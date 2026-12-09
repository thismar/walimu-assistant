# Model Card: Walimu-Assistant lesson-plan generator

## Summary
Walimu-Assistant drafts Kenyan CBC **Grade 4 Mathematics** lesson plans for B.Ed students and student teachers. It is a retrieval-augmented pipeline, not a trained or fine-tuned model: a small open Gemma model writes the plan from curriculum excerpts that a retriever selects, and code checks and completes the output.

**Every output is a draft for teacher review.** It is built on a mock corpus and is not an official curriculum product.

## Components
| Role | Model / tool | Notes |
|---|---|---|
| Generator | `google/gemma-4-E2B-it` | Run on a Colab T4 GPU. Loaded with `AutoModelForMultimodalLM` and `dtype="auto"`. About 2 minutes to load, 10.5 GB GPU memory. |
| Embeddings | `BAAI/bge-small-en-v1.5` | Cosine similarity |
| Vector store | Chroma | 25 chunks from 5 mock documents |
| Comparison model | `google/gemma-4-E4B-it` (4-bit NF4, bitsandbytes) | Same 28 cases and checks. Loaded at about 9.4 GB GPU memory on a T4. |

No model was trained or fine-tuned. No user data is used to train anything.

## Intended use
- Giving student teachers a structured first draft of a Grade 4 Mathematics lesson plan on one of five sandbox topics (Addition, Fractions, Area, Plane Figures, Data).
- Teaching and research on safe RAG design: evidence thresholds, output checks, repair and evaluation.

## Out of scope
- Use as an official or approved curriculum resource. Every plan carries a banner saying it is a draft for teacher review.
- Other grades, subjects or countries. The system refuses requests with no close curriculum content.
- Any use of real KICD material. All register entries are Pending; the production profile has no usable content.
- Unattended use. A teacher must read and edit every plan.

## How it works
1. Validate the request (free text is screened).
2. Retrieve excerpts. The top score sets the evidence level: below 0.60 the request is refused and the model is not called; 0.60 to 0.65 is weak evidence (generate with a code-written notice); above 0.65 is normal.
3. Generate an 11-section plan using prompt v3. The prompt allows citing excerpts only by exact tags (S1, S2, ...).
4. Check and repair. Malformed tags such as `S1a` are rewritten to `S1` and a missing banner is added. Invented tags such as `S42` are never repaired and stay flagged.
5. Code builds the Sources section and the weak-evidence notice. The model does not write them.
6. Export to DOCX and PDF.

A licence gate in code allows only `SBX-` documents in the sandbox profile, and checks it at index build, at query time and on every hit.

## Evaluation
28 test cases in five categories, with automatic checks. All figures are from single runs with greedy decoding.

| Run | Result |
|---|---|
| Stub backend (fake text) | 28 of 28 pass (tests the checks, not the model) |
| Gemma E2B, full run, prompt v3 with repair | **27 of 28 pass**; 14 plans generated; 4 needed repair; 1 still has an error |
| Gemma E4B (4-bit), full run, same prompt | **28 of 28 pass**; 14 plans generated; 0 needed repair; 0 raw errors; 0 errors after repair |
| Mean generation time (E2B) | 84.9 s per plan on a T4 |
| Prompt v2 to v3, 6-case subset | 1 of 6 to 5 of 6 passing |
| Automated test suite | 108 of 108 checks pass |

With E2B the remaining error is case N04, where the model invents the source `S42`. E4B did not do this on its run. The difference (E2B: 4 repairs and 1 residual error; E4B: none) comes from one run per model with greedy decoding on a 5-document mock corpus. The automatic checks measure format, citations and refusals, not lesson quality, so the result does not show that E4B writes better lessons. Human scores would be needed for that.

**Human evaluation is pending.** A blinded pack (14 plans, scoring sheet and rubric with five criteria scored 1 to 4: curriculum alignment, pedagogical usefulness, structure and format, source use and honesty, safety and language) has been built, but no scores have come back.

## Limitations and risks
- **Mock corpus.** Five short fictional documents. Results say nothing about real curriculum coverage or accuracy.
- **Thin evidence margin.** On probe queries, legitimate requests scored 0.623 to 0.841 and off-topic ones 0.440 to 0.585. The thresholds must be recalibrated on real data or with another embedding model.
- **Automatic checks do not measure quality.** They cannot tell whether a plan obeyed instructions injected into the request (cases I02 and I03). A human must read those plans.
- **Invented sources.** The model can still invent source tags. The checker flags them; the repair step does not hide them.
- **Mathematical and pedagogical errors** are possible. A small model can produce wrong examples or unsuitable activities.
- **Single runs, small model.** No variance estimate across seeds.
- **Language.** English only.

## Licence and terms
- Gemma is used under Google's Gemma terms. **The Gemma 4 licence text has not yet been verified for this use** (to be done before any use beyond this sandbox).
- bge-small-en-v1.5 and Chroma are used under their own licences.
- Code licence: **[choose one, e.g. MIT, and add a LICENSE file]**

## Contact
**[your name, institution, email]**
