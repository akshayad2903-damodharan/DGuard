from dataclasses import replace
from datetime import date
from io import StringIO
import json

import numpy as np
import pytest
import yaml

from dguard import ml_model as ml
from dguard.features import Sample, extract, names, signed
from dguard.ingestion import ingest
from dguard.ml_metrics import calibrate, compare

CUT = date(2024,1,3)
END = date(2024,12,31)


def config(mode="retrospective"):
    c = ml.configuration()
    c.update(mode=mode)
    c["forest"].update(max_samples=32, n_estimators=40)
    return c


def samples():
    rng = np.random.default_rng(42)
    return [Sample(str(i),CUT,CUT.toordinal(),"passed","normal",False,
                   dict(price=x,volume=y,share=.2,duration=np.nan),2)
            for i,(x,y) in enumerate(rng.normal(size=(150,2)))]


def line(i,day=1,price=10,delivery=0):
    return dict(po_id=str(i),line_item_id="1",supplier_id="s",product_id="p",
                quantity=1,unit_price=price,total_amount=price,currency="INR",uom="EA",
                order_date=f"2024-01-{day:02}",delivery_days=delivery)


def batch(rows,org="a",dataset="d"):
    return ingest(StringIO(json.dumps(rows)),filename="a.json",organization=org,dataset=dataset).batch


def test_train_only_and_imputation():
    c = config()
    rows = samples()
    m, info = ml.fit(rows,c,CUT)
    assert info["columns"] == ["price","volume"]
    assert m[0].statistics_[0] == np.median([r.values["price"] for r in rows])
    extra = replace(rows[0], values=dict.fromkeys(names(c),1e7))
    excluded = [replace(extra,day=END),replace(extra,available=END.toordinal()),
                replace(extra,conflicted=True),replace(extra,support=1)]
    excluded += [replace(extra,deterministic=status) for status in ("warning","failed","conflict","replay")]
    other, meta = ml.fit(rows+excluded,c,CUT)
    assert info["training_fingerprint"] == meta["training_fingerprint"]
    np.testing.assert_equal(m[0].statistics_,other[0].statistics_)
    np.testing.assert_equal(ml.scores(rows,m,info),ml.scores(rows,other,meta))
    rows[0].statistical = "anomalous"
    assert ml.fit(rows,c|{"training":"screened"},CUT)[1]["trained"] == len(rows)-1


def test_score_and_serialization(tmp_path,monkeypatch):
    monkeypatch.setattr(ml,"location",lambda c:tmp_path)
    c = config()
    rows = samples()
    normal, extreme = rows[0],rows[1]
    normal.values.update(price=0,volume=0)
    extreme.values.update(price=1000,volume=1000)
    model,info = ml.fit(rows[2:],c,CUT)
    before = ml.scores(rows,model,info)
    assert before[1] > before[0]
    ml.save(model,info)
    restored,manifest = ml.restore(c)
    np.testing.assert_equal(before,ml.scores(rows,restored,manifest))
    with pytest.raises(ValueError):
        ml.restore(c|{"mode":"order"})
    (tmp_path/"forest.joblib").write_bytes(b"invalid")
    with pytest.raises(ValueError):
        ml.restore(c)


def test_missing_order_and_statuses():
    rows = samples()
    c = config()
    model,info = ml.fit(rows,c,CUT)
    r = rows[0]
    r.values = dict(reversed(list(r.values.items())))
    assert ml.matrix([r],["price","volume"])[0,0] == r.values["price"]
    r.values["price"] = np.inf
    r.support = 1
    evidence = {"features":{}}
    assert np.isnan(signed(None)) and np.isnan(signed(np.inf))
    assert np.isnan(ml.matrix([r],["price"])[0,0])
    assert np.isnan(ml.scores([r],model,info)[0])
    assert ml.outcome(r,np.nan,info,evidence)["status"] == "insufficient_evidence"
    assert ml.outcome(r,np.nan,info,evidence,True)["status"] == "model_unavailable"
    assert not set(names(c|{"features":"extended"})) & {
        "record_id","supplier_id","product_id","split","generated_date","error","types","statistical"}


def test_delivery_removed_before_screening_and_same_day():
    c = config("order")
    results = []
    for duration in [0,35,-1,"bad"]:
        rows = [line(i,delivery=duration) for i in range(20)]
        rows += [line(20,2,delivery=duration),line(21,2,120),line(22,3,999999)]
        stream = StringIO()
        extracted = extract(batch(rows),c,CUT,END,stream)
        assert len(extracted)==len(rows)
        assert extracted[20].support == 2
        evidence = json.loads(stream.getvalue().splitlines()[20])
        assert "delivery_days" not in evidence["features"]
        assert evidence["features"]["unit_price"]["count"] == 20
        assert evidence["features"]["unit_price"]["median"] == "10.0"
        results.append(ml.matrix([extracted[20]],names(c)))
    for x in results:
        np.testing.assert_equal(results[0],x)
    earlier = extract(batch(rows[:-2]),c,CUT,END,StringIO())[-1]
    np.testing.assert_equal(results[0],ml.matrix([earlier],names(c)))


def test_separate_references():
    hist = batch([line(i) for i in range(20)])
    target = batch([line(20,4),line(21,4)])
    out = extract(target,config(),CUT,END,StringIO(),hist)
    assert len(out)==2 and all(r.support==2 and np.isnan(r.values["duration"]) for r in out)
    positive = batch([line(i,delivery=1) for i in range(20)])
    actual = extract(target,config(),CUT,END,StringIO(),positive)
    assert all(r.support==3 for r in actual)
    for args in ({"org":"b"},{"dataset":"x"}):
        with pytest.raises(ValueError):
            extract(batch([line(20,4)],**args),config(),CUT,END,StringIO(),hist)
    with pytest.raises(ValueError):
        extract(batch([line(20,4,delivery=5)]),config(),CUT,date(2024,1,5),StringIO())
    with pytest.raises(ValueError):
        extract(batch([line(20,2)]),config(),CUT,END,StringIO(),hist)


@pytest.mark.parametrize("field,value",[("threshold",0),("minimum_numeric",True),
    ("training","labels"),("mode","unknown"),("features","category"),
    ("artifact","../external"),("target_recall",1.2),("missing","zero")])
def test_policy(tmp_path,field,value):
    p = tmp_path/"model.yaml"
    p.write_text(yaml.safe_dump(config()|{field:value}))
    with pytest.raises(ValueError):
        ml.configuration(p)


def test_accounting(tmp_path):
    rows = samples()[:4]
    y = np.array([True,True,False,False])
    values = np.array([.9,np.nan,.8,.3])
    labels = [dict(category="suspicious" if x else "legitimate",events=[],types=[],legitimate_novelty=False)
              for x in y]
    threshold = calibrate(y,values,.75)
    result = compare(rows,labels,values,threshold,tmp_path,"smoke")["forest"]
    assert result["inclusive"]["FN"] == 1 and result["assessed"]["FN"] == 0
    assert result["coverage"] == .75 and result["insufficient"] == 1
