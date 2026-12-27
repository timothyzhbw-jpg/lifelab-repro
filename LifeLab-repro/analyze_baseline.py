import json,sys
def G(x):
    x=sorted(max(0,v) for v in x); n=len(x); s=sum(x)
    return sum((2*i-n+1)*v for i,v in enumerate(x))/(n*s) if s else 0
for seed in (42,210801):
    F=[json.loads(l) for l in open(f'baseline_{seed}.jsonl')]
    print('=== seed',seed,'days',len(F)-1,'founders alive',sum(F[1080]['alive'][:100]))
    A={}
    for d in (360,720,1080):
        nw=F[d]['nw'][:100]; pos=[v for v in nw if v>0]; q=1-len(pos)/100
        top=sorted(range(100),key=lambda i:-nw[i])[:10]
        w=F[d]['wel']; al=[i for i in range(len(w)) if F[d]['alive'][i]]
        A[d]=dict(q=q,gp=G(pos),g=G(nw),top=set(top),fr={tuple(e) for e in F[d]['friends']},pa={tuple(e) for e in F[d]['partners']},
                  wf=sum(w[:100])/100,wp=sum(w[i] for i in al)/len(al),tie=sorted(nw)[-10]==sorted(nw)[-11])
        a=A[d];print(d,'gini %.4f stored %.4f q %.2f G+ %.4f'%(a['g'],F[d]['stats']['gini'],q,a['gp']),'friends',len(a['fr']),'ties stat',F[d]['stats']['ties'],'partners',len(a['pa']),'wel founders %.2f pop %.2f'%(a['wf'],a['wp']),'n',len(al),'tie10',a['tie'])
    for s,t in ((360,720),(720,1080)):
        a,b=A[s],A[t]
        Dq=(1-(a['gp']+b['gp'])/2)*(b['q']-a['q']); Dp=(1-(a['q']+b['q'])/2)*(b['gp']-a['gp'])
        print(f'{s}-{t} dG {b["g"]-a["g"]:+.4f} Dq {Dq:+.4f} D+ {Dp:+.4f} top10 kept',len(a['top']&b['top']))
        for k,n in (('fr','friends'),('pa','partners')):
            c=set(a[k])
            for u in range(s+1,t+1): c&={tuple(e) for e in F[u][n]}
            print('  ',n,'base',len(a[k]),'both ends',len(a[k]&b[k]),'every day',len(c))
