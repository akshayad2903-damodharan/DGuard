"""Presentation of current-session records and verified public aggregates."""
from collections import Counter
import json

import altair as alt
import pandas as pd
import streamlit as st

from . import services as svc
from .. import application
from ..evaluation import peak

COLORS = ["#15803D","#B45309","#B91C1C","#64748B"]


from . import theme
from .theme import cards


def histogram(series,label,domain=None):
    values = pd.to_numeric(series,errors="coerce").dropna()
    st.markdown("**"+label+"**")
    if values.empty:
        st.caption("Unavailable")
        return
    bars = alt.Chart(pd.DataFrame({"Value":values.astype(float)})).mark_bar(
        color="#0D9488",cornerRadiusTopLeft=3,cornerRadiusTopRight=3).encode(
        x=alt.X("Value:Q",bin=alt.Bin(maxbins=16),title=None,
                scale=alt.Scale(domain=domain) if domain else alt.Scale(zero=False)),
        y=alt.Y("count():Q",title="Lines"),tooltip=["count()"])
    st.altair_chart(bars.properties(height=165),width="stretch")
    st.caption(f"{len(values):,} available of {len(series):,}")


def profile(work):
    records = work.batch.records
    if work.profile is None:
        work.profile = application.inspect(work.batch,**{k:work.batch.metadata[k] for k in ("organization","dataset")})
    p = work.profile
    cols = p["columns"]
    schema = svc.load("schema")
    required = schema["required"] + schema["conditional"]
    counts = Counter(tuple(r.normalized.get(k) for k in schema["business_key"]) for r in records)
    duplicates = sum(n for key,n in counts.items() if n>1 and all(key))
    cards({"Rows":p["records"],"Source fields":len(records[0].raw),
           "Schema":f"{sum(k in cols for k in required)}/{len(required)}",
           "Missing values":sum(c["missing"] for c in cols.values()),"Repeated key lines":duplicates})
    st.caption("Order dates  /  "+(" to ".join(p["dates"]) or "Unavailable")+
               f"   |   {len(p['pairs']):,} supplier and product pairs   |   "
               f"{p['history']['sufficient_pct']}% with sufficient earlier history within this file")
    a,b,c = st.tabs(["Column quality","Supplier & product mix","Order distributions"])
    with a:
        st.subheader("Field coverage")
        issues = Counter(name for row in records for name,issue in row.issues.items() if issue=="conversion_failed")
        fields = [dict(field=k,types=", ".join(v["types"]) or "Unavailable",missing=v["missing"],
                       invalid=issues[k],unique=v["unique"],coverage=1-v["missing"]/len(records)) for k,v in cols.items()]
        st.dataframe(fields,hide_index=True,column_config={"coverage":st.column_config.ProgressColumn(
                     "Populated",min_value=0.,max_value=1.,format="percent")})
        with st.expander("Inspect a field"):
            k = st.selectbox("Column",list(cols))
            st.json(cols[k])
        st.caption("Missing includes failed conversions. Repeated keys need validation to distinguish conflicts from replays.")
    with b:
        for row in (("supplier_id","product_id"),("currency","unit_of_measure")):
            for col,k in zip(st.columns(2),row):
                with col.container(border=True):
                    st.subheader(k.replace("_"," ").title()+f"  /  {cols[k]['unique']} unique")
                    theme.bars(dict(Counter(p["distributions"][k]).most_common(8)))
        st.caption("Top eight by line count per field.")
    with c:
        for col,k in zip(st.columns(3),["quantity","unit_price","total_amount"]):
            with col.container(border=True):
                histogram(pd.Series([r.normalized.get(k) for r in records]),k.replace("_"," ").title())
        st.caption("Values are unconverted. Check currency and unit mix before comparing magnitudes.")


def overview(work):
    if work.result.get("reference_version"):
        st.caption("Assessed with reference "+work.result["reference_version"][:12])
    r,df = work.result,work.table
    if r["evidence_warning"]:
        st.warning("Missing or incompatible model or history. Review evidence gaps before release.")
    cards({"Inputs":r["inputs"],**{v:r[k] for k,v in svc.ROUTES.items()}})
    eligible = df[df.eligible]
    coverage = f"{eligible.covered.mean():.1%}" if len(eligible) else "Unavailable"
    cards({"Auto-accept":f"{r['silver']/r['inputs']:.1%}","Human workload":r["workload"],
           "Evidence coverage":coverage,"Runtime":f"{r['seconds']:.2f} s"})
    st.caption("All IDs reconciled  /  "+("Reused" if r["reused"] else "Published")+
               "  /  Coverage uses required evidence on deterministic passes. Acceptance does not measure accuracy.")
    a,b=st.columns([1.2,1])
    with a.container(border=True):
        st.subheader("Physical routing")
        theme.bars({label:r[k] for k,label in svc.ROUTES.items()},r["inputs"],theme.ROUTES)
        st.caption("Bronze to Silver  /  Only accepted lines enter Silver.")
        if st.button("Investigate decisions",icon=":material/manage_search:"):
            st.session_state.jump = "Decision Center"
            st.rerun()
    with b.container(border=True):
        st.subheader("Review drivers")
        theme.bars({"Anomaly alerts":r["reviews"].get("anomaly",0),
                    "Uncertainty holds":r["reviews"].get("uncertainty",0),
                    "Quarantined":r["quarantine"]},color=(theme.BLUE,"#D97706","#DC2626"))
        st.caption("Workload excludes suppressed replays.")
        st.markdown("**Most frequent rules**")
        issues = Counter(code for group in df.violations for code in group)
        theme.bars(dict(issues.most_common(3)),color="#64748B")
    scores,history,segments,export = st.tabs(["Scores & risk","Historical evidence","Suppliers & products","Downloads"])
    with scores:
        a,b = st.columns([1.3,1])
        with a:
            k = st.selectbox("Score distribution",svc.SCORES,index=2,format_func=str.title)
            histogram(df[k],k.title(),[0,100])
        with b:
            st.subheader("Risk by physical outcome")
            st.dataframe(df.groupby("route").risk.agg(["count","median","max"]).rename(columns={"count":"Scored"}))
            st.caption(f"{df.risk.isna().sum()} unavailable risk scores. A missing score is never treated as zero.")
    with history:
        st.caption(f"{len(eligible)-eligible.covered.sum()} eligible lines lack required evidence.")
        if work.history:
            st.dataframe(pd.DataFrame(work.history).T)
        for k,col in zip(["statistics","ml"],st.columns(2)):
            with col:
                histogram(eligible[k],k.upper() if k=="ml" else k.title(),[0,100])
    with segments:
        for key in ("supplier_id","product_id"):
            st.subheader(key.replace("_"," ").title())
            st.dataframe(svc.safe_grid(pd.crosstab(df[key],df.route)))
    with export:
        downloads(work)


def downloads(work):
    st.subheader("Download results")
    options = [*svc.ROUTES.values(),"Assessment summary","Audit","Review history"]
    if work.local:
        options.append("Intake provenance")
    source = st.selectbox("Export",options)
    if source=="Audit":
        data = (work.folder/"audit.jsonl").read_bytes()
        name,mime = "audit.jsonl","application/x-ndjson"
    elif source=="Intake provenance":
        data = json.dumps(dict(batch_id=work.batch.metadata["batch_id"],**work.batch.metadata["intake"]),indent=2)
        name,mime = "intake.json","application/json"
    elif source=="Assessment summary":
        data = json.dumps({k:v for k,v in work.result.items() if k!="output"},indent=2)
        name,mime = "summary.json","application/json"
    elif source=="Review history":
        data = json.dumps(work.reviews(),indent=2)
        name,mime = "reviews.json","application/json"
    else:
        route = next(k for k,v in svc.ROUTES.items() if v==source)
        df = work.table[work.table.route==route].drop(columns="violations")
        if route=="replay":
            df = df[["record_id","decision","route","reasons"]]
        data = svc.csv_export(df)
        name,mime = route+".csv","text/csv"
    st.download_button("Download "+source,lambda:data,file_name=name,mime=mime,on_click="ignore",
                       icon=":material/download:",type="primary")
    st.caption("Current batch only. Keep exported evidence private. CSV text is spreadsheet-sanitized.")


def center(work):
    with st.container(key="disposition"):
        label = st.radio("Disposition",list(svc.ROUTES.values()),horizontal=True)
    route = next(k for k,v in svc.ROUTES.items() if v==label)
    df = work.table[work.table.route==route]
    st.caption("Replay means no second Silver write. The decision field retains the logical verdict.")
    query = st.text_input("Search ID, purchase order, supplier or product")
    if query:
        df = df[df[["record_id","purchase_order_id","supplier_id","product_id"]].astype(str)
                .apply(lambda c:c.str.contains(query,regex=False,case=False)).any(axis=1)]
    with st.expander("Filter and sort",icon=":material/filter_list:"):
        filters = st.columns(2)
        codes = filters[0].multiselect("Triggered rules",sorted({x for group in df.violations for x in group}))
        available = filters[1].selectbox("Required evidence",["All","Available","Missing","Not evaluated"])
        if codes:
            df = df.loc[df.violations.map(lambda v:bool(set(codes).intersection(v)))]
        if available!="All":
            df = df.loc[~df.eligible if available=="Not evaluated" else df.eligible & (df.covered==(available=="Available"))]
        for col,k in zip(st.columns(2),["supplier_id","product_id"]):
            selected = col.multiselect(k.replace("_"," ").title(),sorted(df[k].dropna().unique()))
            if selected:
                df = df[df[k].isin(selected)]
        reasons = st.multiselect("Reasons",sorted({x for s in df.reasons for x in s.split(", ") if x}))
        if reasons:
            df = df.loc[df.reasons.map(lambda s:bool(set(s.split(", ")) & set(reasons)))]
        low,high = st.slider("Risk",0,100,(0,100))
        if (low,high)!=(0,100):
            df = df[df.risk.between(low,high)]
        dates = st.date_input("Order date range",value=[])
        if len(dates)==2:
            df = df[df.order_date.between(*dates)]
        sort = st.selectbox("Sort by",["risk","trust","order_date","purchase_order_id"])
        df = df.sort_values(sort,ascending=st.checkbox("Ascending"),kind="stable")
    if df.empty:
        st.info("No lines match this selection.")
        return False
    a,b = st.columns([1,3])
    page = a.number_input("Page",1,(len(df)+39)//40,1)
    b.download_button("Export matches",lambda:svc.csv_export(df.drop(columns="violations")),
                      "matches.csv","text/csv",on_click="ignore",icon=":material/download:")
    part = df.iloc[40*(page-1):40*page]
    st.caption(f"{len(df)} matches  /  Up to 40 lines per page")
    st.dataframe(svc.safe_grid(part[["purchase_order_id","line_item_id","supplier_id","product_id","order_date",
                       "decision","route","risk","trust","reasons","record_id"]]),hide_index=True,
                 column_config={"purchase_order_id":"Order","line_item_id":"Line","supplier_id":"Supplier",
                                "product_id":"Product","order_date":"Date","decision":"Decision","route":"Route",
                                "risk":st.column_config.NumberColumn("Risk",format="%.2f"),
                                "trust":st.column_config.NumberColumn("Trust",format="%.2f")})
    selected = st.selectbox("Select line",part.record_id.tolist(),format_func=lambda k:"Line "+k.split(":")[-1])
    chosen = part.loc[part.record_id==selected].iloc[0]
    st.text(f"{label}   /   {chosen.purchase_order_id}   /   {chosen.supplier_id}   /   {chosen.product_id}")
    st.text(chosen.reasons)
    if st.button("Inspect transaction",type="primary"):
        work.selected = selected
        return True


def explain(work,key=None):
    if not key:
        keys = work.table.record_id.tolist()
        key = st.selectbox("Transaction",keys,index=keys.index(work.selected),
                           format_func=lambda k:"Source line "+k.split(":")[-1],key="transaction")
        work.selected = key
    a = work.evidence(key)
    if work.result.get("reference_version"):
        st.caption("Assessed with reference "+work.result["reference_version"][:12])
    record = next(r for r in work.batch.records if r.record_id==key)
    e = a["evidence"]
    with st.container(border=True):
        st.badge(svc.ROUTES[a["route"]],color=dict(silver="green",flagged="orange",quarantine="red",replay="gray")[a["route"]])
        cols = st.columns(4)
        for col,field in zip(cols,["purchase_order_id","line_item_id","supplier_id","product_id"]):
            col.caption(field.replace("_"," ").upper())
            col.text(str(record.normalized.get(field) or "Unavailable"))
        st.text(a["decision"]+"  /  "+", ".join(a["reasons"]))
    cards({k.title():"N/A" if a["scores"][k] is None else f"{a['scores'][k]:.1f}" for k in svc.SCORES})
    st.caption("N/A means unavailable. Scores describe reliability and review priority, not fraud probabilities.")
    if a["missing"]:
        st.warning("Missing evidence  /  "+", ".join(a["missing"]))
    with st.container(border=True):
        st.subheader("Interpretation and next action")
        st.text(a["explanation"])
    context,model,rules,source=st.tabs(["Price & quantity","Model & scores","Rule checks","Source record"])
    features = e["context"]["features"]
    with context:
        for col,name in zip(st.columns(2),["unit_price","quantity"]):
            item = features.get(name,{})
            with col.container(border=True):
                st.subheader(name.replace("_"," ").title())
                if item.get("median") is not None and item.get("observed") is not None:
                    theme.bars({"Observed":float(item["observed"]),"Median":float(item["median"])},
                               color=(theme.BLUE,theme.TEAL))
                else:
                    st.caption("Comparable median unavailable")
                st.text(item.get("explanation","No comparison for this line."))
        if features:
            st.dataframe(svc.safe_grid(pd.DataFrame([dict(feature=k,**{n:str(v.get(n,"N/A")) for n in
                         ("count","level","median","mad","iqr","lower","upper","relative","status","group")})
                         for k,v in features.items()])),hide_index=True)
    with model:
        st.subheader("Evidence and score availability")
        if work.result.get("reference_version"):
            from .intelligence import calibration_summary
            calibration_summary(json.loads((work.folder/"manifest.json").read_bytes())["model"])
        theme.bars({k.title():a["scores"][k] for k in svc.SCORES},100)
        st.json(dict(statistics=e["context"]["status"],forest=e["status"],score=e["anomaly_score"],
                    threshold=e["threshold"],signals=a["signals"],limitations=a["limitations"],availability=a["score_status"]))
    with rules:
        st.json(dict(checks=a["checks"],violations=a["validation"]["violations"]))
    with source:
        st.code(key,language=None)
        if work.local:
            st.json(work.batch.metadata["intake"])
        st.json(json.loads(json.dumps(dict(original=record.raw,normalized=record.normalized),default=str)))


def review(work):
    st.warning("Reviewer identity is self-reported. Events stay in this session and never release records.")
    keys = work.table.loc[work.table.route=="flagged","record_id"].tolist()
    if not keys:
        st.info("No flagged lines in this batch.")
        return
    timeline = st.empty()
    panel = st.expander("Review queue")
    key = st.selectbox("Flagged line",keys,format_func=lambda k:"Line "+k.split(":")[-1])
    explain(work,key)
    with st.form("review-"+key,clear_on_submit=True):
        who = st.text_input("Reviewer",max_chars=80)
        action = st.selectbox("Disposition",["further_evidence","confirmed_legitimate","confirmed_error","correction_required"])
        reason = st.text_area("Comment",max_chars=1500)
        confirmed = st.checkbox("Confirm this review event")
        if st.form_submit_button("Record review",type="primary"):
            if not who.strip() or not reason.strip() or not confirmed:
                st.warning("Enter reviewer and comment, then confirm.")
            else:
                work.review(key,who,action,reason,confirmed)
                st.success("Event recorded. Automated decision unchanged.")
    history = work.reviews()
    with panel:
        queue = work.table.loc[work.table.route=="flagged",["purchase_order_id","supplier_id","risk","review","record_id"]].copy()
        prior = {e["record_id"] for e in history}
        queue["event"] = queue.record_id.map(lambda k:"Recorded" if k in prior else "Pending")
        st.dataframe(svc.safe_grid(queue),hide_index=True)
    count = len({r["record_id"] for r in history})
    with timeline.container():
        cards({"Flagged":len(keys),"No event yet":len(keys)-count,"Reviewed":count,"Review events":len(history)})
    st.subheader("Audit timeline")
    st.text(work.evidence(key)["assessed_at"]+"   Automated flag")
    events = sorted([r for r in history if r["record_id"]==key],key=lambda x:x["timestamp"])
    if events:
        st.dataframe(svc.safe_grid(pd.DataFrame(events)),hide_index=True)


def research():
    st.write("Compare detection, review cost and automatic releases under a frozen policy on two 50,000-line populations.")
    st.info("Both benchmarks are synthetic. Phase 4 inspected original test novelty. Seed 73021 "
            "replicated training because source and scope prevented original-model transfer.")
    data = svc.research()
    if not data:
        st.warning("Optional aggregate file unavailable. Assessment is independent of this report.")
        return
    pop = st.radio("Population",["Original reserved","Independent 73021"],horizontal=True)
    mode = st.radio("Mode",["order","retrospective"],horizontal=True)
    cell = data["cells"][("original" if pop.startswith("Original") else "independent")+"-"+mode]
    st.subheader("Structural validation")
    cards(cell["structural"])
    st.subheader("Contextual alerts")
    df = pd.DataFrame(cell["methods"]).set_index("method")
    a,b = st.columns(2)
    with a.container(border=True):
        metric = st.selectbox("Detection metric",["recall","precision","F1","FPR"])
        theme.bars({k:None if pd.isna(v) else float(v*100) for k,v in df[metric].items()},100)
        st.caption("Selected metric as a percentage (0 to 100)")
    with b.container(border=True):
        metric = st.selectbox("Operational measure",["workload","releases"])
        theme.bars(df[metric].to_dict(),color=theme.BLUE)
        st.caption("Human interventions or suspicious automatic releases")
    st.caption("Rates are fractions on deterministic passes. Stats = contextual statistics. Forest = Isolation Forest. "
               "Workload counts shared-safeguard flags plus quarantines. Releases count suspicious Silver records.")
    st.dataframe(df)
    st.caption("Matched reviews target the same statistical hits on common scored rows, including crossing ties. "
               "These are ranking diagnostics only.")
    st.warning("Hybrid reduced reviews against safeguarded statistics but released more suspicious lines in every "
               "comparison. Predictive targets remain unmet. Legitimate bulk purchases frequently trigger alerts.")
    cohorts = pd.DataFrame(cell["cohorts"])
    for kind,label in [("legitimate","Legitimate novelty / false-positive rates"),("suspicious","Anomaly-type recall")]:
        st.subheader(label)
        st.dataframe(cohorts[cohorts.kind==kind].drop(columns="kind"),hide_index=True)
    st.caption("Reproduce from the trusted checkout with retained private artifacts using python scripts/evaluate_final.py.")
    with st.expander("Source fingerprints"):
        st.json({k:v for k,v in data.items() if k!="cells"})


def health(info,local,version):
    work = st.session_state.workspace
    cards({"DGuard":version,"Python":info["python"],"Mode":"Interactive" if svc.interactive() else "Local" if local else "Demo"})
    if not info["blocking"]:
        st.success("Required runtime and dependency checks passed.")
    for error in info["blocking"]:
        st.error(error)
    for message in info["warnings"]:
        if svc.interactive() and message.startswith("No trusted external model"):
            st.caption("External evidence comes from this session's activated reference.")
        else:
            st.warning(message)
    a,b=st.columns(2)
    with a.container(border=True):
        st.subheader("Runtime checks")
        for label,k in [("Configuration","config"),("Output storage","output"),("Demo models and history","demo")]:
            st.caption(label)
            st.text(info.get(k,"Unverified"))
    with b.container(border=True):
        st.subheader("Session activity")
        st.text("Batch reconciled" if work.result else "Ready for assessment" if work.batch else "No batch")
        if work.result:
            st.text(work.result["evidence_warning"] or "Model and reference matched")
            st.text(f"Last run {work.result['seconds']:.3f} s")
        st.text(f"Process peak {peak():.1f} MiB" if peak() else "Peak memory unavailable")
        st.json(info["threads"])
    st.caption("Demo compatibility covers the last selected size. Use one active batch per session. "
               "Large inputs and workbooks can exhaust memory before row limits.")
