"""Explicit warehouse for ticket 06: every item, lot, pack, bin, visit simulated; every action charged on its own row.
Usage: explicit_site.py site | run <variant> <seed>   (PYTHONPATH = repo root). Independent of any hours equation."""
import sys, math, json, random, pickle, time
from collections import defaultdict, Counter, deque
from functools import lru_cache
import numpy as np
from Warehouse.layout.Storage_Primitive import Pallet, Singleton, FulfillmentBin, viable_storage_units, _build_units, _max_qty_fits
from Warehouse.kernel.cost_model import handle_var, height_multiplier, DEFAULT_HEIGHT_BRACKETS
from Optimization.simconfig.coverage import transit_day_law

SET = dict(
    n_items=10_000, item_seed=6, sigma=1.516, corr=0.7, cap=0.9,
    lines_day_400k=dict(S=588.65, F=2903.19), mult=dict(S=4.0, F=3.3), plan_miss=0.01, coverage_days=10.0,
    dock_load=0.75, warm=40, days=60, ff_lines=12, spare=1.15,
    lead_s=28800., lead_sigma=0.7, day_s=28800., trailer_positions=26, position_vol=48**3,
    aisle_in=2400, height_in=dict(S=480, F=72),
    vx=dict(S=3.0, F=2.0), vy=dict(S=2.0, F=4.0),            # ft/s; put-away uses the channel's own speeds
    stop=dict(S=15.0, F=10.0), label=dict(S=0.5, F=0.5), put_stop=0.5, put_label=0.2,
    hands=dict(S=(0.58, 0.7, 'pow:1.5', 'log:2'), F=(0.7, 0.09, 'log', 'log')),
    pallet_s=30.0, pallet_s_ft=1.5,
    pack_s=5.0, penalty=1.0, max_side=24, max_ratio=3, max_weight=50,
    cart=dict(S=125000, F=25000), drop=30.0, collect=45.0, group=10, spacing=dict(S=15.0, F=8.0),
    one_way=dict(S=False, F=True))
V = {'topoff': dict(split='topoff'), 'proportional': dict(split='proportional'), 'nodock': dict(split='topoff', nodock=True)}
HTS = dict(small=12, medium=24, large=36, extra_large=48, singleton=48, ff_small=6, ff_medium=12, ff_large=18)
WID = lambda t: 48 if t in ('small', 'medium', 'large', 'extra_large') else 16
UP = dict(small='medium', medium='large', large='extra_large', ff_small='ff_medium', ff_medium='ff_large')
CH = lambda t: 'F' if t.startswith('ff') else 'S'

class Item:                                  # no regime tag: regime_of() answers 'store', so the store packing rule applies
    def __init__(s, h, w, l): s.sku = 0; s.height, s.width, s.length = h, w, l; s.labor_cost = 0.
    def volume(s): return s.height*s.width*s.length

@lru_cache(None)
def packs(dims, q, ch):                      # [(tier, is_pallet, qty)] using the repo's own packing code
    o = Item(*dims)
    u = _build_units(o, FulfillmentBin, q) if ch == 'F' else viable_storage_units(o, q)
    assert sum(x.quantity for x in u) == q
    return [(x.storage_size, type(x) is Pallet, x.quantity) for x in u]

# ---------------------------------------------------------------- the site: items, rates, planned stock
def lead_law():
    p = transit_day_law(SET['lead_s'], SET['lead_sigma'], SET['day_s'])['pmf']
    p = {k: v for k, v in p.items() if k <= 15}; z = sum(p.values()); return {k: v/z for k, v in p.items()}

def line_pmf(lam, M=400):
    f = np.zeros(M); t = math.exp(-lam); f[1] = t
    for k in range(1, 80): t *= lam/k; f[k] += t
    return f

def served_table(rgrid, lams, pk, M=400):     # expected units served first time from T, demand of open days ahead of it
    out = {}
    tail = [sum(p for k, p in pk.items() if k >= u) for u in range(1, 16)]
    for lam in lams:
        f = line_pmf(lam, M); sf = 1-np.cumsum(f); cum = np.r_[0, np.cumsum(sf)]   # cum[a] = E min(q,a)
        F = np.fft.rfft(f, 2*M)
        for i, r in enumerate(rgrid):
            G = np.ones_like(F)
            for t in tail: G = G*(1-r*t+r*t*F)
            g = np.maximum(np.fft.irfft(G, 2*M)[:M], 0)
            out[lam, i] = np.array([float(np.dot(g[:T+1], cum[T::-1])) for T in range(260)])
    return out

def build_site():
    import sqlite3
    c = sqlite3.connect('inventory.db'); rows = c.execute('select sku,height,width,length,weight,line_params from cartons order by sku').fetchall()
    rng = np.random.default_rng(SET['item_seed']); n = SET['n_items']
    pick = np.sort(rng.choice(len(rows), n, replace=False)); it = [rows[i] for i in pick]
    dims = [tuple(r[1:4]) for r in it]; w = [r[4] for r in it]; lam = [round(json.loads(r[5])['lam']) for r in it]
    sh = np.array([_max_qty_fits(Item(*d), FulfillmentBin) > 0 for d in dims])
    z = rng.standard_normal(n); z2 = SET['corr']*z + math.sqrt(1-SET['corr']**2)*rng.standard_normal(n)
    def rates(p, tot):
        r = p/p.sum()*tot
        for _ in range(200):
            c_ = r >= SET['cap']; r[c_] = SET['cap']
            if not c_.any(): break
            r[~c_] *= (tot-SET['cap']*c_.sum())/r[~c_].sum()
        return np.minimum(r, SET['cap'])
    tot = {k: SET['lines_day_400k'][k]*SET['mult'][k]*n/400_000 for k in 'SF'}
    r = dict(S=rates(np.exp(SET['sigma']*z), tot['S']), F=rates(np.where(sh, np.exp(SET['sigma']*z2), 0.), tot['F']))
    pk = lead_law(); ell = sum(k*p for k, p in pk.items())
    e = np.array([l+math.exp(-l) for l in lam]); T = {}; f_ = {}; Qs = {}
    grid = np.geomspace(1e-6, .9, 60); tab = served_table(grid, sorted(set(lam)), pk)
    for k in 'SF':
        x = np.interp(np.log(np.maximum(r[k], 1e-6)), np.log(grid), np.arange(60)); a = np.minimum(x.astype(int), 58); b = x-a
        act = np.nonzero(r[k] > 0)[0]
        def lev(f): return np.maximum(np.ceil(f*e-1e-9), np.rint(SET['coverage_days']*r[k]*e)).astype(int)*(r[k] > 0)
        P = np.rint(r[k]*e*ell).astype(int)
        def miss(f):
            t = np.minimum(lev(f)+P, 259)
            s = sum(r[k][i]*((1-b[i])*tab[lam[i], a[i]][t[i]]+b[i]*tab[lam[i], a[i]+1][t[i]]) for i in act)
            return 1-s/float((r[k]*e)[act].sum())
        lo, hi = .3, 8
        for _ in range(22):
            m = (lo+hi)/2
            if miss(m) > SET['plan_miss']: lo = m
            else: hi = m
        f_[k] = hi; Qs[k] = lev(hi); T[k] = (lev(hi)+P)
    s = dict(sku=[r_[0] for r_ in it], dims=dims, w=w, lam=lam, shared=sh.tolist(), rS=r['S'].tolist(), rF=r['F'].tolist(),
             TS=T['S'].tolist(), TF=T['F'].tolist(), f=f_, ell=ell, pk=pk)
    return s

# ---------------------------------------------------------------- the simulation
class Sim:
    def __init__(s, site, seed, split='topoff', nodock=False):
        s.site, s.split = site, split; s.R = random.Random(1000+seed); s.np = np.random.default_rng(5000+seed)
        s.n = n = len(site['w']); s.dims = site['dims']; s.w = site['w']; s.sh = site['shared']
        s.vol = [a*b*c for a, b, c in s.dims]; s.lam = np.array(site['lam'], float)
        s.r = dict(S=np.array(site['rS']), F=np.array(site['rF'])); s.T = dict(S=site['TS'], F=site['TF'])
        s.hand = {k: [handle_var(s.w[i], s.vol[i], *SET['hands'][k]) for i in range(n)] for k in 'SF'}
        s.awk = [int((max(d) >= SET['max_side'] and max(d)/min(d) >= SET['max_ratio']) or w >= SET['max_weight']) for d, w in zip(s.dims, s.w)]
        s.on = dict(S=[0]*n, F=[0]*n); s.owed = dict(S=[0]*n, F=[0]*n); s.onord = [0]*n
        s.bins = dict(S=[dict() for _ in range(n)], F=[dict() for _ in range(n)])   # location -> units
        s.limit = 10**9 if nodock else site.get('dock_limit', 10**9)
        s.yard = deque(); s.transit = defaultdict(list); s.day = 0; s.log = False
        s.picked = [0]*n; s.dem = [0]*n; s.ordered = [0]*n; s.landed = [0]*n; s.moved_in = [0]*n; s.moved_out = [0]*n
        s.K = list(site['pk']); s.Kp = list(site['pk'].values()); s.rows = {}; s.cnt = Counter(); s.overflow = 0
        s.fill()
    # -- initial stock: replay lines and same-size lots per item so part-used packs are near their long-run mix
    def fill(s):
        s.init_tiers = Counter(); pend = []
        for k in 'SF':
            for i in range(s.n):
                T = s.T[k][i]
                if T <= 0 or s.r[k][i] <= 0: continue
                b = [[t, q] for t, _, q in packs(s.dims[i], T, k)]
                for q in np.maximum(1, s.np.poisson(s.lam[i], SET['ff_lines'])):
                    q = left = min(int(q), T); b.sort(key=lambda x: x[1])
                    while left:
                        g = min(left, b[0][1]); b[0][1] -= g; left -= g
                        if not b[0][1]: b.pop(0)
                    b += [[t, x] for t, _, x in packs(s.dims[i], q, k)]
                for t, q in b: pend.append((i, k, t, q)); s.init_tiers[t] += 1
                s.on[k][i] = T
        s.init = [a+b for a, b in zip(s.on['S'], s.on['F'])]
        na = s.site.get('aisles') or {t: math.ceil(c*SET['spare']/((SET['aisle_in']//WID(t))*(SET['height_in'][CH(t)]//HTS[t]))) for t, c in s.init_tiers.items()}
        s.naisles = na; s.free = {}; s.aid = {'S': 0, 'F': 0}; s.idx = {}
        for t in ('singleton', 'small', 'medium', 'large', 'extra_large', 'ff_small', 'ff_medium', 'ff_large'):
            k = CH(t); L = []
            for _ in range(na.get(t, 0)):
                a = s.aid[k]; s.aid[k] += 1
                L += [(k, a, x, y, t) for x in range(SET['aisle_in']//WID(t)) for y in range(SET['height_in'][k]//HTS[t])]
            s.R.shuffle(L); s.free[t] = L
        for i, k, t, q in pend: s.bins[k][i][s.seat(t)] = q
    def seat(s, t):
        while not s.free[t]:
            s.overflow += 1; t = UP[t]
        L = s.free[t]; j = s.R.randrange(len(L)); L[j], L[-1] = L[-1], L[j]; return L.pop()
    @staticmethod
    def xy(b): return b[2]*WID(b[4])+WID(b[4])//2, b[3]*HTS[b[4]]+HTS[b[4]]//2      # bin centre, inches
    def ch(s, task, act, k, count, qty, sec, base=None):
        if s.log:
            r = s.rows.setdefault((task, act, k), {}).setdefault(s.day, [0., 0., 0., 0.])
            r[0] += count; r[1] += qty; r[2] += sec; r[3] += sec if base is None else base
    def c(s, name, v=1):
        if s.log: s.cnt[name] += v
    # -- one put-away pack, from the aisle mouth
    def put(s, i, k, t, pal, q, task='putaway'):
        b = s.seat(t); s.bins[k][i][b] = q; s.on[k][i] += q; x, y = s.xy(b); X, Y = x/12, y/12
        s.ch(task, 'walk', k, 1, X, X/SET['vx'][k]); s.ch(task, 'lift', k, 1, Y, Y/SET['vy'][k])
        if pal:
            s.ch(task, 'equipment_move', k, 1, Y, SET['pallet_s']+SET['pallet_s_ft']*Y)
        else:
            m = height_multiplier(DEFAULT_HEIGHT_BRACKETS, y); a = SET['stop'][k]*SET['put_stop']; l = q*SET['label'][k]*SET['put_label']; h = q*s.hand[k][i]
            s.ch(task, 'stop', k, 1, 1, m*a, a); s.ch(task, 'label', k, 1, q, m*l, l); s.ch(task, 'hands', k, 1, q, m*h, h)
        s.c(f'{task}_packs_{t}'); s.c(f'{task}_units_{t}', q); s.c(f'{task}_{"pallets" if pal else "handpacks"}_{k}')
    def take(s, i, k, q):                                                      # smallest bin first, ties by location
        out = []
        for b, h in sorted(s.bins[k][i].items(), key=lambda z: (z[1], z[0])):
            if not q: break
            g = min(h, q); q -= g; out.append((b, i, g)); s.on[k][i] -= g
            if g == h: del s.bins[k][i][b]; s.freed.append(b)
            else: s.bins[k][i][b] = h-g
        assert q == 0; return out
    # -- a tour: aisles in order, one continuous cart
    def tour(s, k, vis, task='pick'):
        by = defaultdict(lambda: defaultdict(list)); cap = rem = SET['cart'][k]; vx, vy = SET['vx'][k], SET['vy'][k]; L = SET['aisle_in']/12
        for v in vis: by[v[0][1]][v[0][2]].append(v)
        for a in sorted(by):
            X = Y = 0.; row = 0; s.c(f'{task}_aisles_{k}')
            for col in sorted(by[a]):
                g = sorted(by[a][col], key=lambda v: (v[0][3], v[1]))
                if abs(row-g[0][0][3]-1) > abs(row-g[-1][0][3]-1): g.reverse()
                row = g[-1][0][3]+1
                for b, i, q in g:
                    x, y = s.xy(b); x /= 12; yf = y/12
                    s.ch(task, 'walk', k, 1, abs(x-X), abs(x-X)/vx); s.ch(task, 'lift', k, 1, abs(yf-Y), abs(yf-Y)/vy); X, Y = x, yf
                    v = q*s.vol[i]; s.c(f'{task}_vol_{k}', v); s.c(f'{task}_vol2_{k}', v*v)
                    if v > rem:
                        rem = cap; cross = 2*abs(a % SET['group']-(SET['group']-1)/2)*SET['spacing'][k]
                        lane = 2*L if SET['one_way'][k] else 2*x
                        if SET['one_way'][k]: cross += SET['spacing'][k]**2/(SET['group']*SET['spacing'][k]/2)
                        n = max(1, math.ceil(v/cap)); s.c(f'{task}_swaps_{k}', n)
                        for act, ft, sec in (('swap_lane_walk', lane, lane/vx), ('swap_cross_walk', cross, cross/vx), ('swap_climb', 2*yf, 2*yf/vy), ('swap_drop', 0, SET['drop']), ('swap_collect', 0, SET['collect'])):
                            s.ch(task, act, k, n, n*ft, n*sec)
                    rem = max(0, rem-v)
                    m = height_multiplier(DEFAULT_HEIGHT_BRACKETS, y); h = q*s.hand[k][i]; l = q*SET['label'][k]
                    s.ch(task, 'stop', k, 1, 1, m*SET['stop'][k], SET['stop'][k]); s.ch(task, 'label', k, 1, q, m*l, l); s.ch(task, 'hands', k, 1, q, m*h, h)
                    s.c(f'{task}_visits_{k}'); s.c(f'{task}_units_{k}', q); s.c(f'{task}_visits_M{m}_{k}')
            if SET['one_way'][k]:
                s.ch(task, 'exit_walk', k, 1, L-X, (L-X)/vx); s.ch(task, 'exit_lift', k, 1, Y, Y/vy)
            else: s.c(f'UNCHARGED_{task}_walk_back_ft_{k}', X); s.c(f'UNCHARGED_{task}_lower_ft_{k}', Y)
    def receive(s, i, q):                                                      # receiving's channel choice, then pack and put away
        s.landed[i] += q; s.onord[i] -= q
        if s.sh[i]:
            g = {k: max(0, s.T[k][i]+s.owed[k][i]-s.on[k][i]) for k in 'SF'}
            if s.split == 'topoff': f = min(q, g['F'])
            else:
                tot = g['S']+g['F']; e = q*g['F']/tot if tot else 0; f = int(e)+(s.R.random() < e-int(e)); f = min(f, q)
        else: f = 0
        if 0 < f < q: s.c('lots_split')
        s.c('lots_landed')
        for k, u in (('F', f), ('S', q-f)):
            if u:
                s.ch('pack', 'pack_awkward' if s.awk[i] else 'pack_plain', k, u, u, u*SET['pack_s']*(1+SET['penalty']*s.awk[i]))
                s.c(f'landed_portions_{k}'); s.c(f'landed_units_{k}', u)
                for t, pal, n in packs(s.dims[i], u, k): s.put(i, k, t, pal, n)
    def step(s):
        s.freed = []; d = s.day
        for tr in s.transit.pop(d, []): s.yard.append(tr); s.c('trailers_arrived'); s.c('load_pallets_arrived', len(tr))
        left = s.limit
        while s.yard and left:                                                 # trailers first come; inside, last pallet loaded comes off first
            tr = s.yard[0]; got = Counter()
            while tr and left:
                for i, q in tr.pop(): got[i] += q
                left -= 1; s.c('load_pallets_unloaded')
            if not tr: s.yard.popleft()
            for i, q in got.items(): s.receive(i, q)
        s.c('yard_pallets_after', sum(map(len, s.yard)))
        new = {k: {int(i): max(1, int(s.np.poisson(s.lam[i]))) for i in np.nonzero(s.np.random(s.n) < s.r[k])[0]} for k in 'SF'}
        mv = []
        for i in sorted(set(new['F']) | s.late['F']):                          # same-day moves, never taking what the store needs today
            need = s.owed['F'][i]+new['F'].get(i, 0)-s.on['F'][i]
            m = min(need, s.on['S'][i]-s.owed['S'][i]-new['S'].get(i, 0))
            if m > 0: mv.append((i, m))
        if mv:
            vis = []
            for i, m in mv: vis += s.take(i, 'S', m); s.moved_out[i] += m; s.c('moves'); s.c('moved_units', m)
            s.tour('S', vis, 'move')
            for i, m in mv:
                for t, pal, n in packs(s.dims[i], m, 'F'): s.put(i, 'F', t, pal, n, 'move')
        day_dem = Counter()
        for k in 'SF':
            vis = []
            for i in sorted(set(new[k]) | s.late[k]):
                o, q = s.owed[k][i], new[k].get(i, 0); g = min(o+q, s.on[k][i]); s.dem[i] += q; day_dem[i] += q
                miss = q-max(0, g-o) if q else 0; s.owed[k][i] = o+q-g; s.picked[i] += g
                (s.late[k].add if s.owed[k][i] else s.late[k].discard)(i)
                if q: s.c(f'lines_new_{k}'); s.c(f'units_new_{k}', q); s.c(f'first_time_missed_{k}', miss); s.c(f'lines_with_miss_{k}', miss > 0)
                if g:
                    v = s.take(i, k, g); vis += v; s.c(f'lines_visited_{k}')
                    if o: s.c(f'return_units_{k}', min(o, g)); s.c(f'returns_{k}'); s.c(f'returns_sharing_new_{k}', q > 0); s.c(f'return_only_visits_{k}', 0 if q else len(v))
            s.tour(k, vis)
        for b in s.freed: s.free[b[4]].append(b)                                # bins emptied today are free tomorrow
        # reorder to the planned level counting units owed; backfill trailers in random item order; part-full last trailer leaves
        L = []
        for i in day_dem:
            q = s.T['S'][i]*bool(s.r['S'][i] > 0)+s.T['F'][i]*bool(s.r['F'][i] > 0)+s.owed['S'][i]+s.owed['F'][i]-s.on['S'][i]-s.on['F'][i]-s.onord[i]
            assert q >= 0
            if q: L.append((i, q)); s.onord[i] += q; s.ordered[i] += q
        L.sort(); s.R.shuffle(L); s.c('orders', len(L)); pals = []; room = 0; PV = SET['position_vol']
        for i, q in L:
            while q:
                if s.vol[i] > room: pals.append([]); room = PV
                g = min(q, room//s.vol[i]); pals[-1].append((i, g)); room -= g*s.vol[i]; q -= g
        for j in range(0, len(pals), SET['trailer_positions']):
            K = s.R.choices(s.K, s.Kp)[0]; s.transit[d+1+K].append(pals[j:j+SET['trailer_positions']])
        s.day += 1; return len(pals)
    def run(s, warm, days):
        s.late = dict(S=set(), F=set()); p = 0
        for d in range(warm+days): s.log = d >= warm; p += s.step()
        s.check(); return p/(warm+days)
    def check(s):
        tr = [0]*s.n
        for x in list(s.yard)+[t for v in s.transit.values() for t in v]:
            for pal in x:
                for i, q in pal: tr[i] += q
        for i in range(s.n):
            st = s.on['S'][i]+s.on['F'][i]
            assert st == sum(s.bins['S'][i].values())+sum(s.bins['F'][i].values())
            assert s.init[i]+s.ordered[i] == st+tr[i]+s.picked[i] and tr[i] == s.onord[i] and s.init[i]+s.landed[i] == st+s.picked[i]
            assert s.dem[i] == s.picked[i]+s.owed['S'][i]+s.owed['F'][i]
        s.cons = dict(initial=sum(s.init), ordered=sum(s.ordered), on_shelf=sum(s.on['S'])+sum(s.on['F']), in_transit_or_yard=sum(tr), picked=sum(s.picked),
                      demanded=sum(s.dem), owed=sum(s.owed['S'])+sum(s.owed['F']))

if __name__ == '__main__':
    t0 = time.time()
    if sys.argv[1] == 'site':
        site = build_site(); a = Sim(site, 999, nodock=True); site['aisles'] = a.naisles
        ppd = a.run(0, 200); site['pallets_per_day'] = ppd; site['dock_limit'] = round(ppd/SET['dock_load'])
        json.dump(site, open('site.json', 'w')); r = np.array(site['rF']); q = np.sort(np.array(site['rS']))[::-1]
        print(time.time()-t0, 'f', site['f'], 'ell', site['ell'], 'shared', np.mean(site['shared']), 'aisles', a.naisles, 'T', sum(site['TS']), sum(site['TF']), 'pal/day', ppd, site['dock_limit'],
              'overflow', a.overflow, 'lines', q.sum(), r.sum(), 'top20', q[:2000].sum()/q.sum(), 'top1', q[:100].sum()/q.sum(), a.cons)
    else:
        site = json.load(open('site.json')); site['pk'] = {int(k): v for k, v in site['pk'].items()}; site['dims'] = [tuple(d) for d in site['dims']]
        v, seed = sys.argv[2], int(sys.argv[3]); SET['warm'] = int(sys.argv[4]) if len(sys.argv) > 4 else SET['warm']; a = Sim(site, seed, **V[v]); ib = {k: sum(map(len, a.bins[k])) for k in 'SF'}; a.run(SET['warm'], SET['days'])
        n = SET['days']; out = dict(variant=v, seed=seed, warm=SET['warm'], bins_start=ib, rows={'|'.join(k): [sum(x[j] for x in r.values())/n for j in range(4)] for k, r in a.rows.items()},
            counts={k: x/n for k, x in a.cnt.items()}, conservation=a.cons, overflow=a.overflow,
            free={t: len(L) for t, L in a.free.items()}, bins_used={k: sum(map(len, a.bins[k])) for k in 'SF'})
        json.dump(out, open(f'res_{v}_{seed}'+('_w'+sys.argv[4] if len(sys.argv) > 4 else '')+'.json', 'w')); print(v, seed, round(time.time()-t0, 1), a.overflow, a.cons)
