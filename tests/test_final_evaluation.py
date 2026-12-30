"""Synthetic checks only. No benchmark outcomes needed."""
from dataclasses import dataclass
import json
from types import SimpleNamespace

import numpy as np
import pytest

from dguard import evaluation as ev, research_metrics as rm


@pytest.mark.parametrize("name,text", [("policy.yaml", True), ("orders.csv", False)])
def test_freeze(tmp_path, name, text):
    path = tmp_path/name
    path.write_bytes(b"one\n")
    expected = {str(path): ev.digest(path)}
    ev.verify_hashes(expected, text)
    path.write_bytes(b"two\n")
    with pytest.raises(ValueError, match="mismatch"):
        ev.verify_hashes(expected, text)


def test_protocol_pin(tmp_path):
    ev.dump(tmp_path/"protocol.json", {})
    with pytest.raises(ValueError, match="Registration"):
        ev.verify(tmp_path)


def test_partition_and_labels(tmp_path):
    @dataclass
    class Batch:
        records: list
        metadata: dict

    labels = {name: dict(split=name, generated_date=i, category="secret")
              for i,name in enumerate(["train","validation","test"])}
    path = tmp_path/"labels.json"
    ev.dump(path, labels)
    index = ev.split_index(path)
    labels["test"]["category"] = "changed"
    path.write_text(json.dumps(labels))
    assert ev.split_index(path) == index
    batch = Batch([SimpleNamespace(record_id=k, normalized={"key":k}) for k in labels],
                  {"business_key":["key"]})
    groups,_ = ev.partitions(batch,index)
    assert groups["train"].records == batch.records[:1]
    with pytest.raises(ValueError, match="dates"):
        ev.partitions(batch, dict(index,test=("test",1)))
    batch.records[-1].normalized["key"] = "train"
    with pytest.raises(ValueError, match="duplicate"):
        ev.partitions(batch,index)


def test_alignment():
    rows = [{"record_id":x} for x in "ab"]
    assert rm.align(rows,"ba") == rows[::-1]
    with pytest.raises(ValueError):
        rm.align(rows*2,"abab")
    with pytest.raises(ValueError):
        rm.confusion([1],[1,0])


def test_metrics():
    result = rm.confusion([1,1,0,0,0],[1,0,0,0,1])
    assert [result[k] for k in ("TP","FP","TN","FN")] == [1,1,2,1]
    assert result["F1"] == result["precision"] == .5
    assert result["MCC"] == pytest.approx(1/6)
    assert result["FPR"] == pytest.approx(1/3)
    assert result["balanced"] == pytest.approx(7/12)


def test_undefined_and_json(tmp_path):
    r = rm.measure(0,0,3,0)
    assert all(r[k] is None for k in ("MCC","F1","recall","precision","balanced"))
    ev.dump(tmp_path/"a", r)
    assert json.loads((tmp_path/"a").read_text()) == r
    with pytest.raises(ValueError):
        ev.dump(tmp_path/"bad", {"x":float("nan")})


def test_cohort():
    mask,hit,hold = np.array([[1,1,0,1],[1,0,1,0],[1,1,0,0]],bool)
    row = rm.subgroup(mask,hit,hold,~(hit|hold),~hold)
    assert row == dict(n=3,alerts=1,rate=1/3,uncertainty=1,accepted=1,accept_rate=1/3,coverage=1/3)


def test_budget_and_ties():
    y = np.array([1,0,1,0],bool)
    r = rm.ranking(y,{"Stats":np.array([1,1,np.nan,0])},{"Stats":y})["Stats"]
    assert r["available"] == 3 and r["AP"] == .5
    assert r["budget"]["TP"] == 1 and r["matched"]["alerts"] == 2


def test_paired_resampling():
    y = np.array([1,0,1,0],bool)
    args = (y,dict.fromkeys(rm.RANKED,y),~y,np.array([0,1,8,9]),7081,100)
    first = rm.boot(*args)
    assert first == rm.boot(*args)
    assert first["estimates"]["Hybrid-Stats"]["recall"]["bounds"] == [0,0]


def test_conservation(tmp_path):
    row = json.dumps(dict(record_id="a",route="silver"))
    for name in ("audit","bronze","silver","flagged","quarantine","replay","queue"):
        (tmp_path/(name+".jsonl")).write_text(row if name in ("audit","bronze","silver") else "")
    assert ev.reconcile(tmp_path,["a"])["silver"] == 1
    (tmp_path/"replay.jsonl").write_text(row)
    with pytest.raises(ValueError,match="conservation"):
        ev.reconcile(tmp_path,["a"])


def test_private_ledger(tmp_path,monkeypatch):
    live = tmp_path/"live"
    monkeypatch.setattr(ev.routing,"ROOT",live)
    ev.fixture(tmp_path)
    assert not live.exists() and ev.routing.ROOT == live
    assert list(tmp_path.glob("fixture/routes/**/audit.jsonl"))
