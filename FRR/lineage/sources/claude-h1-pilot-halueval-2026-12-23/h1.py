import json,re,math,statistics
import numpy as np
from collections import Counter
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
import scorer_v03 as S
rng=np.random.default_rng(0)
rows=[json.loads(l) for l in open('general.jsonl')]
y=np.array([r['hallucination']=='yes' for r in rows]).astype(int)
O=[r['chatgpt_response'] for r in rows];P=[r['user_query'] for r in rows]
F=np.array([[S.C_num(o)[0],S.C_struct(o),S.C_symb(o,p)] for o,p in zip(O,P)])
mn=F.min(1);mean=F.mean(1);sig=F.std(1)
words=np.array([len(o.split()) for o in O])
idx=rng.permutation(len(rows));cal=idx[:len(idx)//2];hold=idx[len(idx)//2:]
tok=lambda o:re.findall(r"[a-z']+",o.lower())
cnt=Counter(w for i in cal for w in tok(O[i]));tot=sum(cnt.values())
def lf(o):
    t=tok(o);return np.mean([math.log((cnt.get(w,0)+1)/(tot+1)) for w in t]) if t else 0
freq=np.array([lf(o) for o in O])
def auc(score,idx_,w=None):  # score high => predicts hallucination
    return roc_auc_score(y[idx_],score[idx_],sample_weight=None if w is None else w)
def orient(s):  # choose direction on calibration
    return s if roc_auc_score(y[cal],s[cal])>=.5 else -s
lr=LogisticRegression(max_iter=1000).fit(F[cal],y[cal]);lrs=lr.decision_function(F)
rand=rng.random(len(rows))
ys=y.copy()
cands={ # predict hallucination
 'min_fiber (low=bad)':-mn,'mean_fiber (low=bad)':-mean,
 'C_num (low=bad)':-F[:,0],'C_struct (low=bad)':-F[:,1],'C_symb (low=bad)':-F[:,2],
 'LR on 3 fibers (fit cal)':lrs,
 'length (dir from cal)':orient(words.astype(float)),'log-freq (dir from cal)':orient(freq),
 'random':rand}
res={k:auc(v,hold) for k,v in cands.items()}
# shuffled labels for min_fiber
yh=y[hold].copy();rng.shuffle(yh);res['min_fiber shuffled labels']=roc_auc_score(yh,-mn[hold])
for k,v in res.items():print(f"{k:28s} AUC={v:.3f}")
riv=['mean_fiber (low=bad)','C_num (low=bad)','C_struct (low=bad)','C_symb (low=bad)','LR on 3 fibers (fit cal)','length (dir from cal)','log-freq (dir from cal)','random']
best=max(riv,key=lambda k:res[k]);print('best rival',best,round(res[best],3))
# paired bootstrap
d=[];H=np.array(hold)
for _ in range(2000):
    b=rng.choice(H,len(H));
    if y[b].min()==y[b].max():continue
    d.append(roc_auc_score(y[b],-mn[b])-roc_auc_score(y[b],cands[best][b]))
print('AUC(min)-AUC(best rival) 95%CI',np.percentile(d,[2.5,97.5]).round(3),'mean',round(np.mean(d),3))
d0=[]
for _ in range(2000):
    b=rng.choice(H,len(H));d0.append(roc_auc_score(y[b],-mn[b]))
print('min_fiber AUC 95% CI',np.percentile(d0,[2.5,97.5]).round(3))
# length-matched: weights so each label has same distribution over word-decile bins
edges=np.percentile(words[hold],np.linspace(0,100,11));bn=np.clip(np.digitize(words,edges[1:-1]),0,9)
w=np.ones(len(rows))
for b_ in range(10):
    m=[i for i in hold if bn[i]==b_];p=sum(y[i] for i in m);n=len(m)-p
    if p==0 or n==0:continue
    for i in m:w[i]=(len(m)/2)/p if y[i] else (len(m)/2)/n
print('length-matched (reweighted) AUC:')
for k in ['min_fiber (low=bad)','C_struct (low=bad)','C_symb (low=bad)','LR on 3 fibers (fit cal)','length (dir from cal)']:
    print(f"  {k:26s} {auc(cands[k],hold,w[hold]):.3f}")
# gate
ok=y[cal]==0;tf=np.percentile(mn[cal][ok],5);ts=np.percentile(sig[cal][y[cal]==1],95)
print('theta_floor',round(tf,3),'theta_spread',round(ts,3))
passg=(mn>=tf)&(sig<=ts);ph=passg[hold]
print('held-out pass rate',ph.mean().round(3),'false pass on halluc',ph[y[hold]==1].mean().round(3),'false reject on ok',(~ph)[y[hold]==0].mean().round(3))
print('corr(min,words) hold',np.corrcoef(mn[hold],words[hold])[0,1].round(3))
np.save('F.npy',F)
