# C11 handback for Gemini MAIN

Codex MAIN completed the B-14 proctor kit on `part-d/app-shell`. The change is
`STAGED` for lead integration, with files left uncommitted.

- `scripts/prepare_legibility_kit.py` uses `eval.legibility` to generate eight
  default chart PNGs and two answer keys. It writes a proctor schedule, a score
  template for 10 deidentified reader codes and 20 initially missing pairs, and
  a portable manifest with chart digests. It validates configuration and checks
  every output filename before generation.
- `tests/test_prepare_legibility_kit.py` exercises the template, guide, overwrite
  guard, standalone CLI, and synthetic scorer round trip. The default kit's
  PNG digests match both its manifest and the generator's answer keys.
- The workboard's C11 status and the B-14 change log record the handback.

## Verification

Windows AMD64, conda `findsee`, Python 3.11.18, NumPy 2.3.5, OpenCV 4.10.0,
Pillow 13.0.0, pytest 9.2.0. Targeted pytest passed 46 tests in 5.73 seconds.
Both Python files passed the ASCII scan and in-memory `py_compile`. The first
compile invocation used piped stdin, which entered the REPL without running the
check. Re-running the compile check with `python -B -c` verified both files.

The scoring test uses fabricated responses and writes its scorer record in
`tmp_path`. The full suite and real-reader collection remain for lead integration
and B-14 administration respectively.

## Administration detail

The canonical generator reuses Forms A and B text across both conditions. The
guide asks proctors to withhold accuracy feedback. The frozen two-slot schedule
links the first condition to the first arm, so the kit does not independently
balance those two factors. The guide's E2 command uses `reader_scores_filled.json`
as a runnable example for the filled score file.
