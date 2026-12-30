"""Local packaging and application smoke checks, independent of research inputs."""
import json
from io import BytesIO
from pathlib import Path

import pytest

from dguard import application, cli, demo, doctor
from dguard.ingestion import bounded_read, ingest
from dguard.schema_mapping import CONFIG


@pytest.mark.parametrize("argv,code", [(["--help"],0),(["--version"],0),([],2),(["assess","x.csv"],2)])
def test_parser(argv,code):
    with pytest.raises(SystemExit) as exc:
        cli.main(argv)
    assert exc.value.code == code


def test_doctor(tmp_path, monkeypatch):
    assert not doctor.diagnose(tmp_path)["blocking"]
    monkeypatch.setattr(doctor,"version",lambda _: "invalid")
    assert doctor.diagnose(tmp_path)["blocking"]
    assert cli.main(["--home",str(tmp_path),"doctor"]) == 1


def test_resources():
    for name in ("schema","statistics","model","model_order","settings","rules","decision","phase6_lock"):
        assert (CONFIG/(name+".yaml")).is_file()


def test_bounded():
    class Stream(BytesIO):
        def read(self,n):
            assert n <= 65536
            return super().read(min(2000,n))
    data = b"x"*90000
    assert bounded_read(Stream(data),100000)==data
    assert bounded_read(Stream(data),65536)==data[:65537]
    assert ingest(Stream(data),organization="a",dataset="b",filename="x.csv",
                  settings={"max_bytes":65536}).errors == ["File exceeds byte limit"]


def test_memory_error():
    class Broken(BytesIO):
        def read(self,n):
            raise MemoryError
    with pytest.raises(MemoryError):
        ingest(Broken(),organization="a",dataset="b",filename="x.csv")


def test_logs_and_mapping(tmp_path,capsys):
    source = tmp_path/"sample file.csv"
    source.write_text("po_id,line_item_id,partner,item_code,order_date,units,item_cost,total_amount,currency,uom\n"
                      "1,1,SECRET-ID,P,2025-02-01,3,2,6,USD,EA\n")
    mapping = tmp_path/"mapping.json"
    mapping.write_text('{"partner":"supplier_id"}')
    args = [str(source),"--organization","a","--dataset","b"]
    assert cli.main(["profile",*args])==1
    args.extend(["--mapping",str(mapping)])
    assert cli.main(["profile",*args])==0
    args.extend(["--reference","2025-03-01"])
    assert cli.main(["validate",*args])==0
    assert cli.main(["--home",str(tmp_path),"assess",*args,"--mode","order","--no-history"])==0
    out,err=capsys.readouterr()
    assert "SECRET-ID" not in out+err
    assert '"flagged": 1' in out


@pytest.mark.parametrize("payload",["=2+1","  +1","-1","@x","\tcmd","\rfoo"])
def test_export(payload):
    assert application.spreadsheet_cell(payload)=="'"+payload
    assert application.spreadsheet_cell(-1)==-1


def test_traversal(tmp_path):
    with pytest.raises(ValueError):
        application.private(tmp_path/".."/"escape")


def test_demo(tmp_path,monkeypatch):
    home=tmp_path/"a b"
    result=demo.run(home)
    record=result["assessment"]
    assert not record["evidence_warning"] and record["conserved"]
    assert [record[k] for k in ("inputs","silver","flagged","quarantine","replay")]==[98,90,4,3,1]
    folder=Path(record["output"])
    silver=(folder/"silver.jsonl").read_bytes()
    assert demo.run(home)["assessment"]["reused"]
    assert (folder/"silver.jsonl").read_bytes()==silver
    assert "demo" in doctor.diagnose(home)
    assert not demo.run(home,"retrospective")["assessment"]["evidence_warning"]
    demo.generate(tmp_path)
    for name in ("history.csv","orders.csv"):
        assert (tmp_path/name).read_bytes()==(home/"demo"/name).read_bytes()
    model=home/"demo/models/phase5_order/forest.joblib"
    model.write_bytes(b"invalid")
    monkeypatch.setattr(demo.ml_model.joblib,"load",lambda _:pytest.fail("untrusted model loaded"))
    with pytest.raises(ValueError):
        demo.initialize(home)
    fallback=application.assess(home/"demo/orders.csv",**demo.SCOPE,output=tmp_path/"safe",
            models=home/"demo/models",history=home/"demo/history.csv",mode="order",reference=demo.REFERENCE)
    assert fallback["evidence_warning"] and fallback["silver"]==0


def test_storage_reserve(tmp_path,monkeypatch):
    monkeypatch.setenv("DGUARD_MIN_FREE_MIB","99999999999")
    with pytest.raises(OSError,match="staging"):
        application.assess("nothing.csv",output=tmp_path,mode="order",reference=demo.REFERENCE,**demo.SCOPE)


def test_foreign_scope_before_load(tmp_path,monkeypatch):
    folder = tmp_path/"models"/"phase5_order"
    folder.mkdir(parents=True)
    (folder/"manifest.json").write_text(json.dumps(dict(scope=["another","tenant"])))
    monkeypatch.setattr(demo.ml_model.joblib,"load",lambda _:pytest.fail("foreign load"))
    with application.workspace(tmp_path/"reports",folder.parent,["a","b"]):
        with pytest.raises(ValueError,match="scope"):
            demo.ml_model.restore(demo.ml_model.configuration(CONFIG/"model_order.yaml"))
