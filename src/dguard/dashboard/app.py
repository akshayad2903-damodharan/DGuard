"""Streamlit navigation, intake and execution."""
from datetime import date
from importlib.metadata import version
import logging
import os
from pathlib import Path
from zipfile import BadZipFile

import pandas as pd
import streamlit as st

from . import services as svc, views, theme, intelligence, public_demo
from .resolution import LINE, UNIT, InvalidMapping, unique_orders
from .. import doctor, ingestion
from ..schema_mapping import load, map_columns

PAGES = ["Home","Data Intake","Data Profiling","Reference Intelligence","Reliability Assessment","Decision Overview",
         "Decision Center","Transaction Explainability","Human Review","Research Lab","System Health"]
VERSION = version("dguard")


def go(page):
    st.session_state.jump = page
    st.rerun()


def execute(work,fn):
    with st.status("Running the reliability gate",expanded=True) as status:
        st.write("Ingestion and mapping, normalization and deterministic checks")
        st.write("History preparation, contextual statistics and Isolation Forest where supported")
        st.write("Scoring, decisions, physical routing and audit verification")
        st.caption("Execution plan. Completion is reported only after publication.")
        init = fn()
        status.update(label="Audit published or verified",state="complete")
    st.session_state.init = init
    go(PAGES[5])


def demo_controls(work):
    with st.container(border=True):
        st.subheader("Synthetic assessment")
        st.caption("Seed 8103   /   960 reference lines   /   Isolated demo models")
        a,b = st.columns(2)
        size = a.selectbox("Batch",["Small","Medium"])
        mode = b.selectbox("Assessment",["Order-time","Retrospective"])
        if st.button("Run Synthetic Demo",type="primary",icon=":material/play_arrow:",width="stretch"):
            execute(work,lambda:work.synthetic(96 if size=="Small" else 998,
                                              "order" if mode=="Order-time" else "retrospective"))


def home(work,local):
    theme.hero()
    left,right = st.columns([1.1,1])
    with left:
        demo_controls(work)
    with right.container(border=True):
        st.subheader("Current workspace")
        if work.batch:
            st.text(" / ".join(work.batch.metadata[k] for k in ("organization","dataset")))
            st.caption(f"{len(work.batch.records):,} lines  /  "+("External input" if work.local else "Synthetic demo"))
            if work.result:
                r = work.result
                st.write(f"**{r['silver']:,} accepted**  /  {r['workload']:,} for review  /  {r['replay']:,} replays")
                if st.button("View decisions",icon=":material/arrow_forward:"):
                    go(PAGES[5])
            elif st.button("Profile active dataset"):
                go(PAGES[2])
        else:
            st.badge("Awaiting first batch",color="blue",icon=":material/inbox:")
            st.write("Start with the small demo. Inspect flagged lines and compare each price with its historical range.")
        a,b = st.columns(2)
        if a.button("Data Intake",icon=":material/upload_file:",width="stretch"):
            go(PAGES[1])
        if b.button("Research Lab",icon=":material/science:",width="stretch"):
            go(PAGES[9])
    st.subheader("From Bronze to Silver")
    theme.flow()
    st.caption("Statistics and Isolation Forest inform five scores. Missing evidence blocks release. "
               "Identical replays never create a second Silver line.")


def loaded(work):
    rows = [r.normalized for r in work.batch.records]
    st.success(f"Loaded {len(rows):,} external records. All required columns are resolved. "
               "Individual values still need validation.")
    st.subheader("Normalized preview")
    frame = pd.DataFrame(rows)
    st.dataframe(svc.safe_grid(frame.head(10).astype("string")),hide_index=True)
    st.download_button("Download normalized CSV",lambda:svc.csv_export(frame),
                       "normalized.csv","text/csv",on_click="ignore")
    a,b = st.columns(2)
    if a.button("Go to Data Profiling",type="primary"):
        go(PAGES[2])
    if b.button("Go to Reliability Assessment"):
        go(PAGES[4])


def public_reference(work):
    st.subheader("Northwind / purchasing")
    st.caption("5,000 synthetic historical purchases. The first visitor initializes the fixed "
               "order-time model. Later sessions reuse the same synthetic evidence.")
    if not work.company_ready:
        if st.button("Prepare synthetic reference",type="primary"):
            with st.spinner("Screening history, fitting the forest and calibrating on later dates"):
                public_demo.initialize(work)
    if work.company_ready:
        stats,info = public_demo.details(work)
        intelligence.readiness(stats)
        intelligence.details(info)
        if work.company_input:
            if st.button("Go to Reliability Assessment"):
                go(PAGES[4])
        elif st.button("Go to Data Intake"):
            go(PAGES[1])


def intake(work,local,historical=False):
    if not local:
        st.subheader("Northwind / purchasing")
        st.caption("100 synthetic assessment lines. The separate history contains 5,000 earlier purchases.")
        if st.button("Load synthetic orders",type="primary"):
            public_demo.load_orders(work)
            st.rerun()
        if work.company_input:
            st.success("100 synthetic orders active. Inspect the profile before assessment.")
            st.dataframe(pd.DataFrame([r.normalized for r in work.batch.records[:10]]),hide_index=True)
            if st.button("Go to Data Profiling"):
                go(PAGES[2])
            if st.button("Go to Reference Intelligence"):
                go(PAGES[3])
        else:
            st.info("Uploads are disabled. Load the fixed orders or run a built-in demo.")
        demo_controls(work)
        return
    if not historical:
        intelligence.summary(work)
    schema = load("schema")
    required = schema["required"]+schema["conditional"]
    choices = required+schema["optional"]
    state = st.session_state
    labels = ["1  Upload","2  Source","3  Mapping","4  Resolve","5  Activate"]
    if historical:
        labels[-1] = "5  Validate"
    wizard = "history_steps" if historical else "wizard"
    steps = st.tabs(labels,key=wizard,on_change="rerun")

    def advance(i):
        state[wizard] = labels[i]

    def onward(i):
        st.button("Continue to "+labels[i].split()[-1].lower(),key=f"next{i}",
                  icon=":material/arrow_forward:",on_click=advance,args=(i,))

    with steps[0]:
        mb,rows_limit,columns = svc.guard.limits(historical) if svc.interactive() else (32,5000,100)
        st.write(f"CSV or JSON in UTF-8, or a values-only XLSX workbook. Up to {rows_limit:,} lines and {columns} columns ({mb} MiB).")
        st.markdown("**Required fields**  /  "+", ".join(required))
        st.caption("Order and line IDs identify duplicates. Supplier and product IDs select comparable history. "
                   "Order dates prevent future comparisons. Quantity, price and gross total support arithmetic checks. "
                   "Currency and unit prevent comparisons between incompatible amounts.")
        st.caption("Optional  /  "+", ".join(schema["optional"]))
        st.download_button("Download procurement CSV template",",".join(choices)+"\r\n",
                           "procurement-template.csv","text/csv",on_click="ignore")
        file = st.file_uploader("Historical file" if historical else "Procurement file",type=["csv","xlsx","json"],max_upload_size=mb)
    if not file:
        for step in steps[1:]:
            step.info("Choose a file in Upload to start this step.")
        if historical:
            return
        if work.local:
            loaded(work)
        else:
            st.info("Choose a file to begin. No changes are made until activation.")
        return
    with steps[0]:
        ext = Path(file.name).suffix.lower()
        token = ("history-" if historical else "") + file.file_id
        if state.get("upload_token")!=token:
            state.pop("parsed",None)
            state.sheets = svc.upload(file.getvalue(),ext,historical=historical) if ext==".xlsx" else []
            state.upload_token = token
        sheet = st.selectbox("Worksheet",state.sheets,key=token) if ext==".xlsx" else None
        if not state.get("parsed") or state.parsed[-1]!=sheet:
            state.parsed = svc.upload(file.getvalue(),ext,sheet,historical=historical)
        parsed = state.parsed
        headers,rows = parsed[2:4]
        prefix = f"{token}-{sheet}"
        st.caption(f"{file.size:,} bytes  /  {len(rows):,} records  /  {len(headers)} columns")
        with st.expander("Original preview (first 10 rows)"):
            st.caption("Table previews escape spreadsheet formulas. Bronze retains original parsed values.")
            st.dataframe(svc.safe_grid(pd.DataFrame(rows[:10],columns=headers).astype("string")),hide_index=True)
        onward(1)
    with steps[1]:
        st.subheader("Identify the source")
        st.caption("Both fields are required. Use stable names so history stays with the right organization and dataset.")
        a,b = st.columns(2)
        org = a.text_input("Organization",max_chars=128 if svc.interactive() else None,placeholder="Example: Acme Manufacturing",
                           help="The company or business unit that owns the orders.",key=prefix+"-org")
        dataset = b.text_input("Dataset",max_chars=128 if svc.interactive() else None,placeholder="Example: purchasing-orders",
                               help="A consistent name for the source or procurement feed.",key=prefix+"-dataset")
        onward(2)
    suggested = map_columns(headers,schema)
    explicit = {}
    with steps[2]:
        st.caption("Asterisks mark required destinations. Extra fields stay in Bronze. "
                   "Choose the matching original column for any missing field.")
        grid = st.columns(3)
        for i,h in enumerate(headers):
            suggestion = suggested.columns.get(h)
            with grid[i%3]:
                st.text(h)
                target = st.selectbox(f"Field {i+1}",["Unmapped"]+choices,
                    format_func=lambda k:k+" *" if k in required else k,
                    index=1+choices.index(suggestion) if suggestion else 0,
                    key=f"{prefix}-{i}",label_visibility="collapsed")
                if target!="Unmapped":
                    explicit[h]=target
        onward(3)
    mapped = map_columns(headers,schema,explicit)
    present = set(mapped.columns.values())
    with steps[3]:
        st.subheader("Resolve missing fields")
        single = False
        if LINE not in present:
            if unique_orders(rows,mapped,schema):
                single = st.checkbox("I confirm each purchase order has one line. Assign line_item_id = 1.",
                                     key=prefix+"-single")
            else:
                st.warning("Repeated, blank or unmapped purchase order IDs make line numbering ambiguous. "
                           "Map the original line identifiers or add the correct line_item_id values at source.")
        codes = load("rules")["rules"]["SUPPORTED"]["parameters"]
        defaults = {}
        if "currency" not in present:
            currency = st.text_input("Currency default if absent",key=prefix+"-currency",
                                     help="Type a code to confirm it for all lines. "+", ".join(codes["precision"]))
            if currency.strip():
                defaults["currency"]=currency.strip().upper()
        units = ""
        if UNIT not in present:
            st.write("EA = each, KG = kilogram, L = litre, M = metre, BOX = box.")
            how = st.radio("Unit source",["One confirmed unit for every row","Map units by product ID"],key=prefix+"-how")
            if how.startswith("One"):
                st.caption("Only if every row uses the same unit, type its code below. "
                           "Submitting confirms this choice for the entire dataset.")
                value = st.text_input("Unit default if absent",key=prefix+"-unit")
                if value.strip():
                    defaults[UNIT]=value.strip().upper()
            else:
                units = st.text_area("Product units (JSON)",max_chars=500000 if svc.interactive() else None,placeholder='{"P001":"KG","P002":"BOX"}',
                                     help="Use each product ID exactly once. Submitting confirms this mapping.",
                                     key=prefix+"-products")
        if set(required)<=present:
            st.success("Required fields are mapped. Review the source before activation.")
        onward(4)
    notice = st.empty()
    summary = st.empty()
    scope = (org.strip(),dataset.strip())
    signature = (prefix,scope,explicit,defaults,single,units)
    current = work.local and state.get("loaded_signature")==signature
    if historical:
        notice.info("Historical candidate only. Assessment input remains separate.")
    elif current:
        notice.success(f"Active external input / {len(rows)} records")
    else:
        prior = ("previous external" if work.local else "synthetic") if work.batch else None
        notice.info(f"Pending upload / {len(rows)} records. "+(
            f"The {prior} workspace remains active until validation succeeds." if prior else "Validate to activate it."))
    available = present | set(defaults) | set(schema["defaults"])
    if single:
        available.add(LINE)
    errors = [msg for msg in mapped.errors if not msg.startswith("Missing required column")]
    products = None
    if units:
        try:
            products = json.loads(units,object_pairs_hook=ingestion.pairs)
            if not isinstance(products,dict):
                raise ValueError
            product = next(h for h,k in mapped.columns.items() if k=="product_id")
            ids = {str(r.get(product) or "").strip() for r in rows}
            if "" in ids or set(products)!=ids or not all(isinstance(v,str) and v.strip().upper() in codes["units"]
                                                          for v in products.values()):
                raise ValueError
            available.add(UNIT)
        except (ValueError,StopIteration):
            errors.append("Provide a JSON object with exactly one supported unit per product ID.")
    for field,allowed in (("currency",codes["precision"]),(UNIT,codes["units"])):
        if field in defaults and defaults[field] not in allowed:
            errors.append(f"Unsupported {field}. Choose from "+", ".join(allowed))
            available.discard(field)
    missing = [k for k in required if k not in available]
    with summary.container():
        total = len(required)
        st.progress((total-len(missing))/total,text=f"{total-len(missing)} of {total} required fields available")
        st.caption("Available / "+", ".join(k for k in required if k in available))
        if missing:
            st.warning("Missing required fields / "+", ".join(missing))
    if any(h in suggested.columns and h not in explicit for h in headers):
        errors.append("Map every recognized source column to a destination.")
    with steps[4]:
        st.subheader("Historical validation" if historical else "Review before activation")
        st.text(" / ".join(v or "Missing source name" for v in scope))
        st.caption(f"{len(rows):,} records  /  {len(mapped.columns)} mapped columns  /  {len(mapped.extras)} extras")
        if single:
            st.write("Confirmed single-line orders. Assign line 1.")
        if defaults or products:
            st.json({"defaults":defaults,"product_units":products or {}},expanded=False)
        if missing or not all(scope):
            st.warning("Complete the source and resolve missing fields before activating.")
        if historical:
            intelligence.validate(work,parsed,signature,errors,missing,dict(scope=scope,explicit=explicit,
                                  defaults=defaults,single=single,products=products))
            return
        if st.button("Validate mapping and load",type="primary"):
            if missing:
                errors.append("Resolve "+", ".join(missing)+" in step 4 or map existing columns in step 3.")
            if not all(scope):
                errors.append("Organization and Dataset are both required.")
            if not errors:
                try:
                    work.intake(parsed,scope,explicit,defaults,single,products)
                except InvalidMapping as exc:
                    errors = exc.errors
                else:
                    state.loaded_signature = signature

                    st.rerun()
            st.error("Upload not loaded. "+ " ".join(errors))
        elif errors:
            st.warning(" ".join(errors))
        if current:
            loaded(work)



def assess(work):
    if work.company_input:
        theme.cards({"Input":"Northwind","Lines":len(work.batch.records),"Policy":load("decision")["version"]})
        st.caption("Synthetic order-time assessment / as of "+str(public_demo.AS_OF))
        if not work.company_ready:
            st.info("Prepare the matching synthetic reference before assessing these orders.")
            if st.button("Go to Reference Intelligence"):
                go(PAGES[3])
            return
        stats,info = public_demo.details(work)
        st.caption("Synthetic history cutoff "+stats["cutoff"])
        intelligence.calibration_summary(info)
        if st.button("Assess synthetic orders",type="primary"):
            execute(work,lambda:public_demo.assess(work))
        return
    theme.cards({"Input": "External" if work.local else "Demo", "Lines":len(work.batch.records) if work.local else "Choose size", "Policy":load("decision")["version"]})
    st.info("Order-time excludes actual delivery. Retrospective needs orders completed by the reference date.")
    if not work.local:
        demo_controls(work)
        return
    st.text(" / ".join(work.batch.metadata[k] for k in ("organization","dataset")))
    st.caption("Input and scope are fixed at Data Intake. Change them there before running.")
    mode = st.selectbox("Mode",["order","retrospective"])
    reference = st.date_input("Assessment reference date",date.today(),min_value=date(1900,1,1))
    intelligence.summary(work,preflight=False)
    if work.active_reference:
        available = intelligence.check(work,mode,reference)
    else:
        available = not svc.interactive() and svc.compatibility(work.batch,mode,reference)[0] is not None
    if available and not work.active_reference:
        st.success("Administrator model metadata and historical source match. Final checks run during assessment.")
    elif not available:
        st.warning("No compatible external model and historical source were found. DGuard cannot establish a reliable baseline. Structurally valid rows are held for review. Demo evidence is never used.")
    use = st.radio("Evidence source",(["Active session reference" if svc.interactive() else "Active private reference" if work.active_reference else "Administrator history and model"] if available else [])+["No history"])
    st.caption("Ready for full compatibility checks" if available and use!="No history" else "Ready for validation with uncertainty holds")
    if st.button("Assess active input",type="primary"):
        execute(work,lambda:work.external(mode,reference, use!="No history"))


def main():
    theme.setup()
    state = st.session_state
    local = os.getenv("DGUARD_MODE")=="local"
    if "workspace" in state and state.get("server_mode")!=os.getenv("DGUARD_MODE"):
        state.workspace.reset()
        state.clear()
    if "workspace" not in state:
        state.server_mode = os.getenv("DGUARD_MODE")
        state.workspace = svc.Workspace()
    work = state.workspace
    if "jump" in state:
        state.page = state.pop("jump")
    page = theme.shell(work,local,VERSION,PAGES,svc.interactive())
    try:
        if svc.interactive():
            st.warning("Public demonstration environment. Upload only synthetic or non-confidential procurement data. Do not upload sensitive organizational information.")
        elif not local:
            st.info("Public demonstration / synthetic data only. Start the calibrated example in Data Intake. "
                    "Use fictional reviewer names and notes. Do not enter confidential information.")
        if page!=PAGES[0]:
            st.title(page)
        if page==PAGES[0]:
            home(work,local)
        elif page==PAGES[1]:
            intake(work,local or svc.interactive())
        elif page==PAGES[3]:
            if local or svc.interactive():
                intelligence.panel(work,intake)
            else:
                public_reference(work)
        elif page==PAGES[4]:
            assess(work)
        elif page==PAGES[9]:
            views.research()
        elif page==PAGES[10]:
            views.health(doctor.diagnose(work.demo_home()),local,VERSION)
        elif page==PAGES[2] and work.batch:
            views.profile(work)
        elif not work.result:
            st.info("Run a demo or assess your active input to unlock this view.")
            if st.button("Open assessment"):
                go(PAGES[4])
        elif page==PAGES[5]:
            views.overview(work)
        elif page==PAGES[6]:
            if views.center(work):
                go(PAGES[7])
        elif page==PAGES[7]:
            views.explain(work)
        else:
            views.review(work)
    except MemoryError:
        st.error("Insufficient memory. Restart in a fresh process with fewer concurrent jobs.")
        raise
    except ingestion.Reject as exc:
        st.error(str(exc))
    except (BadZipFile,UnicodeError,ValueError,TypeError):
        st.error("Check file structure, mapping, completed dates and scope. A published batch cannot change its settings.")
    except OSError:
        st.error("Check available storage, active writers and permissions. An interrupted run may require inspection.")
    except Exception as exc:
        logging.error("Dashboard operation failed (%s)",type(exc).__name__)
        st.error("Operation interrupted. Check System Health and ask the operator to inspect the private workspace.")

