"""Read-only progress of the running world. Usage: python3.14 progress.py"""
import json, sqlite3, sys, time
from collections import defaultdict
from pathlib import Path
from town import server
db=sqlite3.connect((Path(__file__).resolve().parent/'runs/world1_overflow_1080d/study.sqlite').as_uri()+'?mode=ro',uri=True)
day=db.execute('SELECT max(day) FROM frames').fetchone()[0] or 0
c=defaultdict(lambda:[0,0,0.0,0,0]); err=defaultdict(int); first=last=None
for m,fee,s,e,b in db.execute('SELECT model,fee,started,elapsed,reply FROM calls WHERE reply IS NOT NULL'):
    r=server.unpack(b); p=r.get('provider') or ('Featherless' if m.split('/')[0] in('Qwen','THUDM') else 'OpenRouter')
    x=c[m.split('/')[-1],p]; x[0]+=1; x[2]+=fee
    first=min(first or s,s); last=max(last or s,s+e)
    if r.get('error'): x[1]+=1; err[p,r['error'],round(fee,3)]+=1
    else: x[3]+=r['input']; x[4]+=r['output']
took={}  # seconds per settled day, from the log, so shutdowns do not count
for line in (Path(__file__).resolve().parent/'runs/world1_overflow_1080d/run.log').read_text().splitlines():
    p=line.split()
    if len(p)==6 and p[0]=='world1_overflow_1080d' and float(p[5])>5: took[int(p[2])]=float(p[5])
recent=[took[d] for d in sorted(took)[-10:]]; pace=sum(recent)/max(len(recent),1)
print(f'day {day}/1080, last {len(recent)} days {pace:.0f} s/day (range {min(recent,default=0):.0f}-{max(recent,default=0):.0f}), ETA {pace*(1080-day)/3600:.0f} h more')
print('model, provider: calls, errors, CNY, input tok, output tok')
for k,v in sorted(c.items()): print(' ',*k,v[0],v[1],round(v[2],3),v[3],v[4])
held=sum(fee*n for (_,_,fee),n in err.items()); tot=sum(v[2] for v in c.values())-held; fl=sum(v[2] for k,v in c.items() if k[1]=='Featherless')-sum(f*n for (p,_,f),n in err.items() if p=='Featherless')
print('spent CNY',round(tot,2),'(plus',round(held,2),'held in the ledger for failed requests)','| Featherless USD',round(fl/7.2,3),'| per day CNY',round(tot/max(day,1),3)); print('errors',dict(err))
if day: s=json.loads(db.execute('SELECT stats FROM frames WHERE day=?',(day,)).fetchone()[0]); print({k:s.get(k) for k in('gini','happy','founderHappy','ties','couples','population')})
