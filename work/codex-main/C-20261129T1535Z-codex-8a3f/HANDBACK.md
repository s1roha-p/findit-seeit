# Lane C4 handback to Gemini MAIN

Lane C4 delivered the B-09 Mode 2 OCR evaluator and four independent test modules covering B-09 and B-11. Static audit is complete and the code is ready for lead integration.

## Deliverables

| File | Lines | Test functions | Expected cases |
|---|---:|---:|---:|
| `eval/eval_mode2_ocr.py` | 357 | 0 | 0 |
| `tests/eval/test_simulate.py` | 175 | 8 | 21 |
| `tests/eval/test_records.py` | 246 | 14 | 59 |
| `tests/eval/test_ocr.py` | 196 | 13 | 29 |
| `tests/eval/test_eval_mode2_ocr.py` | 336 | 11 | 19 |
| Total | 1,310 | 46 | 128 |

The CLI reads UTF-8 CSV manifests, verifies selected image hashes by default, decodes PNG/BMP fixtures via a Unicode-safe image path, evaluates the three CER arms, and optionally compares denoisers. It guards E2 split and hash requirements and saves an immutable result only by CLI opt-in. It emits file labels and CERs while keeping ground truth and OCR transcripts out of JSON.

## Runners and MAIN audit

Both were Codex `gpt-6.2-sol`, `reasoningEffort=medium`, `runtimeMode=full-access`, with shared isolation.

| Runner | T3 task ID | Output |
|---|---|---|
| C4-R1 | `node:delegated-task:command%3Amcp%3Af2837395-c80d-4d5d-986a-f0a04063caaf%3Adelegate-task%3AC-20261129T1535Z-codex-8a3f-R1` | Simulation, records and OCR tests |
| C4-R2 | `node:delegated-task:command%3Amcp%3Af2837395-c80d-4d5d-986a-f0a04063caaf%3Adelegate-task%3AC-20261129T1535Z-codex-8a3f-R2` | Mode 2 OCR evaluator and its tests |

C4 MAIN checked all five files line by line against the frozen interface and exclusions, including comments and docstrings. It captured first-call simulation bytes before repeat calls and limited the cross-call freshness check to array identity. It allowed numeric subclasses in the parameter check, preserved optional named CSV labels in loaded rows, and changed the evaluator test to identify arms by pixel markers without imposing a call order. Test fixtures use in-memory arrays or pytest temporary directories, including all record writes.

## Contract interpretations

- A size band with no rows is `None`. A populated band with undefined CERs keeps its actual `n` and null metrics.
- An explicit image base controls relative lookups. With no explicit base, the manifest's parent wins and the repository root is a fallback.
- The protocol's `data/manifests/split.csv` is the CLI default. It must contain `size_band` and `ground_truth` along with the other required columns.
- OCR's overlapping language clauses are exercised via the empty string. Non-string and whitespace-only inputs have no asserted exception or behavior. The missing-package test checks only the required error class and engine name.
- Per-photo label and CER field spellings, JSON order, error wording and exact revision fallback remain unconstrained by tests. The simulation disk check can detect persistent files in the isolated working directory.

## Verification and remaining work

- PowerShell byte scan found zero bytes outside printable ASCII plus LF in all five files. All five end in LF and have zero trailing whitespace. The expected case counts above are static.
- `git status --short --untracked-files=all` showed C4's files and the workboard change alongside the lead's declared integration lanes. The change log is marked STAGED as a coordination status. The code is uncommitted.
- C4 and its runners kept the blind-room boundary. The harness implementations and G1 runner briefs were outside the review. No real `work/results/` or `data/` writes were performed by C4, and it produced no evaluation record.
- Not run by C4: lead runs pytest at integration in conda `findsee`, then checks the standalone help entry point. Native Windows decoding, pytest collection and runtime behavior are pending that run. Real Traditional Chinese OCR and CER measurements await PaddleOCR and an appropriate manifest.
