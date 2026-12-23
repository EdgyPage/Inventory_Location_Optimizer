"""Explicit site with: random or location tie-break, trailer order (fifo, lifo, need), split rule (topoff, proportional, even), a dock spell.
Demand, trailer make-up and trailer delays come from their own random streams, so cases with one seed see the same orders and trailers."""
import json,random,math,sys,time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import explicit_site as X
def load():
    s=json.load(open('site.json')); s['pk']={int(k):v for k,v in s['pk'].items()}; s['dims']=[tuple(d) for d in s['dims']]; return s
class E(X.Sim):
    def __init__(s,site,seed,split,ties,trailer,spell):
        super().__init__(site,seed,split='topoff'); s.split=split; s.ties,s.trailer,s.spell=ties,trailer,spell; s.main=s.R; s.tr=random.Random(77+seed); s.full=s.limit
    def take(s,i,k,q):
        if not s.ties: return super().take(i,k,q)
        out=[]
        for b,h in sorted(s.bins[k][i].items(),key=lambda z:(z[1],s.main.random())):
            if not q: break
            g=min(h,q); q-=g; out.append((b,i,g)); s.on[k][i]-=g
            if g==h: del s.bins[k][i][b]; s.freed.append(b)
            else: s.bins[k][i][b]=h-g
        return out
    def receive(s,i,q):
        if s.split!='even' or not s.sh[i]: return super().receive(i,q)
        g={k:max(0,s.T[k][i]+s.owed[k][i]-s.on[k][i]) for k in 'SF'}; f=min(q,g['F'],max(0,math.floor((q+g['F']-g['S'])/2+s.main.random())))
        s.landed[i]+=q; s.onord[i]-=q; s.c('lots_landed')
        if 0<f<q: s.c('lots_split')
        for k,u in (('F',f),('S',q-f)):
            if u:
                s.ch('pack','pack_awkward' if s.awk[i] else 'pack_plain',k,u,u,u*5.*(1+s.awk[i]))
                for t,pal,n in X.packs(s.dims[i],u,k): s.put(i,k,t,pal,n)
    def step(s):
        s.limit=round(s.full/2) if s.spell and 40<=s.day<50 else s.full
        if s.trailer!='fifo' and len(s.yard)+len(s.transit.get(s.day,[]))>1:
            for tr in s.transit.pop(s.day,[]): s.yard.append(tr); s.c('trailers_arrived'); s.c('load_pallets_arrived',len(tr))
            def key(tr):
                c=Counter()
                for p in tr:
                    for i,q in p: c[i]+=q
                return -sum(min(q,s.owed['S'][i]+s.owed['F'][i]) for i,q in c.items())/max(1,len(tr))
            part=[t for t in s.yard if getattr(s,'open_',None) is t]; rest=[t for t in s.yard if getattr(s,'open_',None) is not t]     # a part-emptied trailer is finished first
            rest=rest[::-1] if s.trailer=='lifo' else sorted(rest,key=key); s.yard.clear(); s.yard.extend(part+rest)
        r=super().step(); s.open_=s.yard[0] if s.yard and len(s.yard[0])<26 else None; return r
    # trailer make-up and delay from their own stream: the parent uses s.R only through these calls at the end of a day
def one(a):
    split,ties,trailer,spell,seed=a; t=time.time(); s=E(load(),seed,split,ties,trailer,spell)
    class Mix:                                   # routes shuffle/choices (trailers) to their own stream, everything else to the main one
        def __getattr__(z,n): return getattr(s.tr if n in('shuffle','choices') else s.main,n)
    s.R=Mix(); s.run(40,60); n=60; h=Counter()
    for (task,act,k),r in s.rows.items(): h[('swap' if act.startswith('swap') and task=='pick' else task)+'_'+k]+=sum(x[2] for x in r.values())/3600/n
    c={k:v/n for k,v in s.cnt.items()}; w={'|'.join(k):sum(x[2] for x in r.values())/n for k,r in s.rows.items()}; q={'|'.join(k):sum(x[1] for x in r.values())/n for k,r in s.rows.items()}
    return dict(case=a[:4],seed=seed,h=dict(h),tot=sum(h.values()),c=c,w=w,q=q,left=s.cons['in_transit_or_yard'],owed=s.cons['owed'],yard=sum(map(len,s.yard)),t=time.time()-t)
if __name__=='__main__':
    J=[tuple(x)+(sd,) for sd in range(int(sys.argv[3]),int(sys.argv[4])) for x in eval(sys.argv[1])]
    with ProcessPoolExecutor(4) as ex: R=list(ex.map(one,J))
    json.dump(R,open(sys.argv[2],'w')); print(len(R),sum(r['t'] for r in R)/len(R))
