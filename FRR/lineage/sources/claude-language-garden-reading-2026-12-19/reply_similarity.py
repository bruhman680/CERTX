# Exploratory read of saved story records (Codex branch codex/frr-progress-2026-10-07, FRR/explorations/language-garden-three-stories*-v1/records).
# PREDICTIONS WRITTEN BEFORE RUNNING (Claude, 2026-12-19):
#  P1 mean consecutive-reply 5-gram Jaccard is higher in positions 8-15 than 1-7 within an arc, in >=2 of 3 arcs of three-stories-next-v1.
#  P2 replies 418 and 419 have Jaccard >= .5.
#  P3 across all 6 arcs (two folders), share of consecutive pairs with Jaccard >= .5 is below 25%.
# Usage: python3 reply_similarity.py <explorations dir>
import json,glob,sys,re,collections
root=sys.argv[1].rstrip('/')
def grams(t,n=5):
    w=re.findall(r"[a-z']+",t.lower()); return {tuple(w[i:i+n]) for i in range(max(0,len(w)-n+1))}
def jac(a,b): return len(a&b)/len(a|b) if a|b else 0
allpairs=[]
for fol in ('language-garden-three-stories-v1','language-garden-three-stories-next-v1'):
    R=[json.load(open(f)) for f in sorted(glob.glob(f'{root}/{fol}/records/entry-*.json'),key=lambda p:int(re.findall(r'(\d+)\.json',p)[0]))]
    arcs=collections.defaultdict(list)
    for r in R: arcs[r['story_index']].append(r)
    print('==',fol,len(R),'entries')
    for s,rs in sorted(arcs.items()):
        G=[grams(r['reply']['text']) for r in rs]
        J=[jac(G[i-1],G[i]) for i in range(1,len(G))]
        V=[jac(grams(rs[i]['visitor']),G[i]) for i in range(len(G))]
        h1=sum(J[:7])/7; h2=sum(J[7:])/len(J[7:])
        print(f"arc {s} {rs[0]['story_title'][:28]:28s} n={len(rs)} first-half mean J {h1:.3f} second-half {h2:.3f} | pairs>=.5: {sum(j>=.5 for j in J)}/{len(J)} | stop token_limit {sum(r['reply']['stop']=='token_limit' for r in rs)}/{len(rs)} | mean reply~visitor J {sum(V)/len(V):.3f}")
        print('   J:',' '.join(f'{j:.2f}' for j in J))
        allpairs+=J
        if fol.endswith('next-v1') and s==3: print('   418-419 Jaccard:',round(J[-1],3))
print('share of consecutive pairs >= .5 over all 6 arcs: %d/%d = %.3f'%(sum(j>=.5 for j in allpairs),len(allpairs),sum(j>=.5 for j in allpairs)/len(allpairs)))
