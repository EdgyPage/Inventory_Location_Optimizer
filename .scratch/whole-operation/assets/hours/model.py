"""Assembled hours model, ticket 06. lists(): per-item replay (real packs, smallest bin first, landed lots split by the receiving
rule, same-day moves) -> rows by bin type. hours(): the text equations on those rows. PYTHONPATH = repo root."""
import math, random, json, sys, copy
import numpy as np
from concurrent.futures import ProcessPoolExecutor
import explicit_site as X
from Optimization.simconfig.equation_text import parse_model
from Warehouse.kernel.cost_model import handle_var, height_multiplier, DEFAULT_HEIGHT_BRACKETS
S=X.SET; TIERS=['small','medium','large','extra_large','singleton','ff_small','ff_medium','ff_large']; TI={t:i for i,t in enumerate(TIERS)}
VM=32
G=['pS','pF','vS','vF','mo','mi','rS','rF']; NG=len(G)*8*3; SC=['miss_S','miss_F','moves','lots','splits','ret_S','ret_F','cost2_S','cost2_F','newu_S','newu_F','new_S','new_F']
CH=parse_model('channel day',open('equations.txt').read()); SITE=parse_model('site day',open('equations_site.txt').read())
HG={2:0,3:1,4:2}; NH=3*8*VM
def geom(t):
    k=X.CH(t); H=X.HTS[t]; n=S['height_in'][k]//H; y=(np.arange(n)*H+H/2)/12
    m=[height_multiplier(DEFAULT_HEIGHT_BRACKETS,12*a) for a in y]
    return dict(up=float(y.mean()),m=float(np.mean(m)),gap_up=float(np.abs(y[:,None]-y[None]).mean()),ft=100.,per=(2400//X.WID(t))*n,pallet=int(t in TIERS[:4]))
GEO={t:geom(t) for t in TIERS}
def lev(f,r,e,cd,ell): return np.where(r>0,np.maximum(np.ceil(f*e-1e-9),np.rint(cd*r*e))+np.rint(r*e*ell),0).astype(int)
def replay(a):
    dims,lam,rS,rF,TS,TF,rule,moves,seed,N,hS,hF,KD,KC=a
    R=random.Random(seed); rnd=R.random; e=lam+math.exp(-lam); out=np.zeros((8,8,3)); hist=np.zeros((3,8,VM)); sc=np.zeros(len(SC))
    def gap(r): return 10**9 if r<=0 else 1+int(math.log(1-rnd())/math.log(1-r))
    L=math.exp(-lam)
    def line():
        k=0;p=rnd()
        while p>L: k+=1; p*=rnd()
        return max(1,k)
    P=lambda q,k:[[g,TI[t]] for t,_,g in X.packs(dims,q,k)]
    r=dict(S=rS,F=rF); T=dict(S=TS,F=TF); B=dict(S=P(TS,'S') if TS else [],F=P(TF,'F') if TF else []); on=dict(S=TS,F=TF); owed=dict(S=0,F=0)
    burnd=max((8+2.5*T[k]/e)/r[k] for k in 'SF' if r[k]>0); end=burnd+max(N/(rS+rF),.25*burnd); end=min(end,burnd+4*N/(rS+rF)); 
    nx=dict(S=gap(rS),F=gap(rF)); arr={}; t=0; log=False; h=dict(S=hS,F=hF); st=dict(S=15.,F=10.); snap=np.zeros(8)
    def take(k,q,g):
        b=B[k]; b.sort(); c=0.; n=0; cnt=[0]*8
        while q:
            u=min(q,b[0][0]); q-=u; cnt[b[0][1]]+=1; on[k]-=u; b[0][0]-=u; n+=1; c+=st[k]+u*h[k]
            if log: o=out[g,b[0][1]]; o[0]+=1; o[1]+=u; o[2]+=u*u
            if not b[0][0]: b.pop(0)
        if log:
            for z,x in enumerate(cnt):
                if x: hist[HG[g],z,min(x,VM)-1]+=1
        return c
    def put(k,q,g):
        p=P(q,k); B[k].extend(p); on[k]+=q
        if log:
            for u,z in p: o=out[g,z]; o[0]+=1; o[1]+=u; o[2]+=u*u
    while True:
        t=min(nx['S'],nx['F'],min(arr) if arr else 10**9)
        if t>end: break
        log=t>burnd
        for A in arr.pop(t,[]):
            gS=max(0,TS+owed['S']-on['S']); gF=max(0,TF+owed['F']-on['F'])
            if rF<=0: f=0
            elif rule=='topoff': f=min(A,gF)
            elif rule=='even': f=min(A,gF,max(0,math.floor((A+gF-gS)/2+rnd())))     # leave the two gaps as equal as possible
            else: x=A*gF/(gS+gF) if gS+gF else 0; f=min(A,int(x)+(rnd()<x-int(x)))
            if log: sc[3]+=1; sc[4]+=0<f<A
            if f: put('F',f,1)
            if A-f: put('S',A-f,0)
        q=dict(S=0,F=0)
        for k in 'SF':
            if t==nx[k]: q[k]=line(); nx[k]=t+gap(r[k])
        if moves and q['F']+owed['F']>on['F']:
            m=min(q['F']+owed['F']-on['F'],on['S']-owed['S']-q['S'])
            if m>0:
                take('S',m,4); put('F',m,5)
                if log: sc[2]+=1
        for j,k in enumerate('SF'):
            o=owed[k]; need=o+q[k]
            if not need: continue
            g=min(need,on[k]); miss=q[k]-max(0,g-o) if q[k] else 0; owed[k]=need-g; c=0
            if g:
                b0=out[2+j].copy() if log and o and not q[k] else None
                c=take(k,g,2+j)
                if b0 is not None: out[6+j]+=out[2+j]-b0
            if log:
                sc[j]+=miss; sc[5+j]+=bool(o and g); sc[7+j]+=c*c; sc[9+j]+=q[k]; sc[11+j]+=q[k]>0
        if q['S']+q['F']:
            u=rnd(); K=next(d for d,c in zip(KD,KC) if u<=c); arr.setdefault(t+1+K,[]).append(q['S']+q['F'])
    for k in 'SF':
        for g,z in B[k]: snap[z]+=1
    return np.r_[out.ravel(),sc,hist.ravel(),snap]/np.r_[np.full(NG+len(SC)+NH,end-burnd),np.ones(8)]
def chunk(a): return [replay(x) for x in a]
def hand(k,w,v): return np.array([handle_var(float(a),float(b),*S['hands'][k]) for a,b in zip(w,v)])
POOL=None
def lists(st,rule='topoff',moves=True,J=None,N=30,seed=1):
    """st: dims,w,lam,rS,rF,TS,TF -> rows per day by group and bin type: n, units, hands_S, hands_F, vol, vol2, awkward units"""
    rS,rF=st['rS'],st['rF']; n=len(rS); rng=np.random.default_rng(seed)
    if J is None: ix=np.arange(n); wt=np.ones(n)
    else:                                                    # systematic sample in order of weight and volume, chance by share of lines
        p=rS/rS.sum()+rF/rF.sum(); p=np.minimum(1,p/p.sum()*J); p*=J/p.sum(); od=np.lexsort((st['vol'],st['w'],st['shared'])); c=np.cumsum(p[od]); ix=od[np.searchsorted(c,np.arange(rng.random(),c[-1]))]; wt=1/p[ix]
    pk=X.lead_law(); KD=sorted(pk); KC=np.cumsum([pk[d] for d in KD]); KC[-1]=1.1; KC=KC.tolist()
    jobs=[(tuple(st['dims'][i]),float(st['lam'][i]),float(rS[i]),float(rF[i]),int(st['TS'][i]),int(st['TF'][i]),rule,moves,seed*10**7+int(i),N,float(st['hS'][i]),float(st['hF'][i]),KD,KC) for i in ix]
    jobs=[(j,w,i) for j,w,i in zip(jobs,wt,ix) if j[2]+j[3]>0]; o=sorted(range(len(jobs)),key=lambda a:jobs[a][0][0])
    cs=[o[a:a+150] for a in range(0,len(o),150)]; Rr=[None]*len(jobs)
    for c,res in zip(cs,(POOL.map if POOL else map)(chunk,[[jobs[a][0] for a in c] for c in cs])):
        for a,x in zip(c,res): Rr[a]=x
    R=np.array(Rr); W=np.array([j[1] for j in jobs]); ii=np.array([j[2] for j in jobs]); D=R[:,:NG].reshape(-1,8,8,3)
    hS,hF,v,aw=st['hS'][ii],st['hF'][ii],st['vol'][ii],st['awk'][ii]
    f=lambda c,z=1.: np.einsum('i,ijk->jk',W*z,D[:,:,:,c])
    M=dict(n=f(0),units=f(1),hands_S=f(1,hS),hands_F=f(1,hF),vol=f(1,v),vol2=f(2,v*v),awk=f(1,aw))
    scl=dict(zip(SC,(W[:,None]*R[:,NG:NG+len(SC)]).sum(0))); snap=(W[:,None]*R[:,-8:]).sum(0); hist=(W[:,None]*R[:,NG+len(SC):NG+len(SC)+NH]).sum(0).reshape(3,8,VM); scl['hist']=hist
    # exact totals over every item correct the sampled ones (ratio estimate)
    e=st['lam']+np.exp(-st['lam'])
    for k,gs in (('S',[0,2,4,6]),('F',[1,3,5,7])):
        r=st['r'+k]; z=1 if k=='S' else 0; j=2+(k=='F'); est=scl['newu_'+k]
        cor={'units':(r*e).sum()/est,'n':r.sum()/scl['new_'+k]}
        for nm,q in (('hands_S',st['hS']),('hands_F',st['hF']),('vol',st['vol']),('awk',st['awk'])):
            s_=(W*R[:,NG+SC.index('newu_'+k)]*q[ii]).sum(); cor[nm]=(r*e*q).sum()/s_ if s_ else 1
        cor['vol2']=cor['vol']
        for nm in list(M): M[nm][gs]*=cor[nm]
        for nm in ('miss_','ret_','cost2_'): scl[nm+k]*=cor['n']
        hist[0 if k=='S' else 1]*=cor['n']
        if k=='F': hist[2]*=cor['n']
    M['hist']=hist; return M,scl,snap
def rows(M,g,k,aisles,extra=None):
    G_=[G.index(x) for x in g]; o=[]
    for t in TIERS:
        i=TI[t]; n=sum(M['n'][j,i] for j in G_)
        if n<=1e-9: continue
        A=float(max(1,aisles.get(t,1))); x=M['hist'][HG[G_[0]],i] if G_[0] in HG else None
        hit=float((x*(1-(1-1/A)**np.arange(1,VM+1))).sum()) if x is not None else n/A
        o.append(dict(tier=t,hit=max(hit,1e-9),n=float(n),units=float(sum(M['units'][j,i] for j in G_)),hands=float(sum(M['hands_'+k][j,i] for j in G_)),vol=float(sum(M['vol'][j,i] for j in G_)),
          vol2=float(sum(M['vol2'][j,i] for j in G_)),aisles=float(max(1,aisles.get(t,1))),**{a:GEO[t][a] for a in ('up','m','gap_up','ft','pallet')}))
    return o
BASE=dict(load=30.,load_ft=1.5,r_stop=.5,r_label=.2,label=.5,lane=200.,per_item=5.,penalty=1.,drop=30.,collect=45.,group=10.,lower=1,walk_back=0,bins_together=0)
CHAN=dict(S=dict(stop=15.,v=3.,vy=2.,put_v=3.,put_vy=2.,cart=125000.,spacing=15.,one_way=0,lower=0,types=6.),F=dict(stop=10.,v=2.,vy=4.,put_v=2.,put_vy=4.,cart=25000.,spacing=8.,one_way=1,lower=1,types=1.))
def hours(M,aisles,ch=None,base=None,detail=False):
    b={**BASE,**(base or {})}; c={k:{**b,**CHAN[k],**((ch or {}).get(k,{}))} for k in 'SF'}; E={}
    for k in 'SF':
        p=rows(M,['p'+k],k,aisles); v=rows(M,['v'+k],k,aisles)
        E[k]=CH.evaluate({**c[k],'packs':p,'visits':v,'packed_units':float(M['units'][G.index('p'+k)].sum()),'awkward_units':float(M['awk'][G.index('p'+k)].sum())})
    mo=rows(M,['mo'],'S',aisles); mi=rows(M,['mi'],'F',aisles); z=dict(packed_units=0.,awkward_units=0.)
    A=CH.evaluate({**c['S'],'packs':mo,'visits':mo,**z}) if mo else None; Bm=CH.evaluate({**c['F'],'packs':mi,'visits':mi,**z}) if mi else None
    h={'put_S':E['S']['put_h'],'put_F':E['F']['put_h'],'pack_S':E['S']['pack_h'],'pack_F':E['F']['pack_h'],'pick_S':E['S']['pick_h'],'pick_F':E['F']['pick_h'],'swap_S':E['S']['swap_h'],'swap_F':E['F']['swap_h'],
       'move_pick_h':A['pick_h'] if A else 0.,'move_swap_h':A['swap_h'] if A else 0.,'move_put_h':Bm['put_h'] if Bm else 0.}
    h['move_h']=h['move_pick_h']+h['move_swap_h']+h['move_put_h']; h['total_h']=sum(h[a] for a in ('put_S','put_F','pack_S','pack_F','pick_S','pick_F','swap_S','swap_F','move_h'))
    return (h,E,A,Bm) if detail else h
