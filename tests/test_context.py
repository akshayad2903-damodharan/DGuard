from datetime import date
from decimal import Decimal
from io import StringIO
import json

import pytest
import yaml

from dguard.contextual import analyze, feature_vector
from dguard.history import History
from dguard.statistics import policy, evidence, quantile
from dguard.schema_mapping import load
from dguard.ingestion import ingest
from dguard.validation import validate

DAY = date(2024, 5, 1)


def line(i, day, price="10", **opts):
    return dict(po_id=str(i), line_item_id="01", supplier_id="s", product_id="p",
                currency="INR", uom="EA", quantity=1, unit_price=price, total_amount=price,
                order_date=f"2024-01-{day:02}") | opts


def batch(rows, org="a", dataset="b"):
    return ingest(StringIO(json.dumps(rows)), filename="x.json",
                  organization=org, dataset=dataset).batch


def run(rows, **kwargs):
    return list(analyze(batch(rows), reference=DAY, **kwargs))


def base():
    return [line(i, 1) for i in range(20)]


def test_math():
    f = policy()["features"]["quantity"]
    a = evidence([1,2,3,4,5], 10, f)
    assert (a["median"], a["mad"], a["q1"], a["q3"], a["iqr"]) == (3,1,2,4,2)
    assert a["z"] == Decimal("4.72142825")
    assert a["lower"] == -1 and a["upper"] == 7
    assert quantile([Decimal(1), Decimal(4)], ".75") == Decimal("3.25")
    assert evidence([1,2,3,4,5], 10, dict(f,z=a["z"]))["triggers"] == []
    assert evidence([1,2,3,4,5], 7, dict(f,z=1))["triggers"] == []


@pytest.mark.parametrize("value", [None, float("inf"), Decimal("NaN"), Decimal("1e500")])
def test_unavailable(value):
    f = policy()["features"]["unit_price"]
    assert evidence([], 1, f) is None
    assert evidence([value], 1, f) is None
    assert evidence([1], value, f) is None


def test_constant():
    f = policy()["features"]["unit_price"]
    for v in (Decimal(".00001"), Decimal("1e90"), Decimal(0), Decimal("100")):
        a = evidence([v]*20, v, f)
        assert not a["triggers"] and a["z"] is None
    assert not evidence([100]*19+[110], 110, f)["triggers"]
    assert evidence([100]*19+[110], 111, f)["triggers"]


@pytest.mark.parametrize("key,value", [("minimum",1), ("min_features",5),
                                        ("reference","labels"), ("quantity_band",-1),
                                        ("allow_warnings","yes"), ("relationship_days",0)])
def test_invalid(tmp_path,key,value):
    path = tmp_path/"bad.yaml"
    path.write_text(yaml.safe_dump(load("statistics") | {key:value}))
    with pytest.raises(ValueError):
        policy(path)


def test_point_in_time():
    rows = base()+[line(20,2)]
    earlier = run(rows)[-1]
    assert earlier["status"] == "normal" and not earlier["complete"]
    assert earlier["features"]["delivery_days"]["status"] == "unavailable"
    future = run(rows+[line(21,3,"999999999"), line(0,4,"11"), line(22,5)])
    assert future[20]["features"] == earlier["features"]
    assert future[21]["status"] == "anomalous" and not future[21]["admitted"]
    assert future[22]["deterministic"] == "conflict"
    assert future[23]["features"]["unit_price"]["count"] == 20
    assert len(future) == 24
    assert future[19]["features"]["quantity"]["count"] == 0
    assert run(rows) == run(rows)


@pytest.mark.parametrize("field,value", [("currency","USD"),("uom","KG"),("product_id","other")])
def test_incompatible(field,value):
    o = run(base()+[line(20,2,**{field:value})])[-1]
    assert o["features"]["unit_price"]["count"] == 0
    assert o["status"] == "insufficient_history"


def test_fallback():
    o = run(base()+[line(20,2,supplier_id="other")])[-1]
    assert o["features"]["relationship"]["novelty"] == "unseen_supplier"
    assert o["features"]["unit_price"]["quality"] == "fallback"
    assert o["status"] == "normal"
    assert feature_vector(o)["unit_price_fallback"]
    assert not any(k in feature_vector(o) for k in ("record_id","split","types","generated_date"))
    assert run(base()+[line(20,2,product_id="new")])[-1]["features"]["relationship"]["novelty"] == "unseen_product"


def test_rare():
    rows = [line(i,1) for i in range(40)] + [line(41,1,supplier_id="b")]
    rows += [line(i+42,1,supplier_id="b",product_id="other") for i in range(10)]
    f = run(rows+[line(60,2,supplier_id="b")])[-1]["features"]["relationship"]
    assert f["frequency"] == Decimal(1)/41 and f["novelty"] == "rare"


def test_scope():
    h = History(policy())
    o = validate(batch([line(1,1)]),reference=DAY)[0]
    h.admit(o,"normal")
    for org, dataset in [("b","b"),("a","a")]:
        other = validate(batch([line(2,2)],org,dataset),reference=DAY)[0]
        assert not h.select(other,"quantity")[1]


def test_exclusions():
    rows = base()+[line(0,1),line(22,1,quantity=0),line(23,2)]
    out = run(rows)
    assert out[20]["deterministic"] == "replay"
    assert out[21]["status"] == "not_evaluated"
    assert out[22]["features"]["quantity"]["count"] == 20
    reviewed = policy() | {"reference":"reviewed"}
    with pytest.raises(ValueError):
        run(rows,config=reviewed)
    ids = {batch(rows).records[1].record_id}
    assert sum(x["admitted"] for x in run(rows,config=reviewed,reviewed_ids=ids)) == 1
    assert not run(rows,config=policy()|{"freeze_after":date(2023,1,1)})[-1]["admitted"]


def test_delivery_observability():
    rows = [line(i,1,delivery_days=2) for i in range(20)]
    out = run(rows+[line(21,3,delivery_days=2),line(22,4,delivery_days=15)])
    assert out[20]["features"]["delivery_days"]["count"] == 0
    assert out[21]["features"]["delivery_days"]["status"] == "anomalous"


def test_snapshot_and_band():
    rows = base()+[line(20,2),line(21,3)]
    c = policy() | {"quantity_band": 2, "freeze_after":date(2024,1,1)}
    out = run(rows,config=c)
    assert out[-1]["features"]["unit_price"]["quantity_conditioned"]
    assert out[-1]["features"]["unit_price"]["count"] == 20
    assert not out[-1]["admitted"]
    assert "delivery_days_z" not in feature_vector(out[-1])
    assert "delivery_days_z" in feature_vector(out[-1], retrospective=True)


def test_new_pair_and_warning_policy():
    rows = [line(i,1) for i in range(40)]
    rows += [line(i+40,1,product_id="other",supplier_id="b") for i in range(10)]
    out = run(rows+[line(60,2,supplier_id="b")])[-1]
    assert out["features"]["relationship"]["novelty"] == "new_pair"
    assert out["status"] == "normal"
    rules = load("rules")
    rules["rules"]["DATE"]["severity"] = "warning"
    rules["rules"]["DATE"]["parameters"]["min"] = "2024-01-02"
    assert not run([line(1,1)],rules=rules)[0]["admitted"]
    assert run([line(1,1)],rules=rules,config=policy()|{"allow_warnings":True})[0]["admitted"]


def test_no_label_access_and_split_metrics(tmp_path):
    from dguard.context_metrics import benchmark
    import inspect
    assert "labels" not in inspect.signature(analyze).parameters
    result = run(base()+[line(20,2,"500")])
    assert not result[-1]["admitted"]
    path = tmp_path/"out.jsonl"
    path.write_text("".join(json.dumps(r,default=str)+"\n" for r in result))
    labels = {r["record_id"]:dict(split="test",legitimate_novelty=False) for r in result}
    assert benchmark(path,labels)["development"]["inclusive"]["TP"] == 0
    with pytest.raises(ValueError):
        benchmark(path,{})
