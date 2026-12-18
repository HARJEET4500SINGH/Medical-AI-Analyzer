"""Session-only upload workflow, with an explicit verification step before comparison."""

import re
from hashlib import sha256
from uuid import uuid4

import streamlit as st

from src.models import ALIASES
from src.uploads import MAX_MB, Draft, UploadError, read_upload, render_page, reviewed_rows

TEMPLATES = {
    "Lipid panel": (
        "Total cholesterol",
        "Triglycerides",
        "HDL cholesterol",
        "LDL cholesterol",
        "VLDL cholesterol",
        "Non-HDL cholesterol",
    ),
    "CBC": (
        "Hemoglobin",
        "Hematocrit",
        "White blood cells",
        "Red blood cells",
        "Platelets",
        "MCV",
        "MCH",
        "MCHC",
        "RDW",
    ),
    "Custom": ("",),
}


def suggested_template(filename):
    # The filename can select a blank form. It is never evidence of a result.
    words = set(re.findall(r"[a-z]+", filename.casefold()))
    if words.intersection({"lipid", "lipids", "cholesterol"}):
        return "Lipid panel"
    if "cbc" in words:
        return "CBC"
    return "Custom"


def manual_entries(records):
    filled = [
        row
        for row in records
        if any(str(row.get(field) or "").strip() for field in ("Value", "Unit", "Range"))
    ]
    if not filled:
        raise UploadError(
            "Enter at least one measured value from a readable original, or upload a clearer file."
        )
    return filled


def clear_results():
    for k in ("report", "active", "history", "sid"):
        st.session_state.pop(k, None)


def reset_upload():
    clear_results()
    for k in ("draft", "draft_id", "confirmed", "edited", "use_cloud", "revision", "upload_error"):
        st.session_state.pop(k, None)


def forget():
    reset_upload()
    st.session_state.upload_id = uuid4().hex


def edit_again():
    clear_results()
    st.session_state.pop("confirmed", None)
    st.session_state.revision = uuid4().hex


def review(raw: bytes, draft: Draft, available: bool, filename: str):
    state = st.session_state
    manual = not draft.records and "edited" not in state
    template = ""
    if manual:
        if draft.image_size and max(draft.image_size) < 1100:
            w, h = draft.image_size
            st.warning(
                f"This image is {w} × {h} pixels. OCR could not reliably read the results. "
                "Upload the original PDF or a full-resolution photo cropped to the results table. "
                "Enlarging a thumbnail cannot restore missing digits."
            )
        else:
            st.warning(
                "OCR could not identify supported results. Try the original PDF or a clearer image of the table."
            )
        st.subheader("Enter results manually", anchor=False)
        template = st.radio(
            "Blank form",
            list(TEMPLATES),
            horizontal=True,
            index=list(TEMPLATES).index(suggested_template(filename)),
            key="template-" + state.revision,
        )
        st.write(
            "These marker names are suggestions. Copy values, units and ranges only from a readable original. "
            "Leave unused rows empty. Switching forms clears your entries."
        )
        initial = [
            {"Page": 1, "Marker": marker, "Value": "", "Unit": "", "Range": ""}
            for marker in TEMPLATES[template]
        ]
    else:
        initial = state.get("edited", draft.records)
        st.subheader("Review results", anchor=False)
        st.write(
            "Check each value, unit and range. Add missing rows or remove incorrect ones. Keep only one result per marker."
        )
    if draft.records and "OCR" in draft.methods:
        st.warning(
            "OCR can miss decimal points, digits or inequality signs. Verify each row against the original before continuing."
        )
        incomplete = [
            row["Marker"] for row in initial if not row.get("Unit") or not row.get("Range")
        ]
        if incomplete:
            st.caption(
                "Check the unit or reference cell for "
                + ", ".join(incomplete)
                + ". If the original has no clear limit, leave it blank."
            )
    st.caption(
        "Use a dot for decimals and a comma only for thousands. Leave an unclear range blank. Use the same units as the original report."
    )
    with st.expander("Compare with the original page"):
        number = st.selectbox("Page to view", range(1, len(draft.methods) + 1), key="original_page")
        try:
            st.image(render_page(raw, number), width="stretch")
        except Exception:  # noqa: BLE001 - do not echo uploaded content in backend errors.
            st.warning("The preview is unavailable. Check the original file directly.")
    editor_id = state.revision + template
    with st.form("verify-" + editor_id):
        records = st.data_editor(
            initial,
            num_rows="dynamic",
            hide_index=True,
            width="stretch",
            key="rows-" + editor_id,
            column_config={
                "Page": st.column_config.NumberColumn(
                    width="small", min_value=1, max_value=len(draft.methods), step=1, default=1
                ),
                "Marker": st.column_config.SelectboxColumn(
                    options=list(ALIASES), width="large", required=True
                ),
                "Value": st.column_config.TextColumn("Value", max_chars=25, required=not manual),
                "Unit": st.column_config.TextColumn("Unit", max_chars=36),
                "Range": st.column_config.TextColumn("Report range", max_chars=80),
            },
        )
        live = False
        if available:
            live = st.checkbox(
                "Use NVIDIA NIM for explanations", value=state.get("use_cloud", False)
            )
            st.caption(
                "Optional. NVIDIA receives approved marker names, high or low labels and public references. Cloud tracing is off for uploads."
            )
        checked = st.checkbox("I checked these rows against the original report.")
        submit = st.form_submit_button("Analyze reviewed results", type="primary", width="stretch")
    if submit:
        if not checked:
            st.warning("Confirm that you have checked the rows first.")
        else:
            try:
                if manual:
                    records = manual_entries(records)
                rows = reviewed_rows(records, len(draft.methods))
            except UploadError as err:
                st.error(str(err))
            else:
                state.edited = records
                state.confirmed = rows
                state.use_cloud = live
                st.rerun()
    st.stop()


def upload(available):
    state = st.session_state
    state.setdefault("upload_id", uuid4().hex)
    st.subheader("Upload a CBC or lipid report", anchor=False)
    st.caption(
        "Upload one English-language report. Digital text and scanned pages are read on this computer. Remove identifying details first when possible."
    )
    file = st.file_uploader(
        "Report file",
        type=["pdf", "png", "jpg", "jpeg"],
        key="upload-" + state.upload_id,
        on_change=reset_upload,
        max_upload_size=MAX_MB,
        label_visibility="collapsed",
    )
    if file is None:
        st.info(
            "Choose a PDF with up to 12 pages or a clear, upright photo. You can check and correct the extracted rows before analysis."
        )
        st.stop()
    raw = file.getvalue()
    identity = sha256(raw).hexdigest()
    if state.get("draft_id") != identity:
        reset_upload()
        state.draft_id = identity
        state.revision = uuid4().hex
    a, b, c = st.columns([2, 1, 1])
    c.button("Clear report", on_click=forget, width="stretch")
    force = False
    if "confirmed" in state:
        b.button("Edit results", on_click=edit_again, width="stretch")
    elif raw.startswith(b"%PDF-"):
        force = b.button(
            "Retry with OCR",
            help="Read every page as an image. This replaces any edits.",
            width="stretch",
        )
    if force:
        reset_upload()
        state.draft_id = identity
        state.revision = uuid4().hex
    if "draft" not in state and "upload_error" not in state:
        status = st.empty()
        try:
            state.draft = read_upload(
                raw,
                force,
                lambda page, count, action: status.info(f"{action} page {page} of {count}…"),
            )
        except UploadError as err:
            state.upload_error = str(err)
        finally:
            status.empty()
    if "upload_error" in state:
        st.error(state.upload_error)
        st.stop()
    draft = state.draft
    n = draft.methods.count("OCR")
    pages = len(draft.methods)
    summary = f"{len(draft.records)} rows detected" if draft.records else "Manual entry available"
    if "confirmed" in state:
        summary = f"{len(state.confirmed)} reviewed"
    a.caption(f"{pages} {'page' if pages == 1 else 'pages'} · {n} read with OCR · {summary}")
    if "confirmed" not in state:
        review(raw, draft, available, file.name)
    return state.confirmed, state.use_cloud, state.revision
