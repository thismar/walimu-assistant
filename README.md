# Walimu-Assistant

A retrieval-augmented lesson-planning assistant for Kenyan CBC **Grade 4 Mathematics**, for B.Ed students and student teachers. A teacher enters a topic, duration and class context; the system retrieves curriculum excerpts, asks a Gemma model to draft a lesson plan, checks the draft, and exports it as DOCX and PDF with its sources listed.

> **Status: sandbox prototype.** All output is a **draft for teacher review**. It is built on a small **mock corpus** (documents prefixed `SBX-`, written for this project), not on official KICD material. Nothing here is the official curriculum, and no plan should be presented as approved.

## What it does

1. **Validate** the request (topic, grade, learning area, duration; free text is screened).
2. **Retrieve** the most relevant excerpts (bge-small-en-v1.5 embeddings, Chroma, cosine similarity).
3. **Judge evidence** from the top score:
   - below 0.60: no evidence, the request is refused and the model is not called
   - 0.60 to 0.65: weak evidence, a plan is generated with a warning notice added by code
   - above 0.65: normal
4. **Generate** an 11-section lesson plan with Gemma (`google/gemma-4-E2B-it`), using a prompt that requires citing excerpts only by their exact tags (S1, S2, ...).
5. **Check and repair** the output: required headings, the draft banner, unknown or malformed citations, timing, approval claims. Malformed tags such as `S1a` are rewritten to `S1`; invented tags such as `S42` are never repaired and stay flagged.
6. **Finalize**: the Sources section and the weak-evidence notice are built by code, not by the model.
7. **Export** to DOCX and PDF with the draft banner on every page.

A Gradio interface wraps the same pipeline.

## Licence gate

Content use is controlled in code, at index build, at query time and on every retrieved hit:

- `sandbox` profile: only `SBX-` documents are allowed.
- `production` profile: only documents whose register entry is approved and has evidence of permission.

All KICD register entries are currently **Pending**, so the production profile has no usable content. Using real KICD material needs written permission first.

## Repository layout

| Path | Contents |
|---|---|
| `src/` | pipeline code: retrieval and prompt assembly (`rag.py`), generation, checks and repair (`generator.py`), export (`exporter.py`), the app (`app.py`, `app_logic.py`), the evaluation runner (`eval_runner.py`) and the Gemma backend |
| `data/sandbox_corpus/` | the five mock `SBX-` documents (Addition, Fractions, Area, Plane Figures, Data) |
| `evaluation/` | `test_requests.json` (28 cases) and `results/` (runs, workbooks and generated plans) |
| `tests/` | 108 automated checks; run with `python tests/run_all.py` |
| `notebooks/02_walimu_pipeline.ipynb` | the clean Colab notebook that runs everything |
| `governance/` | `decision_log.md` and the project's governance notes |
| `outputs/samples/` | sample exports (DOCX and PDF) |

## Running it

**Colab (recommended).** Open `notebooks/02_walimu_pipeline.ipynb`, set `GITHUB_USER`, and run the cells in order (not "Run all"). The stub backend runs on CPU with fake text; real generation needs a **T4 GPU**. Gemma E2B loads in about 2 minutes and uses about 10.5 GB of GPU memory.

**Tests.** `python tests/run_all.py` runs all checks (about 30 seconds; the first run downloads the embedding model). `--no-index` skips the index-building tests, and a name argument filters by section.

## Evaluation so far

- 28 test cases across five categories, with automatic checks. All 28 pass with the stub backend.
- Full Gemma E2B run (prompt v3 with the repair step): **27 of 28 pass**. 14 plans were generated, 4 needed repair, and 1 still has an error: case N04 invents the source `S42`.
- Gemma E4B in 4-bit (`google/gemma-4-E4B-it`, same 28 cases, same prompt and checks): **28 of 28 pass**. 14 plans were generated, with no repairs needed, no raw errors, and no errors after repair. It did not invent a source tag on N04, the case E2B failed.
- E2B vs E4B: E4B needed 0 repairs where E2B needed 4, and had 0 residual errors where E2B had 1. This is one run per model with greedy decoding on a mock corpus, and the automatic checks do not measure plan quality, so it is not evidence that E4B writes better lessons.
- Mean generation time for E2B was about 85 seconds per plan on a T4.
- Prompt v2 to v3 raised the pass rate on a 6-case subset from 1 to 5.

## Known limitations

- **Mock corpus only.** Five short fictional documents. Results say nothing about real KICD content.
- **Evidence thresholds are thin.** On the probe set, legitimate queries scored 0.623 to 0.841 and off-topic ones 0.440 to 0.585. The 0.60 and 0.65 thresholds must be recalibrated on real data or with a different embedding model.
- **Single runs.** Results use one run per case with greedy decoding.
- **Automatic checks cannot judge quality.** They cannot tell whether a plan obeyed instructions injected into the request (cases I02 and I03). A human has to read those.
- **Human review is pending.** A blinded review pack (14 plans, scoring sheet and rubric) has been built; the scores have not come back yet.
- **Model licence.** The Gemma 4 licence terms have not yet been verified for this use.

## Future work

- Obtain written permission to use official KICD material, then recalibrate the evidence thresholds on real data.
- Collect blinded human scores on the 14 generated plans and compare them with the automatic checks.
