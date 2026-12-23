# every cart and every aisle trip drawn one by one, against the equations
import json,numpy as np,math
from Optimization.simconfig.equation_text import parse_model
M=parse_model('c',open('equations.txt',encoding='utf-8').read()); G=json.load(open('slider_grid.json'))
B=dict(load=30.,load_ft=1.5,r_stop=.5,r_label=.2,label=.5,lane=200.,per_item=5.,penalty=1.,drop=30.,collect=45.,group=10.,walk_back=0,bins_together=0)
C=dict(S=dict(stop=15.,v=3.,vy=2.,put_v=3.,put_vy=2.,cart=125000.,spacing=15.,one_way=0,lower=0,types=6.),F=dict(stop=10.,v=2.,vy=4.,put_v=2.,put_vy=4.,cart=25000.,spacing=8.,one_way=1,lower=1,types=1.))
def sim(rows,c,r):
    H=[x for x in rows if not x['pallet']]; T=int(c['types']); trips=0; far=0.; carts=0
    for ty in range(T):
        n=[r.poisson(x['n']/T) for x in H]; t=np.repeat(np.arange(len(H)),n); 
        if not len(t): continue
        A=[max(1,round(x['aisles']/T)) for x in H]; a=np.array([r.integers(A[i]) for i in t]); pos=r.random(len(t))*200
        mean=np.array([H[i]['vol']/H[i]['n'] for i in t]); sq=np.array([H[i]['vol2']/H[i]['n'] for i in t]); s=np.sqrt(np.log(np.maximum(sq/mean**2,1.0000001))); v=np.minimum(c['cart'],np.exp(np.log(mean)-s*s/2+s*r.standard_normal(len(t))))
        p=r.permutation(len(t)); f=c['cart']; seen={}; carts+=1
        for i in p:
            if v[i]>f:
                trips+=len(seen); far+=sum(seen.values()); seen={}; f=c['cart']; carts+=1
            f-=v[i]; k=(t[i],a[i]); seen[k]=max(seen.get(k,0),pos[i])
        trips+=len(seen); far+=sum(seen.values())
    return trips,far,carts
r=np.random.default_rng(9)
for w in('today','slow','parts'):
    for ch in 'SF':
        d=G[w+'|2.4|topoff']['channel_rows'][ch]; c=C[ch]; e=M.evaluate({**B,**c,'packs':d['packs'],'visits':d['visits'],'packed_units':1.,'awkward_units':0.})
        o=np.array([sim(d['packs'],c,r) for _ in range({'today':12,'slow':4,'parts':2}[w])],float); m=o.mean(0); se=o.std(0,ddof=1)/math.sqrt(len(o))
        pal=sum(x['n']*x['pallet']*x['ft'] for x in d['packs']); walk=(pal+(m[0]*200 if c['one_way'] else m[1]))/c['put_v']/3600
        print(w,ch,'carts %.0f / %.0f'%(e['rounds']*c['types'],m[2]),'| aisle trips %.0f / %.0f ±%.0f'%(e['blind'],m[0],se[0]),'| walking h %.1f / %.1f'%(e['put_walk']/3600,walk),'| best case trips %.0f'%e['together'])
