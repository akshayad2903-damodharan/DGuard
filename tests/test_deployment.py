"""Cloud release checks using only the fixed synthetic company example."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest
from dguard.dashboard import public_demo, reference, services


def test_public_boundaries(monkeypatch):
    monkeypatch.delenv("DGUARD_MODE", raising=False)
    work = services.Workspace()
    for fn,args in [(services.upload,(b"x",".csv")), (reference.open_version,("a"*64,)),
                    (reference.screen,(None,None,"order")), (reference.train,({},)),
                    (reference.save,({},None)), (work.intake,(None,None,None,None)),
                    (work.external,("order",None,True)), (services.compatibility,(None,None,None))]:
        with pytest.raises(PermissionError):
            fn(*args)
    with pytest.raises(ValueError):
        public_demo.assess(work)


def test_company_sessions(monkeypatch):
    monkeypatch.setenv("DGUARD_MODE","public")
    monkeypatch.delenv("DGUARD_ALERT_RATE", raising=False)
    monkeypatch.setattr(reference,"store",lambda:pytest.fail("private store access"))
    app = AppTest.from_file(str(Path("streamlit_app.py").resolve()),default_timeout=120).run()

    def check():
        assert not app.exception and not app.error and not app.file_uploader

    def page(name):
        app.sidebar.radio[0].set_value(name).run()
        check()

    def click(label):
        next(b for b in app.button if b.label==label).click().run()
        check()

    check()
    assert any("Public demonstration" in item.value for item in app.info)
    page("Data Intake")
    click("Load synthetic orders")
    page("Data Profiling")
    page("Reference Intelligence")
    assert not app.text_input
    click("Prepare synthetic reference")
    work = app.session_state["workspace"]
    stats,info = public_demo.details(work)
    assert stats["training"]==3840 and stats["calibration"]==1000
    assert reference.calibrated(info)
    page("Reliability Assessment")
    click("Assess synthetic orders")
    assert work.result["conserved"] and work.result["inputs"]==100
    assert [work.result[k] for k in services.ROUTES]==[64,24,11,1]
    assert (work.folder/"silver.jsonl").is_file()
    assert not work.local and not work.active_reference
    monkeypatch.setattr(reference,"_train",lambda *_:pytest.fail("unexpected retraining"))
    other = services.Workspace()
    public_demo.initialize(other)
    public_demo.load_orders(other)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(public_demo.assess,[work,other]))
    assert work.result["reused"] and not other.result["reused"]
    assert work.folder!=other.folder and work.table is not other.table
    key=work.table.loc[work.table.route=="flagged","record_id"].iloc[0]
    work.review(key,"Example","further_evidence","Check contract",True)
    assert len(work.reviews())==1 and not other.reviews()
    for name in ("Decision Center","Transaction Explainability","Human Review","Research Lab","System Health"):
        page(name)
    other.reset()

