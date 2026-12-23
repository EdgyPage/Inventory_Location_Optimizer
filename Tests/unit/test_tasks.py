"""Tasks composed from actions (`Optimization/simconfig/tasks.py`).

Three kinds of check: arithmetic a reader can redo from the comments, equality with the cost
functions the simulator charges from today, and what must be refused rather than guessed."""
from __future__ import annotations

import json
import random

import pytest

from Optimization.config.channels import fulfillment_pick_config
from Optimization.simconfig import tasks as t
from Optimization.simconfig.configs.store import store
from Warehouse.kernel.cost_model import SpeedProfile, aisle_exit_cost, travel_cost
from Warehouse.operations.putaway import PutawayCost, put_cost
from Warehouse.picking.Pick import PickConfig

LANE = 2400.0                                              # 200 ft, in inches


def _store_cfg():
    return PickConfig(**{k: v for k, v in store().items() if k != 'name'})


STORE = t.channel_values(_store_cfg(), 'store')
FF = t.channel_values(fulfillment_pick_config(), 'fulfillment', lane=LANE)
PALLET = dict(walked=360, lifted=48, y=48)


# ── worked by hand ───────────────────────────────────────────────────────────────────────────

def test_a_store_pick_on_a_high_shelf():
    # 30 ft (10 s), up 10 ft (5 s).  One item by hand: 0.58 x 4^1.5 + 0.7 x log2(1024) = 11.64 s.
    # Above 8 ft everything at the bin is x 1.2: stop 15, label 2 x 0.5, hands 2 x 11.64.
    r = STORE.result(t.PICK, walked=360, lifted=120, y=120, q=2, w=4.0, vol=1024.0)
    assert [r[a] for a in ('walk', 'lift', 'stop', 'label', 'hands')] == pytest.approx(
        [10.0, 5.0, 18.0, 1.2, 27.936])
    assert r['seconds'] == pytest.approx(62.136)


def test_the_same_pack_put_away():
    # A put stops for half as long and labels a fifth as long: 1.2 x (7.5 + 0.2 + 23.28).
    event = dict(walked=360, lifted=120, y=120, q=2, w=4.0, vol=1024.0)
    assert STORE.seconds(t.PUT, **event, needed=0, others=0) == pytest.approx(15 + 1.2 * 30.98)


def test_a_pallet_grows_with_height():
    # 10 s of walking; at 4 ft 2 s up and 36 s to set down; at 40 ft 20 s up and 90 s.
    assert STORE.seconds(t.PUT_PALLET, **PALLET) == pytest.approx(48.0)
    assert STORE.seconds(t.PUT_PALLET, walked=360, lifted=480, y=480) == pytest.approx(120.0)


@pytest.mark.parametrize('a, b, c, w, seconds', [
    (12, 12, 12, 10, 5),        # a box
    (48, 10, 10, 10, 10),       # long: 48 in and 4.8 times its shortest side
    (48, 20, 20, 10, 5),        # 48 in but only 2.4 times
    (20, 5, 5, 10, 5),          # 4 times but only 20 in
    (24, 8, 8, 10, 10),         # exactly on both limits counts as long
    (12, 12, 12, 50, 10),       # heavy
    (48, 10, 10, 90, 10),       # both is still one penalty
])
def test_packing_an_awkward_item_takes_twice_as_long(a, b, c, w, seconds):
    assert STORE.seconds(t.PACK, a=a, b=b, c=c, w=w) == pytest.approx(seconds)


def test_a_cart_swap():
    # 60 ft at 2 ft/s, 4 ft down at 4 ft/s, then drop 30 s and collect 45 s.
    assert FF.seconds(t.SWAP, walked=720, lifted=48) == pytest.approx(30 + 1 + 30 + 45)


def test_hours_add_up_by_department_and_action():
    h = t.Hours()
    assert h.charge('put-away', STORE, t.PUT_PALLET, times=75, **PALLET) == pytest.approx(3600)
    h.charge('packing', STORE, t.PACK, times=720, a=12, b=12, c=12, w=10)
    assert h.by('dept') == pytest.approx({'put-away': 1.0, 'packing': 1.0})
    assert h.by('dept', 'action')['put-away', 'equipment'] == pytest.approx(0.75)
    assert h.by()[()] == pytest.approx(h.total) == pytest.approx(2.0)


# ── the same seconds the simulator charges today ─────────────────────────────────────────────

@pytest.mark.parametrize('cfg, values', [(_store_cfg(), STORE), (fulfillment_pick_config(), FF)])
def test_pick_put_and_way_out_equal_the_simulator(cfg, values):
    rng, speed = random.Random(11), SpeedProfile(cfg.x_speed, cfg.y_speed)
    for _ in range(300):
        x, y = rng.uniform(0, LANE), rng.uniform(0, 480)
        w, vol, q = rng.uniform(0.2, 90), rng.uniform(1, 40_000), rng.randint(1, 12)
        event = dict(walked=x, lifted=y, y=y, w=w, vol=vol, q=q)
        assert values.seconds(t.PICK, **event) == pytest.approx(
            travel_cost(x, y, cfg.x_speed, cfg.y_speed)
            + cfg.closed_form.evaluate(y=y, w=w, vol=vol, q=q), rel=1e-12)
        assert values.seconds(t.PUT, **event, needed=0, others=0) == pytest.approx(
            put_cost(x, y, w, vol, q, speed, PutawayCost.from_pick(cfg)), rel=1e-12)
        assert values.seconds(t.WAY_OUT, walked=LANE - x, lifted=y) == pytest.approx(
            sum(aisle_exit_cost(x, y, LANE, speed.x_pace, speed.y_pace)), rel=1e-12)


# ── one action, every task ───────────────────────────────────────────────────────────────────

def test_a_slower_walk_slows_only_the_walking_in_every_task():
    slow = FF.but(pace_walk=2.0)
    for task, event in ((t.PICK, dict(walked=240, lifted=0, y=0, w=1, vol=1, q=1)),
                        (t.PUT_PALLET, PALLET), (t.WAY_OUT, dict(walked=240, lifted=0)),
                        (t.SWAP, dict(walked=240, lifted=0))):
        was, now = FF.result(task, **event), slow.result(task, **event)
        assert now['walk'] == pytest.approx(2 * was['walk'])
        assert now['seconds'] - was['seconds'] == pytest.approx(was['walk'])
    assert slow.inputs['pace_walk'].source == 'declared'
    assert FF['pace_walk'] == 1.0


def test_two_tasks_may_share_a_name():
    one, two = (t.Task('move', '', (t.Part('drop', n),)) for n in ('1', '2'))
    assert [STORE.seconds(k) for k in (one, two, one)] == [30.0, 60.0, 30.0]


def test_values_do_not_follow_a_dict_they_were_made_from():
    inputs = dict(STORE.inputs)
    values = t.Values('copy', inputs, STORE.hands, STORE.height)
    inputs['load_s'] = inputs['load_s']._replace(value=100.0)
    assert values.seconds(t.PUT_PALLET, **PALLET) == pytest.approx(48.0)


# ── the trace ────────────────────────────────────────────────────────────────────────────────

def test_a_record_survives_storage_and_replays():
    rec = json.loads(json.dumps(STORE.record(t.PUT_PALLET, **PALLET)))
    assert t.replay(rec) == pytest.approx(48.0)
    assert rec['inputs']['load_s'] == {'value': 30.0, 'unit': 's', 'source': 'designed',
                                       'note': 'setting a pallet at floor level'}
    assert rec['by_action'] == pytest.approx({'walk': 10.0, 'lift': 2.0, 'equipment': 36.0})


def test_a_changed_record_is_refused():
    rec = STORE.record(t.PUT_PALLET, **PALLET)
    with pytest.raises(ValueError, match='replays to'):
        t.replay({**rec, 'event': {**rec['event'], 'y': 60}})
    with pytest.raises(ValueError, match='not the ones'):
        t.replay({**rec, 'equations': rec['equations'].replace('/ 12', '/ 6')})


# ── refused, not guessed ─────────────────────────────────────────────────────────────────────

def test_unloading_has_no_time():
    with pytest.raises(ValueError, match='not modelled'):
        STORE.seconds(t.UNLOAD)


@pytest.mark.parametrize('event, why', [
    (dict(walked=360, lifted=48), r"missing \['y'\]"),
    (dict(**PALLET, w=5), r"not used by this task \['w'\]"),
    (dict(**PALLET, load_s=1), 'change it with but'),
    (dict(PALLET, walked=-1), 'walk came to'),
    (dict(PALLET, y=float('nan')), 'equipment came to'),
])
def test_a_bad_event_is_refused(event, why):
    with pytest.raises(ValueError, match=why):
        STORE.seconds(t.PUT_PALLET, **event)


def test_bad_values_are_refused():
    with pytest.raises(ValueError, match='has no input'):
        STORE.but(load=5)
    with pytest.raises(ValueError, match='source'):
        STORE.but(source='guess', load_s=5)
    with pytest.raises(ValueError, match='lane length'):
        t.channel_values(fulfillment_pick_config(), 'fulfillment')
    with pytest.raises(ValueError, match='lane length'):
        t.channel_values(_store_cfg(), 'store', lane=LANE)
    with pytest.raises(ValueError, match='times'):
        t.Hours().charge('put-away', STORE, t.PUT_PALLET, times=-1, **PALLET)
    with pytest.raises(ValueError, match='appears twice'):
        t.Task('odd', '', (t.Part('walk'), t.Part('walk'))).text('0', '1')
