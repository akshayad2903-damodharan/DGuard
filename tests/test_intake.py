"""Schema completion on synthetic fixtures only."""
import json
from pathlib import Path

import pytest
pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

from dguard.dashboard import services as svc
from dguard.dashboard.resolution import InvalidMapping, LINE, UNIT

HEADER = ("purchase_order_id,supplier_id,supplier_name,product_id,product_name,department,"
          "warehouse,order_date,quantity,unit_price,total_amount,delivery_days,region,currency")
SCOPE = ("buyer","orders")


def sample(n=25):
    lines = [f"O{i},S1,Vendor,P{i%2},Part,Ops,W,2025-02-01,2,10,20,4,North,USD" for i in range(n)]
    return ("\n".join([HEADER,*lines])+"\n").encode()


@pytest.fixture
def local(monkeypatch):
    monkeypatch.setenv("DGUARD_MODE","local")
    return svc.Workspace()


def test_provenance(local):
    parsed = svc.upload(sample(),".csv")
    with pytest.raises(InvalidMapping,match="line_item_id"):
        local.intake(parsed,SCOPE,{}, {UNIT:"EA"})
    with pytest.raises(InvalidMapping,match="unit_of_measure"):
        local.intake(parsed,SCOPE,{}, {},single=True)
    with pytest.raises(InvalidMapping,match="supported"):
        local.intake(parsed,SCOPE,{}, {UNIT:"ZZ"},single=True)
    local.intake(parsed,SCOPE,{}, {UNIT:"kg"},single=True)
    assert len(local.batch.records)==25
    local.external("order",svc.demo.REFERENCE,False)
    assert local.result["flagged"]==25 and local.result["silver"]==0
    folder = local.folder
    metadata = json.loads((folder/"manifest.json").read_text())["source"]["intake"]
    assert metadata["generated"][LINE]["unique_orders"]==25
    assert metadata["confirmed_defaults"]=={UNIT:"KG"}
    bronze = [json.loads(line)["raw"] for line in (folder/"bronze.jsonl").read_text().splitlines()]
    assert bronze==parsed[3] and LINE not in bronze[0] and UNIT not in bronze[0]
    assert all(r.normalized[LINE]=="1" for r in local.batch.records)
    local.intake(parsed,SCOPE,{}, {},True,{"P0":"KG","P1":"EA"})
    with pytest.raises(ValueError,match="defaults"):
        local.external("order",svc.demo.REFERENCE,False)


@pytest.mark.parametrize("replacement",[b"O0",b" O0 ",b""])
def test_ambiguous_orders(local,replacement):
    parsed=svc.upload(sample(2).replace(b"O1,",replacement+b","),".csv")
    with pytest.raises(InvalidMapping,match="unique"):
        local.intake(parsed,SCOPE,{}, {UNIT:"EA"},single=True)
    assert local.batch is None


def test_mixed_units(local):
    parsed=svc.upload(sample(2),".csv")
    for units in ({"P0":"EA"},{"P0":"EA","P1":"ZZ"}):
        with pytest.raises(InvalidMapping):
            local.intake(parsed,SCOPE,{}, {},True,units)
    local.intake(parsed,SCOPE,{}, {},True,{"P0":"L","P1":"BOX"})
    assert [r.normalized[UNIT] for r in local.batch.records]==["L","BOX"]
    assert all(UNIT not in r.raw for r in local.batch.records)


def test_pending_and_submit(local):
    app=AppTest.from_file(str(Path("streamlit_app.py").resolve()),default_timeout=60).run()
    def click(label):
        next(b for b in app.button if b.label==label).click().run()
        assert not app.exception
    click("Run Synthetic Demo")
    work=app.session_state["workspace"]
    previous=work.result
    app.sidebar.radio[0].set_value("Data Intake").run()
    app.file_uploader[0].upload("orders.csv",sample(),"text/csv").run()
    assert any("Pending upload" in m.value for m in app.info)
    click("Validate mapping and load")
    assert "Organization" in app.error[0].value
    for item in app.text_input:
        if item.label in ("Organization","Dataset"):
            item.set_value("example")
    click("Validate mapping and load")
    assert LINE in app.error[0].value and UNIT in app.error[0].value
    assert work.result is previous and not work.local
    app.checkbox[0].check()
    next(t for t in app.text_input if t.label=="Unit default if absent").set_value("EA")
    click("Validate mapping and load")
    assert not app.error and any("Loaded 25" in s.value for s in app.success)
    assert work.local and work.result is work.folder is work.table is None
    assert len(app.get("download_button"))==2
    click("Go to Data Profiling")
    assert app.metric[0].value=="25"
