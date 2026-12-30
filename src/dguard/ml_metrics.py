"""Offline development labels and calibration only."""
from collections import Counter
import csv

import numpy as np
from sklearn.metrics import average_precision_score, precision_recall_curve

from .context_metrics import matrix


def calibrate(y, scores, target):
    ok = np.isfinite(scores)
    if not ok.any() or not y.sum():
        raise ValueError("Calibration requires assessed examples and validation positives")
    p, r, thresholds = precision_recall_curve(y[ok],scores[ok])
    recall = r[:-1]*y[ok].sum()/y.sum()
    valid = np.where(recall >= target)[0]
    if len(valid):
        return float(thresholds[max(valid,key=lambda i:(p[i],recall[i]))])
    return float(thresholds[0])


def metrics(y, alerts):
    tp = int((alerts & y).sum())
    n = int(alerts.sum())
    result = matrix(Counter(TP=tp, FP=n-tp, FN=int(y.sum())-tp, TN=int((~y & ~alerts).sum())))
    return dict(result, alerts=n, correct_per_100=100*tp/n if n else None,
                false_per_correct=(n-tp)/tp if tp else None)


def describe(y, alerts, ok, labels, ranking, path):
    result = dict(inclusive=metrics(y,alerts), assessed=metrics(y[ok],alerts[ok]),
                  coverage=float(ok.mean()), insufficient=int((~ok).sum()))
    for name, mask in (("inclusive",np.ones(len(y),dtype=bool)), ("assessed",ok)):
        if mask.any() and y[mask].any():
            result[name]["ap"] = float(average_precision_score(y[mask],ranking[mask]))
    p,r,t = precision_recall_curve(y,ranking)
    with path.open("w",newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["threshold","precision","recall"])
        writer.writerows(zip(t,p,r))
    result["cohorts"] = {}
    for event in ("novelty","bulk","seasonal","price_change","new_supplier","new_product",
                  "rare_pair","combination","extreme_price","unusual_quantity","slow_delivery"):
        mask = np.array([l["legitimate_novelty"] if event == "novelty"
                         else event in l["events"] or event in l["types"] for l in labels])
        n = int(mask.sum())
        hits = int((mask & alerts).sum())
        result["cohorts"][event] = dict(total=n, alerts=hits, rate=hits/n if n else None,
                                        insufficient=int((mask & ~ok).sum()))
    return result


def compare(rows, labels, scores, threshold, root, prefix):
    y = np.array([l["category"]=="suspicious" for l in labels])
    statistical = np.array([r.statistical=="anomalous" for r in rows])
    assessed = np.array([r.statistical in ("normal","anomalous") for r in rows])
    enhanced = np.array([r.enhanced for r in rows])
    ok = np.isfinite(scores)
    ml = scores >= threshold
    no = np.zeros(len(y),dtype=bool)
    results = {}
    for name, alerts, available in [
        ("rules",no,~no), ("statistics",statistical,assessed), ("conditioned",enhanced,assessed|enhanced),
        ("forest",ml,ok), ("either",statistical|ml,(assessed & ok)|statistical|ml),
        ("both",statistical & ml,assessed & ok)]:
        rank = scores if name == "forest" else alerts.astype(float)
        results[name] = describe(y,alerts,available,labels,np.where(available,rank,-1.),
                                 root/f"{prefix}-{name}-pr.csv")
    budget = int(statistical.sum())
    order = np.argsort(-np.where(ok,scores,-np.inf),kind="stable")
    top = no.copy()
    top[order[:min(budget,int(ok.sum()))]] = True
    results["ml_at_stat_budget"] = metrics(y,top)
    hits = int((y & statistical).sum())
    k = np.flatnonzero(np.cumsum(y[order] & ok[order]) >= hits)
    if hits and len(k):
        results["ml_at_stat_recall"] = metrics(y,scores >= scores[order[k[0]]])
    return results
