"""Private onboarding alongside the assessment wizard."""
from datetime import date

import streamlit as st

from .services import interactive
from . import reference as ref, theme


def summary(work, *, preflight=True):
    if work.local:
        st.text("Assessment / "+work.batch.metadata["organization"]+" / "+work.batch.metadata["dataset"])
    else:
        st.caption("No active external assessment input")
    if not work.active_reference:
        st.caption("No session reference selected" if interactive() else "No private reference selected")
        return
    try:
        _,_,info,s = ref.selected(work)
    except ValueError as exc:
        st.warning(str(exc))
        return
    st.text("Reference "+work.active_reference[:12]+" / "+" / ".join(info["scope"])+" / "+s["mode"]+" / cutoff "+s["cutoff"])
    calibration_summary(info)
    if work.local and preflight:
        check(work,s["mode"],date.today())


def check(work,mode,day):
    try:
        ref.for_assessment(work,mode,day)
    except ValueError as exc:
        st.warning(str(exc))
        return False
    st.success("Model and history compatible. Per-line support is checked during assessment.")
    return True


def readiness(s):
    n = s["total"]
    theme.cards({"Historical":n,"Eligible":s["eligible"],"Excluded":n-s["eligible"],
                 "Training coverage":f'{s["eligible"]/n:.1%}'})
    theme.cards({"Suppliers":s["suppliers"],"Products":s["products"],"Relationships":s["pairs"]})
    st.text(s["first"]+" to "+s["last"]+" / "+s["mode"]+" / cutoff "+s["cutoff"])
    st.caption(f'{s["training"]} training through {s["training_end"]} / '
               f'{s["calibration"]} calibration from {s["calibration_start"]} to {s["last"]}. '
               'Coverage includes both eligible partitions.')
    if s["excluded"]:
        st.json(s["excluded"])


def calibration_summary(info):
    cal = info.get("calibration")
    if cal:
        st.caption(f'Calibrated / model {info["training_fingerprint"][:12]} / '
                   f'organization threshold {cal["threshold"]:.6f} / {cal["count"]} calibration lines')
        st.caption(f'{cal["start"]} to {cal["end"]} / historical tail budget {cal["policy"]["target"]:.2%} / '
                   f'observed alerts {cal["rate"]:.2%}. This measures alert volume, not anomaly prevalence.')


def details(info):
    st.text("Trained on "+str(info["trained"])+" rows in "+format(info["training_seconds"],".3f")+" s")
    calibration_summary(info)
    st.text("Features / "+", ".join(info["columns"]))
    with st.expander("Model details"):
        st.json({k:info[k] for k in ("config","contracts","packages","training_fingerprint")})


def validate(work,parsed,signature,errors,missing,options):
    state = st.session_state
    mode = st.selectbox("Training mode",list(ref.demo.MODES))
    identity = (signature,mode)
    if st.button("Validate historical records",type="primary"):
        state.pop("candidate",None)
        state.pop("trained",None)
        if missing or errors or not all(options["scope"]):
            st.error("Enter both source names and resolve missing fields. "+", ".join(missing)+" "+" ".join(errors))
            return
        try:
            with st.spinner("Checking prior evidence and structural rules"):
                state.candidate = identity,ref.screen(parsed,options,mode)
        except ValueError as exc:
            st.error(str(exc))
            return
    if "candidate" not in state or state.candidate[0]!=identity:
        return
    draft = state.candidate[1]
    s = draft["stats"]
    st.subheader("Reference readiness")
    readiness(s)
    if s["training"]<s["minimum"]:
        st.warning(f'Need at least {s["minimum"]} eligible lines. Add earlier comparable purchases.')
        return
    if s["calibration"]<s["policy"]["minimum"]:
        st.warning(f'Limited readiness. Need {s["policy"]["minimum"]} eligible calibration rows. Add more recent history.')
        return
    st.caption(f'Ready to calibrate / historical alert budget {s["policy"]["target"]:.2%}')
    if work.local:
        scope = tuple(work.batch.metadata[k] for k in ("organization","dataset"))
        if scope == tuple(options["scope"]) and any(
                r.normalized.get("order_date") and r.normalized["order_date"]<=date.fromisoformat(s["cutoff"])
                for r in work.batch.records):
            st.error("History overlaps the active assessment. Supply only earlier purchases.")
            return
    st.subheader("6  Train")
    if "trained" not in state:
        st.info("Screened and ready to fit. Model not trained yet. Check exclusions before proceeding.")
        if st.button("Train reference model",type="primary"):
            try:
                with st.spinner("Fitting Isolation Forest on historical records"):
                    state.trained = ref.train(draft)
            except ValueError as exc:
                st.error(str(exc))
    if "trained" in state:
        details(state.trained[1])
        st.subheader("7  Activate for this session" if interactive() else "7  Save and activate")
        if st.button("Activate session reference" if interactive() else "Save and activate reference",type="primary"):
            ref.activate(work,draft,state.trained)
            state.pop("candidate")
            state.pop("trained")
            st.rerun()


def panel(work,intake):
    st.write("Use earlier purchases only. Validation and training never use the active assessment input.")
    summary(work)
    if work.active_reference:
        if not interactive():
            st.caption("Keep this private reference key for reuse after a reset or restart. Never share it.")
            st.code(work.active_reference,language=None)
        if st.button("Deactivate reference"):
            work.active_reference = work.session_reference = None
            st.rerun()
        try:
            _,_,info,s = ref.selected(work)
            with st.expander("Active reference readiness"):
                readiness(s)
                details(info)
        except ValueError:
            st.warning("Deactivate the unavailable reference and choose another version.")
    if not interactive():
        with st.expander("Activate saved reference"):
            with st.form("restore_reference",clear_on_submit=True):
                version = st.text_input("Private reference key",type="password")
                activate = st.form_submit_button("Activate reference")
            if activate:
                try:
                    _,_,info,s = ref.open_version(version.strip())
                    if work.local:
                        ref.compatible(version.strip(),work.batch,s["mode"],date.today())
                except ValueError as exc:
                    st.error(str(exc))
                else:
                    work.active_reference = version.strip()
                    st.rerun()
    with st.expander("Download synthetic company example"):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from .company import generate
        st.caption("Use Northwind and purchasing for both files. Keep the evaluation labels separate.")
        def download(name):
            with TemporaryDirectory() as tmp:
                generate(Path(tmp))
                return (Path(tmp)/name).read_bytes()
        for name in ("dguard_company_historical.csv","dguard_company_assessment.csv","assessment_labels.csv"):
            st.download_button(name,lambda name=name:download(name),name,"text/csv",on_click="ignore")
    st.subheader("Create a reference version")
    intake(work,True,True)

