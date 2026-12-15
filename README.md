# Lab Notes · Medical Lab Report & Reference Explainer

**Standalone RAG track · Project 3**

A Streamlit application for reading six **fictional** CBC and lipid reports. A reader can compare every value with its own printed limits, see cited explanations of flagged rows and ask about any marker in the current sample. This educational demonstration cannot diagnose, advise on treatment or process arbitrary patient uploads.

[10-minute narrated walkthrough](Lab-Notes-Demo.mp4) · [Transcript](docs/demo-script.md) · [Evaluation evidence](docs/langfuse_traces/offline.json) · [Failure and fix](eval/failure_case.md)

![Lab Notes showing a synthetic CBC, its complete results and two cited explanations](docs/dashboard.png)

## Run the local preview

Use [uv](https://docs.astral.sh/uv/) and Python 3.12. From the project directory, one command installs the locked environment and launches the app.

```powershell
uv run --locked streamlit run src/app.py
```

Open the local address in the terminal. Choose CBC-01, try “What are red blood cells?” and “Is this a sign of lymphoma?”, then select LIP-03 to inspect a strict threshold and an unclear range. Changing reports resets the chat.

**Local preview** uses checked passages directly and requires no credentials. It runs extraction, comparisons, the LangGraph workflow, source matching and chat safety checks. It makes no inference calls. **Connected mode** uses NVIDIA embeddings and generation. Langfuse Cloud requires separate project credentials. The checked-in results measure local behavior only.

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

See [data provenance and limitations](data/README.md). No OCR engine is required for the selected files. The parser rejects scans and unsupported layouts. It expects the four-column sample tables and checks each PDF against its manifest.

## Enable the hosted workflow

1. Copy `.env.example` to `.env` only if it does not exist. Keep it out of Git. Set `NVIDIA_API_KEY` locally. The proposed [Nemotron 3.5 Bolt E4B](https://build.nvidia.com/nvidia/nemotron-3.5-bolt-e4b/apireference) chat ID includes the documented staging prefix for direct calls. Verify access for your account. [Nemotron 3.5 Embed 1B](https://build.nvidia.com/nvidia/nemotron-3_5-embed-1b/apireference) uses passage and query modes. Both model IDs are configurable.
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

## Two-step workflow

| Stage | Behavior |
| --- | --- |
| 1 · Local extraction | `src/extraction.py` reads the table using pdfplumber. `src/flags.py` uses decimal comparisons, printed intervals and strict or inclusive operators. Missing and unclear bounds stay unclassified. |
| 2 · Retrieval and explanation | `src/workflow.py` runs the LangGraph steps. The hosted retriever uses normalized NumPy vectors and an exact marker filter. There is one reviewed excerpt per supported marker. Streamlit joins explanations with values locally. |
| Follow-up questions | `src/guardrails.py` recognizes common marker aliases, checks unsafe requests before retrieval and asks for clarification when a marker is ambiguous. Source gaps are distinct from refusals. |
| Observability | `src/telemetry.py` scopes the LangChain callback to retrieval, records stage durations, source IDs, model usage and anonymous session tags, and filters inputs and outputs. Local work uses zero model tokens. Unknown API usage remains unavailable. |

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

[Evaluation runner](eval/run_eval.py) · [Answer key](eval/dataset.json) · [Before](docs/langfuse_traces/offline-before.json) · [After](docs/langfuse_traces/offline.json) · [Local SDK spans](docs/langfuse_traces/sdk-local.json)

Citation tests check the expected dataset chunk and character offset. Human review is needed for generated meaning. The rule-based refusal check can miss unfamiliar wording or refuse a safe question. Passing a small fixed suite is not evidence of clinical validity. The sample limits are fictional. Do not use this demonstration to make medical decisions.

## Submission status

The video is a captioned walkthrough made from local app captures and recorded results, with a section explaining the connected verification steps. The Langfuse SDK trace uses a local in-memory exporter. Actual cloud dashboard proof, GitHub publication and a shared Drive video link remain pending. The local video link and [caption file](docs/captions.srt) are included for review.
