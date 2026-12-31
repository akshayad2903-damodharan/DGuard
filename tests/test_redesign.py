"""Browser-independent checks for navigation and displayed evidence."""
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest

from test_intake import sample


def start():
    return AppTest.from_file(str(Path("streamlit_app.py").resolve()), default_timeout=60).run()


def click(app, label):
    next(b for b in app.button if b.label == label).click().run()
    assert not app.exception


def test_steps_retain_source_and_confirmations(monkeypatch):
    monkeypatch.setenv("DGUARD_MODE", "local")
    app = start()
    app.sidebar.radio[0].set_value("Data Intake").run()
    app.file_uploader[0].upload("orders.csv", sample(), "text/csv").run()
    click(app, "Continue to source")
    assert app.session_state["wizard"].endswith("Source")
    for field in app.text_input:
        if field.label in ("Organization", "Dataset"):
            field.set_value("example")
    click(app, "Continue to mapping")
    click(app, "Continue to resolve")
    app.checkbox[0].check()
    next(t for t in app.text_input if t.label == "Unit default if absent").set_value("KG")
    click(app, "Continue to activate")
    assert app.session_state["wizard"].endswith("Activate")
    click(app, "Validate mapping and load")
    work = app.session_state["workspace"]
    assert work.local and work.result is None
    assert len(work.batch.records) == 25
    assert work.batch.records[0].normalized["unit_of_measure"] == "KG"


def test_display_and_filter_preserve_assessment(monkeypatch):
    monkeypatch.setenv("DGUARD_MODE", "public")
    app = start()
    click(app, "Run Synthetic Demo")
    work = app.session_state["workspace"]
    result = work.result
    metrics = {m.label: m.value for m in app.metric}
    for label, key in zip(("Inputs", "Accept", "Flag", "Quarantine", "Replay"),
                          ("inputs", "silver", "flagged", "quarantine", "replay")):
        assert metrics[label] == str(result[key])
    app.sidebar.radio[0].set_value("Decision Center").run()
    app.main.radio[0].set_value("Flag").run()
    next(x for x in app.selectbox if x.label == "Required evidence").set_value("Missing").run()
    table = work.table
    count = len(table[(table.route == "flagged") & table.eligible & ~table.covered])
    assert any(c.value.startswith(f"{count} matches") for c in app.caption)
    assert work.result is result and result["conserved"]
    assert not app.exception

