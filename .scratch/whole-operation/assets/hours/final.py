import json,copy,math,numpy as np,model as m,wh
O={}
for f in ('w0','wa','wb','wc','wd','we','wf'): O.update(json.load(open(f+'.json')))
def M_(o): return {k:np.array(v,float) for k,v in o['M'].items()}
gS=[0,2,6]; gF=[1,3,4,5,7]
def scale(M,s,f):
    N={k:v.copy() for k,v in M.items()}; mv=M['units'][4].sum()/M['units'][0].sum()
    for k in N:
        if k=='hist': N[k][0]*=s; N[k][1:]*=f
        else: N[k][[2,6]]*=s; N[k][gF]*=f; N[k][0]*=(1-mv)*s+mv*f
    return N
TR=dict(today=21,slow=77,parts=156); LN=dict(today=(588.65,2903.19),slow=(2354.6,9580.5),parts=(4709.2,20322.3))
law=m.X.lead_law(); T={}
for key,o in O.items():
    M=M_(o); A=o['aisles']; w=key.split('|')[0]; h=m.hours(M,A); L=LN[w]; ds=m.hours(scale(M,1.01,1),A); df=m.hours(scale(M,1,1.01),A); U=(o['sc']['newu_S'],o['sc']['newu_F'])
    dep=lambda q:dict(put_S=q['put_S'],put_F=q['put_F'],pack_S=q['pack_S'],pack_F=q['pack_F'],pick_S=q['pick_S'],swap_S=q['swap_S'],pick_F=q['pick_F'],swap_F=q['swap_F'],moves=q['move_h'],total=q['total_h'])
    a,b,c=dep(h),dep(ds),dep(df); marg={k:((b[k]-a[k])*3600/(.01*U[0]),(c[k]-a[k])*3600/(.01*U[1])) for k in a}
    mo={c_:((d['pick_'+c_]+d['swap_'+c_])-(h['pick_'+c_]+h['swap_'+c_]))/(.01*L[i]) for i,(c_,d) in enumerate((('S',ds),('F',df)))}
    fx={}
    for i,c_ in enumerate('SF'):
        e=o['ch'][c_]; at=e['stops']+e['labels']+e['by_hand']; base=sum(M['n'][2+i])*m.CHAN[c_]['stop']+M['hands_'+c_][2+i].sum(); fx[c_]=math.sqrt(max(0,o['sc']['cost2_'+c_]*(at/base)**2-at**2/L[i]))/3600
    s=m.SITE.evaluate(dict(put_S=h['put_S'],put_F=h['put_F'],pack_S=h['pack_S'],pack_F=h['pack_F'],pick_S=h['pick_S'],pick_F=h['pick_F'],swap_S=h['swap_S'],swap_F=h['swap_F'],move_pick_h=h['move_pick_h'],move_swap_h=h['move_swap_h'],move_put_h=h['move_put_h'],
      delay_days=[dict(p=p) for p in law.values()],trailers=TR[w],cv_S=1/3,cv_F=1/4,lines_S=L[0],lines_F=L[1],more_S=mo['S'],more_F=mo['F'],fixed_S=fx['S'],fixed_F=fx['F']))
    alt={}
    for n,ch,bs in (('store walk back',{'S':dict(walk_back=1)},{}),('store lower to ground',{'S':dict(lower=1)},{}),('bins chosen to keep each cart together',{},dict(bins_together=1)),('put-away returns to mouth, store',{},{}),('foot put crew in store 2 and 4 ft/s',{'S':dict(put_v=2.,put_vy=4.)},{})):
        if 'returns' in n: alt[n]=float(sum(M['n'][0])*100/3/3600)
        else: alt[n]=m.hours(M,A,ch,bs)['total_h']-h['total_h']
    T[key]=dict(h=h,dep=a,sd={k:float(s[k]) for k in ('sd_pick_S','sd_pick_F','sd_in_S','sd_in_F','sd_total','total_h')},marg=marg,ret=(o['ret_S'],o['ret_F']),alt=alt,f=o['f'],miss=(100*o['sc']['miss_S']/U[0],100*o['sc']['miss_F']/U[1]),movedpct=100*M['units'][4].sum()/U[1],units=U)
    print('\n##',key,{k:round(v,1) for k,v in a.items()},'\n sd',{k:round(v,1) for k,v in T[key]['sd'].items()},'fixed',{k:round(v,1) for k,v in fx.items()},'ret',[round(x,2) for x in T[key]['ret']],'\n s/unit',{k:(round(x,1),round(y,1)) for k,(x,y) in marg.items()},'\n alt',{k:round(v,1) for k,v in alt.items()},'moved%',round(T[key]['movedpct'],1))
json.dump(T,open('results.json','w'),indent=1)
# slider grid: rows by bin type for every case
json.dump({k:dict(aisles=o['aisles'],channel_rows={c:dict(packs=m.rows(M_(o),['p'+c],c,o['aisles']),visits=m.rows(M_(o),['v'+c],c,o['aisles']),packed_units=float(M_(o)['units'][int(c=='F')].sum()),awkward_units=float(M_(o)['awk'][int(c=='F')].sum())) for c in 'SF'},moved_out=m.rows(M_(o),['mo'],'S',o['aisles']),moved_in=m.rows(M_(o),['mi'],'F',o['aisles'])) for k,o in O.items()},open('slider_grid.json','w'),indent=0)
# sensitivities
import itertools
for w in ('today','slow','parts'):
    o=O[w+'|2.4|topoff']; M=M_(o); A=o['aisles']; h0=m.hours(M,A)['total_h']; R={}
    def both(p,base=None):
        ch={c:{q:(m.CHAN[c].get(q) if q in m.CHAN[c] else m.BASE[q])*1.1 for q in p} for c in 'SF'}; return m.hours(M,A,ch)['total_h']-h0
    for n,p in (('walking speed (all)',('v','put_v')),('lift speed',('vy','put_vy')),('stop time',('stop',)),('label time',('label',)),('pallet start',('load',)),('pallet s per ft',('load_ft',)),('packing s an item',('per_item',)),('awkward penalty',('penalty',)),('cart size',('cart',)),('drop+collect',('drop','collect')),('swap spacing',('spacing',)),('put-away stop ratio',('r_stop',))): R[n]=both(p)
    def hands(f):
        N=copy.deepcopy(M); N['hands_S']*=f[0]; N['hands_F']*=f[1]; return m.hours(N,A)['total_h']-h0
    R['hand time store']=hands((1.1,1)); R['hand time fulfillment']=hands((1,1.1))
    C=wh.Cat(); st,*_=C.site(*wh.MULT[w],*wh.FL[w],2.4); e=st['lam']+np.exp(-st['lam']); wv=C.D.prod(1).astype(float)
    for n,wk,vk in (('item weight',1.1,1),('item volume, hand time only',1,1.1)):
        ww=st['w'][:40000]; q=[ (st['r'+k]*e*np.tile(m.hand(k,ww*wk,wv*vk),10)).sum()/(st['r'+k]*e*st['h'+k]).sum() for k in 'SF']; R[n]=hands(q)
    g=copy.deepcopy(m.GEO)
    for t in m.TIERS:
        H=m.X.HTS[t]; y=(np.arange(m.X.SET['height_in'][m.X.CH(t)]//H)*H+H/2)/12; mm=[m.height_multiplier(m.DEFAULT_HEIGHT_BRACKETS,12*a) for a in y]; m.GEO[t]['m']=float(np.mean([1+(a-1)*1.1 for a in mm]))
    R['height penalty (0.2, 0.4)']=m.hours(M,A)['total_h']-h0; m.GEO.update(copy.deepcopy(g))
    for t in m.TIERS: m.GEO[t]['ft']*=1.1
    R['aisle length, 10% fewer aisles']=m.hours(M,{t:a/1.1 for t,a in A.items()},None,dict(lane=220.))['total_h']-h0; m.GEO.update(g)
    N=copy.deepcopy(M)
    for k,v in N.items():
        if k in('n','units') : pass
    N['n'][[1,3,5]]/=1.1; N['vol2'][[1,3,5]]*=1.1; R['units per fulfillment bin (approx.)']=m.hours(N,A)['total_h']-h0
    R['store demand']=m.hours(scale(M,1.1,1),A)['total_h']-h0; R['fulfillment demand']=m.hours(scale(M,1,1.1),A)['total_h']-h0
    print('\nSENS',w,round(h0),'; '.join(f'{k} {v:+.1f} ({100*v/h0:+.2f}%)' for k,v in sorted(R.items(),key=lambda x:-abs(x[1]))))
