from datetime import date
from decimal import Decimal
from io import StringIO
import json

import pytest

from dguard.ingestion import ingest
from dguard.rules import compile_policy, read_policy
from dguard.schema_mapping import load
from dguard.validation import validate, summarize, candidates
from dguard.duplicates import Registry
from dguard.diagnostics import coverage, evaluate

DAY = date(2024, 1, 1)
ROW = dict(po_id="001", line_item_id="01", supplier_id="003", product_id="004",
           order_date="2024-01-01", quantity="2", unit_price="4", total_amount="8",
           currency="INR", uom="EA", other="extra")


def batch(*changes, org="a", dataset="orders", schema=None):
    raw = json.dumps([ROW | c for c in changes or [{}]])
    return ingest(StringIO(raw), filename="orders.json", organization=org,
                  dataset=dataset, schema=schema).batch


def check(policy=None, **changes):
    return validate(batch(changes), reference=DAY, config=policy)[0]


@pytest.mark.parametrize("field", list(ROW)[:-1])
def test_required(field):
    o = check(**{field: " "})
    assert "REQUIRED" in o.rule_ids and not o.eligible
    assert ("KEY" in o.rule_ids) == (field in ("po_id", "line_item_id"))


@pytest.mark.parametrize("field,value,rule", [
    ("quantity", "nan", "TYPE"), ("quantity", "Infinity", "TYPE"),
    ("quantity", "many", "TYPE"), ("quantity", 0, "QUANTITY"),
    ("quantity", -1, "QUANTITY"), ("unit_price", 0, "PRICE"),
    ("unit_price", -1, "PRICE"), ("total_amount", -1, "ADJUSTMENT"),
    ("total_amount", 9, "GROSS"), ("delivery_days", -1, "DELIVERY"),
    ("discount_amount", -1, "ADJUSTMENT"), ("discount_amount", 9, "ADJUSTMENT"),
    ("tax_amount", -1, "ADJUSTMENT"), ("tax_amount", "bad", "TYPE"),
    ("order_date", "2023-02-29", "TYPE"), ("currency", "XYZ", "SUPPORTED"),
    ("currency", "U$D", "CODE_FORMAT"), ("uom", "ABC", "SUPPORTED"),
    ("uom", "??", "CODE_FORMAT")])
def test_failures(field, value, rule):
    assert rule in check(**{field: value}).rule_ids


def test_defaults_and_issues():
    schema = load("schema")
    schema["defaults"] = {"currency": "EUR", "unit_of_measure": "KG"}
    row = ROW.copy()
    del row["currency"], row["uom"]
    b = ingest(StringIO(json.dumps([row])), filename="x.json", organization="a",
               dataset="b", schema=schema).batch
    assert validate(b, reference=DAY, schema=schema)[0].eligible
    b.records[0].normalized["quantity"] = Decimal("NaN")
    b.records[0].normalized["unit_price"] = 2.5
    o = validate(b, reference=DAY, schema=schema)[0]
    assert o.rule_ids == ["TYPE", "TYPE"] and "GROSS" in o.skipped


def test_prerequisites_and_original():
    o = check(quantity="bad", supplier_id="", tax_amount=-1)
    assert set(o.rule_ids) == {"TYPE", "REQUIRED", "ADJUSTMENT"}
    assert o.record.raw["quantity"] == "bad"
    assert o.record.issues["quantity"] == "conversion_failed"


@pytest.mark.parametrize("currency,unit,price,total", [
    ("JPY","L","1.5","2"), ("USD","KG","0.005","0.01"),
    ("EUR","M","0.004","0"), ("INR","EA","123456789012345678901234567890.125",
                            "123456789012345678901234567890.13")])
def test_round(currency, unit, price, total):
    assert check(quantity=1, unit_price=price, total_amount=total, currency=currency, uom=unit).eligible


def test_options():
    p = read_policy()
    rules = p["rules"]
    rules["GROSS"]["parameters"].update(rounding="ROUND_HALF_EVEN", tolerance="0.01")
    assert check(p, quantity=1, unit_price="1.005", total_amount=".99").eligible
    assert not check(p, total_amount="8.011").eligible
    rules["PRICE"]["parameters"]["allow_zero"] = True
    assert check(p, unit_price=0, total_amount=0).eligible
    rules["QUANTITY"]["parameters"].update(returns=True, max=3, fractional=False)
    assert check(p, quantity=-2, total_amount=-8).eligible
    assert not check(p, quantity="0.5", total_amount=2).eligible
    assert check(quantity="0.5", total_amount=2).eligible
    assert not check(p, quantity=4, total_amount=16).eligible
    rules["PRICE"]["parameters"]["max"] = 3
    assert "PRICE" in check(p).rule_ids


def test_date_policy():
    p = read_policy()
    r = p["rules"]["DATE"]
    r["parameters"].update(min="2023-01-01", max="2030-01-01", future_days=1)
    assert check(order_date="2040-01-01").eligible
    assert check(p, order_date="2024-01-02").eligible
    assert not check(p, order_date="2024-01-03").eligible
    assert not check(p, order_date="2022-01-01").eligible
    r["severity"] = "warning"
    assert check(p, order_date="2031-01-01").status == "warning"
    r["enabled"] = False
    assert check(p, order_date="2031-01-01").status == "passed"


@pytest.mark.parametrize("code,params", [
    ("GROSS", {"tolerance": -1}), ("GROSS", {"rounding": "bad"}),
    ("PRICE", {"min": 4, "max": 1}), ("DATE", {"future_days": -1}),
    ("QUANTITY", {"fractional": "yes"}), ("SUPPORTED", {"precision": {"EUR": -1}})])
def test_bad_policy(code, params):
    p = read_policy()
    p["rules"][code]["parameters"].update(params)
    with pytest.raises(ValueError):
        compile_policy(p)


def test_bad_rule():
    p = read_policy()
    p["rules"]["UNKNOWN"] = {}
    with pytest.raises(ValueError):
        compile_policy(p)


def test_conservation_and_replay():
    b = batch({}, {}, {"line_item_id":"02"}, {"line_item_id":"03","unit_price":0})
    registry = Registry()
    outcomes = validate(b, reference=DAY, registry=registry)
    assert [o.status for o in outcomes] == ["passed","replay","passed","failed"]
    assert len(candidates(outcomes)) == 2
    assert sum(summarize(outcomes)["statuses"].values()) == 4
    again = validate(b, reference=DAY, registry=registry)
    assert all(o.status == "replay" and not o.eligible for o in again)
    assert again[0].record_id == outcomes[0].record_id


def test_conflict_across_batches():
    registry = Registry()
    def run(b):
        return validate(b, reference=DAY, registry=registry)[0]
    initial = run(batch())
    assert run(batch(org="b")).eligible and run(batch(dataset="b")).eligible
    changed = run(batch({"supplier_id":"099"}))
    assert changed.status == initial.status == "conflict"
    assert not initial.eligible
    assert check().key["purchase_order_id"] == "001"


def test_trusted():
    registry = Registry()
    original = check()
    registry.register(original, trust=True)
    a,b = validate(batch({}, {"supplier_id":"X"}), reference=DAY, registry=registry)
    assert (a.status,b.status,original.status) == ("replay","conflict","passed")


def test_prior_only_and_labels():
    rows = [{"po_id":str(i)} for i in range(20)]
    b = batch({"order_date":"2024-01-02","po_id":"later"}, *rows)
    outcomes = validate(b, reference=DAY)
    assert coverage(b,outcomes)["after"]["sufficient"] == 1
    rows[0]["quantity"] = "bad"
    b = batch({"order_date":"2024-01-02","po_id":"later"}, *rows)
    outcomes = validate(b, reference=DAY)
    assert coverage(b,outcomes)["after"]["sufficient"] == 0
    with pytest.raises(ValueError):
        evaluate(outcomes, {})
    labels = {o.record_id: dict(error=False, category="legitimate",
                                legitimate_novelty=False, types=[]) for o in outcomes}
    assert evaluate(outcomes, labels)["FP"] == 1
    assert outcomes[1].status == "failed"


def test_invalid_date_window_and_fractional_bounds():
    p = read_policy()
    p["rules"]["DATE"]["parameters"].update(min="2025-01-01", future_days=0)
    with pytest.raises(ValueError):
        check(p)
    p["rules"]["QUANTITY"]["parameters"].update(min=".1", max=".9", fractional=False)
    with pytest.raises(ValueError):
        compile_policy(p)


def test_custom_precision_and_net():
    p = read_policy()
    p["rules"]["SUPPORTED"]["parameters"]["precision"]["KWD"] = 3
    assert check(p, currency="KWD", quantity=1, unit_price="1.2345", total_amount="1.235").eligible
    assert check(discount_amount=8, tax_amount=0).eligible
    assert check(discount_amount=9, tax_amount=0).violations[-1]["observed"] == -1


def test_group_cost():
    results = validate(batch({}, {"quantity":3,"total_amount":12}), reference=DAY)
    labels = {o.record_id: dict(error=bool(i), category="error" if i else "legitimate",
                               legitimate_novelty=False, types=["conflicting_key"] if i else [])
              for i,o in enumerate(results)}
    metrics = evaluate(results, labels)
    assert metrics["TP"] == metrics["FP"] == summarize(results)["conflict_groups"] == 1
    assert not candidates(results)
