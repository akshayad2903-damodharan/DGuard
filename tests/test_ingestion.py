from datetime import date
from decimal import Decimal
from io import BytesIO, StringIO
import json

import pytest
from openpyxl import Workbook

from dguard.ingestion import ingest
from dguard.schema_mapping import load, map_columns
from dguard.profiling import profile

ROW = dict(po_id="00001", line_item_id="01", **{"Vendor Code": "007"},
           item_code="005", order_date="2024-02-29", units="3", item_cost="12.30",
           total_amount="36.90", currency=" inr ", uom="ea", note="original")
CSV = ",".join(ROW) + "\n" + ",".join(ROW.values()) + "\n"


def read(data, name="file.csv", org="A", **kwargs):
    stream = StringIO(data) if isinstance(data, str) else BytesIO(data)
    return ingest(stream, organization=org, dataset="orders", filename=name, **kwargs)


def test_bronze(tmp_path):
    path = tmp_path / "test.csv"
    path.write_bytes(CSV.encode())
    batch = ingest(path, organization="A", dataset="orders").batch
    record = batch.records[0]
    assert record.raw == ROW and record.position == 1
    assert batch.metadata["filename"] == path.name
    assert record.record_id == read(CSV).batch.records[0].record_id
    assert record.record_id != read(CSV, org="B").batch.records[0].record_id
    assert record.normalized["purchase_order_id"] == "00001"
    assert record.normalized["supplier_id"] == "007"
    assert record.normalized["unit_price"] == Decimal("12.30")
    assert record.normalized["order_date"] == date(2024, 2, 29)
    assert record.normalized["currency"] == "INR"
    assert record.normalized["unit_of_measure"] == "EA"
    assert batch.mapping.extras == ["note"] and "note" not in record.normalized


@pytest.mark.parametrize("data,name", [
    ("", "a.csv"), ("a,b", "a.csv"), ("a,b\nx", "a.csv"),
    ("a,a\n1,2", "a.csv"), ('a\n"broken', "a.csv"), (b"\xff", "a.csv"),
    ("[]", "a.json"), ("{}", "a.json"), ('[{"x":1,"x":2}]', "a.json"),
    ("[1]", "a.json"), ('[{"x":[]}]', "a.json"), ("[", "a.json"),
    ("junk", "a.xlsx"), (CSV, "a.xls"), ("name\nJohn", "a.csv"),
])
def test_rejection(data, name):
    result = read(data, name)
    assert result.batch is None and result.errors


def test_limits():
    assert read(CSV, settings={"max_bytes": 10}).errors
    assert read(json.dumps([ROW]*2), "f.json", settings={"max_records": 1}).errors


def test_excel():
    book = Workbook()
    book.active.append(["a", "a"])
    book.active.append([1, 2])
    sheet = book.create_sheet("Orders")
    sheet.append(list(ROW))
    sheet.append(list(ROW.values()))
    output = BytesIO()
    book.save(output)
    assert "Duplicate" in read(output.getvalue(), "a.xlsx").errors[0]
    result = read(output.getvalue(), "a.xlsx", sheet="Orders")
    assert result.batch.records[0].raw == ROW
    assert read(output.getvalue(), "a.xlsx", sheet="absent").errors
    sheet["A2"] = "=1+2"
    output = BytesIO()
    book.save(output)
    assert read(output.getvalue(), "a.xlsx", sheet="Orders").errors


@pytest.mark.parametrize("bad", ["NaN", "Infinity", "-inf", "", None, True, "1,000", "invalid"])
def test_mixed_json_and_failed_conversion(bad):
    row = dict(ROW, units=bad, order_date="01/02/2023")
    del row["Vendor Code"]
    batch = read(json.dumps([ROW, row]), "a.json").batch
    assert len(batch.records) == 2
    r = batch.records[1]
    assert r.raw == row and r.normalized["quantity"] is None
    assert set(r.issues) == {"quantity", "supplier_id", "order_date"}
    assert r.record_id != batch.records[0].record_id


def test_mapping():
    assert map_columns([*ROW, "supplier_id"]).errors
    assert map_columns([*ROW, "Vendor-Code"]).errors
    headers = [h for h in ROW if h != "units"] + ["Amount ordered"]
    assert map_columns(headers).errors
    assert not map_columns(headers, explicit={"Amount ordered": "quantity"}).errors
    schema = load("schema")
    schema["aliases"]["supplier_id"].append("units")
    assert map_columns(ROW, schema).errors
    assert not map_columns(ROW, schema, {"units": "quantity"}).errors


def test_defaults_are_explicit():
    row = ROW.copy()
    del row["currency"], row["uom"]
    data = json.dumps([row])
    assert read(data, "a.json").errors
    schema = load("schema")
    schema["defaults"] = {"currency": "USD", "unit_of_measure": "kg"}
    batch = read(data, "a.json", schema=schema).batch
    assert batch.records[0].normalized["unit_of_measure"] == "KG"
    assert "currency" not in batch.records[0].raw


def test_profile_strict_prior_and_distinct_orders():
    rows = [dict(ROW, po_id="00002", order_date="2024-03-01"), ROW, ROW,
            dict(ROW, order_date="invalid")]
    report = profile(read(json.dumps(rows), "a.json").batch, minimum=1)
    assert report["history"]["prior_counts"] == {0: 2, 1: 1}
    assert report["history"]["unavailable"] == 1
    assert report["columns"]["order_date"]["missing"] == 1
    assert report["columns"]["quantity"]["mean"] == "3"
    json.dumps(report)
