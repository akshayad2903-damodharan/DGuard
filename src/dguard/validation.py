"""Deterministic checks on normalized Bronze rows. No evaluation labels."""
from collections import Counter
from datetime import date
from decimal import Decimal, localcontext
import re

from .duplicates import Registry
from .rules import compile_policy, read_policy
from .schema_mapping import load


class Outcome:
    def __init__(self, record, meta, policy, version):
        self.record = record
        self.record_id = record.record_id
        self.policy = policy
        self.details = {k: meta[k] for k in ("organization", "dataset", "batch_id")}
        self.key = {k: record.normalized.get(k) for k in meta["business_key"]}
        self.scope = (meta["organization"], meta["dataset"], tuple(self.key.items()))
        self.signature = tuple(sorted((k, v) for k, v in record.normalized.items() if v is not None))
        if "conversion_failed" in record.issues.values():
            self.signature += (("invalid_raw", repr(record.raw)),)
        self.version = version
        self.violations = []
        self.skipped = []
        self.status = "not_evaluated"

    @property
    def rule_ids(self):
        return [v["rule_id"] for v in self.violations]

    @property
    def critical(self):
        return any(v["severity"] == "critical" for v in self.violations)

    @property
    def eligible(self):
        return self.status in ("passed", "warning")

    def add(self, code, fields, observed=None, expected=None):
        rule = self.policy[code]
        if rule["enabled"]:
            self.violations.append(dict(rule_id=code, severity=rule["severity"],
                                        fields=fields, explanation=rule["explanation"],
                                        observed=observed, expected=expected))

    def duplicate(self, code, related):
        self.violations = [v for v in self.violations if v["rule_id"] != "REPLAY"]
        self.add(code, list(self.key), related, "one consistent version")
        self.status = "conflict" if code == "CONFLICT" else "replay"

    def export(self):
        return dict(**self.details, record_id=self.record_id, business_key=self.key,
                    status=self.status, eligible=self.eligible, version=self.version,
                    violations=self.violations, skipped=self.skipped)


def outside(value, bounds):
    return ((bounds["min"] is not None and value < bounds["min"]) or
            (bounds["max"] is not None and value > bounds["max"]))


def check(out, schema, reference):
    row = out.record.normalized
    params = {k: v["parameters"] for k, v in out.policy.items()}
    mandatory = set(schema["required"] + schema["conditional"]) | set(out.key)
    valid = {}
    for field in sorted(mandatory | set(row)):
        value = row.get(field)
        typ = Decimal if field in schema["decimal_fields"] else {
            "order_date": date, "delivery_days": int}.get(field, str)
        if out.record.issues.get(field) == "conversion_failed":
            out.add("TYPE", [field], "conversion_failed", typ.__name__)
        elif value is None or isinstance(value, str) and not value.strip():
            if field in mandatory:
                out.add("REQUIRED", [field], "missing", "nonblank")
        elif type(value) is not typ or typ is Decimal and not value.is_finite():
            out.add("TYPE", [field], "invalid", typ.__name__)
        else:
            valid[field] = value
    if not out.key.keys() <= valid.keys():
        out.add("KEY", sorted(out.key.keys() - valid.keys()))
    for field, pattern, allowed in (
        ("currency", "[A-Z]{3}", params["SUPPORTED"]["precision"]),
        ("unit_of_measure", "[A-Z][A-Z0-9]*", params["SUPPORTED"]["units"]),
    ):
        if field in valid:
            if not re.fullmatch(pattern, valid[field]):
                out.add("CODE_FORMAT", [field], "malformed", pattern)
            elif valid[field] not in allowed:
                out.add("SUPPORTED", [field], valid[field], list(allowed))
    day = valid.get("order_date")
    window = params["DATE"]
    if day and (outside(day, window) or window["future_days"] is not None
                and (day - reference).days > window["future_days"]):
        out.add("DATE", ["order_date"], day, dict(window, reference=reference))
    if valid.get("delivery_days", 0) < 0:
        out.add("DELIVERY", ["delivery_days"], valid["delivery_days"], ">= 0")
    with localcontext() as ctx:
        # Include both integer and fractional places, including product and carries.
        ctx.prec = 32 + sum(len(x.as_tuple().digits) + abs(x.as_tuple().exponent)
                            for x in valid.values() if isinstance(x, Decimal))
        amounts(out, valid, params)
    out.status = ("failed" if out.critical else "warning" if any(
        v["severity"] == "warning" for v in out.violations) else "passed")


def amounts(out, values, params):
    q, price, total = (values.get(k) for k in ("quantity", "unit_price", "total_amount"))
    qp, pp, gp = (params[k] for k in ("QUANTITY", "PRICE", "GROSS"))
    credit = q is not None and q < 0 and qp["returns"]
    if q is not None and (not q or q < 0 and not credit or outside(abs(q), qp)
                          or not qp["fractional"] and q != q.to_integral_value()):
        out.add("QUANTITY", ["quantity"], q, qp)
    if price is not None and (price < 0 or not price and not pp["allow_zero"] or outside(price, pp)):
        out.add("PRICE", ["unit_price"], price, pp)
    digits = params["SUPPORTED"]["precision"].get(values.get("currency"))
    if None in (digits, q, price, total) or {"PRICE", "QUANTITY"}.intersection(out.rule_ids):
        out.skipped.append("GROSS")
    else:
        quantum = Decimal(1).scaleb(-digits)
        expected = (q * price).quantize(quantum, rounding=gp["rounding"])
        if abs(total - expected) > gp["tolerance"]:
            out.add("GROSS", ["quantity", "unit_price", "total_amount"], total, expected)
    discount, tax = (values.get(k, 0) for k in ("discount_amount", "tax_amount"))
    if total is not None and (total > 0 if credit else total < 0):
        out.add("ADJUSTMENT", ["total_amount"], total, "<= 0" if credit else ">= 0")
    for field, amount in (("discount_amount", discount), ("tax_amount", tax)):
        if amount < 0 or credit and amount:
            out.add("ADJUSTMENT", [field], amount, "zero for returns or nonnegative")
    # A valid discount and nonnegative tax imply nonnegative net.
    if not credit and total is not None and total >= 0 and discount > total:
        out.add("ADJUSTMENT", ["discount_amount", "total_amount"], discount, total)
        if tax >= 0 and not any(v["rule_id"] == "TYPE" and "tax_amount" in v["fields"]
                                for v in out.violations):
            net = total - discount + tax
            if net < 0:
                out.add("ADJUSTMENT", ["total_amount", "discount_amount", "tax_amount"],
                        net, "net payable >= 0")


def validate(batch, *, reference, config=None, schema=None, registry=None):
    if type(reference) is not date:
        raise ValueError("Supply a reference date")
    schema = load("schema") if schema is None else schema
    config = read_policy() if config is None else config
    policy = compile_policy(config)
    window = policy["DATE"]["parameters"]
    if (window["min"] and window["future_days"] is not None and
            (window["min"] - reference).days > window["future_days"]):
        raise ValueError("Minimum order date exceeds future tolerance")
    registry = Registry() if registry is None else registry
    results = []
    for record in batch.records:
        outcome = Outcome(record, batch.metadata, policy, config["version"])
        check(outcome, schema, reference)
        registry.register(outcome)
        results.append(outcome)
    return results


def candidates(results):
    return [o.record for o in results if o.eligible]


def summarize(results):
    counts = Counter(o.status for o in results)
    return dict(total=len(results), statuses={k: counts[k] for k in
                ("passed", "failed", "warning", "conflict", "replay", "not_evaluated")},
                conflict_groups=len({o.scope for o in results if o.status == "conflict"}),
                eligible=sum(o.eligible for o in results),
                critical_any=sum(o.critical for o in results),
                issues=Counter(code for o in results for code in o.rule_ids))
