"""Pre-specified Phase 7 measurements from paired, completed audit rows."""
from collections import Counter
from datetime import date
import json
from math import sqrt
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score, precision_recall_curve, roc_curve

from .evaluation import require

METHODS=("Rules","Stats","Forest","Either","Both","Hybrid")
RANKED=("Stats","Forest","Hybrid")


def div(a,b):
    return float(a/b) if b else None


def measure(t,f,n,u):
    t,f,n,u=map(int,(t,f,n,u))
    recall,specificity=div(t,t+u),div(n,n+f)
    return dict(N=t+f+n+u,TP=t,FP=f,TN=n,FN=u,alerts=t+f,prevalence=div(t+u,t+f+n+u),
                accuracy=div(t+n,t+f+n+u),precision=div(t,t+f),recall=recall,specificity=specificity,
                F1=div(2*t,2*t+f+u),balanced=None if None in (recall,specificity) else (recall+specificity)/2,
                FPR=div(f,f+n),FNR=div(u,u+t),MCC=div(t*n-f*u,sqrt((t+f)*(t+u)*(n+f)*(n+u))),
                AP=None,ROC_AUC=None,correct_per_100=div(100*t,t+f),false_per_hit=div(f,t))


def confusion(y,p):
    y,p=np.asarray(y,bool),np.asarray(p,bool)
    require(y.shape==p.shape,"Unpaired predictions")
    return measure(sum(y&p),sum(~y&p),sum(~y&~p),sum(y&~p))


def operating(y,hit,hold,legit,critical,replay,errors,coverage):
    flags=(hit|hold)&~critical&~replay
    accepted=~(flags|critical|replay)
    workload=int(flags.sum()+critical.sum())
    correct=int((hit&y).sum()+(critical&errors).sum())
    return dict(N=len(y),accepted=int(accepted.sum()),flagged=int(flags.sum()+replay.sum()),
                physical_flags=int(flags.sum()),quarantine=int(critical.sum()),replay=int(replay.sum()),
                acceptance=div(accepted.sum(),len(y)),legitimate_accepted=int((accepted&legit).sum()),
                legitimate_accept_rate=div((accepted&legit).sum(),legit.sum()),
                legitimate_held=int((~accepted&legit).sum()),error_silver=int((accepted&errors).sum()),
                suspicious_silver=int((accepted&y).sum()),suspicious_share=div((accepted&y).sum(),accepted.sum()),
                protection=div((~accepted&y).sum(),y.sum()),anomaly=int((flags&hit).sum()),
                uncertainty=int((flags&~hit).sum()),workload=workload,
                workload_rate=workload/len(y),yield_per_100=div(100*correct,workload),
                false_per_hit=div(workload-correct,correct),coverage=coverage)


def subgroup(mask,hit,hold,accepted,available):
    n=int(mask.sum())
    alerts=int((mask&hit).sum())
    accept=int((mask&accepted).sum())
    return dict(n=n,alerts=alerts,rate=div(alerts,n),uncertainty=int((mask&hold&~hit).sum()),
                accepted=accept,accept_rate=div(accept,n),coverage=div((mask&available).sum(),n))


def ranking(y,scores,binary):
    common=np.logical_and.reduce([np.isfinite(s) for s in scores.values()])
    yc=y[common]
    out={}
    for name,signal in scores.items():
        used=np.isfinite(signal)
        yy,s=y[used],signal[used]
        item={"available":int(used.sum()),"AP":None,"ROC_AUC":None}
        if len(np.unique(yy))==2:
            item.update(AP=float(average_precision_score(yy,s)),ROC_AUC=float(roc_auc_score(yy,s)))
            precision,recall,_=precision_recall_curve(yy,s)
            fpr,tpr,_=roc_curve(yy,s)
            item.update(pr=[recall.tolist(),precision.tolist()],roc=[fpr.tolist(),tpr.tolist()])
        signal=signal[common]
        target=binary["Stats"][common]
        k=int(target.sum())
        hits=int((yc&target).sum())
        order=np.argsort(-signal,kind="stable")
        pred=np.zeros(len(yc),bool)
        pred[order[:k]]=True
        item.update(common_n=len(yc),budget=confusion(yc,pred),baseline=confusion(yc,target))
        matches=np.flatnonzero(np.cumsum(yc[order])>=hits)
        item["matched"]=confusion(yc,signal>=signal[order[matches[0]]]) if hits and len(matches) else None
        if len(np.unique(yc))==2:
            item.update(common_AP=float(average_precision_score(yc,signal)),common_ROC=float(roc_auc_score(yc,signal)))
        out[name]=item
    return out


def interval(x):
    finite=x[np.isfinite(x)]
    return dict(valid=len(finite),bounds=np.percentile(finite,[2.5,97.5]).tolist() if len(finite) else None)


def boot(y,signals,holds,days,seed,draws):
    block=(days-days.min())//7
    _,idx=np.unique(block,return_inverse=True)
    size=int(idx.max())+1
    rng=np.random.default_rng(seed)
    weights=rng.multinomial(size,np.ones(size)/size,size=draws)
    def series(x):
        counts=np.bincount(idx,weights=x,minlength=size)
        return np.r_[counts.sum(),weights@counts]
    def ratio(a,b):
        return np.divide(a,b,out=np.full_like(a,np.nan),where=b>0)
    results={}
    for name,hit in signals.items():
        flag=hit|holds
        tp,fp,fn,tn=[series(m) for m in (y&hit,~y&hit,y&~hit,~y&~hit)]
        results[name]=dict(precision=ratio(tp,tp+fp),recall=ratio(tp,tp+fn),F1=ratio(2*tp,2*tp+fp+fn),
                           FPR=ratio(fp,tn+fp),flag_rate=ratio(series(flag),tp+fp+fn+tn),
                           missed_share=ratio(series(~flag&y),tp+fn),
                           silver_share=ratio(series(~flag&y),series(~flag)))
    def summary(x):
        return dict(point=float(x[0]) if np.isfinite(x[0]) else None,**interval(x[1:]))
    report={k:{m:summary(x) for m,x in v.items()} for k,v in results.items()}
    for name in ("Stats","Forest"):
        diffs={}
        for m,x in results["Hybrid"].items():
            delta=x-results[name][m]
            diffs[m]=dict(**summary(delta),relative=div(delta[0],results[name][m][0])
                          if np.isfinite(delta[0]) else None)
        report["Hybrid-"+name]=diffs
    return dict(blocks=size,estimates=report)


def align(rows,expected):
    by_id={r["record_id"]:r for r in rows}
    require(len(by_id)==len(rows)==len(expected) and set(by_id)==set(expected),"Unpaired IDs")
    return [by_id[k] for k in expected]


def analyze_case(root,run,plan):
    folder=root/run["directory"]
    path=Path("data")/plan["datasets"][run["source"]][0]/"labels.json"
    labels={k:v for k,v in json.loads(path.read_text()).items() if v["split"]=="test"}
    ids=sorted(labels,key=lambda x:int(x.split(":")[-1]))
    with (folder/"audit.jsonl").open(encoding="utf8") as f:
        rows=align([json.loads(line) for line in f],ids)
    truth=[labels[k] for k in ids]
    array=lambda fn:np.array([fn(r) for r in rows],dtype=bool)
    y=np.array([l["category"]=="suspicious" for l in truth])
    err=np.array([l["error"] for l in truth])
    legit=~(y|err)
    critical=array(lambda r:r["route"]=="quarantine")
    replay=array(lambda r:r["route"]=="replay")
    eligible=array(lambda r:r["validation"]["status"]=="passed")
    require(np.array_equal(eligible,~(critical|replay)),"Unexpected warning or disposition")
    available=array(lambda r:not r["missing"])
    coverage=div((available&eligible).sum(),eligible.sum())
    a=array(lambda r:r["evidence"]["context"]["status"]=="anomalous")&eligible
    b=array(lambda r:r["evidence"]["status"]=="anomalous")&eligible
    hybrid=array(lambda r:r["review"]=="anomaly")
    none=np.zeros(len(y),bool)
    signals=dict(zip(METHODS,(none,a,b,a|b,a&b,hybrid)))
    common=array(lambda r:any(k!="RISK_THRESHOLD" for k in r["reasons"] if k!="POLICY_PASS"))&eligible
    accepted=array(lambda r:r["route"]=="silver")
    require(np.array_equal(accepted,eligible&~(hybrid|common)),"Hold reconciliation failure")
    raw,ops,conf={}, {}, {}
    for name,hit in signals.items():
        conf[name]=confusion(y[eligible],hit[eligible])
        for group,hold in [(raw,none),(ops,common)]:
            group[name]=operating(y,hit,hold,legit,critical,replay,err,coverage)
    for k,field in (("accepted","silver"),("physical_flags","flagged"),("quarantine","quarantine"),("replay","replay")):
        require(ops["Hybrid"][k]==run["physical"][field],"Physical count mismatch")
    ablations={"no_integrity":operating(y,none,none,legit,none,none,err,coverage),
               "no_uncertainty":raw["Hybrid"],"no_stats":ops["Forest"],"no_forest":ops["Stats"],
               "full":ops["Hybrid"]}
    for name,remove in (("no_confidence",{"LOW_CONFIDENCE"}),("no_trust",{"LOW_OR_UNKNOWN_TRUST"}),
                        ("no_floors",{"LOW_CONFIDENCE","LOW_OR_UNKNOWN_TRUST"}),("no_unseen",{"UNSEEN_ENTITY"})):
        hold=eligible&array(lambda r:bool(set(r["reasons"])-remove-{"POLICY_PASS","RISK_THRESHOLD"}))
        ablations[name]=operating(y,hybrid,hold,legit,critical,replay,err,coverage)
    score={k:np.array([r["scores"][k] for r in rows],float) for k in rows[0]["scores"]}
    rank=ranking(y[eligible],{"Stats":score["statistics"][eligible],
            "Forest":np.array([r["evidence"]["anomaly_score"] for r in rows],float)[eligible],
            "Hybrid":score["risk"][eligible]},{k:v[eligible] for k,v in signals.items()})
    for k,detail in rank.items():
        conf[k].update(AP=detail["AP"],ROC_AUC=detail["ROC_AUC"],scored=detail["available"])
    risk=score["risk"]
    candidates=np.flatnonzero(eligible&~common&np.isfinite(risk))
    order=candidates[np.argsort(risk[candidates],kind="stable")]
    ends=np.r_[np.flatnonzero(np.diff(risk[order])),len(order)-1] if len(order) else np.array([],int)
    selective=[((ends+1)/len(y)).tolist(),(np.cumsum(y[order])[ends]/(ends+1)).tolist()]
    fs=[r["evidence"]["context"]["features"] for r in rows]
    events={k:np.array([k in l["events"] for l in truth]) for k in
            ("bulk","seasonal","price_change","new_supplier","new_product")}
    events.update(novelty=np.array([l["legitimate_novelty"] for l in truth]),
                  new_pair=np.array([f["relationship"].get("novelty")=="new_pair" for f in fs]),
                  sparse=np.array([f["unit_price"].get("attempts",{}).get("exact",0)<20 for f in fs]),
                  fallback=np.array([any(v["quality"]=="fallback" for v in f.values()) for f in fs]),
                  unsupported=~available)
    types={k:np.array([k in l["types"] for l in truth]) for k in sorted({k for l in truth for k in l["types"]})}
    cohorts={}
    for kind,groups,mask in (("legitimate",events,legit&eligible),("suspicious",types,y&eligible)):
        for k,g in groups.items():
            if kind=="suspicious" and not (g&y).any():
                continue
            cohorts[k]=dict(kind=kind,**{m:subgroup(g&mask,h,common,eligible&~h&~common,available)
                                          for m,h in signals.items()})
    overlap={group:[int((mask&test).sum()) for test in (a&b,a&~b,~a&b,~a&~b)]
             for group,mask in [("positive",eligible&y),("legitimate",eligible&legit)]}
    days=np.array([date.fromisoformat(r["evidence"]["context"]["date"]).toordinal()
                   for r in rows if r["validation"]["status"]=="passed"])
    ci=boot(y[eligible],{k:v[eligible] for k,v in signals.items() if k in RANKED},common[eligible],days,
            plan["bootstrap_seed"],plan["draws"])
    examples={}
    for kind,mask in (("legitimate accept",legit&accepted),("true alert",y&hybrid),
                      ("false alert",legit&hybrid),("suspicious accept",y&accepted),
                      ("confirmed quarantine",err&critical),("unseen",events["new_supplier"]|events["new_product"]),
                      ("insufficient",eligible&~available),("disagreement",a^b),("replay",replay)):
        if mask.any():
            i=int(np.flatnonzero(mask)[0])
            examples[kind]=dict(position=int(ids[i].split(":")[-1]),truth=truth[i],audit=rows[i])
    return dict(structural=confusion(err,critical),context=conf,operations=ops,raw=raw,ablations=ablations,
                ranking=rank,selective=selective,cohorts=cohorts,overlap=overlap,ci=ci,examples=examples,
                overlapping_events=sum(len(l["events"])>1 for l in truth),
                incompatible=int(array(lambda r:any(v["rule_id"] in ("SUPPORTED","CODE_FORMAT")
                    for v in r["validation"]["violations"])).sum()),
                distributions={k:np.histogram(v[np.isfinite(v)],bins=10,range=(0,100))[0].tolist()
                               for k,v in score.items()})
