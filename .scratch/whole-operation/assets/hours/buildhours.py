import json,html
import os; H=os.path.dirname(os.path.abspath(__file__))+'/'; R=os.path.abspath(H+'..')+'/'
b=open(R+'limits-calculator.html',encoding='utf-8').read(); css=b[b.index('<style>'):b.index('</style>')+8]
J=json.load(open(H+'hours.json'))
core='''const HOURS=(()=>{
'''+J['model']+'''
const D='''+json.dumps(J['data'],separators=(',',':'))+''';
const base={load:30,load_ft:1.5,r_stop:.5,r_label:.2,label:.5,lane:200,per_item:5,penalty:1,drop:30,collect:45,group:10,walk_back:0,bins_together:0};
const own={S:{stop:15,v:3,vy:2,put_v:3,put_vy:2,cart:125000,spacing:15,one_way:0,lower:0,types:6},F:{stop:10,v:2,vy:4,put_v:2,put_vy:4,cart:25000,spacing:8,one_way:1,lower:1,types:1}};
const pace=(rows,k)=>rows.map(r=>({...r,hands:r.hands*k}));
function run(key,all,S,F,hS=1,hF=1){const d=D[key],a={...base,...all},s={...a,...own.S,...S},f={...a,...own.F,...F},z={packed_units:0,awkward_units:0};
 const ch=(o,c,k)=>channel({...o,packs:pace(c.packs,k),visits:pace(c.visits,k),packed_units:c.packed_units,awkward_units:c.awkward_units});
 const s1=ch(s,d.S,hS),f1=ch(f,d.F,hF),mo=pace(d.mo,hS),mi=pace(d.mi,hF),m1=channel({...s,packs:mo,visits:mo,...z}),m2=channel({...f,packs:mi,visits:mi,...z});
 const h={put_S:s1.put_h,put_F:f1.put_h,pack_S:s1.pack_h,pack_F:f1.pack_h,pick_S:s1.pick_h,pick_F:f1.pick_h,swap_S:s1.swap_h,swap_F:f1.swap_h,moves:m1.pick_h+m1.swap_h+m2.put_h};
 return{h,total:Object.values(h).reduce((x,y)=>x+y,0),S:s1,F:f1,d}}
return{run,D}})();
if(typeof module!=='undefined')module.exports=HOURS;
'''
open(H+'hourscore.js','w',encoding='utf-8').write(core)
page='''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PROTOTYPE: Where do the hours go?</title>
'''+css+'''<style>.stack td:nth-child(n+2){white-space:nowrap}.mini{height:8px;background:var(--line);border-radius:4px;min-width:90px}.mini i{display:block;height:100%;background:var(--series-1);border-radius:0 4px 4px 0;min-width:2px}pre{white-space:pre-wrap;font-size:12px;margin:0}</style></head><body class="viz-root"><main>
<h1>Where do the hours go?</h1>
<p>Labour hours a day for every department, built from the actions people do. Change a time, a speed or the warehouse and see which department it moves.</p>
<p class="sub">Prototype. Formulas, not a simulation, for 400,000 items placed at random. Task times are designed, not measured. Unloading is not modelled, so it is missing from every total.</p>
<div class="grid"><section class="card"><h2>The warehouse</h2><div class="row" id="wh"></div><label>Fulfillment shelf space<select id="sh"></select></label><label>Receiving, for a shared item<select id="ru"></select></label><p class="sub" id="note" style="margin-top:8px"></p><h2 style="margin-top:18px">Times and speeds</h2><div id="ctl"></div><div class="row" style="margin-top:16px"><button id="reset">Back to starting values</button></div></section>
<div><section class="card" aria-live="polite"><div class="verdict" id="v"></div><p class="sub" id="v2"></p></section>
<section class="card"><h2>Hours a day</h2><div class="scroll"><table id="dep" class="stack"></table></div></section>
<section class="card"><h2>What the time is spent on</h2><div class="row" id="look"></div><div id="act"></div></section>
<section class="card"><h2>What one more unit ordered costs</h2><div class="scroll"><table id="marg"></table></div><p class="sub" style="margin-top:10px">Seconds of work in each department, at the starting times. This is the overview table from the seam design.</p></section></div></div>
<section class="card"><details><summary>The equations behind this page</summary><p class="sub">The page's code is generated from this text.</p><pre>'''+html.escape(chr(10).join(J['eq']))+'''</pre></details></section>
<section class="card"><details><summary>What this leaves out</summary><ul><li>Unloading, which is treated as a constant.</li><li>Better placement: goods go to random bins, so nothing is credited for putting fast sellers close. That is the starting point a better choice is measured against.</li><li>Walking between aisles and from the dock, which is inside the fixed times.</li><li>At today's shelf size bins may run out, which would add moves. That is not counted.</li><li>Put-away carts are sorted by type of goods only. Nobody knows where the free bins are, so a cart goes wherever its goods happen to land.</li><li>The best case for choosing bins ignores whether enough free bins stand side by side.</li><li>Walking back out of a store aisle is inside the other times.</li></ul></details></section>
</main><script>
'''+core+'''
const $=i=>document.getElementById(i),n0=x=>Math.round(x).toLocaleString(),W={today:"Today's",slow:'Slow commercial',parts:'Parts site'},RU={topoff:'Top off fulfillment, rest to the store',even:'Even out the two gaps',proportional:'Split in proportion to each gap'};
const C=[['stopS','Stop, store',0,40,1,'s'],['stopF','Stop, fulfillment',0,40,1,'s'],['handS','Moving by hand, store',.1,2,.05,'x'],['handF','Moving by hand, fulfillment',.1,3,.05,'x'],['vS','Walking speed, store',1,6,.1,'ft/s'],['vF','Walking speed, fulfillment',1,6,.1,'ft/s'],['load','Pallet move, setup',0,120,5,'s'],['load_ft','Pallet move, each foot up',0,5,.1,'s'],['per_item','Packing an item',0,20,.5,'s'],['penalty','Extra packing if awkward',0,4,.1,'x'],['drop','Drop a cart',0,120,5,'s'],['collect','Collect a cart',0,120,5,'s'],['cartF','Cart size, fulfillment',.5,3,.1,'x'],['out','Choosing bins for a cart of goods',0,1,1,'']];
const start={stopS:15,stopF:10,handS:1,handF:1,vS:3,vF:2,load:30,load_ft:1.5,per_item:5,penalty:1,drop:30,collect:45,cartF:1,out:0};let s={...start},w='today',sh='2.4',ru='topoff',look='F';
$('ctl').innerHTML=C.map(c=>c[0]=='out'?`<label>${c[1]}<select data-k="out"><option value="0">Blind: any free bin</option><option value="1">Together: best case, for comparison</option></select></label>`:`<label>${c[1]} <b id="v_${c[0]}"></b><input type="range" data-k="${c[0]}" min="${c[2]}" max="${c[3]}" step="${c[4]}"></label>`).join('');
$('ctl').oninput=e=>{s={...s,[e.target.dataset.k]:+e.target.value};draw()};$('wh').innerHTML=Object.entries(W).map(([k,t])=>`<button data-w="${k}">${t}</button>`).join('');$('wh').onclick=e=>{if(e.target.dataset.w){w=e.target.dataset.w;draw()}};
$('sh').innerHTML=[['1.0',"Today's size"],['1.7','1.7 times today'],['2.4','2.4 times today']].map(([v,t])=>`<option value="${v}">${t}</option>`).join('');$('sh').onchange=e=>{sh=e.target.value;draw()};$('ru').innerHTML=Object.entries(RU).map(([v,t])=>`<option value="${v}">${t}</option>`).join('');$('ru').onchange=e=>{ru=e.target.value;draw()};$('reset').onclick=()=>{s={...start};draw()};
$('look').innerHTML='<button data-l="F">Fulfillment</button><button data-l="S">Store</button>';$('look').onclick=e=>{if(e.target.dataset.l){look=e.target.dataset.l;draw()}};
const calc=(k,q)=>HOURS.run(k,{load:q.load,load_ft:q.load_ft,per_item:q.per_item,penalty:q.penalty,drop:q.drop,collect:q.collect,bins_together:q.out},{stop:q.stopS,v:q.vS,put_v:q.vS},{stop:q.stopF,v:q.vF,put_v:q.vF,cart:25000*q.cartF},q.handS,q.handF);
function draw(){let k=`${w}|${sh}|${ru}`,fall=false;if(!HOURS.D[k]){k=`${w}|${sh}|topoff`;fall=true}$('note').textContent=fall?'This receiving rule was only worked out for other shelf sizes, so topping off is shown.':'';
for(const c of C){document.querySelector(`[data-k=${c[0]}]`).value=s[c[0]];if(c[5])$('v_'+c[0]).textContent=c[5]=='x'?s[c[0]].toFixed(2)+'x':s[c[0]]+' '+c[5]}$('sh').value=sh;$('ru').value=ru;[...$('wh').children].forEach(b=>b.setAttribute('aria-pressed',b.dataset.w==w));[...$('look').children].forEach(b=>b.setAttribute('aria-pressed',b.dataset.l==look));
const o=calc(k,s),z=calc(k,start),d=o.total-z.total,sd=o.d.sd*o.total/z.total;$('v').textContent=`${n0(o.total)} hours a day`;$('v2').textContent=`Usual day-to-day swing: about ${n0(sd)} hours either way. ${Math.abs(d)<.5?'These are the starting values.':`${n0(Math.abs(d))} hours ${d>0?'more':'less'} than with the starting values.`} Units missed on an ordinary day, after same-day moves: store ${o.d.miss[0].toFixed(1)}%, fulfillment ${o.d.miss[1].toFixed(1)}%.`;
const h=o.h,R=[['Put-away',h.put_S,h.put_F],['Packing at the dock',h.pack_S,h.pack_F],['Picking',h.pick_S,h.pick_F],['Cart swaps',h.swap_S,h.swap_F],['Moves, store to fulfillment',null,null,h.moves]],T=R.map(r=>r[3]??r[1]+r[2]),m=Math.max(...T);
$('dep').innerHTML='<thead><tr><th>Department</th><th>Store</th><th>Fulfillment</th><th>Both</th><th>Share</th><th></th></tr></thead><tbody>'+R.map((r,i)=>`<tr><td>${r[0]}</td><td>${r[1]==null?'':n0(r[1])}</td><td>${r[2]==null?'':n0(r[2])}</td><td>${n0(T[i])}</td><td>${(100*T[i]/o.total).toFixed(0)}%</td><td><div class="mini"><i style="width:${100*T[i]/m}%"></i></div></td></tr>`).join('')+'<tr><td>Unloading</td><td colspan="5" style="text-align:left">not modelled</td></tr></tbody>';
const x=o[look],q=3600,A=[['Walking to put away',x.put_walk/q],['Walking to pick',x.walk/q],['Moving by hand, picking',x.by_hand/q],['Moving by hand, put-away',x.put_hands/q],['Pallet moves',x.put_pallet/q],['Cart swaps',x.swap_h],['Stops',(x.stops+x.put_stop)/q],['Packing',x.pack_h],['Lifting and reaching up',(x.lift+x.put_lift)/q],['Labels',(x.labels+x.put_label)/q]].filter(a=>a[1]>.05).sort((a,b)=>b[1]-a[1]),am=Math.max(...A.map(a=>a[1]),1e-9);
$('act').innerHTML=A.map(([t,v])=>`<div class="lim" title="${t}: ${v.toFixed(1)} hours a day"><div class="t"><span>${t}</span><span>${n0(v)} h</span></div><div class="bar"><i style="width:${100*v/am}%"></i></div></div>`).join('');
const g=o.d.marg,sum=(a,b)=>[g[a][0]+g[b][0],g[a][1]+g[b][1]],M=[['Put-away',sum('put_S','put_F')],['Packing',sum('pack_S','pack_F')],['Picking',sum('pick_S','pick_F')],['Cart swaps',sum('swap_S','swap_F')],['Moves',g.moves],['All departments',g.total]];
$('marg').innerHTML='<thead><tr><th>Department</th><th>One more store unit</th><th>One more fulfillment unit</th></tr></thead><tbody>'+M.map(r=>`<tr><td>${r[0]}</td><td>${r[1][0].toFixed(0)} s</td><td>${r[1][1].toFixed(0)} s</td></tr>`).join('')+'</tbody>'}
draw();
</script></body></html>
'''
open(R+'hours-calculator.html','w',encoding='utf-8',newline='\n').write(page); print(len(page)//1024,'KB')
