"""Offline diagnostics. Never consulted by the validation engine."""
from collections import Counter
from .profiling import history
from .schema_mapping import load


def coverage(batch, outcomes):
    rows = [r.normalized for r in batch.records]
    keys = batch.metadata["business_key"]
    minimum = load("settings")["min_history"]
    if [r.record_id for r in batch.records] != [o.record_id for o in outcomes]:
        raise ValueError("Expected one ordered outcome per batch row")
    eligible = [o.eligible for o in outcomes]
    def measure(targets, allowed=None):
        if not targets:
            return {"targets": 0, "sufficient": 0, "sufficient_pct": None}
        data = history(targets, keys, minimum, allowed)
        data.pop("prior_counts")
        return dict(targets=len(targets), **data)
    return dict(before=measure(rows), after=measure(rows, eligible),
                candidates=measure([r for r, keep in zip(rows, eligible) if keep]))


def evaluate(outcomes, labels):
    if len(labels) != len(outcomes) or set(labels) != {o.record_id for o in outcomes}:
        raise ValueError("Record IDs do not match evaluation labels")
    matrix, totals, detected, costs = Counter(), Counter(), Counter(), Counter()
    for o in outcomes:
        label = labels[o.record_id]
        positive = label["error"]
        rejected = o.status in ("failed", "conflict")
        matrix[("T" if positive == rejected else "F") + ("P" if rejected else "N")] += 1
        costs[label["category"]] += int(rejected)
        costs["legitimate_novelty"] += int(rejected and label["legitimate_novelty"])
        costs["legitimate_conflicts"] += int(o.status == "conflict" and label["category"] == "legitimate")
        totals.update(label["types"])
        if rejected:
            detected.update(label["types"])
    tp, fp, tn, fn = (matrix[k] for k in ("TP", "FP", "TN", "FN"))
    def ratio(a, b):
        return a / b if b else None
    return dict(TP=tp, FP=fp, TN=tn, FN=fn, precision=ratio(tp, tp+fp),
                recall=ratio(tp, tp+fn), f1=ratio(2*tp, 2*tp+fp+fn),
                false_positive_rate=ratio(fp, fp+tn), rejected=costs,
                types={k: [detected[k], v] for k, v in totals.items()})
