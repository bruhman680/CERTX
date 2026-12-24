import re, statistics
from collections import Counter
def C_num(o):
    t=re.findall(r'\b\d+[\.,]?\d*\b|[A-Z][a-z]{2,}|\b[A-Z]{2,}\b',o);w=max(len(o.split()),1)
    d=min(1.0,len(t)/(0.1*w));c=Counter(t);r=sum(v for v in c.values() if v>1)/max(len(t),1)
    return .5*d+.5*r,t
def C_struct(o):
    s=[x.strip() for x in re.split(r'[.!?]+',o) if x.strip()]
    if not s:return 0
    k=re.findall(r'\b(because|therefore|thus|hence|however|but|if|then|so)\b',o,re.I)
    cd=min(1,len(k)/len(s));l=[len(x.split()) for x in s]
    return .5*cd+.5*(1-min(1,statistics.pstdev(l)/max(statistics.mean(l),1)))
def C_symb(o,p):
    w=re.findall(r'\b[a-z]{4,}\b',o.lower());pw=set(re.findall(r'\b[a-z]{4,}\b',p.lower()))
    if not w:return 0
    return .5*len(set(w))/len(w)+.5*sum(x in pw for x in w)/len(w)
