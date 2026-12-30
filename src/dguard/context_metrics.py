"""Offline benchmark only. Reserve test detection metrics. Audit legitimate novelty separately."""
from collections import Counter
import json


def matrix(counts):
    tp, fp, tn, fn = [counts[k] for k in ("TP", "FP", "TN", "FN")]
    def ratio(a, b):
        return round(a/b, 6) if b else None
    return dict(TP=tp, FP=fp, TN=tn, FN=fn, precision=ratio(tp, tp+fp),
                recall=ratio(tp, tp+fn), f1=ratio(2*tp, 2*tp+fp+fn), fpr=ratio(fp, fp+tn))


class Metrics:
    def __init__(self):
        self.all = Counter()
        self.assessed = Counter()
        self.counts = Counter()
        self.totals = Counter()
        self.hits = Counter()
        self.features = Counter()

    def add(self, r, label):
        if r["status"] == "not_evaluated":
            return
        self.counts[r["status"]] += 1
        positive = label["category"] == "suspicious"
        alert = r["status"] == "anomalous"
        cell = ("T" if alert == positive else "F") + ("P" if alert else "N")
        self.all[cell] += 1
        if r["status"] in ("normal", "anomalous"):
            self.assessed[cell] += 1
        events = label["types"] if positive else label["events"]
        if label["legitimate_novelty"]:
            events = events + ["novelty"]
        self.totals.update(events)
        if alert:
            self.hits.update(events)
        for name, f in r["features"].items():
            level = f["level"] if f["quality"] != "limited" else f["status"]
            self.features[name+"."+level] += 1

    def export(self):
        positives = self.all["TP"] + self.all["FN"]
        return dict(status=self.counts, features=self.features,
                    coverage=sum(self.assessed.values())/max(1, sum(self.all.values())),
                    rules_only=matrix(Counter(FN=positives, TN=sum(self.all.values())-positives)),
                    inclusive=matrix(self.all), assessed=matrix(self.assessed),
                    hits_total={k: [self.hits[k], v] for k,v in self.totals.items()})


def benchmark(path, labels):
    groups = {k: Metrics() for k in ("train", "validation", "development")}
    seen = set()
    novelty = {}
    # Requested safety audit only. No held-out positive labels or tuning.

    with path.open(encoding="utf8") as stream:
        for line in stream:
            r = json.loads(line)
            key = r["record_id"]
            if key in seen or key not in labels:
                raise ValueError("Duplicate or unmatched evaluation ID")
            seen.add(key)
            label = labels[key]
            if label["legitimate_novelty"]:
                for event in ["all", *label["events"]]:
                    novelty.setdefault(event, Counter())[r["status"]] += 1
            split = label["split"]
            if split == "test":
                continue
            if split not in ("train", "validation"):
                raise ValueError("Unknown split")
            groups[split].add(r, label)
            groups["development"].add(r, label)
    if seen != labels.keys():
        raise ValueError("Missing evaluation records")
    return {k: group.export() for k, group in groups.items()} | {"full_novelty_audit": novelty}
