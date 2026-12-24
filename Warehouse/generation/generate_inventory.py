"""
Generate an Inventory with configurable dimension and weight distributions and
persist it to SQLite.

Each order's length, width, and height are sampled from a dim_spec; weight is
sampled from a weight_spec.  Both specs support plain distributions and mixture
models, making it easy to produce bimodal, trimodal, or heavy-tailed inventories.

Supported dim distributions
---------------------------
  triangular  low, high, mode (default mode=high → left-skewed toward large)
  uniform     low, high
  normal      mean, std  (clipped to [3, 48])
  beta        alpha, beta, low, high  (beta variate scaled to [low, high])
  mixture     components: [{prob, spec}, ...]  (recursive, picks one component per draw)

Supported weight distributions
-------------------------------
  volume_poisson         Poisson(lam = volume^(1/3))  — default, size-correlated
  volume_scaled_poisson  Poisson(lam = scale * volume^(1/3))  — adjustable scale
  poisson_fixed          Poisson(lam)  — fixed mean, size-independent
  uniform                low, high
  normal                 mean, std  (clipped to [1, ∞))
  mixture                components: [{prob, spec}, ...]

Output layout
-------------
<out_dir>/<name>/
    inventory.db    — SQLite: orders + run_metadata
    params.json     — full parameter record (dim_spec, weight_spec, seed, …)
    stats.json      — per-group counts, dimension / weight / demand summaries
    plots/
        group_sizes.png
        dimensions.png
        weight.png
        demand.png
        volume_vs_weight.png
        singleton_split.png

Usage (CLI)
-----------
python generate_inventory.py [--name NAME] [--num-skus 76500] [--seed 42]
    [--dim-spec '{"dist":"triangular","low":3,"high":48,"mode":48}']
    [--weight-spec '{"dist":"volume_poisson"}']
python generate_inventory.py --help

Callable API (used by generate_profile_suite.py)
-----------------------------------------
from Warehouse.generation.generate_inventory import generate_run, load_inventory_from_db
run_dir  = generate_run(name='default', num_skus=76500, seed=42, out_dir='...')
inventory = load_inventory_from_db(run_dir + '/inventory.db')
"""

import matplotlib
matplotlib.use('Agg')

import argparse
import json
import math
import os
import random
import sqlite3
import sys
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime
from statistics import NormalDist
from matplotlib.patches import Patch

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
from scipy.stats import gaussian_kde

_HERE = os.path.dirname(os.path.abspath(__file__))
_WH   = os.path.dirname(_HERE)           # parent Warehouse/ — output dirs
# repo root on sys.path so package imports resolve when run as a script
# (python Warehouse/generation/generate_inventory.py ...).
_REPO_ROOT = os.path.dirname(_WH)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from Schema import compat as _compat
from Schema import identity as _identity
from Schema import connect as _connect
from Schema import dataset as _dataset
from Schema import shape as _shape
from Warehouse.catalog.Order import Order, StorageHandleConfig
from Warehouse.catalog.Demand import Demand, LineDistribution
from Warehouse.catalog.Inventory_Builder import Inventory
from Warehouse.kernel.regime import FULFILLMENT
from Warehouse.layout.Storage_Primitive import FulfillmentBin, Storage_Type

_DEFAULT_OUT_DIR  = os.path.join(_WH, 'generated', 'inventories')
_HANDLINGS        = ['conveyable', 'non-conveyable']
_CATEGORIES       = ['food', 'clothing', 'electronic', 'furniture', 'seasonal', 'chemical']
_CARTON_MAX_DIM   = 48
_SINGLETON_MAX_DIM = 16

DEFAULT_DIM_SPEC      = {'dist': 'triangular', 'low': 3, 'high': 48, 'mode': 48}
DEFAULT_WEIGHT_SPEC   = {'dist': 'volume_poisson'}
# Demand defaults for plan families: frequency is a fractional pick RATE in (0,1];
# qty_rate is integer units/pick (Order.build clamps it to [MIN_QTY, MAX_QTY]).
DEFAULT_FREQ_SPEC     = {'dist': 'uniform', 'low': 0.0,  'high': 1.0}
DEFAULT_QTY_SPEC      = {'dist': 'uniform', 'low': 1.0,  'high': 20.0}

# Supply model
# ─────────────────────────────────────────────────────────────────────────────
# The catalogue carries NO stock levels (ADR-0002, department-calibration "Field the floor",
# decision 5).  It used to author each SKU's order-up-to quantity and reorder point as
# `coverage_batches x expected_batch_demand` -- a generation batch is not a unit of time, so
# the authored level was a bespoke conversion implicit in the inventory (worth 1,771 store
# days on the reference catalogue).  Every run now derives its levels at setup from a
# declared coverage in DAYS (`Optimization/simconfig/coverage.py`, driven by
# `simdriver/era_coverage.fixed_point` in every mode) and records them in its own planned
# inventory's `stock_levels` table.  What the catalogue keeps of the supply side:
#
# lead_time_mean     = mean batches before a placed order arrives (per-SKU).
#   → 0.0 = immediate; >0 = delayed orders sampled per-SKU at run time.
#
# supply_cv          = coefficient of variation for received reorder quantity.
#   → 0.0 = perfect fulfillment; 0.1 = "ordered 50, got 45".
#   → drawn from HalfNormal(supply_cv_mean) per SKU at profile time.
LEAD_TIME_MEAN_BATCHES:       float = 0.0
LEAD_TIME_CV:                 float = 0.50
SUPPLY_CV_MEAN:               float = 0.0


# ── distribution samplers ──────────────────────────────────────────────────────

def _poisson_rng(lam: float, rng: random.Random) -> int:
    """Knuth's algorithm with normal approximation for large λ."""
    if lam <= 0:
        return 0
    if lam > 30:
        return max(0, round(rng.gauss(lam, math.sqrt(lam))))
    threshold = math.exp(-lam)
    k, p = 0, 1.0
    while p > threshold:
        k += 1
        p *= rng.random()
    return k - 1


def sample_rate(spec: dict, rng: random.Random) -> float:
    """Sample a demand rate (pick frequency or quantity-per-pick) from *spec*.

    Returns a float; the caller (Order.build) clamps frequency to (0,1] and
    qty_rate to the integer range [MIN_QTY, MAX_QTY].  Supported:
      uniform   low, high
      fixed     value
      normal    mean, std
      mixture   components: [{prob, spec}, ...]
    """
    dist = spec.get('dist', 'uniform')
    if dist == 'uniform':
        return rng.uniform(float(spec['low']), float(spec['high']))
    elif dist == 'fixed':
        return float(spec['value'])
    elif dist == 'normal':
        return rng.gauss(float(spec['mean']), float(spec['std']))
    elif dist == 'mixture':
        components = spec['components']
        chosen     = rng.choices(components, weights=[c['prob'] for c in components], k=1)[0]
        return sample_rate(chosen['spec'], rng)
    else:
        raise ValueError(f'Unknown rate distribution: {dist!r}')


def sample_dim(spec: dict, rng: random.Random, max_cap: int = _CARTON_MAX_DIM) -> int:
    """Sample one order dimension from *spec*, clipped to [3, max_cap].

    max_cap is passed down through mixture components so singleton orders
    (max_cap=16) are respected even inside nested mixture specs.
    """
    lo   = 3
    dist = spec.get('dist', 'triangular')

    if dist == 'triangular':
        low  = max(lo, spec.get('low', 3))
        high = min(max_cap, spec.get('high', _CARTON_MAX_DIM))
        mode = min(high, max(low, spec.get('mode', high)))
        return max(lo, min(max_cap, round(rng.triangular(low, high, mode))))

    elif dist == 'uniform':
        low  = max(lo, spec.get('low', 3))
        high = min(max_cap, spec.get('high', _CARTON_MAX_DIM))
        return rng.randint(low, high)

    elif dist == 'normal':
        mean = spec.get('mean', 25.0)
        std  = spec.get('std', 10.0)
        return max(lo, min(max_cap, round(rng.gauss(mean, std))))

    elif dist == 'beta':
        alpha = spec.get('alpha', 2.0)
        beta  = spec.get('beta', 2.0)
        low   = max(lo, spec.get('low', 3))
        high  = min(max_cap, spec.get('high', _CARTON_MAX_DIM))
        v = rng.betavariate(alpha, beta)
        return max(lo, min(max_cap, round(low + v * (high - low))))

    elif dist == 'mixture':
        components = spec['components']
        probs      = [c['prob'] for c in components]
        chosen     = rng.choices(components, weights=probs, k=1)[0]
        return sample_dim(chosen['spec'], rng, max_cap)

    else:
        raise ValueError(f'Unknown dim distribution: {dist!r}')


def sample_weight(spec: dict, length: int, width: int, height: int,
                  rng: random.Random) -> int:
    """Sample order weight from *spec*."""
    dist = spec.get('dist', 'volume_poisson')

    if dist == 'volume_poisson':
        lam = (length * width * height) ** (1 / 3)
        return max(1, _poisson_rng(lam, rng))

    elif dist == 'volume_scaled_poisson':
        scale = spec.get('scale', 1.0)
        lam   = scale * (length * width * height) ** (1 / 3)
        return max(1, _poisson_rng(lam, rng))

    elif dist == 'poisson_fixed':
        lam = float(spec.get('lam', 10.0))
        return max(1, _poisson_rng(lam, rng))

    elif dist == 'uniform':
        low  = int(spec.get('low', 1))
        high = int(spec.get('high', 50))
        return rng.randint(low, high)

    elif dist == 'triangular':
        # Size-independent skewed weight: mode near `low` with a thin tail to `high` is
        # a positive (right) skew — e.g. low=1, mode=2.5, high=10 for light fulfillment SKUs.
        low  = float(spec.get('low', 1.0))
        high = float(spec.get('high', low))
        mode = min(high, max(low, float(spec.get('mode', low))))
        return max(1, round(rng.triangular(low, high, mode)))

    elif dist == 'normal':
        mean = float(spec.get('mean', 20.0))
        std  = float(spec.get('std', 10.0))
        return max(1, round(rng.gauss(mean, std)))

    elif dist == 'mixture':
        components = spec['components']
        probs      = [c['prob'] for c in components]
        chosen     = rng.choices(components, weights=probs, k=1)[0]
        return sample_weight(chosen['spec'], length, width, height, rng)

    else:
        raise ValueError(f'Unknown weight distribution: {dist!r}')


# ── creation plan (per-category SKU families) ──────────────────────────────────

@dataclass
class Family:
    """One category's SKU archetype.  Every *_spec accepts any dist incl. 'mixture'
    (multimodal).  length/width/height are sampled INDEPENDENTLY from their own specs;
    weight from weight_spec; demand from freq_spec (rate in (0,1]) and qty_spec
    (integer units/pick).  handling_split is the per-family (conveyable, non-conveyable)
    propensity; share is the family's relative SKU fraction (normalized across the plan)."""
    category:       str
    share:          float
    handling_split: tuple                       # (conveyable, non-conveyable)
    length_spec:    dict
    width_spec:     dict
    height_spec:    dict
    weight_spec:    dict
    freq_spec:      dict = field(default_factory=lambda: dict(DEFAULT_FREQ_SPEC))
    qty_spec:       dict = field(default_factory=lambda: dict(DEFAULT_QTY_SPEC))
    # Regime tagging for a MIXED catalog.  When handling_override is set (e.g. 'fulfillment'),
    # this family's handling is fixed to it instead of drawn from handling_split — so the SKU
    # carries the fulfillment BinKey.  When cube_sizes is set, each SKU is a cube (L=W=H) drawn
    # from those sizes instead of independent per-dimension samples (fulfillment items are small
    # cubes).  Both None ⇒ ordinary store family, unchanged.
    handling_override: str | None   = None
    cube_sizes:        tuple | None = None


_HANDLING_LABELS = ['conveyable', 'non-conveyable']


def fulfillment_family(share: float = 0.3, cube_sizes: tuple = (4, 6, 8),
                       freq_spec: dict | None = None, qty_spec: dict | None = None) -> 'Family':
    """A ready-made fulfillment family for a mixed catalog: small cubes (4/6/8), tagged with
    the ('fulfillment','fulfillment') BinKey so the planner routes them to fulfillment bins.
    dimension specs are placeholders (cube_sizes overrides them); weight is volume-scaled so
    the small cubes stay light."""
    _dummy = {'dist': 'uniform', 'low': min(cube_sizes), 'high': max(cube_sizes)}
    return Family(
        category='fulfillment', share=share, handling_split=(1.0, 0.0),
        length_spec=_dummy, width_spec=_dummy, height_spec=_dummy,
        weight_spec={'dist': 'volume_poisson'},
        freq_spec=freq_spec or dict(DEFAULT_FREQ_SPEC),
        qty_spec=qty_spec or dict(DEFAULT_QTY_SPEC),
        handling_override='fulfillment', cube_sizes=tuple(cube_sizes),
    )


# Default fulfillment weight: right-skewed, mode ~2.5, capped at 10 (light forward-pick items).
DEFAULT_FF_WEIGHT_SPEC = {'dist': 'triangular', 'low': 1.0, 'mode': 2.5, 'high': 10.0}


def fulfillment_families(total_share: float, *, cube_fraction: float = 0.3,
                         weight_spec: dict | None = None,
                         dim_low: int = 3, dim_high: int = 16,
                         cube_sizes: tuple = (4, 6, 8),
                         freq_spec: dict | None = None,
                         qty_spec: dict | None = None) -> list['Family']:
    """A fulfillment sub-catalog summing to *total_share*: a RECTANGULAR family (independent L/W/H,
    each triangular over [dim_low, dim_high]) plus a small-CUBE family.  Both are tagged
    handling_override='fulfillment' so the planner routes them to fulfillment bins, and both draw
    weight from *weight_spec* (default: right-skewed, mode ~2.5, max 10).

    cube_fraction is the cube share of the fulfillment SKUs (default 0.3 ⇒ rectangles preferred).
    dim_high is capped at 16 so every SKU fits the 16×16×18 FulfillmentBin envelope (footprint 16,
    tallest tier 18).  Returns [rect_family, cube_family]; omit either when its share rounds to 0.
    """
    wspec = dict(weight_spec) if weight_spec else dict(DEFAULT_FF_WEIGHT_SPEC)
    lo    = max(3, int(dim_low))
    hi    = min(16, max(lo, int(dim_high)))
    mode  = (lo + hi) / 2.0
    dim   = {'dist': 'triangular', 'low': lo, 'high': hi, 'mode': mode}
    fspec = freq_spec or dict(DEFAULT_FREQ_SPEC)
    qspec = qty_spec  or dict(DEFAULT_QTY_SPEC)

    cube_share = total_share * cube_fraction
    rect_share = total_share - cube_share
    fams: list[Family] = []
    if rect_share > 0:
        fams.append(Family(
            category='fulfillment', share=rect_share, handling_split=(1.0, 0.0),
            length_spec=dict(dim), width_spec=dict(dim), height_spec=dict(dim),
            weight_spec=dict(wspec), freq_spec=dict(fspec), qty_spec=dict(qspec),
            handling_override='fulfillment',
        ))
    if cube_share > 0:
        fams.append(fulfillment_family(
            share=cube_share, cube_sizes=tuple(cube_sizes),
            freq_spec=dict(fspec), qty_spec=dict(qspec),
        ))
        fams[-1].weight_spec = dict(wspec)   # skewed weight for cubes too (overrides volume_poisson)
    return fams


def build_inventory_from_plan(
    num_skus       : int,
    plan           : list,                      # list[Family]
    seed           : int,
    *,
    lead_time        : float        = 0.0,      # fixed per-SKU lead time (batches) when no range
    lead_time_range  : tuple | None = None,     # (lo, hi): per-SKU lead ~ randint(lo, hi) if set
    supply_cv_max    : float        = 0.15,     # per-SKU supply_cv ~ Uniform(0, supply_cv_max)
    demand_override  : tuple | None = None,     # (freq_spec, qty_spec) overriding every family
) -> Inventory:
    """Build one mixed inventory from a per-category creation plan.

    Per SKU: pick a family by share; handling by the family's propensity; sample each
    dimension independently + weight + demand + the supply side (lead, supply_cv).
    `lead` is the fixed `lead_time` unless `lead_time_range=(lo,hi)` is given, in which case each
    SKU draws lead ~ randint(lo, hi) from a SEPARATE rng — so two profiles built with the same seed
    (e.g. lead 0 vs random) have IDENTICAL physical inventory, differing only in lead.
    All physical guardrails (integer, min 1, caps) are applied inside Order.build.
    NO stock level is authored here: a run derives every SKU's order-up-to and reorder point
    at setup from its declared coverage in days (ADR-0002).
    """
    rng      = random.Random(seed)
    # Dedicated rng for per-SKU lead so it never perturbs the physical-attribute sequence.
    lead_rng = random.Random(seed + 1_000_003) if lead_time_range else None
    fams     = list(plan)
    shares   = [f.share for f in fams]
    orders  = []

    for i in range(num_skus):
        fam      = rng.choices(fams, weights=shares, k=1)[0]
        handling = (fam.handling_override if fam.handling_override
                    else rng.choices(_HANDLING_LABELS, weights=list(fam.handling_split), k=1)[0])

        if fam.cube_sizes:
            # Small cube SKU (fulfillment): one size for all three dimensions.
            L = W = H = rng.choice(list(fam.cube_sizes))
        else:
            L = sample_dim(fam.length_spec, rng, _CARTON_MAX_DIM)
            W = sample_dim(fam.width_spec,  rng, _CARTON_MAX_DIM)
            H = sample_dim(fam.height_spec, rng, _CARTON_MAX_DIM)
        wt = sample_weight(fam.weight_spec, L, W, H, rng)

        fspec, qspec = demand_override if demand_override else (fam.freq_spec, fam.qty_spec)
        freq     = sample_rate(fspec, rng)
        qty_rate = sample_rate(qspec, rng)

        # The rate is clamped to the integer every reader of the file sees (Order.build
        # re-clamps on load) and the law is stamped AT that value -- one value on disk and
        # in memory.
        qr_c     = Order._clamp_int(qty_rate, Order.MIN_QTY, Order.MAX_QTY)

        lead = (lead_rng.randint(int(lead_time_range[0]), int(lead_time_range[1]))
                if lead_time_range else lead_time)
        # per-SKU supply reliability ~ Uniform(0, supply_cv_max): drives the reorder-quantity
        # variation in check_reorders so restocks can split across different storage units.
        sv = rng.uniform(0.0, supply_cv_max) if supply_cv_max > 0.0 else 0.0

        # Fine-grained family label persisted for the distribution plots: fulfillment
        # families collapse to one (handling, category) cell, so record the rect/cube split
        # (and the exact cube size, since a cube has L==W==H) that is otherwise lost here.
        if fam.handling_override == 'fulfillment':
            subtype = f'cube_{L}' if fam.cube_sizes else 'rect'
        else:
            subtype = fam.category

        o = Order.build(
            sku=i + 1, handling=handling, category=fam.category,
            length=L, width=W, height=H, weight=wt,
            relative_frequency=freq, qty_rate=qty_rate,
            lead_time_mean=lead, supply_cv=sv,
            line=LineDistribution.poisson(qr_c),        # the stamped law, at the clamped rate
        )
        o.subtype = subtype
        orders.append(o)

    Order.next_sku = num_skus + 1
    return Inventory(orders)


# ── items sold in both channels ────────────────────────────────────────────────

#: One unit on most fulfillment order lines: max(1, Poisson(1)), 1.37 on average.
DEFAULT_FF_LINE_SPEC = {'dist': 'fixed', 'value': 1}


def fits_fulfillment(order: Order) -> bool:
    """Whether one unit fits a fulfillment bin, turned any way: what decides who sells an item."""
    try:
        FulfillmentBin(order, 1)
    except ValueError:
        return False
    return True


def sell_in_both_channels(inventory: Inventory, plan: list, *, seed: int, popularity: float,
                          freq_spec: dict | None = None, line_spec: dict | None = None,
                          demand_override: tuple | None = None) -> tuple:
    """`(every item as the store sells it, {sku: Order} of those fulfillment sells too)`.

    THE STORE SELLS EVERY ITEM; FULFILLMENT EVERY ITEM OF WHICH ONE UNIT FITS ITS BINS, and nothing else
    decides it.  An item keeps its size and weight.  One drawn from a fulfillment family had no store goods
    type or store demand: it gets both from a store family, drawn by share.  `demand_override`, `(freq_spec,
    qty_spec)`, stands for every family's store demand, as in `build_inventory_from_plan`.

    Its demand in fulfillment is its own: how often it is ordered comes from `freq_spec` and the units on a
    line from `line_spec`.  `popularity` (0 to 1) says how closely an item's rank among the items both sell
    goes together in the two channels: normal scores of the ranks are correlated by that much.

    Everything here is drawn from streams of its own, so the sizes, weights and store demand of the items
    drawn as store items are what they are without it.
    """
    if not 0.0 <= popularity <= 1.0:
        raise ValueError(f'popularity must be 0 to 1, got {popularity!r}')
    families = [f for f in plan if not f.handling_override]
    if not families:
        raise ValueError('the plan has no store family to give an item its goods type')
    rng, shares = random.Random(f'{seed}/store side'), [f.share for f in families]
    orders = []
    for o in inventory.orders:
        if o.storage_type[0] == FULFILLMENT:
            fam = rng.choices(families, weights=shares, k=1)[0]
            handling = rng.choices(_HANDLING_LABELS, weights=list(fam.handling_split), k=1)[0]
            often, many = demand_override or (fam.freq_spec, fam.qty_spec)
            was, o = o, _as(o, handling, fam.category, sample_rate(often, rng), sample_rate(many, rng))
            o.subtype = was.subtype
        orders.append(o)
    both = [o for o in orders if fits_fulfillment(o)]
    rng, normal = random.Random(f'{seed}/fulfillment side'), NormalDist()
    freq_spec, line_spec = freq_spec or dict(DEFAULT_FREQ_SPEC), line_spec or dict(DEFAULT_FF_LINE_SPEC)
    often = sorted(sample_rate(freq_spec, rng) for _ in both)
    by_store = sorted(both, key=lambda o: (o.demand.relative_frequency, o.sku))
    score = {o.sku: popularity * normal.inv_cdf((rank + 0.5) / len(both))
             + math.sqrt(1.0 - popularity ** 2) * rng.gauss(0.0, 1.0) for rank, o in enumerate(by_store)}
    rate = dict(zip(sorted(score, key=lambda sku: (score[sku], sku)), often))
    return Inventory(orders), {o.sku: _as(o, FULFILLMENT, FULFILLMENT, rate[o.sku], sample_rate(line_spec, rng)) for o in both}


def _as(o: Order, handling: str, category: str, freq: float, qty_rate: float) -> Order:
    """The same item sold another way."""
    qty = Order._clamp_int(qty_rate, Order.MIN_QTY, Order.MAX_QTY)
    return Order.build(o.sku, handling, category, o.length, o.width, o.height, o.weight, freq, qty,
                       lead_time_mean=o.lead_time_mean, supply_cv=o.supply_cv, line=LineDistribution.poisson(qty))


# ── inventory builder ──────────────────────────────────────────────────────────

def build_inventory_with_profile(
    num_skus                     : int,
    handling_splits              : list[float],
    category_splits              : list[float],
    singleton_fraction           : float,
    dim_spec                     : dict,
    weight_spec                  : dict,
    seed                         : int,
    lead_time_mean_batches       : float = LEAD_TIME_MEAN_BATCHES,
    lead_time_cv                 : float = LEAD_TIME_CV,
    supply_cv_mean               : float = SUPPLY_CV_MEAN,
) -> Inventory:
    """Build an Inventory from one dimension spec + one weight spec (the profile suite path).

    Bypasses Order.__init__ so any distribution can be used.
    Order.next_sku is reset to 1 at the start of this function.

    Per-SKU attributes (all stored in DB):
      expected_batch_demand = freq × qty_rate
      lead_time_mean    = mean batches before a placed order arrives.
                          0 = immediate.  Sampled per-SKU from N(mean, mean*cv)
                          when lead_time_mean_batches > 0, else fixed at 0.
      supply_cv         = coefficient of variation for received quantity.
                          0.0 = perfect; 0.1 → "ordered 50, got 45".
                          Per-SKU value drawn from HalfNormal(supply_cv_mean).

    NO stock level is authored (ADR-0002): the order-up-to and the reorder point are a run's
    declaration, derived at setup from its coverage in days; the reorder rule at runtime is
    `ideal = equilibrium_qty + pipeline - position; received = max(1, round(N(ideal, ideal*supply_cv)))`
    over the levels the run declared.
    """
    storage = Storage_Type()
    rng     = random.Random(seed)
    Order.next_sku = 1
    orders = []

    for _ in range(num_skus):
        handling     = rng.choices(storage.handling_storage_types, weights=handling_splits, k=1)[0]
        category     = rng.choices(storage.category_storage_types, weights=category_splits, k=1)[0]
        is_singleton = rng.random() < singleton_fraction
        cap          = _SINGLETON_MAX_DIM if is_singleton else _CARTON_MAX_DIM

        l  = sample_dim(dim_spec, rng, cap)
        w  = sample_dim(dim_spec, rng, cap)
        h  = sample_dim(dim_spec, rng, cap)
        wt = sample_weight(weight_spec, l, w, h, rng)

        freq     = rng.uniform(0.0, 1.0)
        qty_rate = rng.uniform(0.5, 20.0)
        expected = freq * qty_rate

        c              = object.__new__(Order)   # noqa: the inline path predates Order.build
        c._sku         = Order.next_sku
        Order.next_sku += 1
        c.storage_type          = (handling, category)
        c.storage_handle_config = StorageHandleConfig(handling, category)
        c.lift_group            = (handling, category)
        c.length       = l
        c.width        = w
        c.height       = h
        c.weight       = wt
        # The rate is clamped to the integer every reader of the file sees (`Order.build`
        # re-clamps on load) and the law is stamped AT that value -- one value on disk and in
        # memory.  `expected` above keeps the drawn float, which is what the recorded
        # `expected_batch_demand` has always been.
        qr_c           = Order._clamp_int(qty_rate, Order.MIN_QTY, Order.MAX_QTY)
        c.demand       = Demand.from_rates(freq, qr_c, LineDistribution.poisson(qr_c))

        c.expected_batch_demand = expected
        # NO stock declaration here (ADR-0002): the four level slots stay UNSET on a generated
        # order, and `declare_stock` is the one thing that ever writes them.

        if lead_time_mean_batches > 0.0:
            lt = rng.gauss(lead_time_mean_batches, lead_time_mean_batches * lead_time_cv)
            c.lead_time_mean = max(0.0, lt)
        else:
            c.lead_time_mean = 0.0

        # Per-SKU supply reliability: abs(N(0, supply_cv_mean)) keeps values ≥ 0.
        # SKUs with higher supply_cv have less predictable fulfillment quantities.
        if supply_cv_mean > 0.0:
            c.supply_cv = abs(rng.gauss(0.0, supply_cv_mean))
        else:
            c.supply_cv = 0.0

        # Order is a slots class with no class-level defaults: assign what __init__ would
        # have (direct non-getattr reads of labor_cost/handle_var exist downstream).
        c.labor_cost = 0.0
        c.handle_var = 0.0

        orders.append(c)

    return Inventory(orders)


# ── DB schema ──────────────────────────────────────────────────────────────────

_SCHEMA = '''
    CREATE TABLE IF NOT EXISTS cartons (   -- persisted table name (data, not code): kept stable across the Order rename
        sku                   INTEGER PRIMARY KEY,
        handling              TEXT    NOT NULL,
        category              TEXT    NOT NULL,
        length                INTEGER NOT NULL,
        width                 INTEGER NOT NULL,
        height                INTEGER NOT NULL,
        weight                INTEGER NOT NULL,
        relative_frequency    REAL    NOT NULL,
        demand_qty_rate       REAL    NOT NULL,
        -- The LINE LAW, stamped per SKU (department-calibration, "Stamp the line distribution
        -- on the SKU"): the family one pick line's quantity is drawn from and its parameters
        -- as JSON (the creation_plan precedent; NULL = the family takes none).  Every reader
        -- -- the sampler, expected_travel, staffing, coverage -- goes through `Demand.line`;
        -- none re-derives a law from demand_qty_rate.  Pre-stamp vintage 0e234fbfc739 lacks
        -- both columns: the `cartons` query's override serves NULLs and the loader
        -- reconstructs Poisson(demand_qty_rate), provenance `assumed`.
        line_family           TEXT    NOT NULL,
        line_params           TEXT,
        expected_batch_demand REAL    NOT NULL DEFAULT 0,
        lead_time_mean        REAL    NOT NULL DEFAULT 0.0,
        supply_cv             REAL    NOT NULL DEFAULT 0.0,
        -- Fine-grained family label for distribution plots: an item drawn from a store family
        -- carries its `category`; one drawn from a fulfillment family, whoever sells it,
        -- 'rect' | 'cube_4' | 'cube_6' | 'cube_8'
        -- (the rect/cube split + cube size that is otherwise lost at Order.build).
        subtype               TEXT
    );
    -- THE ITEMS FULFILLMENT SELLS TOO, with their demand there.  `cartons` is then every item as the store
    -- sells it.  An item is here exactly when one unit of it fits a fulfillment bin
    -- (`sell_in_both_channels`).  Empty on a catalogue whose items belong to one channel each.
    CREATE TABLE IF NOT EXISTS fulfillment_items (
        sku                INTEGER PRIMARY KEY,
        relative_frequency REAL    NOT NULL,
        demand_qty_rate    REAL    NOT NULL,
        line_family        TEXT    NOT NULL,
        line_params        TEXT
    );
    -- THE RUN'S STOCK DECLARATION, and the reason `cartons` no longer holds one (ADR-0002,
    -- department-calibration "Field the floor", decision 5).  A stock level is not a fact
    -- about a SKU: `equilibrium_qty` / `reorder_point` / `stock_plan` used to be authored at
    -- generation as `coverage_batches x expected_batch_demand`, and a generation batch is not
    -- a unit of time -- on the reference catalogue that level was worth 1,771 store days.
    -- Every run now DERIVES its levels at setup from a declared coverage in days
    -- (`Optimization/simconfig/coverage.py`) and records them here, in its own
    -- `planned_inventory.db`, which its workers reload.
    --
    -- A GENERATED CATALOGUE LEAVES THIS TABLE EMPTY.  That emptiness is the contract: no row
    -- means no declaration (`Order.stock_declared()` is False), as against a NULL column,
    -- which would read as an authored level that happens to be missing.  Both files are one
    -- family and one shape -- only the rows differ.
    --
    -- `stock_plan` is the packing the warehouse planner wrote for exactly this quantity, as
    -- JSON run-lengths (NULL = the default pallet/singleton rule).  `pipeline_qty` is the
    -- stamped lead pipeline (department-calibration, "Build the line floor", decision 6 of
    -- "Choose the coverage floor"): `round(d_s x lead)`, the in-transit allowance
    -- `_fire_reorders` adds to the order-up-to.  NULL = not stamped, and
    -- `Order.pipeline_allowance` falls back to the rp x lead / (lead + 1) heuristic.
    -- Vintages 0e234fbfc739 / 4ff06991df47 / 025f4b1548a9 carry all four in `cartons`
    -- instead; their `stock_levels` overrides read them from there, so an archived planned
    -- inventory still yields the levels its run fielded.
    CREATE TABLE IF NOT EXISTS stock_levels (
        sku             INTEGER PRIMARY KEY,
        equilibrium_qty INTEGER NOT NULL,
        reorder_point   INTEGER NOT NULL,
        stock_plan      TEXT,
        pipeline_qty    INTEGER
    );
    CREATE TABLE IF NOT EXISTS run_metadata (
        key   TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    -- Structured, queryable record of the creation plan: one row per
    -- (handling, storage_type/category, order parameter).  The distribution
    -- "family" is `distribution` (e.g. triangular / normal / mixture /
    -- volume_poisson); its parameters are a JSON string in `params` (NULL when
    -- the distribution takes none, e.g. volume_poisson).  Populated only for
    -- creation-plan builds (the legacy single-spec path leaves it empty).
    CREATE TABLE IF NOT EXISTS creation_plan (
        handling       TEXT NOT NULL,
        storage_type   TEXT NOT NULL,   -- category
        parameter      TEXT NOT NULL,   -- length | width | height | weight | relative_frequency | quantity
        distribution   TEXT NOT NULL,   -- distribution family / name
        params         TEXT,            -- JSON string of distribution params (NULL if none)
        handling_share REAL NOT NULL,   -- this handling's propensity within the family
        family_share   REAL NOT NULL,   -- the family's relative SKU share
        PRIMARY KEY (handling, storage_type, parameter)
    );
'''

# (Family attr → order parameter name) for the creation_plan table rows.
_PLAN_PARAM_SPECS = [
    ('length',    'length_spec'),
    ('width',     'width_spec'),
    ('height',    'height_spec'),
    ('weight',    'weight_spec'),
    ('relative_frequency', 'freq_spec'),
    ('quantity',  'qty_spec'),
]
_HANDLINGS_ORDER = ['conveyable', 'non-conveyable']


#: The ONE ordered DDL list: `_init_db` executes it and the declared shape is BUILT from it, so
#: the declaration cannot drift from what the writer creates.  `_SCHEMA` is a multi-statement
#: script, hence the single-element tuple — `_shape.shape_of_ddl` dispatches to `executescript`.
#: No `_identity.meta_ddl(...)` entry here: this family stamps into `run_metadata`, which the
#: script above ALREADY declares (with a stricter `value TEXT NOT NULL`).  A family whose meta
#: table were created only by `stamp()` could never have observed == declared.
_ALL_DDL = (_SCHEMA,)


# ── Schema identity ───────────────────────────────────────────────────────────
# Registered here, in the writer, so `Schema/` stays a stdlib-only leaf that imports no writer
# (context/architecture.yml forbids `schema -> generation`).

def declared_inventory_shape() -> dict:
    return _shape.shape_of_ddl(_ALL_DDL)


#: ONE family covers both `inventory.db` (the generated catalogue) and `planned_inventory.db`
#: (the grown/stock-planned copy the sim workers reload).  They are the same family because they
#: are the same FILE SHAPE: `save_inventory_to_db` writes both through this `_init_db`, so both
#: carry cartons + run_metadata + creation_plan and hash identically.  Identity is a property of
#: the schema, not of the role a file plays — a second family would be a second name for one
#: shape, and would have to be kept in step by hand for no gain.  (context/artifacts.yml lists
#: only `tables: [cartons]` for planned_inventory.db because that is the table its READER needs;
#: that is a subset claim about consumption, not a claim that the other two are absent.)
#: A shape that exists in the cold archive and is DELIBERATELY NOT vetted.  Derived from the
#: `planned_inventory.db` of `comparison_20260623_150217`, recorded so nobody re-derives it and
#: assumes the omission was an oversight: its `cartons` table has `demand_frequency` where every
#: later one has `relative_frequency` + `subtype`.  `load_inventory_from_db` selects
#: `relative_frequency` BY NAME, so that file cannot be loaded at all — vetting it would promise
#: a read that raises `OperationalError` two lines later, with a worse message.
UNVETTED_ARCHIVE_INVENTORY_SCHEMA_ID = 'c59cc6aa5fd3'

#: The vintage BEFORE the line law was stamped on the SKU: every generated `inventory.db` and
#: every frozen `planned_inventory.db` from 2026-07-09 to 2026-09-06 (the reference pair
#: included) — `cartons` without `line_family` / `line_params`.  Still vetted: the `cartons`
#: query's override below serves the two columns as NULL and `load_inventory_from_db`
#: reconstructs Poisson(demand_qty_rate) with provenance `assumed`; regeneration is never
#: forced, and the staffing record names the reconstruction (`calibration[<pair>].line_law`).
PRE_LINE_LAW_INVENTORY_SCHEMA_ID = '0e234fbfc739'

#: The vintage BEFORE the lead pipeline was stamped on the SKU: every file written between
#: the line-law stamp and the line floor (both 2026-09-06) — `cartons` with the two line-law
#: columns and without `pipeline_qty`.  Still vetted: its `cartons` override serves the column
#: as NULL and `Order.pipeline_allowance` falls back to the manager's heuristic, which is what
#: every run of that vintage fired.  Nothing is regenerated.
PRE_PIPELINE_INVENTORY_SCHEMA_ID = '4ff06991df47'

#: The vintage BEFORE the stock declaration left the catalogue (ADR-0002): `cartons` still
#: carrying `equilibrium_qty` / `reorder_point` / `stock_plan` / `pipeline_qty` and no
#: `stock_levels` table — every file written between the line floor (2026-09-06) and this
#: change.  Still vetted, and the `stock_levels` override below is what makes it readable: it
#: reads the four columns out of THAT vintage's `cartons`, so an archived planned inventory
#: still yields the levels its run fielded, under the same logical names.  A generated
#: catalogue of this vintage yields its AUTHORED levels — the loader reports what the file
#: says; whether to keep them is the caller's business, and every run re-derives.
PRE_STOCK_SPLIT_INVENTORY_SCHEMA_ID = '025f4b1548a9'

#: The vintage BEFORE items were sold in both channels: every file written between the stock split
#: (2026-09-07) and 2026-12-23, without `fulfillment_items`.  It still loads; its items belong to one channel.
PRE_BOTH_CHANNELS_INVENTORY_SCHEMA_ID = '4536857cb860'

INVENTORY_DB_FAMILY = _identity.register(_identity.Family(
    name='inventory_db',
    declared_shape=declared_inventory_shape,
    meta_table='run_metadata',      # already declared above; shared with the params_json row
    # Commit windows: dce445b.. (2026-07-09) to the line-law stamp (43a8dce2, 2026-09-06), the
    # line-law stamp to the line floor (same day), and the line floor to the stock split
    # (2026-09-07).  Before the first entry landed the tuple was empty by RESULT, not omission:
    # every file from 2026-07-09 on re-derived to one id.
    known_ids=(PRE_LINE_LAW_INVENTORY_SCHEMA_ID, PRE_PIPELINE_INVENTORY_SCHEMA_ID,
               PRE_STOCK_SPLIT_INVENTORY_SCHEMA_ID, PRE_BOTH_CHANNELS_INVENTORY_SCHEMA_ID),
))

# ── the read, by NAME (Schema.dataset) ────────────────────────────────────────
# The publisher side of the versioned read: `load_inventory_from_db` binds a file to ITS OWN
# vintage and asks for `cartons` and `stock_levels`; the current shape is served by the
# canonical SQL, each earlier vintage by its override, and the consumer never branches on a
# version.  `:limit` is SQLite's `LIMIT -1` = no limit.  New columns go at the END of
# `_CARTON_COLS`, so every older override is "the prefix it has + NULLs for the rest".
_CARTON_COLS = ('sku', 'handling', 'category', 'length', 'width', 'height', 'weight',
                'relative_frequency', 'demand_qty_rate', 'lead_time_mean', 'supply_cv',
                'line_family', 'line_params')
_dataset.register_query(_dataset.Query(
    name='cartons', family='inventory_db',
    sql='SELECT ' + ', '.join(_CARTON_COLS) + ' FROM cartons ORDER BY sku LIMIT :limit',
    columns=_CARTON_COLS,
    tables={'cartons': _CARTON_COLS}))

#: The run's stock declaration, by logical name.  ONE query serves both physical homes: the
#: `stock_levels` table on a current file, and `cartons` on every older vintage — which is
#: exactly what the per-vintage override mechanism is for.  A consumer asks for the levels and
#: never learns which table answered.
_LEVEL_COLS = ('sku', 'equilibrium_qty', 'reorder_point', 'stock_plan', 'pipeline_qty')
_dataset.register_query(_dataset.Query(
    name='stock_levels', family='inventory_db',
    sql='SELECT ' + ', '.join(_LEVEL_COLS) + ' FROM stock_levels ORDER BY sku LIMIT :limit',
    columns=_LEVEL_COLS,
    tables={'stock_levels': _LEVEL_COLS}))


#: The items fulfillment sells too.  An older vintage has no such table and no such item.
_FULFILLMENT_COLS = ('sku', 'relative_frequency', 'demand_qty_rate', 'line_family', 'line_params')
_dataset.register_query(_dataset.Query(
    name='fulfillment_items', family='inventory_db',
    sql='SELECT ' + ', '.join(_FULFILLMENT_COLS) + ' FROM fulfillment_items ORDER BY sku',
    columns=_FULFILLMENT_COLS,
    tables={'fulfillment_items': _FULFILLMENT_COLS}))
_NO_FULFILLMENT_ITEMS = ('SELECT sku, relative_frequency, demand_qty_rate, NULL AS line_family, NULL AS line_params '
                         'FROM cartons WHERE 0')


def _cartons_override_sql(n_present: int) -> str:
    """The `cartons` query for a vintage holding the first `n_present` of `_CARTON_COLS`:
    the columns it has by name, every later one as NULL, in the canonical order."""
    have = _CARTON_COLS[:n_present]
    missing = _CARTON_COLS[n_present:]
    return ('SELECT ' + ', '.join(have)
            + ''.join(f', NULL AS {c}' for c in missing)
            + ' FROM cartons ORDER BY sku LIMIT :limit')


def _levels_from_cartons_sql(*, pipeline: bool) -> str:
    """The `stock_levels` query for a pre-split vintage, which holds the declaration in
    `cartons`.  `pipeline=False` is a vintage older than the stamp: the column is served NULL
    and `Order.pipeline_allowance` falls back to the manager's heuristic, as those runs fired.
    """
    return ('SELECT sku, equilibrium_qty, reorder_point, stock_plan, '
            + ('pipeline_qty' if pipeline else 'NULL AS pipeline_qty')
            + ' FROM cartons ORDER BY sku LIMIT :limit')


# `cartons`: only the pre-line-law vintage is short of a column now — the other two hold every
# name the canonical SQL selects, so they are served by it unchanged.
_dataset.override('inventory_db', 'cartons', PRE_LINE_LAW_INVENTORY_SCHEMA_ID,
                  _cartons_override_sql(len(_CARTON_COLS) - 2))   # no law
_dataset.override('inventory_db', 'stock_levels', PRE_LINE_LAW_INVENTORY_SCHEMA_ID,
                  _levels_from_cartons_sql(pipeline=False))
_dataset.override('inventory_db', 'stock_levels', PRE_PIPELINE_INVENTORY_SCHEMA_ID,
                  _levels_from_cartons_sql(pipeline=False))
_dataset.override('inventory_db', 'stock_levels', PRE_STOCK_SPLIT_INVENTORY_SCHEMA_ID,
                  _levels_from_cartons_sql(pipeline=True))


for _before in (PRE_LINE_LAW_INVENTORY_SCHEMA_ID, PRE_PIPELINE_INVENTORY_SCHEMA_ID, PRE_STOCK_SPLIT_INVENTORY_SCHEMA_ID,
                PRE_BOTH_CHANNELS_INVENTORY_SCHEMA_ID):
    _dataset.override('inventory_db', 'fulfillment_items', _before, _NO_FULFILLMENT_ITEMS)


def _init_db(db_path: str) -> sqlite3.Connection:
    parent = os.path.dirname(os.path.abspath(db_path))
    if parent:
        os.makedirs(parent, exist_ok=True)   # sqlite can't create missing dirs
    # TRUNCATE-FRESH (user decision): the DDL is CREATE IF NOT EXISTS and every write is
    # INSERT OR REPLACE, so regenerating a SMALLER catalogue over an existing --name dir would
    # silently keep the stale rows beyond the new range.  The exact hazard sim_assets guards for
    # planned_inventory.db with the same os.remove; the descriptor's fresh params_digest is what
    # makes the regeneration detectable downstream.
    if os.path.exists(db_path):
        print(f'[inventory] regenerating {db_path} FRESH (stale-row guard: existing file removed)')
        try:
            os.remove(db_path)
        except PermissionError as exc:
            raise SystemExit(
                f'cannot regenerate {db_path}: the file is open in another process '
                f'(a viewer, a notebook, an analysis run?). Close it and retry. ({exc})'
            ) from exc
    conn = sqlite3.connect(db_path)
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('PRAGMA synchronous=NORMAL')
    for stmt in _ALL_DDL:
        conn.executescript(stmt)
    # STRICT: this is an interactive data-gen CLI.  Producing a catalogue whose shape has no
    # committed document would make it unrecoverable at the next DDL change, and the fix is
    # one command — stopping here costs nothing.
    _compat.stamp_checked(conn, INVENTORY_DB_FAMILY, strict=True)
    conn.commit()
    return conn


# ── save / load ────────────────────────────────────────────────────────────────

def save_inventory_to_db(inventory: Inventory, db_path: str, params: dict, fulfillment: dict | None = None) -> None:
    """Write an inventory to `db_path`: the SKUs' own facts into `cartons`, and — only for the
    orders a run has DECLARED a level on — the declaration into `stock_levels`.

    A generated catalogue declares nothing, so its `stock_levels` is empty; a run's
    `planned_inventory.db` carries one row per fielded SKU (ADR-0002).  Both are one shape.
    `fulfillment` is `{sku: Order}` of the items fulfillment sells too (`sell_in_both_channels`).
    """
    conn = _init_db(db_path)
    rows = []
    levels = []
    for c in inventory.orders:
        rows.append((
            c.sku, c.storage_type[0], c.storage_type[1],
            c.length, c.width, c.height, c.weight,
            c.demand.relative_frequency, c.demand.quantity_rate,
            *c.demand.line.to_row(),
            getattr(c, 'expected_batch_demand', 0.0),
            getattr(c, 'lead_time_mean',        0.0),
            getattr(c, 'supply_cv',             0.0),
            getattr(c, 'subtype', None),
        ))
        if c.stock_declared():
            sp = getattr(c, 'stock_plan', None)
            levels.append((
                c.sku, int(c.equilibrium_qty), int(c.reorder_point),
                json.dumps(sp) if sp else None,
                getattr(c, 'pipeline_qty', None),   # the era's stamp; NULL = not stamped
            ))
    conn.executemany(
        'INSERT OR REPLACE INTO cartons '
        '(sku, handling, category, length, width, height, weight, '
        ' relative_frequency, demand_qty_rate, line_family, line_params, expected_batch_demand, '
        ' lead_time_mean, supply_cv, subtype) '
        'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
        rows,
    )
    if fulfillment:
        strange = set(fulfillment) - {c.sku for c in inventory.orders}
        if strange:
            raise ValueError(f'the store does not sell {sorted(strange)[:5]}, so fulfillment cannot')
        conn.executemany('INSERT INTO fulfillment_items VALUES (?,?,?,?,?)', [
            (sku, o.demand.relative_frequency, o.demand.quantity_rate, *o.demand.line.to_row())
            for sku, o in sorted(fulfillment.items())])
    if levels:
        conn.executemany(
            'INSERT OR REPLACE INTO stock_levels '
            '(sku, equilibrium_qty, reorder_point, stock_plan, pipeline_qty) '
            'VALUES (?,?,?,?,?)',
            levels,
        )
    conn.execute('INSERT OR REPLACE INTO run_metadata VALUES (?,?)',
                 ('params_json', json.dumps(params, indent=2)))

    # Structured creation-plan rows (present only for creation-plan builds).
    plan = params.get('creation_plan')
    if plan:
        _save_creation_plan(conn, plan)

    conn.commit()                        # connect.close checkpoints, it does not commit
    _connect.close(conn)


def _save_creation_plan(conn: sqlite3.Connection, plan: list) -> None:
    """Write one creation_plan row per (handling, category, parameter).  `plan` is the
    list of family dicts (dataclasses.asdict(Family)); each *_spec is split into its
    distribution name + a JSON params string (NULL when the distribution takes none)."""
    rows = []
    for fam in plan:
        cat    = fam['category']
        fshare = fam['share']
        # A family with handling_override (e.g. fulfillment) is a single handling, not a
        # conveyable/non-conveyable split — store one row per parameter under that handling
        # so the label matches the SKUs' actual handling (and the plots find their data).
        override = fam.get('handling_override')
        hlist    = ([(override, 1.0)] if override
                    else list(zip(_HANDLINGS_ORDER, fam['handling_split'])))
        # storage_type keys the row (PK: handling, storage_type, parameter).  The two
        # fulfillment families share handling='fulfillment' AND category='fulfillment', so
        # keying on category would collide and INSERT OR REPLACE would drop the rect family.
        # Key fulfillment rows by their family label ('rect' | 'cube') so both survive; store
        # families keep their category (matches how the plots look them up).
        storage_type = ('cube' if fam.get('cube_sizes') else 'rect') if override else cat
        for handling, hshare in hlist:
            for param_name, spec_key in _PLAN_PARAM_SPECS:
                spec   = fam[spec_key]
                dist   = spec.get('dist')
                pdict  = {k: v for k, v in spec.items() if k != 'dist'}
                rows.append((handling, storage_type, param_name, dist,
                             json.dumps(pdict) if pdict else None,
                             float(hshare), float(fshare)))
    conn.executemany(
        'INSERT OR REPLACE INTO creation_plan '
        '(handling, storage_type, parameter, distribution, params, handling_share, family_share) '
        'VALUES (?,?,?,?,?,?,?)',
        rows,
    )


def load_inventory_from_db(db_path: str, limit: int | None = None) -> Inventory:
    """Reconstruct an Inventory from a DB written by save_inventory_to_db.

    Bound to the file's OWN vintage (`Schema.dataset.bind`) and read by NAME (the `cartons`
    query above): the current shape serves the stamped line law; the pre-stamp vintage's
    override serves NULLs and the law is reconstructed as Poisson(demand_qty_rate) with
    provenance `assumed` -- built by `Order.build` from the CLAMPED rate, which is exactly
    what every pre-stamp load sampled.  Every order is rebuilt through Order.build, so the
    same physical guardrails (integer dims/weight, min-1, caps) are enforced on load as on
    generation.

    The STOCK DECLARATION rides a second named query (ADR-0002).  A file that declares one --
    a run's own planned inventory, or any pre-split vintage, whose override reads the four
    columns out of `cartons` -- has `declare_stock` called for each SKU it names; a generated
    catalogue declares nothing and its orders come back with the level slots UNSET, which
    `Order.stock_declared()` reports.  The two reads share `ORDER BY sku LIMIT :limit`, so a
    limited load sees the same SKUs on both sides.

    HARD FAIL on an unvetted shape, and of the six wired checks this is the least negotiable:
    every caller is a simulation about to consume ~500 GB of compute and WRITE the result.
    `bind` raises `UnsupportedSchema` naming the id and the whole structural diff before a
    single row is read, and `UnsupportedQuery` if a vetted vintage has no SQL to serve it --
    never a bare `OperationalError: no such column` that says nothing about WHICH vintage.
    """
    lim = -1 if limit is None else int(limit)
    with _dataset.bind(db_path, 'inventory_db') as ds:
        rows = ds.query('cartons', limit=lim)
        levels = {int(r['sku']): r for r in ds.query('stock_levels', limit=lim)}

    orders = []
    max_sku = 0
    for r in rows:
        fam = r['line_family']
        line = LineDistribution.from_row(fam, r['line_params'], 'declared') if fam else None
        sku = int(r['sku'])
        c = Order.build(
            sku=sku, handling=r['handling'], category=r['category'],
            length=r['length'], width=r['width'], height=r['height'], weight=r['weight'],
            relative_frequency=r['relative_frequency'], qty_rate=r['demand_qty_rate'],
            lead_time_mean=r['lead_time_mean'], supply_cv=r['supply_cv'], line=line)
        lv = levels.get(sku)
        if lv is not None:
            raw_sp = lv['stock_plan']
            # JSON stores tuples as lists; restore (is_singleton, qty, count) tuples.
            stock_plan = ([(bool(s), int(q), int(n)) for s, q, n in json.loads(raw_sp)]
                          if raw_sp else None)
            c.declare_stock(lv['equilibrium_qty'], lv['reorder_point'],
                            stock_plan=stock_plan,
                            pipeline_qty=lv['pipeline_qty'])   # NULL = not stamped
        orders.append(c)
        max_sku = max(max_sku, sku)

    Order.next_sku = max_sku + 1
    return Inventory(orders)


def load_fulfillment_items(db_path: str, inventory: Inventory) -> dict:
    """`{sku: Order}`: the items of `inventory`, loaded from the same file, that fulfillment sells too, each with
    its demand there.  Empty where every item belongs to one channel."""
    own = {o.sku: o for o in inventory.orders}
    with _dataset.bind(db_path, 'inventory_db') as ds:
        rows = ds.query('fulfillment_items')
    out = {}
    for r in rows:
        o = own.get(int(r['sku']))
        if o is not None:                               # a limited load
            out[o.sku] = Order.build(
                o.sku, FULFILLMENT, FULFILLMENT, o.length, o.width, o.height, o.weight, r['relative_frequency'],
                r['demand_qty_rate'], lead_time_mean=o.lead_time_mean, supply_cv=o.supply_cv,
                line=LineDistribution.from_row(r['line_family'], r['line_params'], 'declared'))
    return out


def load_run_inventory(path: str, limit: int | None = None) -> Inventory:
    """The ONE loader both the parent (`sim_assets.build_shared_assets`) and the workers
    (`strategy_runner._build_arm`) use for a run's inventory.

    It is a thin pass-through today, and the reason it survives as a named seam is the reason
    it stopped branching.  It used to CLEAR the `pipeline_qty` stamp on a flag-off load, so the
    manager's `rp x lead / (lead + 1)` heuristic stood byte for byte whatever file was handed
    in.  That guard existed because the era was the only regime that declared its own levels;
    flag-off inherited the catalogue's authored ones and had to stay byte-identical with the
    archive.  Since ADR-0002 there is ONE planner contract: every run declares its levels at
    setup, in days, and stamps the lead pipeline that goes with them ("Field the floor",
    decision 6).  Honouring the stamp in one mode and discarding it in the other would field a
    level whose reorder point encodes a LINE while pricing its pipeline by a heuristic that
    assumes the reorder point encodes lead-time demand -- the exact defect the stamp was
    introduced to fix.  The era flag now decides only whether the clock cuts and caps.

    It lives HERE, beside the loader it wraps, and not in `sim_assets` where it was written:
    that module imports CONFIG at module level, and the worker importing this function from
    it inside `_build_arm` dragged CONFIG into every spawned process -- past an import-time
    guard that could not see a function-body import (`Tests/unit/test_config_reaches_the_worker.py`
    now walks those too).  `sim_assets` re-exports the name for its parent-side callers.
    """
    return load_inventory_from_db(path, limit=limit)


# ── statistics ─────────────────────────────────────────────────────────────────

def compute_stats(df: pd.DataFrame) -> dict:
    def _summary(s: pd.Series) -> dict:
        return {
            'min': float(s.min()), 'max': float(s.max()),
            'mean': float(s.mean()), 'median': float(s.median()), 'std': float(s.std()),
            'p25': float(s.quantile(0.25)), 'p75': float(s.quantile(0.75)),
            'p95': float(s.quantile(0.95)),
        }

    df = df.copy()
    df['volume'] = df['length'] * df['width'] * df['height']

    groups = {}
    for (h, c), sub in df.groupby(['handling', 'category']):
        groups[f'{h}/{c}'] = {'count': int(len(sub)), 'fraction': float(len(sub) / len(df))}

    return {
        'total_skus'        : int(len(df)),
        'groups'            : groups,
        'handling_counts'   : df['handling'].value_counts().to_dict(),
        'category_counts'   : df['category'].value_counts().to_dict(),
        'singleton_count'   : int(df['is_singleton'].sum()),
        'singleton_fraction': float(df['is_singleton'].mean()),
        'dimensions'        : {
            'length': _summary(df['length']),
            'width' : _summary(df['width']),
            'height': _summary(df['height']),
            'volume': _summary(df['volume']),
        },
        'weight': _summary(df['weight']),
        'demand': {
            'relative_frequency': _summary(df['relative_frequency']),
            'quantity_rate'     : _summary(df['demand_qty_rate']),
        },
        'lead_time_mean' : _summary(df['lead_time_mean'])  if 'lead_time_mean'  in df.columns else {},
        'supply_cv'      : _summary(df['supply_cv'])       if 'supply_cv'       in df.columns else {},
    }


# ── plots ──────────────────────────────────────────────────────────────────────

# Footer watermark naming the generated inventory; set per-run in generate_run().
_WATERMARK: str = ''


def _save_close(fig, path: str) -> None:
    if _WATERMARK:
        fig.text(0.995, 0.004, _WATERMARK, ha='right', va='bottom',
                 fontsize=7, color='0.55', alpha=0.85)
    fig.savefig(path, dpi=150, bbox_inches='tight')
    plt.close(fig)


def plot_group_sizes(df: pd.DataFrame, out_dir: str, title_suffix: str = '') -> None:
    groups = df.groupby(['handling', 'category']).size().reset_index(name='count')
    labels = [f"{r['handling'][:4]}\n{r['category']}" for _, r in groups.iterrows()]
    colors = ['#5b9bd5' if h == 'conveyable' else '#f4a030' for h in groups['handling']]

    fig, ax = plt.subplots(figsize=(13, 5))
    ax.bar(range(len(groups)), groups['count'], color=colors, alpha=0.85, edgecolor='white')
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels(labels, fontsize=9)
    ax.set_ylabel('SKU count')
    ax.set_title(f'SKU count by (handling × category) group{title_suffix}', fontweight='bold')
    ax.grid(axis='y', alpha=0.3)
    ax.legend(handles=[Patch(color='#5b9bd5', label='conveyable'),
                       Patch(color='#f4a030', label='non-conveyable')], fontsize=9)
    _save_close(fig, os.path.join(out_dir, 'group_sizes.png'))


def plot_dimensions(df: pd.DataFrame, out_dir: str, title_suffix: str = '') -> None:
    df = df.copy()
    df['volume'] = df['length'] * df['width'] * df['height']

    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    fig.suptitle(f'Order Dimension Distributions{title_suffix}', fontsize=13, fontweight='bold')
    for ax, col, title in [
        (axes[0, 0], 'length', 'Length'),
        (axes[0, 1], 'width',  'Width'),
        (axes[1, 0], 'height', 'Height'),
        (axes[1, 1], 'volume', 'Volume  (L × W × H)'),
    ]:
        vals = df[col].values
        ax.hist(vals, bins=60, color='#5b9bd5', alpha=0.75, edgecolor='white')
        ax.axvline(vals.mean(),     color='red',    lw=1.5, linestyle='--', label=f'Mean   {vals.mean():.1f}')
        ax.axvline(np.median(vals), color='orange', lw=1.5, linestyle=':',  label=f'Median {np.median(vals):.1f}')
        ax.set_title(title, fontsize=10)
        ax.set_ylabel('Count')
        ax.legend(fontsize=8)
        ax.grid(axis='y', alpha=0.3)
    plt.tight_layout()
    _save_close(fig, os.path.join(out_dir, 'dimensions.png'))


def plot_weight(df: pd.DataFrame, out_dir: str, title_suffix: str = '') -> None:
    vals = df['weight'].values
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5))
    fig.suptitle(f'Order Weight Distribution{title_suffix}', fontsize=13, fontweight='bold')

    axes[0].hist(vals, bins=80, color='#70ad47', alpha=0.75, edgecolor='white')
    axes[0].axvline(vals.mean(),     color='red',    lw=1.5, linestyle='--', label=f'Mean   {vals.mean():.1f}')
    axes[0].axvline(np.median(vals), color='orange', lw=1.5, linestyle=':',  label=f'Median {np.median(vals):.1f}')
    axes[0].set_xlabel('Weight');  axes[0].set_ylabel('Count')
    axes[0].set_title('Histogram');  axes[0].legend(fontsize=9);  axes[0].grid(axis='y', alpha=0.3)

    if len(vals) > 1 and vals.max() > vals.min():
        kde = gaussian_kde(vals, bw_method='silverman')
        xs  = np.linspace(vals.min(), vals.max(), 500)
        axes[1].fill_between(xs, kde(xs), alpha=0.4, color='#70ad47')
        axes[1].plot(xs, kde(xs), color='#70ad47', lw=2)
        axes[1].axvline(vals.mean(),     color='red',    lw=1.5, linestyle='--')
        axes[1].axvline(np.median(vals), color='orange', lw=1.5, linestyle=':')
    axes[1].set_xlabel('Weight');  axes[1].set_ylabel('Density')
    axes[1].set_title('KDE');  axes[1].grid(alpha=0.3)
    plt.tight_layout()
    _save_close(fig, os.path.join(out_dir, 'weight.png'))


def plot_demand(df: pd.DataFrame, out_dir: str) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.5))
    fig.suptitle('Demand Distributions', fontsize=13, fontweight='bold')
    for ax, col, title, color in [
        (axes[0], 'relative_frequency', 'Relative Frequency', '#5b9bd5'),
        (axes[1], 'demand_qty_rate',    'Quantity Rate',      '#f4a030'),
    ]:
        vals = df[col].values
        ax.hist(vals, bins=50, color=color, alpha=0.75, edgecolor='white')
        ax.axvline(vals.mean(),     color='red',    lw=1.5, linestyle='--', label=f'Mean   {vals.mean():.3f}')
        ax.axvline(np.median(vals), color='orange', lw=1.5, linestyle=':',  label=f'Median {np.median(vals):.3f}')
        ax.set_xlabel(title);  ax.set_ylabel('Count')
        ax.set_title(title);  ax.legend(fontsize=9);  ax.grid(axis='y', alpha=0.3)
    plt.tight_layout()
    _save_close(fig, os.path.join(out_dir, 'demand.png'))



def plot_volume_vs_weight(df: pd.DataFrame, out_dir: str, title_suffix: str = '') -> None:
    df = df.copy()
    df['volume'] = df['length'] * df['width'] * df['height']
    fig, ax = plt.subplots(figsize=(9, 6))
    hb = ax.hexbin(df['volume'], df['weight'], gridsize=60, cmap='YlOrRd', mincnt=1)
    fig.colorbar(hb, ax=ax, label='SKU count')
    ax.set_xlabel('Volume  (L × W × H)', fontsize=10)
    ax.set_ylabel('Weight', fontsize=10)
    ax.set_title(f'Volume vs Weight  (hex-bin){title_suffix}', fontsize=12, fontweight='bold')
    ax.grid(alpha=0.2)
    _save_close(fig, os.path.join(out_dir, 'volume_vs_weight.png'))


def plot_singleton_split(df: pd.DataFrame, out_dir: str) -> None:
    sing = df[df['is_singleton'] == 1]
    pall = df[df['is_singleton'] == 0]
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))
    fig.suptitle('Singleton vs pallet-range dimension distributions', fontsize=12, fontweight='bold')
    for ax, col in zip(axes, ['length', 'width', 'height']):
        ax.hist(pall[col], bins=40, color='#5b9bd5', alpha=0.6, edgecolor='white', label=f'Pallet  n={len(pall):,}')
        ax.hist(sing[col], bins=20, color='#f4a030', alpha=0.7, edgecolor='white', label=f'Singleton  n={len(sing):,}')
        ax.set_title(col.capitalize());  ax.set_ylabel('Count')
        ax.legend(fontsize=8);  ax.grid(axis='y', alpha=0.3)
    plt.tight_layout()
    _save_close(fig, os.path.join(out_dir, 'singleton_split.png'))


def plot_dim_kde_overlay(df: pd.DataFrame, out_dir: str, title_suffix: str = '') -> None:
    """Overlay KDE curves for each dimension on a single plot."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    fig.suptitle(f'Dimension KDE{title_suffix}', fontsize=12, fontweight='bold')

    for col, color in [('length', '#5b9bd5'), ('width', '#f4a030'), ('height', '#70ad47')]:
        vals = np.asarray(df[col], dtype=float)
        if vals.max() > vals.min():
            kde = gaussian_kde(vals, bw_method='silverman')
            xs  = np.linspace(vals.min(), vals.max(), 400)
            axes[0].plot(xs, kde(xs), lw=2, color=color, label=col)
    axes[0].set_xlabel('Dimension value');  axes[0].set_ylabel('Density')
    axes[0].set_title('Length / Width / Height KDE')
    axes[0].legend(fontsize=9);  axes[0].grid(alpha=0.3)

    df = df.copy()
    df['volume'] = df['length'] * df['width'] * df['height']
    v = np.asarray(df['volume'], dtype=float)
    if v.max() > v.min():
        kde = gaussian_kde(v, bw_method='silverman')
        xs  = np.linspace(v.min(), v.max(), 400)
        axes[1].fill_between(xs, kde(xs), alpha=0.3, color='#5b9bd5')
        axes[1].plot(xs, kde(xs), lw=2, color='#5b9bd5')
    axes[1].set_xlabel('Volume');  axes[1].set_ylabel('Density')
    axes[1].set_title('Volume KDE');  axes[1].grid(alpha=0.3)
    plt.tight_layout()
    _save_close(fig, os.path.join(out_dir, 'dim_kde.png'))


# ── creation-plan distribution plots ────────────────────────────────────────────

# (order parameter name, dataframe column, value range for histogram bins)
_CP_PARAMS = [
    ('length',    'length',           (1, 48)),
    ('width',     'width',            (1, 48)),
    ('height',    'height',           (1, 48)),
    ('weight',    'weight',           (1, 200)),
    ('relative_frequency', 'relative_frequency', (0, 1)),
    ('quantity',  'demand_qty_rate',  (1, 20)),
]
_CONV_COLOR, _NCONV_COLOR, _FF_COLOR = '#5b9bd5', '#f4a030', '#70ad47'
# Canonical handling → colour (also fixes column order). Fulfillment is its own handling
# (via handling_override), so it needs a column/colour alongside conveyable/non-conveyable.
_HANDLING_COLORS = {'conveyable': _CONV_COLOR, 'non-conveyable': _NCONV_COLOR, 'fulfillment': _FF_COLOR}


def plot_creation_plan(df: pd.DataFrame, plan_lookup: dict, out_dir: str,
                       title_suffix: str = '') -> None:
    """Render a graph for EVERY creation_plan row plus an aggregate-by-handling view.

    df         : order dataframe (handling, category, length/width/height/weight,
                 relative_frequency, demand_qty_rate).
    plan_lookup: {(handling, storage_type, parameter): (distribution, params_str)} —
                 the creation_plan rows, used to annotate each subplot.

    Output (out_dir):
      param_<parameter>.png   — grid (rows=category × cols=handling): the realized
                                histogram for each (handling, category, parameter) row,
                                titled with that row's distribution family + params.
      aggregate_by_handling.png — conveyable vs non-conveyable overlaid per parameter,
                                + overall handling counts + per-category handling share.
    """
    os.makedirs(out_dir, exist_ok=True)
    cats      = sorted(df['category'].unique())
    # Only the handlings actually present, in canonical order — so fulfillment gets its own
    # column (its SKUs are handling='fulfillment', never conveyable/non-conveyable).
    present   = set(df['handling'].unique())
    handlings = [h for h in _HANDLING_COLORS if h in present]

    # ── one subplot per (handling, category, parameter) row, grouped by parameter ──
    for pname, col, (lo, hi) in _CP_PARAMS:
        fig, axes = plt.subplots(len(cats), len(handlings),
                                 figsize=(5.5 * len(handlings), 2.1 * len(cats) + 1), squeeze=False)
        fig.suptitle(f'{pname} — distribution per family × handling{title_suffix}',
                     fontsize=12, fontweight='bold')
        for i, cat in enumerate(cats):
            for j, h in enumerate(handlings):
                ax   = axes[i][j]
                sub  = df[(df['category'] == cat) & (df['handling'] == h)][col].values
                dist, prm = plan_lookup.get((h, cat, pname), ('—', None))
                if len(sub):
                    ax.hist(sub, bins=30, range=(lo, hi),
                            color=_HANDLING_COLORS.get(h, '#888888'),
                            alpha=0.8, edgecolor='white')
                spec_txt = f'{dist}{(" " + prm) if prm else ""}'
                ax.set_title(f'{cat} · {h[:4]}  n={len(sub)}\n{spec_txt}', fontsize=7)
                ax.tick_params(labelsize=6)
        plt.tight_layout()
        _save_close(fig, os.path.join(out_dir, f'param_{pname}.png'))

    # ── aggregate by handling: conv vs non-conv overlay per parameter + split bars ──
    fig, axes = plt.subplots(2, 4, figsize=(18, 8))
    fig.suptitle(f'Aggregate by handling split{title_suffix}', fontsize=13, fontweight='bold')
    for k, (pname, col, (lo, hi)) in enumerate(_CP_PARAMS):
        ax = axes[k // 4][k % 4]
        for h in handlings:
            vals = df[df['handling'] == h][col].values
            if len(vals):
                ax.hist(vals, bins=40, range=(lo, hi), density=True, histtype='step',
                        lw=2, color=_HANDLING_COLORS.get(h, '#888888'), label=f'{h} (n={len(vals):,})')
        ax.set_title(pname, fontsize=10); ax.legend(fontsize=6); ax.grid(alpha=0.3)

    # overall handling counts
    ax = axes[1][2]
    hc = df['handling'].value_counts().reindex(handlings).fillna(0)
    ax.bar(range(len(handlings)), hc.values, color=[_HANDLING_COLORS.get(h, '#888888') for h in handlings])
    ax.set_xticks(range(len(handlings))); ax.set_xticklabels([h[:4] for h in handlings], fontsize=8)
    conv_pct = df['handling'].eq('conveyable').mean() * 100
    ax.set_title(f'handling counts  (conveyable {conv_pct:.0f}%)', fontsize=10)
    ax.grid(axis='y', alpha=0.3)

    # per-category handling share (stacked to 1.0)
    ax = axes[1][3]
    ct   = (df.groupby(['category', 'handling']).size().unstack(fill_value=0)
              .reindex(index=cats).reindex(columns=handlings, fill_value=0))
    frac = ct.div(ct.sum(axis=1).replace(0, 1), axis=0)
    bottom = np.zeros(len(cats))
    for h in handlings:
        vals = np.asarray(frac[h].values, dtype=float)
        ax.bar(range(len(cats)), vals, bottom=bottom, color=_HANDLING_COLORS.get(h, '#888888'), label=h)
        bottom += vals
    ax.set_xticks(range(len(cats))); ax.set_xticklabels(cats, rotation=45, ha='right', fontsize=6)
    ax.set_ylim(0, 1); ax.set_title('handling share by category', fontsize=10); ax.legend(fontsize=6)
    plt.tight_layout()
    _save_close(fig, os.path.join(out_dir, 'aggregate_by_handling.png'))


# Fulfillment sub-family ordering + colours (rect first, then cubes ascending by size).
_FF_SUBTYPE_COLORS = {
    'rect':   '#70ad47',
    'cube_4': '#4472c4',
    'cube_6': '#7030a0',
    'cube_8': '#c00000',
}


def _ff_subtypes(ff_df: pd.DataFrame) -> list[str]:
    """Subtypes present in the fulfillment frame, in canonical order (rect, cubes ascending)."""
    present = set(ff_df['subtype'].dropna().unique())
    ordered = [s for s in _FF_SUBTYPE_COLORS if s in present]
    # include any unexpected subtype labels (e.g. a new cube size) after the canonical ones
    return ordered + sorted(present - set(ordered))


def plot_fulfillment_distributions(ff_df: pd.DataFrame, plan_lookup: dict, out_dir: str,
                                   title_suffix: str = '') -> None:
    """Fulfillment-only distribution plots, faceted by the `subtype` sub-family.

    The store-centric (handling × category) faceting collapses fulfillment into a single
    cell, so this renders its OWN views broken down by subtype (rect | cube_4 | cube_6 |
    cube_8).  ``plan_lookup`` keys are (handling, storage_type, parameter) where storage_type
    is the fulfillment FAMILY ('rect' | 'cube'); a subtype maps to its family for annotation.
    """
    if ff_df.empty:
        return
    os.makedirs(out_dir, exist_ok=True)
    subs = _ff_subtypes(ff_df)

    def _family(subtype: str) -> str:            # subtype -> creation_plan family label
        return 'cube' if subtype.startswith('cube') else 'rect'

    # ── one figure per parameter: a column of per-subtype histograms (data-scaled range) ──
    for pname, col, _rng in _CP_PARAMS:
        fig, axes = plt.subplots(len(subs), 1,
                                 figsize=(6.5, 1.9 * len(subs) + 1), squeeze=False)
        fig.suptitle(f'fulfillment {pname} — distribution per sub-family{title_suffix}',
                     fontsize=12, fontweight='bold')
        for i, st in enumerate(subs):
            ax  = axes[i][0]
            sub = ff_df[ff_df['subtype'] == st][col].values
            dist, prm = plan_lookup.get(('fulfillment', _family(st), pname), ('—', None))
            if len(sub):
                ax.hist(sub, bins=30, color=_FF_SUBTYPE_COLORS.get(st, '#888888'),
                        alpha=0.85, edgecolor='white')
            spec_txt = f'{dist}{(" " + prm) if prm else ""}'
            ax.set_title(f'{st}  n={len(sub):,}   {spec_txt}', fontsize=8)
            ax.grid(axis='y', alpha=0.3); ax.tick_params(labelsize=7)
        plt.tight_layout()
        _save_close(fig, os.path.join(out_dir, f'param_{pname}.png'))

    # ── overview: per-subtype counts + overlaid distributions of the key parameters ──
    overlay = [('length', 'length'), ('width', 'width'), ('height', 'height'),
               ('weight', 'weight'), ('relative_frequency', 'relative_frequency'),
               ('demand_qty_rate', 'quantity rate'), ('lead_time_mean', 'lead time')]
    fig, axes = plt.subplots(2, 4, figsize=(18, 8))
    fig.suptitle(f'fulfillment sub-family overview{title_suffix}', fontsize=13, fontweight='bold')

    # panel 0: SKU counts per subtype
    ax = axes[0][0]
    counts = [int((ff_df['subtype'] == st).sum()) for st in subs]
    ax.bar(range(len(subs)), counts, color=[_FF_SUBTYPE_COLORS.get(s, '#888888') for s in subs],
           alpha=0.85, edgecolor='white')
    ax.set_xticks(range(len(subs))); ax.set_xticklabels(subs, rotation=30, ha='right', fontsize=8)
    ax.set_title(f'SKU count by sub-family  (n={len(ff_df):,})', fontsize=10)
    ax.grid(axis='y', alpha=0.3)

    # panels 1..: step-histogram overlays per subtype for each parameter
    for k, (col, title) in enumerate(overlay, start=1):
        ax = axes[k // 4][k % 4]
        if col not in ff_df.columns:
            ax.set_visible(False); continue
        for st in subs:
            vals = ff_df[ff_df['subtype'] == st][col].values
            if len(vals):
                ax.hist(vals, bins=30, density=True, histtype='step', lw=2,
                        color=_FF_SUBTYPE_COLORS.get(st, '#888888'), label=st)
        ax.set_title(title, fontsize=10); ax.legend(fontsize=6); ax.grid(alpha=0.3)
    plt.tight_layout()
    _save_close(fig, os.path.join(out_dir, 'subfamily_overview.png'))


# ── callable API ───────────────────────────────────────────────────────────────

def generate_run(
    name                         : str,
    num_skus                     : int                = 76_500,
    handling_splits              : list[float] | None = None,
    category_splits              : list[float] | None = None,
    singleton_fraction           : float              = 0.5,
    seed                         : int                = 42,
    out_dir                      : str                = _DEFAULT_OUT_DIR,
    dim_spec                     : dict | None        = None,
    weight_spec                  : dict | None        = None,
    lead_time_mean_batches       : float              = LEAD_TIME_MEAN_BATCHES,
    lead_time_cv                 : float              = LEAD_TIME_CV,
    supply_cv_mean               : float              = SUPPLY_CV_MEAN,
    creation_plan                : list | None        = None,   # list[Family] → plan-based build
    lead_time                    : float              = 0.0,    # fixed lead time for plan builds
    lead_time_range              : tuple | None       = None,   # (lo,hi): per-SKU lead ~ randint
    supply_cv_max                : float              = 0.15,   # plan builds: supply_cv ~ U(0, max)
    demand_override              : tuple | None       = None,   # (freq_spec, qty_spec) for plan builds
    both_channels                : dict | None        = None,   # plan builds: `sell_in_both_channels`' keywords
    verbose                      : bool               = True,
) -> str:
    """Generate one inventory run and return the path to the created run_dir.

    Parameters
    ----------
    name               : folder name under out_dir
    num_skus           : total SKU count
    handling_splits    : [conv_weight, nconv_weight]  (normalised internally)
    category_splits    : 6 category weights (normalised internally)
    singleton_fraction : fraction of SKUs capped at singleton dimensions (≤16)
    seed               : reproducibility seed
    out_dir            : parent directory; run is created at out_dir/name/
    dim_spec           : dict describing the dimension distribution (see module docstring)
    weight_spec        : dict describing the weight distribution
    verbose            : print progress lines
    """
    def _log(msg):
        if verbose:
            print(msg)

    run_dir  = os.path.join(out_dir, name)
    plot_dir = os.path.join(run_dir, 'plots')
    os.makedirs(plot_dir, exist_ok=True)

    t0 = time.perf_counter()
    if creation_plan is not None:
        # ── plan-based build: per-category families, per-dimension multimodal specs ──
        params = {
            'name'                          : name,
            'timestamp'                     : datetime.now().strftime('%Y%m%d_%H%M%S'),
            'seed'                          : seed,
            'num_skus'                      : num_skus,
            'mode'                          : 'creation_plan',
            'lead_time'                     : lead_time,
            'lead_time_range'               : list(lead_time_range) if lead_time_range else None,
            'supply_cv_max'                 : supply_cv_max,
            'demand_override'               : list(demand_override) if demand_override else None,
            'carton_bounds'                 : {
                'min_dim': Order.MIN_DIM, 'max_dim': Order.MAX_DIM,
                'min_weight': Order.MIN_WEIGHT, 'max_weight': Order.MAX_WEIGHT,
                'min_qty': Order.MIN_QTY, 'max_qty': Order.MAX_QTY,
            },
            'creation_plan'                 : [asdict(f) for f in creation_plan],
            'both_channels'                 : both_channels,
        }
        with open(os.path.join(run_dir, 'params.json'), 'w') as f:
            json.dump(params, f, indent=2)
        _log(f'[inventory:{name}] {num_skus:,} SKUs  seed={seed}  '
             f'creation_plan({len(creation_plan)} families)  lead_time={lead_time}')
        inventory = build_inventory_from_plan(
            num_skus         = num_skus,
            plan             = creation_plan,
            seed             = seed,
            lead_time        = lead_time,
            lead_time_range  = lead_time_range,
            supply_cv_max    = supply_cv_max,
            demand_override  = demand_override,
        )
    else:
        # ── legacy single-spec build (used by the profile suite) ──
        if handling_splits is None:
            handling_splits = [0.5, 0.5]
        if category_splits is None:
            category_splits = [1 / 6] * 6
        if dim_spec is None:
            dim_spec = DEFAULT_DIM_SPEC
        if weight_spec is None:
            weight_spec = DEFAULT_WEIGHT_SPEC

        h_splits = [w / sum(handling_splits) for w in handling_splits]
        c_splits = [w / sum(category_splits) for w in category_splits]

        params = {
            'name'               : name,
            'timestamp'          : datetime.now().strftime('%Y%m%d_%H%M%S'),
            'seed'               : seed,
            'num_skus'           : num_skus,
            'handling_splits'    : h_splits,
            'category_splits'    : c_splits,
            'handling_labels'    : _HANDLINGS,
            'category_labels'    : _CATEGORIES,
            'singleton_fraction' : singleton_fraction,
            'dim_spec'                     : dim_spec,
            'weight_spec'                  : weight_spec,
            'lead_time_mean_batches'       : lead_time_mean_batches,
            'supply_cv_mean'               : supply_cv_mean,
            'carton_min_dim'               : 3,
            'carton_max_dim'     : _CARTON_MAX_DIM,
            'singleton_max_dim'  : _SINGLETON_MAX_DIM,
        }
        with open(os.path.join(run_dir, 'params.json'), 'w') as f:
            json.dump(params, f, indent=2)

        _log(f'[inventory:{name}] {num_skus:,} SKUs  seed={seed}  '
             f'dim={dim_spec.get("dist")}  weight={weight_spec.get("dist")}')

        inventory = build_inventory_with_profile(
            num_skus                     = num_skus,
            handling_splits              = h_splits,
            category_splits              = c_splits,
            singleton_fraction           = singleton_fraction,
            dim_spec                     = dim_spec,
            weight_spec                  = weight_spec,
            seed                         = seed,
            lead_time_mean_batches       = lead_time_mean_batches,
            lead_time_cv                 = lead_time_cv,
            supply_cv_mean               = supply_cv_mean,
        )
    fulfillment = None
    if both_channels is not None:
        if creation_plan is None:
            raise ValueError('both_channels needs a creation plan, whose store families give an item its goods type')
        inventory, fulfillment = sell_in_both_channels(inventory, creation_plan, seed=seed, demand_override=demand_override,
                                                       **both_channels)
        _log(f'[inventory:{name}] {len(fulfillment):,} of {len(inventory.orders):,} items fit a fulfillment bin and are '
             f'sold in both channels')
    _log(f'[inventory:{name}] Built {len(inventory.orders):,} orders  ({time.perf_counter()-t0:.2f}s)')
    if creation_plan is not None:
        conv = sum(1 for c in inventory.orders if c.storage_type[0] == 'conveyable')
        _log(f'[inventory:{name}] realized conveyable fraction = '
             f'{conv / max(1, len(inventory.orders)):.3f}  (target ~0.75)')

    db_path = os.path.join(run_dir, 'inventory.db')
    t0      = time.perf_counter()
    save_inventory_to_db(inventory, db_path, params, fulfillment)
    # ASCII '->' here and below: U+2192 has no cp1252 mapping and these fire at the END of a
    # long catalogue build, where a UnicodeEncodeError discards the report of work that
    # already succeeded.  `_log` is a `print` wrapper, so these reach the console.
    _log(f'[inventory:{name}] Saved -> {db_path}  ({time.perf_counter()-t0:.2f}s)')

    conn = sqlite3.connect(db_path)
    df   = pd.read_sql_query('SELECT * FROM cartons', conn)
    conn.close()
    # is_singleton is not stored in the DB (derived from dimensions); add it
    # here so stats and plot functions have a consistent column to work with.
    df['is_singleton'] = (
        df[['length', 'width', 'height']].max(axis=1) <= _SINGLETON_MAX_DIM
    ).astype(int)

    stats = compute_stats(df)
    with open(os.path.join(run_dir, 'stats.json'), 'w') as f:
        json.dump(stats, f, indent=2)
    _log(f'[inventory:{name}] weight mean={stats["weight"]["mean"]:.1f}  '
         f'std={stats["weight"]["std"]:.1f}  '
         f'volume mean={stats["dimensions"]["volume"]["mean"]:.0f}')

    global _WATERMARK
    _WATERMARK = (f'{os.path.basename(os.path.dirname(run_dir))}/{name}  ·  '
                  f'{num_skus:,} SKUs  ·  seed {seed}  ·  {params["timestamp"]}')

    sfx = f'  [{name}]'
    # Regime split: store & fulfillment collapse to disjoint (handling,category) cells, so
    # plot each separately.  Store plots run on the store-only frame (fulfillment no longer
    # pollutes their histograms); fulfillment gets its own subtype-faceted subdir.  A
    # store-only inventory has an empty ff frame → store_df == df → byte-identical output.
    store_df = df[df['handling'] != 'fulfillment']
    ff_df    = df[df['handling'] == 'fulfillment']

    plot_group_sizes(store_df, plot_dir, sfx)
    plot_dimensions(store_df, plot_dir, sfx)
    plot_weight(store_df, plot_dir, sfx)
    plot_demand(store_df, plot_dir)
    plot_volume_vs_weight(store_df, plot_dir, sfx)
    plot_singleton_split(store_df, plot_dir)
    plot_dim_kde_overlay(store_df, plot_dir, sfx)

    if creation_plan is not None:
        # one graph per creation_plan row + an aggregate-by-handling figure
        conn = sqlite3.connect(db_path)
        plan_lookup = {
            (h, st, p): (dist, prm)
            for h, st, p, dist, prm in conn.execute(
                'SELECT handling, storage_type, parameter, distribution, params FROM creation_plan')
        }
        conn.close()
        cp_dir = os.path.join(plot_dir, 'creation_plan')
        plot_creation_plan(store_df, plan_lookup, cp_dir, sfx)
        _log(f'[inventory:{name}] creation-plan plots -> {cp_dir}  ({len(plan_lookup)} rows)')
        if not ff_df.empty:
            ff_dir = os.path.join(plot_dir, 'fulfillment')
            plot_fulfillment_distributions(ff_df, plan_lookup, ff_dir, sfx)
            _log(f'[inventory:{name}] fulfillment plots -> {ff_dir}  '
                 f'({ff_df["subtype"].nunique()} sub-families, {len(ff_df):,} SKUs)')

    _log(f'[inventory:{name}] Done.')

    return run_dir


# ── CLI ────────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description='Generate and persist an Inventory to SQLite.',
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument('--name', default=None)
    parser.add_argument('--num-skus', type=int, default=76_500)
    parser.add_argument('--handling-splits', type=float, nargs=2, default=[0.5, 0.5],
                        metavar=('CONV', 'NCONV'))
    parser.add_argument('--category-splits', type=float, nargs=6, default=[1/6]*6, metavar='W')
    parser.add_argument('--singleton-fraction', type=float, default=0.5)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--out-dir', default=_DEFAULT_OUT_DIR)
    parser.add_argument('--dim-spec', default=None,
                        help='JSON string for dimension distribution spec, e.g. '
                             '\'{"dist":"triangular","low":3,"high":48,"mode":48}\'')
    parser.add_argument('--weight-spec', default=None,
                        help='JSON string for weight distribution spec, e.g. '
                             '\'{"dist":"volume_poisson"}\'')
    args = parser.parse_args()

    ts         = datetime.now().strftime('%Y%m%d_%H%M%S')
    name       = args.name or f'inv_{ts}'
    dim_spec   = json.loads(args.dim_spec)   if args.dim_spec   else DEFAULT_DIM_SPEC
    weight_spec = json.loads(args.weight_spec) if args.weight_spec else DEFAULT_WEIGHT_SPEC

    generate_run(
        name               = name,
        num_skus           = args.num_skus,
        handling_splits    = args.handling_splits,
        category_splits    = args.category_splits,
        singleton_fraction = args.singleton_fraction,
        seed               = args.seed,
        out_dir            = args.out_dir,
        dim_spec           = dim_spec,
        weight_spec        = weight_spec,
    )


if __name__ == '__main__':
    main()
