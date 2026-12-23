import sys,json,re,os
A=os.path.dirname(os.path.abspath(__file__)); R=os.path.abspath(A+'/../../../..')
sys.path[:0]=[R]
from Optimization.simconfig.equation_text import parse_model,equation_text
from Warehouse.kernel.closed_form import *
from Warehouse.kernel.closed_form import Cmp
FN={'exp':'Math.exp','ln':'Math.log','sqrt':'Math.sqrt','ceil':'Math.ceil','floor':'Math.floor','abs':'Math.abs','max':'Math.max','min':'Math.min'}
def js(e,b=frozenset()):
    t=type(e).__name__; f=lambda x:js(x,b)
    if t=='Const': return repr(float(e.value)) if e.value>=0 else f'({float(e.value)!r})'
    if t=='Sym': return f"{'r' if e.name in b else 'e'}.{e.name}"
    if t=='Add': return '('+'+'.join(map(f,e.terms))+')'
    if t=='Mul': return '('+'*'.join(map(f,e.factors))+')'
    if t=='Div': return f'({f(e.num)}/{f(e.den)})'
    if t=='Pow': return f'Math.pow({f(e.base)},{f(e.exp)})'
    if t=='Neg': return f'(-{f(e.x)})'
    if t=='Fn': return f"{FN[e.name]}({','.join(map(f,e.args))})"
    if t=='Cmp': return f'({f(e.a)}{e.op}{f(e.b)})'
    if t=='Piecewise': return '('+''.join(f'{f(c)}?{f(v)}:' for v,c in e.cases)+f(e.otherwise)+')'
    if t=='Sum': return f"S(e.{e.over},r=>{js(e.body,frozenset(e.binds))})"
    raise TypeError(t)
txt=open(A+'/equations.txt',encoding='utf-8').read(); M=parse_model('channel day',txt)
model='const S=(rows,f)=>{let a=0;for(const r of rows)a+=f(r);return a};\nconst channel=x=>{const e={...x};'+''.join(f'\ne.{n}={js(M.equation(n).expr)};' for n in M._order)+'\nreturn e};'
g=json.load(open(A+'/slider_grid.json')); res=json.load(open(A+'/results.json'))
rd=lambda o:{k:rd(v) for k,v in o.items() if k not in('gap_up_x',)} if isinstance(o,dict) else [rd(v) for v in o] if isinstance(o,list) else (float('%.7g'%o) if isinstance(o,float) else o)
D={k:dict(S=v['channel_rows']['S'],F=v['channel_rows']['F'],mo=v['moved_out'],mi=v['moved_in'],sd=res[k]['sd']['sd_total'],h0=res[k]['h']['total_h'],marg=res[k].get('marg'),miss=res[k]['miss']) for k,v in g.items()}
json.dump(dict(model=model,data=rd(D),eq=[equation_text(M.equation(n)) for n in M._order]),open(A+'/hours.json','w'))
print(len(json.dumps(rd(D)))//1024,'KB data;',json.dumps(D['today|2.4|topoff']['marg'])[:700]); print(model[:900])
