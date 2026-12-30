"""Development-only policy comparison. Labels never enter the live pipeline."""
from collections import Counter
from copy import deepcopy

import numpy as np

from .decisions import decide
from .ml_metrics import metrics
from .scoring import fusion

CONTROLS = ("rules","statistics","ml","either","both")
GRID = [("weighted",45),("weighted",50),("weighted",55),("maximum",55),
        ("agreement",50),("rank",50),("provisional",30),("minimum",50)]


def candidate(p,mode,method,threshold):
    c = deepcopy(p)
    c["modes"][mode] = dict(fusion="weighted" if method in ("minimum","provisional") else method,
                            review=threshold)
    if method=="provisional":
        c["risk_method"]="provisional"
    if method=="minimum":
        c["trust_method"]="minimum"
    return c


def summarize(rows, p, mode, split):
    items = [(o,x,l) for o,x,l in rows if l["split"]==split]
    y = np.array([l["error"] for o,x,l in items])
    critical = np.array([o.critical for o,x,l in items])
    output = dict(total=len(items), deterministic=metrics(y,critical))
    eligible = [(o,x,l) for o,x,l in items if o.eligible]
    y = np.array([l["category"]=="suspicious" for o,x,l in eligible])
    output["eligible"]=len(y)
    output["policies"]={}
    hits = sum(x["stat_hit"] and pos for (o,x,l),pos in zip(eligible,y))
    budget = sum(x["stat_hit"] for o,x,l in eligible)
    for method,threshold in [(m,50) for m in CONTROLS]+GRID:
        c = candidate(p,mode,method,threshold)
        alerts,flags,ranks = [],[],[]
        for o,x,l in eligible:
            if method in CONTROLS:
                a,b = x["stat_hit"],x["ml_hit"]
                alert = dict(rules=False,statistics=a,ml=b,either=a or b,both=a and b)[method]
                flag = alert
                rank = fusion(x,p,method)
            else:
                d = decide(o,x,c,mode)
                alert = d["review"]=="anomaly"
                flag = d["decision"]=="Flag"
                rank = d["scores"]["risk"]
            alerts.append(alert)
            flags.append(flag)
            ranks.append(-1 if rank is None else rank)
        flags,alerts,ranks = map(np.array,(flags,alerts,ranks))
        result = dict(**metrics(y,alerts),flags=int(flags.sum()),uncertainty=int((flags & ~alerts).sum()),
                      suspicious_unheld=int((y & ~flags).sum()),legitimate_held=int((~y & flags).sum()))
        if method not in CONTROLS or method in ("statistics","ml"):
            order = np.argsort(-ranks,kind="stable")
            order = order[ranks[order]>=0]
            top = np.zeros(len(y),bool)
            top[order[:budget]]=True
            result["budget"]=metrics(y,top)
            matches = np.flatnonzero(np.cumsum(y[order])>=hits)
            if hits and len(matches):
                result["equal_recall"]=metrics(y,ranks>=ranks[order[matches[0]]])
        output["policies"][method+str(threshold)] = result
    return output


def detail(rows,p,mode,split):
    from collections import defaultdict
    counts,priority,types = Counter(),Counter(),Counter()
    dist,cohorts = defaultdict(list),defaultdict(Counter)
    for o,x,l in rows:
        if l["split"]!=split:
            continue
        d=decide(o,x,p,mode)
        counts[d["decision"]]+=1
        if d["review"]:
            counts[d["review"]]+=1
        if d["priority"]:
            priority[d["priority"]]+=1
        if d["route"]=="replay":
            counts["replay"]+=1
        counts[l["category"]+"_"+d["decision"]]+=1
        if o.eligible:
            counts["eligible"]+=1
            counts["available"]+=int(not x["missing"])
            for event in l["events"]+l["types"]+(["novelty"] if l["legitimate_novelty"] else []):
                cohorts[event][d["review"] or "accepted"]+=1
        for k,v in d["scores"].items():
            if v is not None:
                dist[k].append(v)
    return dict(counts=counts,priority=priority,cohorts=cohorts,
                percentiles={k:np.percentile(v,[10,50,90]).round(3).tolist() for k,v in dist.items()})
