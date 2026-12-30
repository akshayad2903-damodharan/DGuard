from datetime import date
import json
from types import SimpleNamespace

import pytest
import yaml
from openpyxl import Workbook

from dguard import routing
from dguard.decisions import decide, explain
from dguard.pipeline import run
from dguard.scoring import components, policy, quality, fusion
from dguard.statistics import policy as stats
from dguard.rules import read_policy

DAY=date(2024,3,1)
ROW=dict(po_id="010",line_item_id="01",vendor_id="S",item_code="P",units=3,
         unit_price=5,total_amount=15,currency="USD",uom="EA",order_date="2024-02-01")


@pytest.fixture(autouse=True)
def private(tmp_path,monkeypatch):
    monkeypatch.setattr(routing,"ROOT",tmp_path/"decisions")


def source(tmp_path,rows):
    path=tmp_path/"orders.json"
    path.write_text(json.dumps(rows))
    return path


def process(path,**kwargs):
    return run(path,organization="acct",dataset="orders",reference=DAY,**kwargs)


def read(report,filename):
    root=routing.ROOT/report["scope"]/report["batch_id"]
    return [json.loads(line) for line in (root/(filename+".jsonl")).read_text().splitlines()]


def fake(status="passed"):
    return SimpleNamespace(status=status,rule_ids=[],critical=status=="failed",eligible=True,
                           policy=read_policy()["rules"],violations=[],skipped=[],
                           record=SimpleNamespace(normalized=dict(ROW,quantity=3,unit_of_measure="EA")))


def signals():
    return dict(quality=100,statistics=20,ml=20,confidence=90,missing=[],unseen=False,
                stat_hit=False,ml_hit=False,limits=[])


@pytest.mark.parametrize("confidence,review",[(0,True),(59,True),(100,False)])
def test_confidence(confidence,review):
    d=decide(fake(),signals()|dict(confidence=confidence),policy(),"order")
    assert (d["decision"]=="Flag")==review
    assert d["scores"]["trust"]<=confidence


def test_precedence():
    p=policy()
    assert decide(fake(),signals(),p,"order")["route"]=="silver"
    for x in [signals(),signals()|{"statistics":100,"ml":100}]:
        assert decide(fake("failed"),x,p,"order")["decision"]=="Quarantine"
    assert decide(fake("warning"),signals(),p,"order")["decision"]=="Flag"
    assert decide(fake(),signals()|dict(unseen=True),p,"order")["review"]=="uncertainty"
    d=decide(fake(),signals()|dict(ml_hit=True,ml=100),p,"order")
    assert d["decision"]=="Flag" and "DETECTOR_DISAGREEMENT" in d["signals"]
    d=decide(fake(),signals()|dict(ml=None,missing=["model"]),p,"order")
    assert d["scores"]["risk"] is None and d["scores"]["trust"] is None


def test_quality():
    o=fake()
    assert quality(o,policy())[0]==100
    o.violations=[dict(rule_id="GROSS",severity="critical")]
    original=quality(o,policy())[0]
    o.violations*=3
    assert 0<original==quality(o,policy())[0]<100
    for r in o.policy.values():
        r["enabled"]=False
    assert quality(o,policy())[0] is None


def test_strength_and_bounds():
    o=fake()
    p=policy()
    f=dict(level="exact",count=20,status="anomalous",mad=0,iqr=0,tolerance=1,
           observed=999999,median=2,explanation="Above baseline")
    ml=dict(context=dict(features=dict(unit_price=f,quantity=f),status="anomalous"),
            threshold=.55,status="anomalous",anomaly_score=.99)
    x=components(o,ml,p,stats())
    assert x["statistics"]==x["ml"]==100
    for method in ("maximum","weighted","rank","agreement","both","either"):
        assert 0<=fusion(x,p,method)<=100
    d=decide(o,x,p,"order")
    assert d["decision"]=="Flag"
    assert all(0<=v<=100 for v in d["scores"].values())
    assert explain(d,o,x,ml)==explain(d,o,x,ml)
    ml["anomaly_score"]=float("nan")
    assert components(o,ml,p,stats())["ml"] is None


@pytest.mark.parametrize("k,v",[("ml_width",0),("minimum_confidence",101),("warnings","pass"),
                                 ("output","../private"),("mandatory",[]),("required",[]),
                                 ("priority",{"medium":80,"high":75}),("review_budget",True)])
def test_invalid(tmp_path,k,v):
    path=tmp_path/"policy.yaml"
    path.write_text(yaml.safe_dump(policy()|{k:v}))
    with pytest.raises(ValueError):
        policy(path)


def test_replay_and_conservation(tmp_path):
    rows=[ROW,ROW,ROW|dict(po_id="011",total_amount=12)]
    path=source(tmp_path,rows)
    r=process(path)
    assert r["summary"]["routes"]=={"flagged":1,"replay":1,"quarantine":1}
    assert process(path)["reused"]
    assert len(read(r,"audit"))==len(rows)==len(read(r,"bronze"))
    assert read(r,"replay")[0]["links"][0]["observed"]==read(r,"bronze")[0]["record_id"]
    assert read(r,"audit")[0]["scores"]["risk"] is None
    assert read(r,"audit")[0]["evidence"]["status"]=="model_unavailable"
    assert process(source(tmp_path,[ROW]))["summary"]["routes"]=={"replay":1}
    assert process(source(tmp_path,[ROW|dict(vendor_id="x")]))["summary"]["routes"]=={"quarantine":1}


def test_interruption(tmp_path,monkeypatch):
    path=source(tmp_path,[ROW])
    with monkeypatch.context() as local:
        local.setattr(routing.Routes,"finish",lambda *_: (_ for _ in ()).throw(OSError("full")))
        with pytest.raises(OSError):
            process(path)
    assert not list(routing.ROOT.glob("*/*/manifest.json"))
    assert process(path)["summary"]["total"]==1
    with pytest.raises(ValueError):
        routing.folder("..")
    with pytest.raises(ValueError):
        routing.encode({"n":float("inf")})


@pytest.mark.parametrize("suffix",["xlsx","csv","json"])
def test_formats(tmp_path,suffix):
    path=tmp_path/("orders."+suffix)
    if suffix=="csv":
        path.write_text(",".join(ROW)+"\n"+",".join(map(str,ROW.values())))
    elif suffix=="xlsx":
        w=Workbook()
        w.active.append(list(ROW))
        w.active.append(list(ROW.values()))
        w.save(path)
    else:
        source(tmp_path,[ROW])
    r=process(path)
    assert r["summary"]["decisions"]=={"Flag":1}
    assert read(r,"flagged")[0]["normalized"]["supplier_id"]=="S"
    for org,dataset in [("other","orders"),("acct","other")]:
        other=run(path,organization=org,dataset=dataset,reference=DAY)
        assert other["summary"]["routes"]=={"flagged":1}


def test_delivery_and_review(tmp_path):
    r=process(source(tmp_path,[ROW|dict(delivery_days=-1),ROW|dict(delivery_days=4)]))
    assert r["summary"]["routes"]=={"flagged":1,"replay":1}
    key=read(r,"audit")[0]["record_id"]
    event=routing.review(r["scope"],r["batch_id"],key,"R1","confirmed_legitimate","checked")
    assert event["original_decision"]=="Flag" and not read(r,"silver")


def test_failure(tmp_path):
    with pytest.raises(ValueError):
        process(source(tmp_path,[]))
    assert len(list((routing.ROOT/"failures").glob("*.json")))==1
    with pytest.raises(ValueError):
        process(source(tmp_path,[ROW]),model_config="config/model.yaml")


def test_published_silver_and_incompatible_model(tmp_path,monkeypatch):
    import numpy as np
    from dguard import pipeline
    from dguard.ingestion import ingest
    from dguard.features import names

    historical=tmp_path/"history.json"
    historical.write_text(json.dumps([ROW|dict(po_id=str(100+i),order_date="2024-01-01")
                                      for i in range(50)]))
    b=ingest(historical,organization="acct",dataset="orders").batch
    class Fixed:
        def score_samples(self,x):
            return np.full(len(x),-.35)
    def restore(c):
        return Fixed(),dict(config=c,columns=names(c),threshold=.55,cutoff="2024-01-15",
                           scope=["acct","orders"],source_batch=b.metadata["batch_id"],sha256="test")
    monkeypatch.setattr(pipeline,"restore",restore)
    path=source(tmp_path,[ROW,ROW,ROW|dict(po_id="two",vendor_id="unseen")])
    r=process(path,history=historical)
    assert r["summary"]["routes"]=={"silver":1,"replay":1,"flagged":1}
    assert read(r,"flagged")[0]["reasons"]==["UNSEEN_ENTITY"]
    assert process(path,history=historical)["reused"] and len(read(r,"silver"))==1
    other=process(source(tmp_path,[ROW]),history=historical)
    assert not read(other,"silver") and len(read(other,"replay"))==1
    incompatible=run(source(tmp_path,[ROW]),history=historical,organization="x",dataset="orders",reference=DAY)
    assert read(incompatible,"audit")[0]["evidence"]["status"]=="model_unavailable"


def test_unresolved_conflict(tmp_path):
    r=process(source(tmp_path,[ROW,ROW|dict(vendor_id="different")]))
    assert len(read(r,"quarantine"))==2 and not read(r,"silver")
