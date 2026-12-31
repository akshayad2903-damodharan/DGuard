"""Historical-only calibration and as-of boundaries for private references."""
from datetime import date
import json

import pytest

pytest.importorskip("streamlit")
from dguard import demo
from dguard.dashboard import reference as ref, services as svc


@pytest.fixture
def source(tmp_path, monkeypatch):
    monkeypatch.setenv("DGUARD_MODE", "local")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.delenv("DGUARD_ALERT_RATE", raising=False)
    demo.generate(tmp_path)
    return (tmp_path/"history.csv").read_bytes()


def screen(data, mode="order"):
    return ref.screen(svc.upload(data, ".csv"),
                      dict(scope=["buyer","orders"], explicit={}, defaults={}), mode)


def test_private_fit_boundary_and_manifest(source, monkeypatch):
    draft = screen(source)
    model, info = ref.train(draft)
    cal = info["calibration"]
    assert max(r.day for r in draft["rows"]) < min(r.day for r in draft["calibration"])
    assert info["trained"] == len(draft["rows"])
    assert cal["count"] == len(draft["calibration"])
    assert cal["training_end"] < cal["start"] <= cal["end"] <= info["cutoff"]
    assert cal["rate"] <= .05 and cal["threshold"] == info["threshold"]
    key = ref.save(draft,(model,info))
    monkeypatch.setenv("DGUARD_ALERT_RATE","0.1")
    assert ref.open_version(key)[2]["calibration"] == cal
    assert json.loads((ref.store()/key/"reference.json").read_bytes())["calibration"] == cal
    # Changes to later scores cannot affect fitted preprocessing or trees.
    for r in draft["calibration"][::5]:
        r.values["price"] = 20
    changed, other = ref.train(draft)
    assert info["training_fingerprint"] == other["training_fingerprint"]
    assert (model["median"].statistics_ == changed["median"].statistics_).all()


def test_delivery_projection(source):
    lines = source.splitlines()
    changed = b"\n".join([lines[0]]+[line.rsplit(b",",1)[0]+b",9" for line in lines[1:]])
    _, before = ref.train(screen(source))
    _, after = ref.train(screen(changed))
    assert before["calibration"] == after["calibration"]
    late = screen(changed,"retrospective")
    boundary = date.fromisoformat(late["stats"]["training_end"]).toordinal()
    assert all(r.available <= boundary for r in late["rows"])
    assert late["stats"]["excluded"]["delivery after training cutoff"] > 0


def test_no_fallback_and_tie_budget(monkeypatch):
    monkeypatch.setenv("DGUARD_ALERT_RATE","0.1")
    policy = ref.policy()
    with pytest.raises(ValueError,match="Limited"):
        ref.calibrate([.4,.5],policy)
    with pytest.raises(ValueError,match="tied"):
        ref.calibrate([.4]*80+[.6]*20,policy)
    cal = ref.calibrate([.4]*85+[.5]*10+[.6]*5,policy)
    assert cal["alerts"] == 5 and .5 < cal["threshold"] <= .6
    monkeypatch.setenv("DGUARD_ALERT_RATE","nan")
    with pytest.raises(ValueError):
        ref.policy()



def test_reject_relabelled_history_and_legacy_threshold(source):
    draft = screen(source)
    key = ref.save(draft,ref.train(draft))
    history,_,info,_ = ref.open_version(key)
    assert ref.calibrated(info)
    del info["calibration"]
    assert not ref.calibrated(info)
    for record in history.records:
        record.normalized["order_date"] = date(2025,2,1)
    with pytest.raises(ValueError,match="Overlapping order"):
        ref.compatible(key,history,"order",demo.REFERENCE)
