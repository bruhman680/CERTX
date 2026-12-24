import json,re,numpy as np
from sklearn.metrics import roc_auc_score
rows=[json.loads(l) for l in open('general.jsonl')]
y=np.array([r['hallucination']=='yes' for r in rows]).astype(int);F=np.load('F.npy')
O=[r['chatgpt_response'] for r in rows];Q=[r['user_query'] for r in rows]
ai=np.array([bool(re.search(r"as an ai|language model|i cannot|i'm sorry|i am sorry|unable to",o.lower())) for o in O])
print('refusal-phrase share: halluc',ai[y==1].mean().round(3),'ok',ai[y==0].mean().round(3))
print('AUC refusal-phrase as predictor',round(roc_auc_score(y,ai),3))
for i,n in enumerate(['C_num','C_struct','C_symb']):print(n,'AUC high=bad (all data, EXPLORATORY)',round(roc_auc_score(y,F[:,i]),3))
nq=np.array([len(q.split()) for q in Q]);print('query length AUC',round(roc_auc_score(y,nq),3))
nl=np.array(['\n' in o for o in O]);print('has newline AUC',round(roc_auc_score(y,nl),3))
