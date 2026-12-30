"""Statistical evidence, without labels or routing decisions."""
from collections import defaultdict
from dataclasses import replace
from decimal import Decimal

from .duplicates import Registry
from .history import History
from .statistics import evidence, number, policy
from .validation import validate


def relationship(history, o):
    c = history.config
    rule = c["relationship"]
    day = o.record.normalized["order_date"].toordinal()
    keys = history.groups(o)
    def count(level):
        return len(history.get(keys[level], day, c["relationship_days"]))
    n, p, s = count("exact"), count("product"), count("supplier")
    freq = Decimal(n)/p if p else None
    enough = p >= rule["support"] and s >= rule["min_supplier"]
    known_s = history.known(keys["supplier_identity"], day, c["relationship_days"])
    known_p = history.known(keys["product_identity"], day, c["relationship_days"])
    if not known_s or not known_p:
        kind = "unseen_supplier" if not known_s else "unseen_product"
        enough = False
    elif not enough:
        kind = "insufficient_support"
    elif not n:
        kind = "new_pair"
    else:
        kind = "rare" if freq < rule["rare_below"] else "established"
    rare = kind == "rare"
    return dict(status="anomalous" if rare else "normal" if enough else "insufficient_history",
                observed=keys["exact"][-2:], group=keys["exact"], level="exact",
                count=n, product_count=p, supplier_count=s, frequency=freq, novelty=kind,
                unseen_supplier=not known_s, unseen_product=not known_p,
                triggers=["rare"] if rare else [], days=c["relationship_days"],
                explanation=f"{kind.replace('_',' ')}. Supplier served {n} of {p} comparable product orders. "
                            f"Supplier support {s}. Minimum product/supplier counts "
                            f"{rule['support']}/{rule['min_supplier']}.")


def numeric(history, o, name, settings):
    r = o.record.normalized
    value = number(r.get(name))
    info = dict(observed=value, days=settings["days"], count=0, triggers=[])
    if value is None:
        return dict(info, status="unavailable", explanation="Missing or outside safe numerical range.")
    level, values, attempts, band = history.select(o, name)
    info.update(level=level, group=history.groups(o)[level], attempts=attempts,
                quantity_conditioned=band, count=len(values))
    minimum = history.config["minimum"]
    if len(values) < minimum:
        return dict(info, status="insufficient_history",
                    explanation=f"Only {len(values)} comparable observations at {level} level. "
                                f"Need {minimum}. No sufficiently supported group.")
    info.update(evidence(values, value, settings))
    status = "anomalous" if info["triggers"] else "normal"
    unit = {"unit_price": r["currency"], "quantity": r["unit_of_measure"], "delivery_days": "days"}[name]
    change = "" if info["relative"] is None else f" ({info['relative']:+.1%})"
    reason = ("outside the permitted change for a stable baseline" if "zero_spread_tolerance" in info["triggers"]
              else "outside both statistical limits" if info["triggers"] else "within policy")
    return dict(info, status=status, explanation=(
        f"{name.replace('_',' ')} {value} {unit} versus median {info['median']} "
        f"across {len(values)} earlier {level} observations{change}, {reason}."))


def assess(history, o):
    c = history.config
    day = o.record.normalized.get("order_date")
    features = {}
    for name, settings in (c["features"] | {"relationship": c["relationship"]}).items():
        if not settings["enabled"]:
            continue
        if not o.eligible or not day:
            result = dict(status="not_evaluated", explanation="Deterministic exclusion or missing date.")
        elif name == "relationship":
            result = relationship(history, o)
        else:
            result = numeric(history, o, name, settings)
        result["quality"] = ("limited" if result["status"] not in ("normal", "anomalous")
                             else "direct" if result["level"] == "exact" else "fallback")
        features[name] = result
    assessed = sum(f["status"] in ("normal", "anomalous") for f in features.values())
    status = "insufficient_history"
    if not o.eligible or not day:
        status = "not_evaluated"
    elif any(f["status"] == "anomalous" for f in features.values()):
        status = "anomalous"
    elif assessed >= c["min_features"]:
        status = "normal"
    return dict(record_id=o.record_id, date=day, version=c["version"], deterministic=o.status,
                status=status, assessed=assessed, complete=assessed == len(features), features=features)


def feature_vector(result, *, retrospective=False):
    vector = {}
    for name, f in result["features"].items():
        if name == "delivery_days" and not retrospective:
            continue
        for k in (("frequency",) if name == "relationship" else ("relative", "z")):
            vector[name+"_"+k] = f.get(k)
        vector[name+"_support"] = f.get("count")
        vector[name+"_missing"] = f["quality"] == "limited"
        vector[name+"_fallback"] = f["quality"] == "fallback"
    return vector


def analyze(batch, *, reference, config=None, reviewed_ids=(), rules=None, schema=None, observer=None, timings=None):
    history = History(policy() if config is None else config)
    if history.config["reference"] == "reviewed" and not reviewed_ids:
        raise ValueError("Provide independently reviewed record IDs for reviewed history")
    from .schema_mapping import load
    from .rules import read_policy
    schema = load("schema") if schema is None else schema
    rules = read_policy() if rules is None else rules
    registry = Registry()
    days = defaultdict(list)
    for r in batch.records:
        days[r.normalized.get("order_date")].append(r)
    for day in sorted(days, key=lambda d: d.toordinal() if d else 4000000):
        if timings is not None:
            from time import perf_counter
            started = perf_counter()
        outcomes = validate(replace(batch, records=days[day]), reference=reference,
                            registry=registry, schema=schema, config=rules)
        if timings is not None:
            timings["validation"] += perf_counter()-started
        for o in outcomes:
            result = assess(history, o)
            if day and o.status == "conflict":
                history.revoked.setdefault(o.scope, day.toordinal())
            result["admitted"] = history.admit(o, result["status"], o.record_id in reviewed_ids)
            if observer is not None:
                observer(history, o, result)
            yield result
