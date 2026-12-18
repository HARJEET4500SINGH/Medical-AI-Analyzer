"""Streamlit entry point. Launch with python -m streamlit run src/app.py."""

import sys
from html import escape
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import streamlit as st

from src import config
from src.extraction import sample_path, samples
from src.rag.retriever import Retriever
from src.telemetry import Trace
from src.upload_ui import reset_upload, upload
from src.workflow import Pipeline

st.set_page_config(page_title="Lab Notes · Report explorer", page_icon="🧪", layout="wide")
st.markdown(
    """<style>
.stMainBlockContainer{max-width:1250px;padding-top:2.8rem;padding-bottom:3rem}
[data-testid="stHeader"]{background:transparent;height:2.2rem}
[data-testid="stVerticalBlock"]{gap:.78rem}
[data-testid="stVerticalBlockBorderWrapper"]{background:white}
.brand{display:flex;align-items:center;gap:.7rem;font-size:20px;font-weight:700;letter-spacing:-.7px;border-bottom:1px solid #d9e3e4;padding:4px 0 18px;color:#123548}
.brand .mark{background:#08796d;border-radius:9px;color:white;display:inline-grid;place-items:center;width:34px;height:34px}
.cap{display:block;font-size:11px;text-transform:uppercase;letter-spacing:1.5px;color:#45636c;font-weight:700}
.brand .cap{margin-left:auto;letter-spacing:1px}
.title{font-size:clamp(26px,3vw,38px);letter-spacing:-1.3px;font-weight:680;line-height:1.2;margin:8px 0 2px}
.summary{display:flex;flex-wrap:wrap;gap:9px;margin:5px 0 0}
.summary div{background:white;flex:1;min-width:95px;border:1px solid #dce6e6;border-radius:12px;padding:13px 18px;font-size:13px;color:#506773}
.summary b{font-size:23px;display:block;color:#123548}
h3{font-weight:650!important;font-size:20px!important;letter-spacing:-.4px;padding-top:4px!important}
.sheet{overflow:auto;border-radius:12px;border:1px solid #dce6e6;background:white}
.sheet table{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}
.sheet td,.sheet th{border:none!important;text-align:left;padding:13px 12px;white-space:nowrap}
.sheet tr+tr td{border-top:1px solid #ebefef!important}
.sheet th{color:#526773;background:#eaf0f0;font-size:12px}
.sheet td:first-child{font-weight:600}
.pill{padding:4px 9px;border-radius:6px;white-space:nowrap;font-size:12px;font-weight:650}
.Low{background:#e2edfc;color:#215593}.High{background:#ffecd9;color:#964710}
.Normal{color:#126755;background:#e1f4eb}.Unclassified{background:#e9ebef;color:#515871}
.explain{border-radius:12px;background:white;border:1px solid #dce6e6;padding:16px 18px;line-height:1.55;font-size:14px;margin-bottom:10px}
.explain strong{font-size:16px}.explain .pill{float:right}
.reason{margin:9px 0 5px;color:#425b65}
.explain a,.ref{font-size:12px;font-weight:600;color:#08796d!important;display:inline-block;margin-top:9px}
</style>""",
    unsafe_allow_html=True,
)


def html(text):
    st.markdown(text, unsafe_allow_html=True)


def badge(flag):
    return f'<span class="pill {flag}">{flag}</span>'


def panel(key):
    return "Complete blood count" if key.startswith("CBC") else "Lipid panel"


html(
    """<div class="brand"><span class="mark">✳</span> Lab Notes <span class="cap">Report explorer · Education only</span></div>"""
)
source = st.segmented_control(
    "Report source",
    ["Sample reports", "Upload New Report"],
    default="Sample reports",
    selection_mode="single",
    on_change=reset_upload,
    label_visibility="collapsed",
    key="source",
)
uploaded = source == "Upload New Report"
available = bool(config.KEY and config.INDEX.exists())
if uploaded:
    checked, live, identity = upload(available)
    sample = None
    key = ("upload", identity, live)
    st.caption(
        "Reviewed upload · "
        + ("NVIDIA NIM explanations enabled" if live else "Local analysis · Cloud services off")
    )
else:
    if source is None:
        st.info("Choose a report source above.")
        st.stop()
    a, b = st.columns([1.5, 1], vertical_alignment="center")
    with b:
        sample = st.selectbox(
            "Sample report",
            list(samples()),
            format_func=lambda s: f"{s}   ·   {panel(s)}",
            key="picker",
        )
    with a:
        html(f'<div class="title">{panel(sample)}</div>')
        st.caption("Synthetic teaching report · Compare each value with its printed limits.")
    options = st.columns([1.5, 1], vertical_alignment="center")
    with options[1]:
        st.download_button(
            "Download sample PDF",
            sample_path(sample).read_bytes(),
            file_name=sample + ".pdf",
            mime="application/pdf",
            width="stretch",
        )
    with options[0]:
        if available:
            live = st.toggle("NVIDIA NIM explanations", value=True, key="sample_live")
        else:
            live = False
            st.caption("Local preview · Reviewed MedlinePlus excerpts · NVIDIA generation off")
    key = ("sample", sample, live)
if st.session_state.get("active") != key:
    st.session_state.history = []
    st.session_state.sid = uuid4().hex
    st.session_state.active = key
    st.session_state.pop("report", None)
retriever = Retriever(live)


def pipeline():
    return Pipeline(
        retriever, Trace(enabled=live and config.LF and not uploaded, session=st.session_state.sid)
    )


if "report" not in st.session_state:
    try:
        with st.spinner("Checking the report and looking up sources…"):
            st.session_state.report = (
                pipeline().reviewed(checked) if uploaded else pipeline().run(sample)
            )
    except (OSError, ValueError):
        st.error(
            "The report or reference data could not be verified. Check the local files and try again."
        )
        st.stop()
report = st.session_state.report
rows = report["rows"]
sources = {d["id"] + "@" + str(d["offset"]): d for d in retriever.docs}


def links(answer):
    return " ".join(
        f'<a class="ref" href="{escape(sources[s]["url"])}" target="_blank" rel="noopener noreferrer">MedlinePlus · {escape(sources[s]["marker"])} ↗</a>'
        for s in answer.sources
        if s in sources
    )


counts = [("All markers", len(rows))] + [
    (f, sum(r.flag == f for r in rows)) for f in ("Normal", "High", "Low", "Unclassified")
]
html(
    '<div class="summary">'
    + "".join(f"<div>{label}<b>{n}</b></div>" for label, n in counts)
    + "</div>"
)
left, right = st.columns([1.62, 1], gap="large")
with left:
    st.subheader("Results", anchor=False)
    table = '<div class="sheet"><table><thead><tr><th>Marker</th><th>Value</th><th>Unit</th><th>Report range</th><th>Flag</th></tr></thead><tbody>'
    for r in rows:
        table += (
            "<tr>"
            + "".join(f"<td>{escape(x or '—')}</td>" for x in (r.marker, r.value, r.unit, r.bounds))
            + f"<td>{badge(r.flag)}</td></tr>"
        )
    html(table + "</tbody></table></div>")
    if uploaded:
        for r in rows:
            if r.flag == "Unclassified":
                st.caption(f"{r.marker} · {r.reason}")
    st.caption(
        "Normal means within the printed limits. An unclear or missing range stays unclassified."
    )
with right:
    st.subheader("Outside the range", anchor=False)
    if not report["answers"]:
        st.info("No classifiable results fall outside their printed limits.")
    for row in rows:
        ans = report["answers"].get(row.marker)
        if ans:
            html(
                f'<div class="explain">{badge(row.flag)}<strong>{escape(row.marker)}</strong><div class="reason">{escape(row.reason)}</div>{escape(ans.text)}<br>{links(ans)}</div>'
            )
            if ans.kind == "outage":
                st.caption("Check NVIDIA access and the index, or use local preview.")
            if live and ans.kind == "excerpt":
                st.caption("Showing the source excerpt after an output check.")
with st.expander("MedlinePlus reference ranges · General guidance"):
    st.caption(
        "These general figures are for education. Your flags use only the printed report ranges. "
        "No age or sex is inferred. A missing report range stays unclassified."
    )
    missing = []
    for row in rows:
        guide = report.get("ranges", {}).get(row.marker)
        if guide is None:
            missing.append(row.marker)
            continue
        html(
            f'<div class="explain"><strong>{escape(guide.marker)}</strong>'
            f'<div class="reason">{escape(guide.guidance)}</div>'
            f'<a class="ref" href="{escape(guide.url)}" target="_blank" rel="noopener noreferrer">'
            "MedlinePlus · Range source ↗</a></div>"
        )
    if missing:
        st.caption("No reviewed range for the reported marker and unit · " + ", ".join(missing))
with st.container(border=True):
    st.subheader("Ask about this report", anchor=False)
    st.caption(
        f"Try “What is {rows[0].marker.lower()}?” or “What is the reference range for {rows[0].marker.lower()}?”   ·   No diagnosis or treatment advice."
    )
    if q := st.chat_input(
        "Ask about a marker in this report", max_chars=400, key="ask-" + st.session_state.sid
    ):
        ans = pipeline().ask(q, rows, sample=sample)
        st.session_state.history.append((q, ans))
    for q, ans in st.session_state.history:
        with st.chat_message("user"):
            st.text(q)
        with st.chat_message("assistant"):
            st.text(ans.text)
            if ans.sources:
                html(links(ans))
            if ans.range_reference:
                st.markdown(f"[MedlinePlus · Range source ↗]({ans.range_reference.url})")
with st.expander("Sources, privacy and limitations"):
    st.write(
        "The built-in samples are fictional. Check uploaded results against your original. This app cannot diagnose or recommend treatment."
    )
    st.write(
        "The PDF, measurements, reference limits and typed questions stay local. Live NVIDIA requests use approved public passages, marker names and optional high or low labels. Only the current report is in scope."
    )
    st.caption(
        "Reference collection · MedlinePlus, National Library of Medicine, via WhiteGlove January 2025. The National Library of Medicine does not endorse this app."
    )
    st.caption(
        "Langfuse sample previews show the sample ID, panel, flag counts and chat outcomes. Questions and answers stay out of traces."
        if live and config.LF and not uploaded
        else "Cloud tracing off"
    )
    st.json([x.model_dump() for x in rows], expanded=False)
