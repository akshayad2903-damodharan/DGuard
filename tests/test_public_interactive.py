"""Exercise the visitor boundary using generated data only."""
from io import BytesIO
from pathlib import Path
from threading import Lock

import pytest
from openpyxl import Workbook

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest
from dguard.dashboard import public_demo, public_limits, reference, services
from dguard.ingestion import Reject


@pytest.fixture(autouse=True)
def interactive(monkeypatch):
    monkeypatch.setenv("DGUARD_MODE","public_interactive")
    monkeypatch.delenv("DGUARD_ALERT_RATE",raising=False)
    monkeypatch.setattr(public_limits,"_next_fit",0)


def test_session_model(monkeypatch):
    a,b = services.Workspace(),services.Workspace()
    history,orders = public_demo.files()
    parsed = services.upload(history,".csv",historical=True)
    options = dict(scope=public_demo.SCOPE,explicit={},defaults={})
    draft = reference.screen(parsed,options,"order")
    model = reference.train(draft)
    assert reference.calibrated(model[1])
    assert model[1]["calibration"]["count"]==1000
    reference.activate(a,draft,model)
    for work in (a,b):
        work.intake(services.upload(orders,".csv"),**options)
    b.active_reference = a.active_reference
    with pytest.raises(ValueError):
        b.external("order",public_demo.AS_OF,True)
    monkeypatch.setattr(reference,"_train",lambda *_:pytest.fail("unexpected fit"))
    a.external("order",public_demo.AS_OF,True)
    assert [a.result[k] for k in services.ROUTES]==[64,24,11,1]
    assert b.result is None and b.session_reference is None
    assert not list(a.root.rglob("*.joblib"))
    a.reset()
    assert not a.root.exists() and a.batch is a.session_reference is a.result is None
    assert b.root.exists()
    b.reset()


def test_interactive_widgets():
    app = AppTest.from_file(str(Path("streamlit_app.py").resolve()),default_timeout=40).run()
    old = app.session_state["workspace"]
    for page in ("Data Intake","Reference Intelligence"):
        app.sidebar.radio[0].set_value(page).run()
        assert len(app.file_uploader)==1 and not app.exception and not app.error
        assert not any("key" in t.label.lower() for t in app.text_input)
    next(b for b in app.button if b.label=="Clear Session Data").click().run()
    assert not old.root.exists() and app.session_state["workspace"] is not old


def test_server_guards(monkeypatch):
    for fn,args in [(reference.store,()),(reference.open_version,("a"*64,)),
                    (reference.save,({},None)),(services.compatibility,(None,None,None))]:
        with pytest.raises(PermissionError):
            fn(*args)
    lock = Lock()
    with public_limits.operation(lock,training=True):
        with pytest.raises(Reject,match="busy"), public_limits.operation(lock):
            pass
    with pytest.raises(Reject,match="cooldown"), public_limits.operation(lock,training=True):
        pass
    monkeypatch.setenv("DGUARD_MODE","PUBLIC_INTERACTIVE")
    with pytest.raises(PermissionError):
        services.upload(b"a,b\n1,2",".csv")


@pytest.mark.parametrize("data,ext",[(b"bad",".xlsx"),(b"not json",".json"),
    (b"[{}]",".csv"),(b"a,b\n1",".csv"),(b"x",".joblib"),(b"a,b\n1,2\x00",".csv"),
    (b'[{"key":[]}]',".json"),(b"a,b\n"*1002,".csv"),(b"x"*10485761,".csv")],ids=["zip","json","wrong","row","model","binary","nested","length","size"])
def test_malformed(data,ext):
    with pytest.raises(Reject):
        services.upload(data,ext)


def test_formats_and_limits(monkeypatch):
    book = Workbook()
    book.active.append(["id","qty"])
    book.active.append(["a",3])
    def read():
        stream = BytesIO()
        book.save(stream)
        return services.upload(stream.getvalue(),".xlsx","Sheet",historical=True)
    assert read()[3]==services.upload(b'[{"id":"a","qty":3}]',".json")[3]
    book.active["A2"]="=SUM(1,1)"
    with pytest.raises(Reject):
        read()
    book.active["A2"]="a"
    book.active["A9000"]="sparse"
    with pytest.raises(Reject,match="records"):
        read()
    monkeypatch.setenv("DGUARD_MAX_COLUMNS","2")
    with pytest.raises(Reject,match="columns"):
        services.upload(b"a,b,c\n1,2,3",".csv")
    monkeypatch.setenv("DGUARD_MAX_HISTORY_ROWS","1")
    with pytest.raises(Reject,match="records"):
        services.upload(b"a,b\n1,2\n3,4",".csv",historical=True)


def test_launcher_default_and_public_override(monkeypatch):
    monkeypatch.delenv("DGUARD_MODE")
    app = AppTest.from_file(str(Path("streamlit_app.py").resolve()),default_timeout=40).run()
    assert services.interactive()
    with pytest.raises(PermissionError):
        reference.store()
    for page in ("Data Intake","Reference Intelligence"):
        app.sidebar.radio[0].set_value(page).run()
        assert len(app.file_uploader)==1 and not app.exception and not app.error
    old = app.session_state["workspace"]
    monkeypatch.setenv("DGUARD_MODE","public")
    app.run()
    assert not old.root.exists()
    for page in ("Data Intake","Reference Intelligence"):
        app.sidebar.radio[0].set_value(page).run()
        assert not app.file_uploader and not app.exception and not app.error
    with pytest.raises(PermissionError):
        services.upload(b"id,qty\na,1",".csv")
