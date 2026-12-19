# Run-length hazard of exact-repeat replies in the story arcs (post-hoc second look after reply_similarity.py).
# PREDICTIONS WRITTEN BEFORE RUNNING (Claude, 2026-12-19):
#  H1 P(next reply is a near-exact repeat, J>=.9 with previous | r consecutive near-exact repeats already) rises with r and is >=.9 for r>=3.
#  H2 P(near-exact repeat | previous pair was NOT a repeat, i.e. r=0) is below .15.
# Unit = one arc (15 replies, a fresh context per arc); transitions inside an arc are dependent, arcs are 6.
import json,glob,sys,re,collections
root=sys.argv[1].rstrip('/')
def grams(t,n=5):
    w=re.findall(r"[a-z']+",t.lower()); return {tuple(w[i:i+n]) for i in range(max(0,len(w)-n+1))}
def jac(a,b): return len(a&b)/len(a|b) if a|b else 0
tab=collections.defaultdict(lambda:[0,0]); firsts=[]
for fol in ('language-garden-three-stories-v1','language-garden-three-stories-next-v1'):
    R=[json.load(open(f)) for f in sorted(glob.glob(f'{root}/{fol}/records/entry-*.json'),key=lambda p:int(re.findall(r'(\d+)\.json',p)[0]))]
    arcs=collections.defaultdict(list)
    for r in R: arcs[r['story_index']].append(r)
    for s,rs in arcs.items():
        G=[grams(r['reply']['text']) for r in rs]; rep=[jac(G[i-1],G[i])>=.9 for i in range(1,len(G))]
        run=0
        for i,x in enumerate(rep):
            tab[min(run,5)][int(x)]+=1
            if x and run==0: firsts.append((fol[-8:],s,i+2))   # first repeated reply index within arc (1-based)
            run=run+1 if x else 0
print("r = consecutive exact repeats so far | transitions | P(next repeats)")
for r in sorted(tab): n=sum(tab[r]); print(r,n,round(tab[r][1]/n,3))
print("arcs with any run (arc, reply position of first repeat):",firsts)
