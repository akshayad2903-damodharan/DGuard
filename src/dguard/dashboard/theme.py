"""DGuard presentation primitives. Only static markup and escaped text enter HTML."""
from html import escape
from pathlib import Path
from urllib.parse import quote

import streamlit as st

NAVY, TEAL, BLUE = "#0F172A", "#0D9488", "#2563EB"
ROUTES = ("#16A34A","#D97706","#DC2626","#64748B")
GROUPS = {0:"Workspace",3:"Intelligence",8:"Governance"}
ICONS = ["home","upload_file","bar_chart","database","tune","space_dashboard","table_rows",
         "manage_search","fact_check","science","monitor_heart"]
LOGO = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 44">
<path fill="#0D9488" d="M20 1 38 8v12q0 14-18 23Q2 34 2 20V8Z"/>
<path fill="#0F172A" d="M20 5 34 11v9q0 11-14 18Q6 31 6 20v-9Z"/>
<path fill="none" stroke="#5EEAD4" stroke-width="3" d="m10 21 6 6 13-14"/>
<path fill="#fff" d="M10 13h8v3h-8zm12 14h6v3h-6z"/></svg>"""
FAVICON = "data:image/svg+xml,"+quote(LOGO)


def setup():
    st.set_page_config(page_title="DGuard | Procurement intelligence",
                       page_icon=FAVICON,layout="wide")
    css = Path(__file__).with_name("design.css").read_text(encoding="utf8")
    css = css.replace("LOGO_URI",FAVICON)
    st.html("<style>"+css+"</style>")


def shell(work,local,version,pages,interactive=False):
    with st.sidebar:
        st.html(f'<div class="dg-brand"><strong>DGuard</strong><small>v{version}</small></div>')
        with st.container(key="navigation"):
            page = st.radio("Workspace",pages,key="page",label_visibility="collapsed",
                format_func=lambda name:f":material/{ICONS[pages.index(name)]}: {name}")
        with st.container(border=True,key="context"):
            st.caption("ACTIVE WORKSPACE")
            if work.batch:
                st.text(work.batch.metadata["dataset"])
                st.caption(("External" if work.local else "Synthetic")+f"  /  {len(work.batch.records):,} lines")
            else:
                st.write("No active dataset")
            st.badge("Public interactive" if interactive else "Local access" if local else "Synthetic only",color="blue" if local else "green")
        with st.expander("Reset session",icon=":material/restart_alt:"):
            st.caption("Removes this session's files and reviews. Download evidence first.")
            if st.button("Clear Session Data" if interactive else "Confirm reset"):
                work.reset()
                st.session_state.clear()
                st.rerun()
    group = GROUPS[max(i for i in GROUPS if i<=pages.index(page))]
    status = "No assessment"
    if work.result:
        status = "Evidence limited" if work.result["evidence_warning"] else "Routes reconciled"
    st.html(f'<div class="dg-crumb"><span>DGuard &nbsp; / &nbsp; {group} &nbsp; / &nbsp; <b>{page}</b></span>'
            f'<span>{"Local" if local else "Public demo"} &nbsp; &middot; &nbsp; {status}</span></div>')
    return page


def hero():
    paths = "".join(f'<path d="M0 {y} H65 Q84 {y} 104 {y+(90-y)*.45} L160 90 H250 L316 {y} H420"/>'
                    for y in range(10,180,20))
    dots = "".join(f'<circle cx="{x}" cy="{y}" r="3" fill="#5eead4"/>'
                   for x,y in [(45,30),(67,130),(314,90),(365,150),(380,50)])
    circuit = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 180"><g stroke="#2dd4bf" opacity=".38" fill="none">{paths}</g>
    {dots}<circle cx="205" cy="90" r="73" fill="#12233b" stroke="#254564"/>
    <circle cx="205" cy="90" r="58" fill="none" stroke="#31978f" stroke-dasharray="3 6"/>
    <g transform="translate(165,46)">{LOGO.replace('<svg ','<svg width="80" height="88" ')}</g></svg>"""
    st.html(f"""<section class="dg-hero"><div><small>PROCUREMENT INTELLIGENCE</small>
    <h1>DGuard</h1><strong>Intelligent Procurement Data Reliability Gate</strong>
    <p>Check every order against business rules and purchase history.
    See what can enter Silver and what needs a second look.</p></div>
    <div class="dg-art" aria-hidden="true" style="background-image:url('data:image/svg+xml,{quote(circuit)}')"></div></section>""")


def flow(result=None):
    items = [("01","Bronze","Keep original lines"),("02","Validate","Check rules and keys"),
             ("03","Compare","Statistics + forest"),("04","Decide","Release or hold")]
    if result:
        items = [("Bronze","Input",result["inputs"]),("Silver","Accepted",result["silver"]),
                 ("Review","Flagged",result["flagged"]),("Investigate","Quarantined",result["quarantine"]),
                 ("Suppress","Replays",result["replay"])]
    st.html('<div class="dg-flow">'+"".join(f'<div><small>{step}</small><b>{label}</b>{value}</div>'
                                            for step,label,value in items)+'</div>')


def bars(data,maximum=None,color=TEAL):
    """Compact accessible counts. The text value is always visible."""
    cap = maximum or max(data.values(),default=0) or 1
    markup = []
    for i,(name,v) in enumerate(data.items()):
        width = min(100,max(0,100*v/cap)) if v is not None else 0
        ink = color[i%len(color)] if isinstance(color,tuple) else color
        display = "Unavailable" if v is None else f"{v:,.1f}" if isinstance(v,float) else f"{v:,}"
        markup.append(f'<div><span>{escape(str(name))}</span><i><em style="width:{width}%;background:{ink}"></em></i><b>{display}</b></div>')
    if markup:
        st.html('<section class="dg-bars">'+"".join(markup)+'</section>')
    else:
        st.caption("No observations")


def cards(items):
    with st.container(horizontal=True,gap="small",key=None):
        for label,value in items.items():
            st.metric(label,value,border=True)

