"""Local onboarding with independent session state and private storage."""
from datetime import date
from pathlib import Path

import pytest
pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

from dguard import demo
from dguard.dashboard import reference as ref, services as svc

SCOPE = ["Example", "parts"]
OPTIONS = dict(scope=SCOPE, explicit={}, defaults={})


@pytest.fixture
def files(tmp_path,monkeypatch):
    monkeypatch.setenv("DGUARD_MODE","local")
    monkeypatch.setenv("LOCALAPPDATA",str(tmp_path))
    demo.generate(tmp_path)
    return [(tmp_path/name).read_bytes() for name in ("history.csv","orders.csv")]


def test_store_and_compatibility(files,monkeypatch):
    history,target = (svc.upload(blob,".csv") for blob in files)
    w = svc.Workspace()
    w.intake(target,SCOPE,{}, {})
    original = w.batch
    draft = ref.screen(history,OPTIONS,"order")
    assert w.batch is original and not w.result
    key = ref.save(draft,ref.train(draft))
    another = ref.save(draft,ref.train(draft))
    assert another != key
    assert ref.open_version(another)[2]["training_fingerprint"] == ref.open_version(key)[2]["training_fingerprint"]
    assert not svc.Workspace().active_reference
    w.active_reference = key
    w.external("order",demo.REFERENCE,True)
    assert w.result["conserved"] and w.result["silver"] == 90
    w.external("order",demo.REFERENCE,True)
    assert w.result["reused"]
    def check():
        ref.compatible(key,w.batch,"order",demo.REFERENCE)
    for scope in (["Other","parts"],["Example","other"]):
        w.intake(target,scope,{}, {})
        with pytest.raises(ValueError,match="mismatch"):
            check()
    w.intake(history,SCOPE,{}, {})
    with pytest.raises(ValueError,match="Overlapping"):
        check()
    w.intake(target,SCOPE,{}, {})
    with pytest.raises(ValueError,match="mode"):
        ref.compatible(key,w.batch,"retrospective",demo.REFERENCE)
    for field,value in (("currency","INR"),("unit_of_measure","KG")):
        w.intake(target,SCOPE,{}, {})
        w.batch.records[0].normalized[field]=value
        with pytest.raises(ValueError,match="Currency"):
            check()
    folder=ref.store()/key/ref.config("order")["artifact"]
    manifest=folder/"manifest.json"
    raw=manifest.read_bytes()
    manifest.write_bytes(b"{}")
    with pytest.raises(ValueError,match="damaged"):
        ref.open_version(key)
    manifest.write_bytes(raw)
    (folder/"forest.joblib").rename(folder/"lost")
    with pytest.raises(ValueError,match="missing"):
        ref.open_version(key)
    monkeypatch.setenv("DGUARD_MODE","public")
    with pytest.raises(PermissionError):
        ref.open_version(key)


def test_screen_errors(files):
    header,*rows=files[0].splitlines()
    def screen(data):
        return ref.screen(svc.upload(data,".csv"),OPTIONS,"order")
    tiny=screen(b"\n".join([header,*rows[:4]]))
    with pytest.raises(ValueError,match="Too few"):
        ref.train(tiny)
    with pytest.raises(ValueError):
        screen(files[0].replace(b"vendor_code",b"other"))
    with pytest.raises(ValueError,match="future"):
        screen(files[0].replace(b"2024-",b"2099-"))
    bad=screen(files[0].replace(b",S0,",b",,",1))
    assert sum(bad["stats"]["excluded"].values())>0


def test_onboarding(files,monkeypatch):
    def app():
        a=AppTest.from_file(str(Path("streamlit_app.py").resolve()),default_timeout=90).run()
        a.sidebar.radio[0].set_value("Reference Intelligence").run()
        return a
    a=app()
    def press(label):
        next(b for b in a.button if b.label==label).click().run()
        assert not a.exception and not a.error
    a.file_uploader[0].upload("past.csv",files[0],"text/csv").run()
    for field in a.text_input:
        if field.label in ("Organization","Dataset"):
            field.set_value("example")
    press("Validate historical records")
    assert not ref.store().exists()
    press("Train reference model")
    w=a.session_state["workspace"]
    assert not w.active_reference and not w.batch
    press("Save and activate reference")
    key=w.active_reference
    assert key and not w.batch
    press("Deactivate reference")
    assert w.active_reference is None
    next(x for x in a.text_input if x.label=="Private reference key").set_value(key)
    press("Activate reference")
    assert w.active_reference==key
    monkeypatch.setenv("DGUARD_MODE","public")
    public=app()
    assert not public.file_uploader and not public.text_input

