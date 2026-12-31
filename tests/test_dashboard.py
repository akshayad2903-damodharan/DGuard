"""Exercise UI sessions without research inputs or shared app data."""
from io import BytesIO
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import Workbook

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

from dguard.dashboard import services as svc

CSV = (b"po_id,line_item_id,partner,item_code,order_date,units,item_cost,total_amount\n"
       b"PO12,01,S1,P7,2025-02-01,3,5.00,15.00\n")
APP = str(Path(__file__).resolve().parents[1]/"streamlit_app.py")


def start():
    app = AppTest.from_file(APP,default_timeout=60).run()
    assert not app.exception and not app.error
    return app


def navigate(app,name):
    app.sidebar.radio[0].set_value(name).run()
    assert not app.exception and not app.error


def click(app,name):
    next(button for button in app.button if button.label==name).click().run()
    assert not app.exception and not app.error


def test_public(monkeypatch):
    monkeypatch.setenv("DGUARD_MODE","public")
    app = start()
    navigate(app,"Data Intake")
    assert not app.file_uploader
    with pytest.raises(PermissionError):
        svc.upload(CSV,".csv")
    navigate(app,"Decision Overview")
    assert app.info
    monkeypatch.setattr(svc,"RESEARCH",Path("absent.yml"))
    navigate(app,"Research Lab")
    assert app.warning


def test_journey(monkeypatch):
    monkeypatch.delenv("DGUARD_MODE",raising=False)
    app = start()
    click(app,"Run Synthetic Demo")
    w = app.session_state["workspace"]
    assert w.table.route.value_counts().to_dict()==dict(silver=90,flagged=4,quarantine=3,replay=1)
    assert w.result["workload"]==7
    assert app.metric[0].value=="98"
    assert app.get("download_button")
    silver = (w.folder/"silver.jsonl").read_bytes()
    monkeypatch.setattr(svc.demo,"run",lambda *_:pytest.fail("unnecessary execution"))
    navigate(app,"Decision Center")
    app.main.radio[0].set_value("Flag").run()
    click(app,"Inspect transaction")
    assert "Transaction Explainability" in app.title[0].value
    assert w.evidence(w.selected)["route"]=="flagged"
    navigate(app,"Human Review")
    with pytest.raises(ValueError):
        w.review(w.selected,"A","confirmed_error","Check",False)
    app.text_input[0].set_value("Reviewer")
    app.text_area[0].set_value("Verify terms")
    app.checkbox[0].check()
    click(app,"Record review")
    assert len(w.reviews())==1
    for page in ("Data Profiling","System Health","Research Lab","Decision Overview"):
        navigate(app,page)
    assert (w.folder/"silver.jsonl").read_bytes()==silver
    second=start()
    other=second.session_state["workspace"]
    assert other.root!=w.root and not other.result and not other.folder
    click(app,"Confirm reset")
    assert not w.root.exists() and other.root.exists()


def test_local(monkeypatch):
    monkeypatch.setenv("DGUARD_MODE","local")
    app=start()
    navigate(app,"Data Intake")
    app.file_uploader[0].upload("input.csv",CSV,"text/csv").run()
    assert not app.exception and not app.error
    assert any("supplier_id" in x.value for x in app.warning)
    for item in app.text_input:
        item.set_value({"Organization":"abc","Dataset":"orders","Currency default if absent":"USD",
                        "Unit default if absent":"EA"}[item.label])
    next(item for item in app.selectbox if item.label=="Field 3").set_value("supplier_id")
    click(app,"Validate mapping and load")
    w = app.session_state["workspace"]
    assert w.batch.records[0].normalized["currency"]=="USD"
    assert "currency" not in w.batch.records[0].raw
    navigate(app,"Data Profiling")
    navigate(app,"Reliability Assessment")
    click(app,"Assess active input")
    assert w.result["flagged"]==1 and not w.result["silver"]
    assert pd.isna(w.table.risk.iloc[0])
    navigate(app,"Transaction Explainability")
    assert any(m.value=="N/A" for m in app.metric)


def test_upload_limits_and_formats(monkeypatch):
    monkeypatch.setenv("DGUARD_MODE","local")
    for raw,ext in [(b"", ".csv"),(b"x",".joblib"),(b"[]",".json"),(b"x,x\n1,2",".csv")]:
        with pytest.raises(ValueError):
            svc.upload(raw,ext)
    assert svc.upload(b'[{"a":1}]',".json")[2]==["a"]
    wb=Workbook()
    wb.active.append(["one"])
    wb.active.append([1])
    stream=BytesIO()
    wb.save(stream)
    assert svc.upload(stream.getvalue(),".xlsx")==["Sheet"]
    assert svc.upload(stream.getvalue(),".xlsx","Sheet")[2]==["one"]
    monkeypatch.setattr(svc,"LIMIT",1)
    with pytest.raises(ValueError,match="limit"):
        svc.upload(b"x\n1\n2",".csv")


def test_safe_download():
    frame=pd.DataFrame({"=header":["@bad","  +sum",None]})
    blob=svc.csv_export(frame).decode("utf-8-sig")
    assert all("'"+v in blob for v in ("=header","@bad","  +sum"))
    assert frame.iloc[0,0]=="@bad"


@pytest.mark.parametrize("suffix",[".json",".xlsx"])
def test_local_physical_formats(tmp_path,monkeypatch,suffix):
    monkeypatch.setenv("DGUARD_MODE","local")
    headers,values=[line.split(",") for line in CSV.decode().splitlines()]
    if suffix==".json":
        import json
        data=json.dumps([dict(zip(headers,values))]).encode()
        sheet=None
    else:
        wb=Workbook()
        wb.active.append(headers)
        wb.active.append(values)
        stream=BytesIO()
        wb.save(stream)
        data=stream.getvalue()
        sheet="Sheet"
    parsed=svc.upload(data,suffix,sheet)
    work=svc.Workspace()
    defaults={"currency":"USD","unit_of_measure":"EA"}
    with pytest.raises(ValueError):
        work.intake(parsed,("example","orders"),{"partner":"product_id"},defaults)
    work.intake(parsed,("example","orders"),{"partner":"supplier_id"},defaults)
    work.external("order",svc.demo.REFERENCE,False)
    assert work.result["flagged"]==1 and work.result["conserved"]
    work.external("order",svc.demo.REFERENCE,False)
    assert work.result["reused"]
    work.intake(parsed,("example","orders"),{"partner":"supplier_id"},dict(defaults,currency="INR"))
    with pytest.raises(ValueError,match="defaults"):
        work.external("order",svc.demo.REFERENCE,False)
    work.reset()
