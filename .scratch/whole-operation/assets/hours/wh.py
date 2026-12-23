import json,sys,math,sqlite3,time,numpy as np
import model as m, explicit_site as X
from concurrent.futures import ProcessPoolExecutor
MULT=dict(today=(1,1),slow=(4,3.3),parts=(8,7)); FL=dict(today=(1.64,2.00),slow=(1.88,2.05),parts=(2.,2.)); FB=1.182e6
class Cat:
    def __init__(s,seed=6,corr=.7,sigma=1.516,tilt=False,copies=10,wk=1.,vk=1.,share=1.):
        rows=sqlite3.connect('inventory.db').execute('select height,width,length,weight,line_params,relative_frequency,handling from cartons order by sku').fetchall() if tilt else [r+(1.,'') for r in sqlite3.connect('inventory.db').execute('select height,width,length,weight,line_params from cartons order by sku')]
        s.D=np.array([r[:3] for r in rows]); isF=np.array([r[-1]=='fulfillment' for r in rows]); lam=np.array([round(json.loads(r[4])['lam']) for r in rows],float); w=np.array([float(r[3]) for r in rows]); sh=np.array([X._max_qty_fits(X.Item(*map(int,d)),X.FulfillmentBin)>0 for d in s.D])
        n=len(rows); N=n*copies; T=lambda a:np.tile(a,copies); v=s.D.prod(1).astype(float); rng=np.random.default_rng(seed); s.sigma=sigma
        s.st=dict(dims=[tuple(map(int,d)) for d in s.D]*copies,w=T(w),lam=T(lam),vol=T(v),shared=T(sh),hS=T(m.hand('S',w*wk,v*vk)),hF=T(m.hand('F',w*wk,v*vk)),awk=T((((s.D.max(1)>=24)&(s.D.max(1)/s.D.min(1)>=3))|(w>=50)).astype(float)))
        if share<1: s.st['shared']&=rng.random(N)<share
        a,b=rng.standard_normal((2,N))
        if tilt:
            from scipy.stats import norm
            f=np.array([r[5] for r in rows],float); f=np.log(np.where(isF,f/f[isF].mean(),f/f[~isF].mean())); f=f-f.mean(); q=T(f)+math.sqrt(max(sigma**2-f.var(),0))*a; a=norm.ppf((np.argsort(np.argsort(q))+.5)/N)   # keeps the catalogue's own frequency, by the channel it was made for
        s.zS=a; s.zF=corr*a+math.sqrt(1-corr**2)*b; s.copies=copies
    def rates(s,kS,kF):
        def go(p,tot):
            r=p/p.sum()*tot
            for _ in range(200):
                c=r>=.9; r[c]=.9
                if (~c).any() and abs(r.sum()-tot)>1e-6: r[~c]*=(tot-.9*c.sum())/r[~c].sum()
                else: break
            return np.minimum(r,.9)
        z=s.copies/10; return go(np.exp(s.sigma*s.zS),588.65*kS*z),go(np.where(s.st['shared'],np.exp(s.sigma*s.zF),0.),2903.19*kF*z)
    def site(s,kS,kF,fS,fF,size):
        st=dict(s.st); st['rS'],st['rF']=s.rates(kS,kF); e=st['lam']+np.exp(-st['lam']); ell=sum(k*p for k,p in X.lead_law().items()); cap=np.array([X._max_qty_fits(X.Item(*d),X.FulfillmentBin) if h else 0 for d,h in zip(st['dims'][:len(s.D)],s.st['shared'][:len(s.D)]|True)]); cap=np.tile(cap,s.copies)
        cd=10.; ok=st['rF']>0
        def bins(f,cd): 
            Q=np.maximum(np.ceil(f*e[ok]-1e-9),np.rint(cd*st['rF'][ok]*e[ok])); return np.ceil(Q/cap[ok]).sum()
        lim=size*FB*s.copies/10; f=fF
        if bins(f,10.)>lim:
            lo,hi=.02,fF
            for _ in range(20):
                f=(lo+hi)/2
                if bins(f,10*f/fF)>lim: hi=f
                else: lo=f
            f=lo; cd=10*f/fF
        st['TS']=m.lev(fS,st['rS'],e,10.,ell); st['TF']=m.lev(f,st['rF'],e,cd,ell); return st,f,lim
def aisles(snap,lim):
    o={t:math.ceil(snap[i]/.95/m.GEO[t]['per']) for i,t in enumerate(m.TIERS[:5])}; F=snap[5:].sum()
    for i,t in enumerate(m.TIERS[5:]): o[t]=max(1,round(snap[5+i]/F*lim/m.GEO[t]['per']))
    return o
def run(C,wh,size,rule='topoff',J=16000,N=25,seed=1,k=None,kk=None):
    kS,kF=k or MULT[wh]; st,f,lim=C.site(kS,kF,*FL[wh],size); M,sc,snap=m.lists(st,rule=rule,J=J,N=N,seed=seed); A=aisles(snap,lim); return st,f,M,sc,snap,A
def pack(M): return {k:(v.tolist()) for k,v in M.items()}
if __name__=='__main__':
    t=time.time(); C=Cat(); out={}
    with ProcessPoolExecutor(4) as ex:
        m.POOL=ex
        for wh in sys.argv[1].split(','):
            for size in map(float,sys.argv[2].split(',')):
              for rule in sys.argv[3].split(','):
                st,f,M,sc,snap,A=run(C,wh,size,rule); h,E,a,b=m.hours(M,A,detail=True)
                nr={**M,'n':M['n'].copy()}; nr['n'][2:4]-=M['n'][6:8]; hh=m.hours(nr,A)
                sc={k:v for k,v in sc.items() if k!='hist'}
                key=f'{wh}|{size}|{rule}'; out[key]=dict(h=h,f=f,aisles=A,sc=sc,snap=snap.tolist(),M=pack(M),ret_S=h['pick_S']-hh['pick_S'],ret_F=h['pick_F']-hh['pick_F'],ch={c:{q:float(E[c][q]) for q in ('put_walk','put_lift','put_pallet','put_stop','put_label','put_hands','opened','walk','lift','stops','labels','by_hand','swaps','swap_s','loads','gap')} for c in 'SF'})
                print(key,round(time.time()-t),'f %.2f'%f,{k:round(v,1) for k,v in h.items()},'ret %.2f %.2f'%(out[key]['ret_S'],out[key]['ret_F']),'miss%% %.2f %.2f moves %.0f'%(100*sc['miss_S']/sc['newu_S'],100*sc['miss_F']/sc['newu_F'],sc['moves']),'moved %.1f%%'%(100*M['units'][4].sum()/sc['newu_F']),'opened %.0f %.0f of %d %d'%(E['S']['opened'],E['F']['opened'],sum(A[x] for x in m.TIERS[:5]),sum(A[x] for x in m.TIERS[5:])),'swaps %.0f %.0f'%(E['S']['swaps'],E['F']['swaps']),flush=True)
    json.dump(out,open(sys.argv[4],'w'))
