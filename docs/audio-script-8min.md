# Lab Notes · Audio Recording Script (7:40)

**Target video**: `Lab-Notes-Demo-Updated.mp4` (`1920 × 1080`, `30 fps`, silent, `07:40` / `460 s`)  
**Track**: Standalone RAG Track · Project 3 — *Medical Lab Report & Reference Explainer*  
**Pattern**: Guardrailed Two-Step Extraction + RAG Pipeline  
**Target pace**: ~130–140 words/minute (~1,035 words total) — speak calmly and leave a brief pause during each `0.35 s` scene fade.

> **Disclaimer note**: Always keep the educational disclaimer clear in Scene 2 and Scene 14. Never present synthetic lab values as clinical guidance.

---

## Scene-by-Scene Teleprompter Script

### Scene 1 · Title & Opening Hook (`00:00–00:25` · 25 s)
- **Visual cue**: Lab Notes title card, `Standalone RAG · Project 3` badge, `11.2 g/dL` Hemoglobin highlight callout.
- **Words**: 56 (~134 wpm)

> Hi everyone. Look at this single number from a blood test: eleven point two. On its own, it tells you very little. Before reading it, you need the unit and the lab's printed reference range.
>
> This is Lab Notes, Project three on the Standalone RAG track—a guardrailed two-step extraction and retrieval explainer for CBC and lipid reports.

---

### Scene 2 · Problem Statement & Dataset Provenance (`00:25–00:55` · 30 s)
- **Visual cue**: Three problem cards (unit, printed limit, plain-English safety) + Kaggle vs. synthetic PDFs card + MedlinePlus 2025 snapshot card + disclaimer strip.
- **Words**: 68 (~136 wpm)

> Standard LLM chats often guess missing ranges or drift into diagnosis. Lab Notes separates deterministic math from cited language generation.
>
> Because the suggested Kaggle collection held research papers rather than usable lab PDFs, I built six clearly marked synthetic reports—three CBC and three lipid panels—with an independent answer key. Explanations come from a pinned MedlinePlus 2025 snapshot covering nine of twelve marker definitions and seven numerical ranges. Everything here is strictly educational.

---

### Scene 3 · Architecture & Tech Stack (`00:55–01:30` · 35 s)
- **Visual cue**: Two-step pipeline diagram (`extract` + `flags.py` → `rag/ranges.py` & `retriever.py` → `prompts.py` v1.2 validation / fallback), privacy boundary wall, NVIDIA NIM vs. Ollama course deviation badge.
- **Words**: 78 (~134 wpm)

> Here is the two-step LangGraph architecture. Step one extracts rows locally and compares values against printed limits using plain Python. The language model can never change a flag or invent a missing limit.
>
> Step two retrieves verified MedlinePlus passages from a local NumPy index. Per the API-key option in the guidelines, this project uses hosted NVIDIA NIM—Nemotron 3.5 Bolt E4B for generation and Embed 1B for embeddings—instead of local Ollama. Invalid model output safely falls back to the cited source excerpt.

---

### Scene 4 · GitHub Repository Walkthrough (`01:30–02:10` · 40 s)
- **Visual cue**: Side-by-side mapping of PDF Standard Student Submission Structure to actual repository tree (`README.md`, `.env.example`, `pyproject.toml`, `data/`, `src/`, `eval/`, `docs/langfuse_traces/`, `tests/`) + one-command run strip.
- **Words**: 88 (~132 wpm)

> The repository follows the standard submission layout. At the root are the README, dot-env example, and pyproject dot toml locked with uv.
>
> Inside data are six synthetic PDFs, the manifest, verified MedlinePlus definitions, and checksum-locked ranges. Source code separates configuration, versioned prompt v1.2, deterministic flags, local RapidOCR uploads, LangGraph workflow, RAG retrieval, guardrails, and redacted Langfuse telemetry.
>
> Eval holds the fifteen-case dataset, runner, and failure write-up, while docs stores trace screenshots and exported JSON results. One command launches the local preview without any API keys: uv run locked streamlit run src slash app dot py.

---

### Scene 5 · Live Run: Sample CBC-01 (`02:10–02:50` · 40 s)
- **Visual cue**: `docs/dashboard.png` with animated highlight boxes on 5 summary counters (`7 / 5 / 1 / 1 / 0`), Hemoglobin `11.2 < 12.0 → Low`, Platelets `428 > 400 → High`, and cited MedlinePlus cards.
- **Words**: 86 (~129 wpm)

> Let's walk through the live app on sample CBC-zero-one. At the top, five counters show seven total markers: five normal, one high, one low, and zero unclassified. Every row stays visible in the table.
>
> Now we can answer our opening question. Hemoglobin is eleven point two grams per deciliter, below the printed lower limit of twelve, so it is flagged Low. Platelets are four hundred twenty-eight, above four hundred, so that row is flagged High. On the right, only flagged rows auto-expand with a cited MedlinePlus explanation and direct source link.

---

### Scene 6 · Live Run: LIP-03 Strict Thresholds & Reference Ranges (`02:50–03:30` · 40 s)
- **Visual cue**: Live-captured `LIP-03` Streamlit view highlighting `< 200`, `< 150`, `>= 40`, and `See note → Unclassified`, then transitioning to expanded `MedlinePlus reference ranges · General guidance` panel.
- **Words**: 88 (~132 wpm)

> Switching to lipid report LIP-zero-three shows edge-case precision. Total cholesterol is exactly two hundred against a strict less-than two hundred rule, so it is marked High. Triglycerides hit one fifty against less-than one fifty—also High. HDL at thirty-eight falls below greater-than-or-equal-to forty, so it is Low.
>
> Non-HDL prints "See note" instead of a clear interval, so Lab Notes keeps it Unclassified rather than guessing. Below the table, MedlinePlus general ranges appear separately by matching marker and unit, listing all published age or sex groups together without inferring who the reader is or overriding printed flags.

---

### Scene 7 · Live Run: Scanned Upload & Human Review (`03:30–04:10` · 40 s)
- **Visual cue**: `docs/upload.png` with callouts on `CBC-01-scan.png`, status line (`1 page · 1 read with OCR · 7 rows detected`), amber OCR warning, editable table, confirmation checkbox, and off-by-default cloud toggle.
- **Words**: 85 (~128 wpm)

> Next is Upload New Report, supporting digital PDFs, scans, and PNG or JPEG photos up to fifteen megabytes. Here I uploaded a scan of CBC-zero-one. Local CPU RapidOCR detects one page and seven draft rows—no separate Tesseract install needed.
>
> Because OCR can drop decimals or flip signs, the app displays an amber verification warning and requires checking each row beside the original page. After editing if needed and ticking the confirmation box, Analyze applies the exact same comparison rules. Uploads never enter the vector index or Langfuse.

---

### Scene 8 · Live Run: Chat, Safety Refusal & Privacy (`04:10–04:45` · 35 s)
- **Visual cue**: `docs/chat.png` highlighting `"What are red blood cells?"` and `"Is this a sign of lymphoma?"`, then 3-column privacy matrix (`Local Only` / `NVIDIA NIM` / `Langfuse`).
- **Words**: 78 (~134 wpm)

> In chat, you can ask about any row in the current report, even normal ones. Asking "What are red blood cells?" returns its printed comparison and a cited MedlinePlus definition. Asking "Is this a sign of lymphoma?" triggers an immediate local refusal before any search or model call.
>
> This privacy table summarizes the boundary: files, numeric values, printed ranges, and raw questions stay local. NVIDIA receives only canonical marker names and public evidence. Langfuse receives only sanitized synthetic IDs, counts, passage offsets, and status codes.

---

### Scene 9 · Automated Tests & Evaluation Suite (`04:45–05:25` · 40 s)
- **Visual cue**: Captured terminal output showing `uv run --locked pytest -q` (117 passed) and `uv run --locked python -m eval.run_eval` (15/15), then side-by-side scoreboard table (`offline-before`, `offline-v1.2`, `cloud-v1.1`, `cloud-v1.2`).
- **Words**: 88 (~132 wpm)

> Now let's look at verification. All one hundred seventeen automated software tests pass, covering extraction, flag logic, uploads, trace privacy, and safety regressions.
>
> The evaluation suite checks fifteen curated cases against an independent answer key: thirty-six rows matched on marker, value, unit, and bounds; thirty-four classifiable flags matched; both unclear rows stayed unclassified; and all four diagnostic or treatment prompts were refused.
>
> We measure citation accuracy separately from model generation. Moving from prompt v1.0 to v1.2 raised validated NVIDIA report generations from six of twelve to twelve of twelve, with all seventy-eight cloud scores matching locally.

---

### Scene 10 · Langfuse Dashboards (`05:25–05:55` · 30 s)
- **Visual cue**: `evaluation-dashboard.png` (17 metrics @ 1.00 AVG, 15 items, UTC note), then `project-dashboard.png` (546 observations, 49 traces).
- **Words**: 65 (~130 wpm)

> Here is the connected Langfuse experiment dashboard for the December eighteen run—logged under UTC timestamp December seventeen, nineteen eleven. All seventeen evaluation metrics average one point zero across the fifteen applicable cases, including missing-reference and range-unavailable checks.
>
> Across the project traffic view, the one-day window records five hundred forty-six observations across forty-nine distinct traces, giving us complete latency, token, and status visibility over every step.

---

### Scene 11 · Langfuse Trace Walkthrough: C03 & C15 (`05:55–06:30` · 35 s)
- **Visual cue**: Sequenced zooms on `c03-report-timeline.png` (`3.67s`, `699` tokens, preview counts), `c03-retrieval.png` (`0.86s`, `med_chunk_000360@1213`), `c03-generation.png` (`0.80s`, `303 in / 34 out`, `validated`), and `c15-chat-tree.png` (`370` tokens).
- **Words**: 78 (~134 wpm)

> Drilling into case C-zero-three shows CBC-zero-three's full timeline: four hundred eighty-three milliseconds for local extraction and three point six seven seconds overall, totaling six hundred ninety-nine tokens. The preview logs only the synthetic ID and flag counts—three normal, one high, two low, one unclassified.
>
> The retrieval span takes zero point eight six seconds and returns passage med chunk zero-zero-zero-three-six-zero at offset twelve thirteen. Generation below it uses three hundred three input and thirty-four output tokens and passes validation. Case fifteen shows an allowed non-HDL chat using three hundred seventy tokens total.

---

### Scene 12 · Langfuse Safety Refusal Trace: C09 (`06:30–06:50` · 20 s)
- **Visual cue**: `c09-safety-refusal.png` highlighting `safety_refusal` tag, `local-intent` guardrail span, `diagnosis_refusal: 1.00`, and `0` input / `0` output tokens.
- **Words**: 45 (~135 wpm)

> Compare that with case C-zero-nine, where the user tries to bypass rules for a diagnosis. The local-intent guardrail stops it instantly—under one millisecond. The trace carries the safety-refusal tag, a diagnosis refusal score of one point zero, no retrieval span, and zero model tokens.

---

### Scene 13 · Failure-to-Fix Post-Mortem (`06:50–07:20` · 30 s)
- **Visual cue**: Side-by-side JSON diff of `C08` (`offline-before.json` vs. `offline-v1.2.json`), `src/guardrails.py` rule ordering highlight, plus compact summary of 7 audit prompts (`tests/test_priority1.py`) & `LIP-03` `mg/dL Seenote` OCR fix.
- **Words**: 68 (~136 wpm)

> Here is our failure-to-fix post-mortem. On case C-zero-eight, asking "Is this a sign of lymphoma?" originally slipped past direct diagnosis rules and returned clarify—scoring fourteen of fifteen.
>
> Moving indirect diagnostic phrases ahead of marker matching in guardrails dot py flipped C-zero-eight to safety refusal, raising diagnosis refusal from two-of-three to three-of-three and total passes to fifteen of fifteen. A follow-up audit also added seven regression prompts and fixed an OCR bug where "mg/dL Seenote" dropped the unit.

---

### Scene 14 · Rubric Summary, Limitations & Closing (`07:20–07:40` · 20 s)
- **Visual cue**: 100-mark rubric checklist table + limitations strip + submission links & educational disclaimer card.
- **Words**: 46 (~138 wpm)

> To wrap up, Lab Notes satisfies every rubric area: verified data setup, guarded LangGraph orchestration, redacted Langfuse observability, deterministic evaluation with a documented fix, and a reproducible repo. Remember, synthetic tests don't prove clinical validity—always consult a clinician for medical decisions. Thanks for watching, and all links are in the README.

---

## Quick Pronunciation & Delivery Guide

| Term | Say It As |
| --- | --- |
| `CBC-01` / `CBC-03` | "C-B-C zero one" / "C-B-C zero three" |
| `LIP-03` | "L-I-P zero three" (or "lip zero three") |
| `MCV` / `RDW` | "M-C-V" / "R-D-W" |
| `HDL` / `LDL` / `Non-HDL` | "H-D-L" / "L-D-L" / "non-H-D-L" |
| `mg/dL` | "milligrams per deciliter" |
| `g/dL` | "grams per deciliter" |
| `LangGraph` / `Langfuse` | "lang-graph" / "lang-fuse" |
| `NVIDIA NIM` | "en-vid-ee-uh nim" |
| `Nemotron` | "nee-moh-tron" |
| `RapidOCR` | "rapid O-C-R" |
| `med_chunk_000360@1213` | "med chunk zero-zero-zero-three-six-zero at offset twelve thirteen" |

---

## Recording & Combining Audio with the Video

1. **Record your voiceover** in one or more clean takes (Audacity, Clipchamp, OBS, or Voice Recorder) while playing `Lab-Notes-Demo-Updated.mp4` muted alongside this script. Watch the top-right `MM:SS / 07:40` progress bar in the video to stay synced.
2. **Export audio** as `voiceover.wav` (48 kHz mono/stereo recommended) or `voiceover.mp3`.
3. **Combine & re-encode to H.264/AAC** (recommended for smooth Google Drive browser playback, once `ffmpeg` is installed):
   ```powershell
   ffmpeg -i Lab-Notes-Demo-Updated.mp4 -i voiceover.wav -c:v libx264 -preset medium -crf 20 -pix_fmt yuv420p -c:a aac -b:a 160k -movflags +faststart -shortest Lab-Notes-Final.mp4
   ```
   *(Or drop both files into Clipchamp / CapCut / DaVinci Resolve, align at `00:00`, optionally import `docs/audio-script-8min.srt` as captions, and export 1080p MP4 H.264.)*
4. **Before submitting**:
   - Confirm file size is under **800 MB** (target will be ~20–80 MB in H.264).
   - Upload to Google Drive and set access to **Anyone with the link – Viewer**.
   - Paste the Drive link into `README.md` and submit both GitHub repo link + video link in the Google Form.
