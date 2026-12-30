"""Phase 5 derives evidence without changing Phase 4 policy or verdicts."""
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
import math

from .contextual import analyze, feature_vector
from .statistics import policy, evidence


def project(batch, mode):
    if mode == "retrospective":
        return batch
    if "delivery_days" in batch.metadata["business_key"]:
        raise ValueError("Order-time identity cannot depend on delivery")
    columns = batch.mapping.columns
    rows = [replace(r,
                    normalized={k:v for k,v in r.normalized.items() if k != "delivery_days"},
                    issues={k:v for k,v in r.issues.items() if k != "delivery_days"},
                    raw={k:v for k,v in r.raw.items() if columns.get(k) != "delivery_days"})
            for r in batch.records]
    return replace(batch, records=rows)


def conditioned(history, outcome, band):
    row = outcome.record.normalized
    day = row["order_date"].toordinal()
    cfg = history.config
    price = cfg["features"]["unit_price"]
    groups = history.groups(outcome)
    count = 0
    for level in (["exact", "product"] if cfg["product_fallback"] else ["exact"]):
        items = history.get(groups[level], day, price["days"])
        values = [i.price for i in items if i.price is not None and i.quantity is not None
                  and (i.quantity >= band) == (row["quantity"] >= band)]
        count = len(values)
        if count >= cfg["minimum"]:
            stats = evidence(values, row["unit_price"], price)
            if stats:
                return dict(**stats, level=level, observed=row["unit_price"], band=band,
                            status="anomalous" if stats["triggers"] else "normal")
    return dict(status="insufficient_history", count=count, band=band)


def signed(x):
    if x is None:
        return math.nan
    x = float(x)
    return math.copysign(math.log1p(abs(x)), x) if math.isfinite(x) else math.nan


def names(c):
    cols = ["price", "volume", "share"]
    if c["mode"] == "retrospective":
        cols.append("duration")
    if c["features"] in ("band", "extended"):
        cols.append("band_price")
    if c["features"] == "extended":
        cols += ["pair_n", "supplier_n", "product_n", "new_pair", "new_supplier",
                 "new_product", "price_fallback", "volume_fallback"]
        cols += [k+"_missing" for k in cols[:cols.index("pair_n")]]
    return cols


@dataclass(slots=True)
class Sample:
    key: str
    day: date | None
    available: int
    deterministic: str
    statistical: str
    enhanced: bool
    values: dict
    support: int
    conflicted: bool = False


def sample(r, c, duration):
    f = r["features"]
    v = feature_vector(r, retrospective=c["mode"] == "retrospective")
    rel = f["relationship"]
    pairs = [("price","unit_price"), ("volume","quantity")]
    if c["mode"] == "retrospective":
        pairs.append(("duration","delivery_days"))
    data = {}
    for col, name in pairs:
        z = v[name+"_z"]
        data[col] = signed(z if z is not None else v[name+"_relative"])
    support = sum(math.isfinite(x) for x in data.values())
    share = rel.get("frequency") if rel["quality"] != "limited" else None
    data["share"] = float(share) if share is not None else math.nan
    band = r.get("band", {})
    data["band_price"] = signed(band.get("relative"))
    data.update({k+"_missing": int(not math.isfinite(x)) for k,x in data.items()})
    data.update(pair_n=signed(rel.get("count")), supplier_n=signed(rel.get("supplier_count")),
                product_n=signed(rel.get("product_count")), new_pair=int(rel.get("novelty")=="new_pair"),
                new_supplier=int(rel.get("unseen_supplier",False)),
                new_product=int(rel.get("unseen_product",False)),
                price_fallback=int(v["unit_price_fallback"]), volume_fallback=int(v["quantity_fallback"]))
    # Replace only price evidence when there is supported band history.
    enhanced = any(x["status"] == "anomalous" for k,x in f.items() if k != "unit_price")
    enhanced |= (band if "median" in band else f["unit_price"])["status"] == "anomalous"
    return Sample(r["record_id"], r["date"], (r["date"].toordinal() if r["date"] else 0)
                  + max(0, duration or 0), r["deterministic"], r["status"], enhanced, data, support)


def extract(batch, config, cutoff, reference, stream, history_batch=None, outcomes=None, timings=None):
    import json
    stats = policy()
    stats["freeze_after"] = cutoff
    if config["mode"] == "order":
        stats["features"]["delivery_days"]["enabled"] = False
    target = project(batch, config["mode"])
    # A reference date is an as-of boundary, even for completed-order files.
    if config["mode"] == "retrospective":
        for record in target.records:
            row = record.normalized
            if (row.get("order_date") and row.get("delivery_days") is not None and
                    row["order_date"].toordinal() + row["delivery_days"] > reference.toordinal()):
                raise ValueError("Delivery after reference date. Supply completed records or use order mode")
    records = target.records
    if history_batch is not None:
        for k in ("organization","dataset","business_key","schema_version"):
            if batch.metadata[k] != history_batch.metadata[k]:
                raise ValueError("Reference scope or schema mismatch")
        if any(r.normalized.get("order_date", None) and r.normalized["order_date"] <= cutoff
               for r in records):
            raise ValueError("Scoring dates must follow the training cutoff")
        records = [r for r in project(history_batch, config["mode"]).records
                   if r.normalized.get("order_date") and r.normalized["order_date"] <= cutoff] + records
    targets = {r.record_id for r in target.records}
    samples, seen = [], {}
    def capture(history, outcome, result):
        if outcome.record_id not in targets:
            return
        if outcomes is not None:
            outcomes.append(outcome)
        if outcome.eligible:
            result["band"] = conditioned(history, outcome, Decimal(str(config["band"])))
        item = sample(result, config, outcome.record.normalized.get("delivery_days"))
        if item.day and item.day <= cutoff:
            if outcome.status == "conflict" and outcome.scope in seen:
                seen[outcome.scope].conflicted = True
            elif outcome.status == "passed":
                seen[outcome.scope] = item
        samples.append(item)
        stream.write(json.dumps(result, default=str, separators=(",",":"))+"\n")
    for _ in analyze(replace(target, records=records), reference=reference, config=stats, observer=capture, timings=timings):
        pass
    if len(samples) != len(target.records):
        raise ValueError("Context count mismatch")
    return samples
