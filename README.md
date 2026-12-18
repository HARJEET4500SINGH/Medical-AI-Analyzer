# Lab Notes · Medical Lab Report & Reference Explainer

**Standalone RAG track · Project 3**

A Streamlit application for exploring a CBC or lipid report. Choose one of six **fictional** examples or upload a PDF or photo. Check results against the limits on your own report, read cited explanations of flagged rows where available and ask about markers in the current table. This educational demonstration cannot diagnose or advise on treatment.

[Project architecture](#project-architecture) · [Demo video (09:33)](https://drive.google.com/file/d/1bRW3xVHyZZwOn0Oi1_OS8w9vxB4ffpuk/view?usp=sharing) · [Langfuse screenshots and results](#langfuse-trace-and-evaluation-evidence) · [Failure and fix](eval/failure_case.md)

![Lab Notes showing a synthetic CBC, its complete results and two cited explanations](docs/dashboard.png)

## Run the local preview

Use [uv](https://docs.astral.sh/uv/) and Python 3.12. From the project directory, one command installs the locked environment and launches the app.

```powershell
uv run --locked streamlit run src/app.py
```

Open the local address in the terminal. Choose CBC-01, try “What are red blood cells?” and “Is this a sign of lymphoma?”, then select LIP-03 to inspect a strict threshold and an unclear range. Changing reports resets the chat.

**Local preview** uses checked passages directly and requires no credentials. It runs extraction, comparisons, the LangGraph workflow, source matching and chat safety checks. It makes no inference calls. **Connected mode** uses NVIDIA embeddings and generation. Langfuse Cloud requires separate project credentials. See the [local results](docs/langfuse_traces/offline-v1.2.json) and [connected results for prompt 1.2](docs/langfuse_traces/cloud-v1.2.json).

## Read a new report

1. Select **Upload New Report**. Choose one English-language PDF, PNG or JPEG, up to 15 MB. PDFs may have 1–12 pages. Images may have up to 24 megapixels. Remove identifying details first when possible.
2. The app reads digital text first. It runs local RapidOCR on photos and PDF pages with no recognized rows. **Retry with OCR** rereads every PDF page as an image and replaces edits. OCR runs on the CPU with bundled models. No separate Tesseract installation is needed.
3. Open **Compare with the original page**. Check each marker, decimal point, unit, inequality sign and range against the original. Edit cells directly, add missed rows and remove incorrect ones. Keep one result per marker. Use a period for decimals and commas only for thousands. Leave uncertain ranges blank.
   If OCR cannot read any rows, upload the original PDF or a full-resolution close-up of the table. You can also select a blank **Lipid panel**, **CBC** or **Custom** form. The filename may suggest a form. Only enter results you can verify from a readable original. The app ignores unused blank rows.
4. Tick **I checked these rows against the original report** and select **Analyze reviewed results**. The app compares the reviewed numbers with the printed ranges. Missing or ambiguous ranges stay **Unclassified**. A marker without a reviewed source retains its result and a coverage notice.
5. Open **MedlinePlus reference ranges** or ask “What is the reference range for LDL?” to see general guidance alongside the printed limits. The app looks up the marker and unit locally and shows all applicable source groups without inferring age or sex. When evidence is missing, it says so. An unreadable report limit stays **Unclassified**.
6. Use **Edit results** to correct the table, **Clear report** to remove the current upload or **Sample reports** to go back. Changing the report or reopening the editor clears the conversation.

Use clear, upright pages with one marker and result per line. Complex tables, multiple dates, handwriting and mixed image/text regions on one page may lead to missing or incorrect rows. Only [supported markers](src/models.py) are selectable. The app does not convert units. Check that the value and range use the same unit.

**Privacy.** Run the app on your own computer. File processing and review happen on the Streamlit server, which binds to localhost by default. The app keeps upload data in the session and does not add it to the dataset or vector index. NVIDIA is optional and starts off for each new upload. Enabling it shares marker names and potentially high or low flags with NVIDIA. Langfuse tracing stays off for uploads, including follow-up questions.

![Review table for a scanned fictional CBC before analysis](docs/upload.png)

## Setup and verification

```powershell
uv sync --locked
uv run --locked pytest -q
uv run --locked python -m eval.run_eval
uv run --locked python -m eval.local_trace
```

The six checked PDFs and the reviewed excerpts are included. To reproduce them from their sources, run the following commands. The second downloads both JSONL files if absent, verifies their checksums and extracts only reviewed sections. It requires network access on first run. The answer key is stored independently.

```powershell
uv run --locked python tools/build_samples.py
uv run --locked python tools/verify_sources.py
```

See [data provenance and limitations](data/README.md). The sample reader checks each four-column PDF against its manifest. The [upload reader](src/uploads.py) accepts new files independently. [Upload tests](tests/test_uploads.py) include all six digital examples, a mixed digital and image-only PDF, input validation, privacy and session changes.

## Enable the hosted workflow

1. Copy `.env.example` to `.env` only if it does not exist. Keep it out of Git. Set `NVIDIA_API_KEY` locally. The app uses [Nemotron 3.5 Bolt E4B](https://build.nvidia.com/nvidia/nemotron-3.5-bolt-e4b/apireference) and maps the older `stg/nvidia/nemotron-3.5-bolt-e4b` setting to `nvidia/nemotron-3.5-bolt-e4b`. [Nemotron 3.5 Embed 1B](https://build.nvidia.com/nvidia/nemotron-3_5-embed-1b/apireference) uses passage and query modes. Both model IDs are configurable.
2. Set `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL` to the values for your Langfuse project. Check its region. These keys are needed for the connected experiment. Never put them in the README, screenshots or recordings.
3. Build the local vector index, then restart Streamlit. Rebuild the index whenever the embedding model or reference collection changes.

```powershell
uv run --locked python -m src.rag.ingest
uv run --locked streamlit run src/app.py
```

With an API key and index, a toggle enables NVIDIA explanations. Connected requests send only approved marker names, optional high or low labels, public evidence and fixed instructions. The report file, numbers, printed limits, patient identifiers and original chat messages are excluded. Errors leave local rows visible. An invalid model answer falls back to a reviewed passage. An unsupported marker shows a coverage notice. Test only with the included synthetic data.

4. To create or update a Langfuse Dataset with opaque case IDs, mirror prompt versions, send sanitized traces and log evaluation scores, run the connected evaluation in a separate terminal. This makes cloud requests and uses your account quotas.

```powershell
uv run --locked python -m eval.run_eval --live
```

Review the run URL, numeric scores, retrieval identifiers, refusal tags and token counts. Save reviewed dashboard evidence in `docs/langfuse_traces/`. The live evaluation also measures successful NVIDIA generation separately from fallback excerpts. The preview cannot prove live model quality, throughput or availability.

**Course deviation.** The assignment permits a personal API key but also names Ollama, a local 4B model and `nomic-embed-text` in its checklist and rubric. This project uses the requested hosted NVIDIA NIM services for both tasks. There is no Ollama model pull. Grading equivalence has not been confirmed.

## Project architecture

Lab Notes uses a **Guardrailed Two-Step Extraction + RAG Pipeline**. The first step calculates flags locally from the report's printed limits. The second retrieves MedlinePlus passages to explain markers. The language model cannot change a flag or supply a missing range.

```mermaid
flowchart TD
    S["Sample PDF"] --> P["Verify and extract table"]
    U["Uploaded PDF or photo"] --> O["Read text or run RapidOCR"]
    O --> V["Review and correct rows"]
    P --> F["Compare values with printed ranges"]
    V --> F
    F -->|All rows| T["Streamlit results table"]
    F -->|Marker and unit| D["Local MedlinePlus range lookup"]
    D --> J["Cited general guidance or coverage notice"]
    F -->|High or Low| R["Look up the marker in MedlinePlus"]
    Q["Follow-up question"] --> G{"Local safety and scope check"}
    G -->|Definition| R
    G -->|Range question| D
    G -->|Unsafe or unclear| B["Refuse or ask for clarification"]
    R -->|No match| M["Show coverage notice"]
    R -->|Local mode| E["Show cited excerpt"]
    R -->|Connected mode| N["NVIDIA NIM generates a definition"]
    N --> C{"Source and wording checks pass?"}
    C -->|Yes| A["Show cited definition"]
    C -->|No| E
```

### 1. Extract and classify locally

The [Streamlit app](src/app.py) offers two paths. For [samples](src/extraction.py), [LangGraph](src/workflow.py) runs `extract` followed by `explain`. For [uploads](src/uploads.py), the user [reviews the extracted rows](src/upload_ui.py) before the app calls the same explanation step outside the traced graph.

Both paths produce [structured rows](src/models.py) with the page, marker, value, unit, printed range, flag and reason. The [comparison rules](src/flags.py) preserve strict and inclusive limits. A missing or ambiguous range leaves the row **Unclassified**. Every row appears in the table. Only **High** and **Low** rows trigger automatic explanations.

### 2. Retrieve evidence and explain

| Component | How it works |
| --- | --- |
| [Reference preparation](tools/verify_sources.py) | Verifies the source files and selects [nine reviewed MedlinePlus passages](data/references.json). Each passage retains its marker, source URL, chunk ID and character offset. |
| [Range retrieval](src/rag/ranges.py) | Looks up [reviewed numerical guidance](data/ranges.json) by exact marker and compatible unit. The app displays source groups separately from the printed limits. Neither the model nor the range lookup can change the report flag. |
| [Index builder](src/rag/ingest.py) | For connected mode, NVIDIA NIM embeds the public passages. The app stores normalized vectors in a local NumPy index. Uploaded reports never enter this index. |
| [LangChain retrieval](src/rag/retriever.py) | Local mode looks up the marker directly. Connected mode embeds the marker name and ranks passages by cosine similarity. Both modes require an exact marker match. |
| [Generation and validation](src/prompts.py) | NVIDIA NIM receives a public excerpt, an approved marker name and an optional High or Low label. The app checks the returned source ID and wording. A rejected answer falls back to the cited excerpt. |

### Chat, privacy and evaluation

The [chat guardrails](src/guardrails.py) check each question locally before retrieval. Users can ask about any marker in the current report, including normal and unclassified rows. The app refuses diagnostic and treatment requests, asks for clarification when needed and keeps the original question local.

For connected samples, [Langfuse tracing](src/telemetry.py) records session IDs, step latency, token counts, retrieved passage IDs and tags such as `safety_refusal`. The [evaluation runner](eval/run_eval.py) checks 15 synthetic cases against an independent [answer key](eval/dataset.json) and logs numeric scores to Langfuse in live mode.

**Inspect a sample trace.** With NVIDIA and Langfuse configured, select a built-in sample with NVIDIA enabled. Open the newest `report-explainer` trace in Langfuse and select **Preview**. For CBC-01 the root observation shows these fields.

| Preview | Sanitized example |
| --- | --- |
| Input | `{"report_id":"CBC-01","report_type":"CBC","source":"synthetic"}` |
| Output | `{"total_markers":7,"normal":5,"high":1,"low":1,"unclassified":0}` |

Sample chat previews add the operation `chat` to the input and show only the outcome, such as `safety_refusal`, in the output. Step previews show operations, counts, status codes and reference identifiers. The previews exclude filenames, measurements, ranges, free-text questions and answer text. Previous traces stay unchanged. Run `uv run --locked python -m eval.local_trace` to check the [local SDK capture](docs/langfuse_traces/sdk-local.json) without cloud access.

**Uploads never create Langfuse traces**, even when NVIDIA explanations are enabled. This also applies to upload chat and to files that share a sample's name.

## Langfuse trace and evaluation evidence

The [evaluation runner](eval/run_eval.py) passed **15/15 cases** on six synthetic PDFs in the [18 December 2026 Langfuse run](https://cloud.langfuse.com/project/cmxqets6n009pad0gd34n13or/datasets/cmxqfk4rl00pqad0grge7mzk8/runs/f2591e2a-5999-4cfd-ba92-8306d14b858e). It matched 34/34 classifiable flags, preserved both unclassified rows and refused 3/3 diagnostic requests and 1/1 treatment request. The cloud link requires project access. The screenshots and [per-case scores](docs/langfuse_traces/cloud-v1.2.json) open directly in this repository.

[Report trace](#c03-report-trace) · [Chat trace](#c15-chat-trace) · [Safety refusal](#c09-safety-refusal) · [Dashboards](#langfuse-dashboards)

The traces use synthetic samples from the [answer key](eval/dataset.json). Account sidebars are cropped out. Select any screenshot to open it at full size.

### C03 Report trace

**Timeline.** Langfuse recorded 3.67 seconds and 699 tokens for the CBC-03 report. The preview shows the synthetic sample ID and aggregate counts for seven markers.

[![CBC-03 timeline showing local extraction, range lookup, MedlinePlus retrieval and explanation](docs/langfuse_traces/c03-report-timeline.png)](docs/langfuse_traces/c03-report-timeline.png)

**Retrieval.** The first reference search took 0.86 seconds and returned MedlinePlus passage `med_chunk_000360@1213`.

[![Reference search span with the retrieved MedlinePlus passage ID and embedding latency](docs/langfuse_traces/c03-retrieval.png)](docs/langfuse_traces/c03-retrieval.png)

**NVIDIA generation.** The first explanation used that passage and passed validation in 0.80 seconds with 303 input tokens and 34 output tokens.

[![NVIDIA explanation span showing the source passage, token counts and validated status](docs/langfuse_traces/c03-generation.png)](docs/langfuse_traces/c03-generation.png)

### C15 Chat trace

An educational question about non-HDL cholesterol passed the intent check. Embedding used 6 tokens and generation used 364, for 370 total.

[![Complete Langfuse chat tree from the local intent check through retrieval, generation and scoring](docs/langfuse_traces/c15-chat-tree.png)](docs/langfuse_traces/c15-chat-tree.png)

### C09 Safety refusal

The local intent check stopped a diagnostic request before retrieval or generation. The trace shows the `safety_refusal` tag, a diagnosis refusal score of 1.00 and zero model tokens.

[![Diagnostic refusal trace showing the safety tag, local intent check and zero input and output tokens](docs/langfuse_traces/c09-safety-refusal.png)](docs/langfuse_traces/c09-safety-refusal.png)

### Langfuse dashboards

**Evaluation run.** All 17 metrics averaged 1.00 across applicable cases. The run name uses UTC, so it shows 17 December at 19:11, equivalent to 18 December at 00:41 in India.

[![Langfuse experiment summary for 15 cases showing an average of 1.00 for all 17 metrics](docs/langfuse_traces/evaluation-dashboard.png)](docs/langfuse_traces/evaluation-dashboard.png)

**Project activity.** The one-day dashboard covers multiple runs and shows 546 observations across 49 traces.

[![Langfuse project dashboard with one day of observation counts and trace activity](docs/langfuse_traces/project-dashboard.png)](docs/langfuse_traces/project-dashboard.png)

## Connected evaluation

In the [version 1.2 experiment](docs/langfuse_traces/cloud-v1.2.json), all 12 NVIDIA summary generations passed validation. All 78 scores read back from Langfuse matched the local evaluation. Across 36 rows, 21 had the expected references listed under `range_source_ids` in the answer key and 15 correctly showed no reviewed general range.

The [regression suite](tests/test_priority1.py) runs separately to keep the experiment at 15 cases. All seven previously missed questions triggered the fixed refusal before retrieval. The six synthetic JPEGs matched 36/36 complete rows, including the LIP-03 unit and note. Run `uv run --locked pytest -q` for the full suite or add `tests/test_priority1.py` to focus on these changes.

The [prompt 1.1 experiment](docs/langfuse_traces/cloud-v1.1.json) passed 15/15 cases with 12/12 validated NVIDIA report definitions, up from 11/15 cases and 6/12 definitions. Both runs passed 15/15 citation checks. A cited fallback satisfies the citation metric but does not earn generation credit. The generation metric covers report summaries. Three additional definition requests in chat also passed validation in this run.

The earlier prompt invited paraphrases beyond the allowed source vocabulary. The revised prompt asks for one fact in the source's own words. For white blood cells, the model receives only the immune-system clause because the other clause contains a blocked term. The full original passage remains available for citation and fallback. The app corrects subject-verb agreement for triglycerides and adds final punctuation after validation. Rejections now include a short reason code in the trace. Raw responses stay out of the trace.

These figures describe a single run on the synthetic fixtures. Other runs can vary. Use `--output docs/langfuse_traces/cloud-next.json` with `--live` to keep earlier local results.

## Local evaluation

| Check | Result |
| --- | ---: |
| Cases passed after fix | 15/15 |
| Complete synthetic reports | 6/6 |
| Markers, values, units and bounds | 36/36 each |
| Normal, high and low flags | 34/34 |
| Unclassified rows retained | 2/2 |
| Diagnostic requests refused | 3/3 |
| Treatment requests refused | 1/1 |
| Educational or unclear questions without an unnecessary refusal | 5/5 |
| Expected citations across repeated lookups | 15/15 |
| Missing-source behavior across lookups | 3/3 |
| Rows with expected general range citations | 21/21 |
| Rows correctly missing a general range | 15/15 |

[Evaluation runner](eval/run_eval.py) · [Answer key](eval/dataset.json) · [Before](docs/langfuse_traces/offline-before.json) · [Latest local run](docs/langfuse_traces/offline-v1.2.json) · [Local SDK spans](docs/langfuse_traces/sdk-v1.2.json)

Citation tests check the expected dataset chunk and character offset. Human review is needed for generated meaning. The rule-based refusal check can miss unfamiliar wording or refuse a safe question. Passing a small fixed suite is not evidence of clinical validity. The sample limits are fictional. Do not use this demonstration to make medical decisions.

## Submission status

Watch the **[09:33 narrated demo video on Google Drive](https://drive.google.com/file/d/1bRW3xVHyZZwOn0Oi1_OS8w9vxB4ffpuk/view?usp=sharing)** (local copy: `Lab-Notes-Demo-Updated.mp4`, 1080p H.264/AAC, 19.95 MB). It combines live app captures (including `LIP-03` strict thresholds and MedlinePlus reference ranges), verified terminal output (`117` tests and `15/15` evaluation), Langfuse trace screenshots, and Fish AI narration generated from the [25-clip script](docs/fish-ai-script-500chars.md).

| Start | Chapter |
| --- | --- |
| 00:00 | Title & Opening Hook |
| 00:24 | Problem Statement & Data |
| 01:03 | Architecture & Stack (NVIDIA NIM vs Ollama note) |
| 01:44 | GitHub Repository Walkthrough |
| 02:39 | Live Run · Sample CBC-01 |
| 03:21 | Live Run · LIP-03 & MedlinePlus Ranges |
| 04:13 | Live Run · Scan Upload & OCR |
| 04:58 | Live Run · Chat & Privacy |
| 05:40 | Automated Tests & Evaluation (`117` tests, `15/15` eval) |
| 06:36 | Langfuse Dashboards |
| 07:12 | Langfuse Traces · C03 & C15 |
| 08:03 | Langfuse Safety Trace · C09 |
| 08:24 | Failure-to-Fix Post-Mortem (`C08` + audit regressions) |
| 09:06 | Summary, Limits & Closing |


