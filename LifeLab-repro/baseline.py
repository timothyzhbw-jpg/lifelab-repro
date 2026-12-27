"""Rule-driven 1,080-day baselines. No model calls. Writes daily stats + edges."""
import sys, json, time
sys.path.insert(0, 'LifeLab-repro')
from town.engine import create, advance, stats, friends, net_worth
seed=int(sys.argv[1]); t=time.time()
w=create(100, seed, {'civic':True}); founders=[p['id'] for p in w['people']]
out=open(f'baseline_{seed}.jsonl','w')
def dump():
    P=w['people']; E=set(); 
    for p in P:
        if p['alive']:
            for q in friends(w,p):
                q=q if isinstance(q,int) else q['id']
                E.add((min(p['id'],q),max(p['id'],q)))
    out.write(json.dumps(dict(day=w['day'],stats=stats(w),friends=sorted(E),
      partners=sorted({(min(p['id'],p['partner']),max(p['id'],p['partner'])) for p in P if p['alive'] and p['partner'] is not None}),
      nw=[net_worth(w,p) for p in P],wel=[p['welfare'] for p in P],alive=[p['alive'] for p in P]),ensure_ascii=False)+'\n')
dump()
for d in range(1080):
    advance(w); w['history'].clear(); dump()
print(seed, 'done', round(time.time()-t,1),'s', json.dumps(stats(w),ensure_ascii=False)[:900])
