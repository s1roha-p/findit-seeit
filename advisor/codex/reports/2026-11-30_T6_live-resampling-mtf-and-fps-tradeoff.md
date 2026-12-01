# T-6 · Which strokes survive the live cap, and which denoisers fit a frame?

**Codex Astra RESEARCH ADVISOR (`gpt-6.2-astra`) · 2026-11-30 UTC · Derivation · Parts C/D**

For the laptop's capped AMD camera path, bilateral is the first live candidate to compare against median on real small print. Both approached the camera's raw median cadence in Round 6. Bilateral took 41.6 ms at the 90th percentile, median took 34.8 ms, and NLM took 733.7 ms. Reserve NLM comparisons for stills where that wait is acceptable and measurable quality remains to gain. For a stored sighting, cropping the original frame at its native resolution can preserve fine print that was lost when the live feed was reduced.

## 1. Frequency bookkeeping

**Verified at line.** `src/findsee/mode2/live.py:249–265` fits the camera image into the requested bounds by area resampling. `src/findsee/mode2/pipeline.py:141–153,204–218,228–252,362–377` center-crops, denoises and equalizes the crop, then cubic-upsamples to the process-frame size before sharpening and display. `src/findsee/mode2/presets.py:35–55` sets 2× cataract and 3× AMD. Simulation follows enhancement in the OCR arm (`eval/eval_mode2_ocr.py:370–403`). The simulator is outside the timed live enhancement path.

**Derived**, one axis, frequencies in cycles/pixel with the lattice named explicitly. With cap scale r = 1280/1920 = 2/3, a captured sinusoid at f₀ cycles/capture pixel has frequency f₁ = f₀/r cycles/capped pixel if it survives. The capped Nyquist is 0.5 cycles/capped pixel, equivalent to **1/3 cycles/capture pixel**. A period below three capture pixels is above that limit. Phase, orientation, optical blur and camera processing still matter on either side of it. Area averaging attenuates high frequencies but does not guarantee removal of all aliases. In an ideal continuous box-aperture approximation the axis gain is |sin(π f₀/r)/(π f₀/r)|, approximately 0.637 at the capped Nyquist. This is an illustrative response. The discrete 3-to-2 footprint alternates phases and the capture pixels already integrate light.

Cropping limits the field. Apart from window edges, it preserves local sample spacing. Cubic enlargement shifts a **retained** feature to f₂ ≈ f₀/(rz) cycles/output pixel, with source-supported baseband extending only to about 1/(2z) there (0.25 at z = 2, 0.167 at z = 3). Higher display frequencies can be produced by interpolation lobes, sharpening and especially thresholding. They supply no independent observation of missing strokes. A six-capture-pixel period becomes four capped pixels and then eight or twelve output pixels. Moving the camera closer *before* sampling can change the number of independent samples across a glyph. Digital zoom after the cap cannot do that.

**Derived, fixed v1 parameters verified at line.** `eval/simulate.py:60–90,155–176,193–204,217–235` and the earlier T-3 agree. Cataract v1 blurs with **σ = 1.4 output px** and compresses amplitude by a further 0.55 × 0.78 × channel transmission (red 1, green 0.94, blue 0.62). AMD v1 blurs the whole field with **σ = 0.6 px**, then blends toward gray with maximum opacity 0.85. At 720p the central radius is 144 px with an 86.4 px feather. Inside the core, 0.15 of the blurred contrast remains. A single global modulation transfer function (MTF) cannot describe the feather. The 2.2 px cataract and 5.0 px AMD-core sigmas in the commission describe hypothetical stronger blurs.

For a low-amplitude sinusoid away from borders and from a varying mask, the continuous Gaussian blur-only modulation factor is Hσ(f) = exp(−2π²σ²f²). It is a small-signal approximation to the sampled Gaussian, especially coarse at σ = 0.6. For the six-pixel capture period above, the entries below are conditional factors **after** the cap and interpolation. Upstream losses are additional.

| Local blur model | No zoom, f = 1/4 | 2×, f = 1/8 | 3×, f = 1/12 |
|---|---:|---:|---:|
| v1 cataract, σ = 1.4 | 0.089 | 0.546 | 0.764 |
| v1 AMD, σ = 0.6 before the mask | 0.641 | 0.895 | 0.952 |
| Hypothetical σ = 2.2 | 0.00255 | 0.225 | 0.515 |
| Hypothetical σ = 5.0 | 4.03 × 10⁻¹⁴ | 0.00045 | 0.0325 |

Thus at 3× a sinusoid wholly inside the AMD v1 core retains approximately 0.952 × 0.15 = 0.143 of its pre-simulator amplitude, and outside the feather approximately 0.952. Zoom can move a previously central stroke into the feather or beyond it, and can also remove the rest of the line. At 2× cataract's red-channel example is 0.546 × 0.429 ≈ 0.234. A binary glyph contains many harmonics, local CLAHE/denoise are signal-dependent and unsharp clips. These numbers apply to the stated simulator component, not to end-to-end glyph recognition.

The Gaussian examples are a numerical simulation. Plain Python in conda `findsee` reproduced the table, crop sizes and reciprocal frame budgets from the saved records with `advisor/codex/tmp/check_t5_t7.py`.

## 2. Field, pixel work and sighting boxes

| Process geometry | 2× center crop | 3× center crop | Pixels after resize |
|---|---:|---:|---:|
| 1920×1080 | 960×540 = 518,400 | 640×360 = 230,400 | 2,073,600 |
| 1280×720 | 640×360 = 230,400 | 427×240 = 102,480 | 921,600 |

**Derived.** 1080p has exactly 2.25× the output sites. At 720p, switching from 2× to 3× cuts the input to denoise/CLAHE to 44.48%, while the later full-frame stages still process 921,600 sites. A useful cost decomposition is fixed work + acquisition/fit + crop-stage work at WH/z² + display-size work at WH. Filter support, search windows, threading, cache and memory traffic set the coefficients. The two presets also differ in their final display transformations. The crop-area ratio alone cannot predict their fps.

**Verified at line.** `src/findsee/mode2/roi.py:236–257,269–301,304–325,333–363` takes a box in the supplied source frame, clamps and pads (default 0.15 per side), enforces minimum side 8, copies the ROI, enhances it and optionally resizes to the requested output size. Upsizing either axis selects cubic, otherwise reducing selects area. Box and source must use the same coordinates. A stored native sighting can bypass the live cap. A sighting stored at capped resolution has already paid its sampling loss.

**Worked ROI.** For an already padded 320×180 ROI, `zoom_override=1.0` sends 57,600 samples to the crop stages and keeps the full box. Inheriting AMD 3× sends 107×60 = 6,420 samples (11.15%) to those stages and discards the rest of the ROI's field. Both produce a 320×180 enhanced ROI before any optional output resize. To 1280×720 the 1× route uses one 4× display enlargement. The inherited 3× route has an internal ≈3× enlargement plus that 4× enlargement, ≈12× linear display magnification over the retained box center. Sharpen/display still run at ROI size. A final cubic resize after binary display can also introduce intermediate color values. The 1× route can spend nearly nine times as much on crop-stage pixels while avoiding an internal resize and retaining much more label context. Frame totals and retained field give no measured ROI latency.

## 3. Saved timing measurements

**From record.** Both E0 records used one seeded synthetic 1280×720 frame on the Windows 10 AMD64 CPU, eight logical CPUs/OpenCV threads, GPU unused, conda findsee, Python 3.11.18, NumPy 2.3.5, OpenCV 4.10.0, recorded revision e331a76. Cells are median ms / p90 ms / fps. FPS is the reciprocal of median latency, not total frames divided by elapsed time. Record identities in `work/results/` are `20261129T234000Z_C_mode2-fps-denoisers` (300 timed after 30 warm-up per variant) and `20261129T234201Z_C_mode2-fps-denoisers` (60 after 10). See `eval/bench_mode2_fps.py:469–512`.

| Preset and filter | E0 300/30 | E0 60/10 |
|---|---:|---:|
| AMD none | 21.03 / 25.02 / 47.56 | 20.39 / 24.50 / 49.05 |
| AMD median | 19.48 / 24.22 / 51.33 | 18.90 / 22.13 / 52.92 |
| AMD bilateral | 19.60 / 23.57 / 51.01 | 19.87 / 22.04 / 50.34 |
| AMD NLM | unmeasured | 650.43 / 686.70 / 1.54 |
| Cataract none | 12.59 / 14.32 / 79.44 | 13.01 / 15.17 / 76.86 |
| Cataract median | 15.03 / 18.41 / 66.54 | 13.80 / 16.57 / 72.44 |
| Cataract bilateral | 15.51 / 18.79 / 64.48 | 15.03 / 17.57 / 66.53 |
| Cataract NLM | unmeasured | 764.21 / 808.72 / 1.31 |

The 300-frame AMD bilateral-minus-median difference is 0.12 ms at the median, the short-run difference 0.97 ms. Individual stage costs cannot be recovered by subtracting these whole-pipeline summaries. In particular, omitting denoise was slower for AMD in both synthetic runs. Threading, run order and input-dependent downstream work remain possible explanations.

**From record.** All four capped E1 benchmarks requested 1280×720, acquired 1920×1080 from camera 0, fit to 720p, drew the overlay in memory and excluded HighGUI. Each mode has 60 timed frames after 10 warm-up. Round 6 shares the E0 revision and package versions. The previous capped benchmark used de01852 and the same reported Python, NumPy and OpenCV versions. The table gives every mode. IDs are abbreviated by timestamp after the shared date 20261129.

| E1 record in work/results | Mode | Loop median / p90 ms | Loop fps | Enhance median / p90 ms |
|---|---|---:|---:|---:|
| 234219Z_C_mode2-camera-bench-median | raw | 31.37 / 45.37 | 31.88 | — |
| same | AMD median | 30.87 / 34.78 | 32.39 | 19.33 / 22.45 |
| 234237Z_C_mode2-camera-bench-bilateral | raw | 31.85 / 44.30 | 31.40 | — |
| same | AMD bilateral | 32.46 / 41.63 | 30.81 | 20.67 / 25.28 |
| 234342Z_C_mode2-camera-bench-nlm | raw | 31.64 / 45.60 | 31.61 | — |
| same | AMD NLM | 693.45 / 733.72 | 1.44 | 683.22 / 720.77 |
| 184841Z_C_mode2-camera-bench | raw | 31.21 / 46.79 | 32.04 | — |
| same | cataract bilateral (draft) | 37.73 / 44.32 | 26.51 | 23.05 / 28.85 |
| same | AMD median (draft) | 42.25 / 46.42 | 23.67 | 25.86 / 29.84 |

`eval/bench_mode2_camera.py:285–345` times read + fit + enhancement (if selected) + overlay. Raw therefore estimates a practical acquisition-path cadence of **31.40–32.04 fps**, not an isolated camera specification. In a buffered camera, read can wait for the next frame while the scene clock continues during compute. A useful limiting model is loop period ≳ max(camera period, active work), with extra scheduling/transfer overhead. Adding the entire raw median to the enhance median double-counts some waiting. Distinct mode segments and nonadditive quantiles also explain why median AMD can briefly appear faster than raw. For NLM, enhancement alone took ~683 of the ~693 ms loop median, strong evidence of a compute limit. The ratios of medians describe the run, not a per-frame stage decomposition.

**Prior interactive E1.** `20261129T165300Z_C_mode2-live-webcam` used actual 1080p without the processing cap, 763 frames, GUI, no separate 30-frame warm-up, revision 0a3077e+dirty, i7-11370H CPU, NumPy 2.4.6 and OpenCV 5.1.0 under findsee. Cataract/AMD/raw fps were 12.49/12.40/31.57 (155/316/292 frames). Loop medians were 80.04/80.64/31.68 ms, p90s 105.46/132.20/43.91 ms, enhanced-mode compute medians 55.71/60.26 ms. Relative to the earlier capped headless record, compute-median ratios are 2.42× cataract and 2.33× AMD, near the 2.25× pixel ratio. GUI, software version, run conditions and sampling differ. This is a consistency check on scale, not an isolated cap-speed estimate.

## 4. Operational bounds on the measured laptop

**Derived from record, conditional on the requested budget.** For a target F frames/s the frame period is 1000/F ms. For the observed median or p90 loop to fit it, respectively, F ≤ 1000/loop_median or F ≤ 1000/loop_p90. The latter is a deadline comparison with an empirical quantile, not a guarantee or a measured sustained rate. These examples introduce no fps gate.

| Round 6 capped AMD | Maximum F at observed median | Maximum F at observed p90 | Implication |
|---|---:|---:|---|
| Median | 32.39 | 28.75 | Fits 30 fps median and 25 fps p90 in this run. Earlier capped AMD fit only 23.67 median / 21.54 p90-equivalent. |
| Bilateral | 30.81 | 24.02 | Fits 30 fps median, misses a 40 ms (25 fps) p90 budget by 1.63 ms. Start with its paired real-photo quality comparison. |
| NLM | 1.44 | 1.36 | Misses even a 2 fps median budget. A still-photo trial is plausible when one-off processing latency is tolerable and paired quality improves. |

At 30 fps (33.33 ms) neither fast filter met the p90 deadline. At 20 fps (50 ms) both fast filters met it in the measured capped cases. If a still-photo budget covers enhancement only at **720p**, the measured p90 requirement for NLM was 0.687 s synthetic AMD, 0.721 s camera AMD and 0.809 s synthetic cataract, before file/UI/OCR costs. The synthetic 720p median and bilateral p90s across both presets and both runs span 16.57–24.22 ms and 17.57–23.57 ms respectively. Larger native photos and small ROIs require their own timing. Cataract NLM has no measured camera loop here. On the six prior OCR cards both conditions already had zero median CER with bilateral and NLM. A cleaner binary mask alone cannot justify the extra wait.

**Hypothesis, prospective.** Subjective P = 0.8 that on a matched 720p AMD headless repeat on this laptop, both fast-filter p90 loops are <50 ms and NLM median enhancement >500 ms. The cheapest live decision check is median vs bilateral on the actual capped GUI path, same camera, scene and settings, counterbalance run order, record process size, loop median/p90 and all attempts. Repeat NLM on a representative *still* only if its dev quality might change the choice. A fast-filter p90 ≥50 ms weakens the headless prediction on a matched repeat. A GUI miss limits demo use even if the headless prediction holds. **Decision: USER** for a default, a new target, or a change in demo scope.

## 5. Self-critique

Frame samples share a stream and the records contain single-run summaries, so p90 has no defensible cross-session confidence interval here. The earlier AMD timing already shows why repeatability matters. The least trusted optical assumption is that a nearly sinusoidal, fully retained local stroke survives the camera cap. MAIN can compare the same framed print at native and capped resolution using the original sighting box and a fixed output size, recording target coverage, paired edits and timing. Arithmetic and Gaussian examples are reproduced in `advisor/codex/tmp/check_t5_t7.py`.
