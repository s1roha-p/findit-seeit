# 2026-12-12_18-05_part-a-mode1-rescue-on-in-app — CLIP rescue on by default in the web app (user decision)

- **Status:** DONE
- **Agent / part:** claude (lead `A-20261212T1526Z-claude-08d5`) / A (two lines and one option in D's `app/main.py`)
- **Backlog id:** B-01; user decision 2026-12-12: "Turn rescue on" for member demos (temporary until dev photos)
- **Commit(s):** see `git log -- tests/app/test_mode1_rescue_flag.py`
- **Baseline:** `792b623` (rescue as an option, off)

## Files
- `src/findsee/mode1/detect.py` — `Detector(rescue=True)` builds `ClipRescue(self.items)` after the model (and
  any first-start download) is ready; `False`/`None` mean off. Keeps tests that replace `Detector` model-free.
- `src/findsee/app/main.py` — `--mode1-rescue {on,off}`, default `on`; passed as `Detector(download_weights=True,
  rescue=...)`; the effective value is printed (`Mode 1 CLIP rescue on`).
- `tests/app/test_mode1_rescue_flag.py` — default/on/off reach the detector and are printed; `rescue=True` builds
  a `ClipRescue` (fake classifier). 4 tests.
- `README.md`, `README.zh-TW.md` — the option, its cost and the way back.

## Evidence
| what | before | after | record ids | tier | split, n |
|---|---|---|---|---|---|
| app startup `main(["--no-launch"])` (real weights, scratch store in the OS temp folder), then `index_photo(phone_08.jpg)` | glasses missed (`20261212T164346Z_A_mode1-lastseen-model-web`) | phone 0.70 and reading glasses 1.00 indexed | this log | E0 | 1 public photo |
| E0 detection numbers behind the decision | see `change_log/2026-12-12_17-55_part-a-mode1-clip-rescue.md` | | `172435Z`, `172458Z` | E0 | web 9, synthetic 3 |
| `tests/mode1`, `tests/app`, Mode 1 detection eval tests, `FINDSEE_TEST_WORLD=1` | 317 | 321 passed | this log | E0 | fakes + real weights |

## Interfaces touched
New CLI option `--mode1-rescue` (default on); `Detector(rescue=...)` also accepts a bool.

## Rollback
`--mode1-rescue off` at run time, or revert the commit.

## Platform coverage
Windows 10, conda `findsee`, CPU. macOS / Linux untested.

## Notes / follow-ups
- Members did not say which items were hard; probe those once the team's dev photos exist (B-01 E1, with
  `--verify none` vs `rescue` as the one-change comparison).
- The end-to-end check created a scratch store under the OS temp folder (`findsee_e2e_*`), outside the
  repository; it holds one copy of a public web photo and its SQLite index.
