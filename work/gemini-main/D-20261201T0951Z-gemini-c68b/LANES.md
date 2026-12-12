# Round 8 Lane Contract & Write-Set Freeze (`D-20261201T0951Z-gemini-c68b`, branch `part-d/app-shell`)

- **Lead orchestrator:** Gemini MAIN `D-20261201T0951Z-gemini-c68b` (Part D + Part C integration)
- **Peer orchestrator:** Codex MAIN `D-20261201T0951Z-codex-4c07` (reused standing thread `mcp:launch:02eba735a4ba0e2eb814637d1c695d32eab8aacdf88ce60db4cdebfc449bfa95`, `freshContext: true`)
- **Commit/Hardware Rule:** Round 7 was committed once (`035ad15`) and pushed on `part-c/dual-orch-test`. All Round 8 edits live on branch `part-d/app-shell` and MUST remain **uncommitted (`STAGED`)** until user approval. Webcam is offline: NEVER open `cv2.VideoCapture`; NEVER write under `data/` or read `.env*` / API keys.
- **Blind-room rule (`docs/project/ORCHESTRATION_METHOD.md`):**
  - Codex Lane C10 (`tests/test_config_and_types.py`, `tests/app/test_controller.py`, `tests/app/test_main.py`, `docs/project/ARCHITECTURE.md`) MUST NOT inspect `src/findsee/types.py` (new types), `src/findsee/config.py`, or `src/findsee/app/*` while writing blind tests, and MUST NOT run `pytest` on its newly written test files.
  - Runners `G7-S1` and `G7-S2` MUST NOT inspect any `tests/` files, run shell commands/tests, or spawn subagents.

## §1. Frozen Public Interfaces & Invariants

All new/edited Python files MUST be strictly pure ASCII (`b < 128`, using `\uXXXX` escapes where non-ASCII text is needed) and follow `CLAUDE.md` rule 1.4 module/class/function docstrings plus detailed inline comments on every block, line, and variable. Existing `findsee.mode2.__all__`, `eval.mode2_diagnostics.__all__`, `findsee.mode2.presets.PRESETS`, and existing `Preset` behavior MUST remain 100% unchanged.

### §1.1 `src/findsee/types.py` (Exclusive owner: `G7-S1`; blind tests: `tests/test_config_and_types.py` by `C10`)
- Pure Python standard library only (`dataclasses`, `datetime`, `math`, `pathlib`).
- Preserve existing `DENOISE_METHODS`, `DISPLAY_MODES`, `_is_real_number`, and `Preset` 100% unchanged.
- Exact `__all__` (8 symbols):
  `["DENOISE_METHODS", "DISPLAY_MODES", "Detection", "Preset", "Query", "Sighting", "Snapshot", "Transcript"]`
- Add five frozen dataclasses (`@dataclass(frozen=True)`) per `docs/project/ARCHITECTURE.md` ("Shared types"), raising `ValueError` in `__post_init__` on any invalid field:
  1. `Snapshot(path: Path, taken_at: datetime, location: str, camera_id: str)`:
     - `path`: must satisfy `isinstance(path, Path)` (`str` or `None` -> `ValueError`).
     - `taken_at`: must be `isinstance(taken_at, datetime)` and timezone-aware (`taken_at.tzinfo is not None and taken_at.utcoffset() is not None`).
     - `location`: non-empty stripped `str`.
     - `camera_id`: non-empty stripped `str`.
  2. `Detection(label: str, score: float, box: tuple[int, int, int, int])`:
     - `label`: non-empty stripped `str`.
     - `score`: `_is_real_number(score)` and `0.0 <= score <= 1.0`.
     - `box`: `isinstance(box, tuple)` of length 4 where every element is a strict `int` (excluding `bool`), satisfying `box[0] < box[2]` and `box[1] < box[3]`.
  3. `Sighting(snapshot: Snapshot, detection: Detection)`:
     - `snapshot`: `isinstance(snapshot, Snapshot)`.
     - `detection`: `isinstance(detection, Detection)`.
  4. `Transcript(text: str, language: str = "zh", audio_seconds: float = 0.0, asr_seconds: float = 0.0)`:
     - `text`: `isinstance(text, str)` (empty string allowed for silence).
     - `language`: non-empty stripped `str`.
     - `audio_seconds` and `asr_seconds`: `_is_real_number(...)` and `>= 0.0`.
  5. `Query(item: str | None, raw_text: str)`:
     - `item`: `None` or non-empty stripped `str`.
     - `raw_text`: `isinstance(raw_text, str)`.

### §1.2 `src/findsee/config.py` (Exclusive owner: `G7-S1`; blind tests: `tests/test_config_and_types.py` by `C10`)
- Pure Python standard library only (`os`, `pathlib`, `types.MappingProxyType`). Never read `.env*` files, never inspect API key env vars (`GEMINI_API_KEY`, `OPENAI_API_KEY`, etc.), never dump `os.environ`, and never create directories or files on import. Pure ASCII (`\uXXXX` escapes).
- Exact `__all__` (16 symbols):
  `["CACHE_DIR", "DATA_DIR", "DEFAULT_DETECTION_SCORE_THRESHOLD", "DEFAULT_RETENTION_HOURS", "DEFAULT_SNAPSHOT_CADENCE_SECONDS", "ENV_VAR_NAMES", "ITEM_SYNONYMS", "MANIFESTS_DIR", "MODELS_DIR", "PRESETS_FILE", "RAW_DATA_DIR", "REPO_ROOT", "RUNTIME_DATA_DIR", "SNAPSHOTS_DIR", "TARGET_ITEMS", "get_data_dir"]`
- Exact definitions:
  - `REPO_ROOT: Path = Path(__file__).resolve().parents[2]`
  - `DATA_DIR: Path = REPO_ROOT / "data"`
  - `RAW_DATA_DIR: Path = DATA_DIR / "raw"`
  - `RUNTIME_DATA_DIR: Path = DATA_DIR / "runtime"`
  - `SNAPSHOTS_DIR: Path = RUNTIME_DATA_DIR / "snapshots"`
  - `MANIFESTS_DIR: Path = DATA_DIR / "manifests"`
  - `PRESETS_FILE: Path = DATA_DIR / "presets.json"`
  - `MODELS_DIR: Path = REPO_ROOT / "models"`
  - `CACHE_DIR: Path = REPO_ROOT / ".cache"`
  - `TARGET_ITEMS: tuple[str, ...]` = 7 items in `WORK_SPLIT.md` order (`\uXXXX` escapes):
    `("\u8001\u82b1\u773c\u93e1", "\u85e5\u888b", "\u9059\u63a7\u5668", "\u9470\u5319", "\u9322\u5305", "\u624b\u6a5f", "\u676f\u5b50")` (`老花眼鏡`, `藥袋`, `遙控器`, `鑰匙`, `錢包`, `手機`, `杯子`).
  - `ITEM_SYNONYMS: MappingProxyType[str, str]`: read-only mapping containing every item in `TARGET_ITEMS`, zh-TW synonyms (`\u773c\u93e1`->`\u8001\u82b1\u773c\u93e1`, `\u85e5`/`\u85e5\u5305`/`\u85e5\u55ae`->`\u85e5\u888b`, `\u9059\u63a7`->`\u9059\u63a7\u5668`, `\u76ae\u593e`->`\u9322\u5305`, `\u6c34\u676f`->`\u676f\u5b50`), and lowercase English aliases (`"glasses"`, `"reading glasses"`, `"medicine"`, `"drug bag"`, `"remote"`, `"keys"`, `"key"`, `"wallet"`, `"phone"`, `"cup"`), where every value is strictly in `TARGET_ITEMS`.
  - `DEFAULT_DETECTION_SCORE_THRESHOLD: float = 0.30`
  - `DEFAULT_RETENTION_HOURS: int = 24`
  - `DEFAULT_SNAPSHOT_CADENCE_SECONDS: int = 300`
  - `ENV_VAR_NAMES: tuple[str, ...] = ("FINDSEE_VLM_PROVIDER", "FINDSEE_VLM_MODEL", "GEMINI_API_KEY", "OPENAI_API_KEY", "FINDSEE_DATA_DIR", "HF_HOME", "TORCH_HOME", "PADDLE_PDX_CACHE_HOME")`
  - `get_data_dir() -> Path`: reads `os.environ.get("FINDSEE_DATA_DIR")` ONLY; returns `Path(raw.strip())` if non-empty stripped string, else returns `DATA_DIR`.

### §1.3 `src/findsee/app/` (Exclusive owner: `G7-S2`; blind tests: `tests/app/test_controller.py` & `tests/app/test_main.py` by `C10`)

1. **`src/findsee/app/__init__.py`:**
   - Exact `__all__` (7 symbols):
     `["AppController", "DemoBackend", "HandoffResult", "Mode1Answer", "Mode2Result", "build_app", "create_demo_controller"]`
   - Re-exports controller symbols from `findsee.app.controller` and `build_app` from `findsee.app.main`.

2. **`src/findsee/app/controller.py`:**
   - Must NOT import `gradio` (UI-agnostic Part D controller layer). Imports stdlib + `cv2`, `numpy`, `findsee.config`, `findsee.types`, `findsee.mode2` (`MEDICATION_DISCLAIMER`, `PRESETS`, `crop_box`, `enhance`, `enhance_roi`, `format_ocr_output`, `get_preset`), `findsee.mode2.cli.build_preset_from_args`, `findsee.mode2.pipeline._validate_image`.
   - Must NEVER import `paddleocr` or `eval.ocr` at module import time (only lazy-import `eval.ocr.read_text` when `enhance_mode2(..., run_ocr=True)` runs without an injected `ocr_fn`).
   - Exact `__all__` (9 symbols):
     `["AppController", "DemoBackend", "HandoffResult", "Mode1Answer", "Mode2Result", "bgr_to_rgb", "create_demo_controller", "draw_sighting_box", "rgb_to_bgr"]`
   - `rgb_to_bgr(image: np.ndarray) -> np.ndarray` and `bgr_to_rgb(image: np.ndarray) -> np.ndarray`: validate `(H, W, 3)` `uint8` `H, W >= 8` via `_validate_image`, return a new contiguous copy with channel 0 and 2 swapped (`np.ascontiguousarray(image[..., ::-1]).copy()`). Never mutate input `image`.
   - `draw_sighting_box(image_bgr: np.ndarray, detection: Detection) -> np.ndarray`:
     - Validate `image_bgr` (`_validate_image`) and `isinstance(detection, Detection)` (`ValueError` otherwise).
     - Validate `detection.box` intersects `[0, W) x [0, H)` (`ValueError` otherwise).
     - Copy `image_bgr` (`out = np.ascontiguousarray(image_bgr).copy()`), clamp rectangle corners cleanly into `[0, W-1]` x `[0, H-1]`, draw a crisp bounding rectangle and short ASCII score tag (`f"{detection.score:.2f}"`), and return `out` (same shape, BGR `uint8`). Never mutate input `image_bgr`.
   - Frozen dataclasses:
     - `@dataclass(frozen=True) class Mode1Answer`: `query: Query`, `sighting: Sighting | None`, `answer_text: str`, `annotated_bgr: np.ndarray | None`, `source_bgr: np.ndarray | None`, `is_stub: bool`.
     - `@dataclass(frozen=True) class HandoffResult`: `sighting: Sighting`, `clamped_box: tuple[int, int, int, int]`, `cropped_bgr: np.ndarray`, `enhanced_bgr: np.ndarray`, `preset: Preset`, `disclaimer: str`.
     - `@dataclass(frozen=True) class Mode2Result`: `enhanced_bgr: np.ndarray`, `preset: Preset`, `ocr_text: str | None`, `disclaimer: str`.
   - `DemoBackend`:
     - Attribute `is_stub: bool = True`.
     - Deterministic offline demo memory holding 3 sightings (canonical keys `"\u85e5\u888b"`, `"\u8001\u82b1\u773c\u93e1"`, `"\u9059\u63a7\u5668"`):
       - `"\u85e5\u888b"` (`藥袋`): loads `REPO_ROOT / "tests" / "fixtures" / "mode2_zh_synth" / "small_01.png"` via `np.fromfile` + `cv2.imdecode` if present (with synthetic in-memory fallback), valid box intersecting the frame.
       - `"\u8001\u82b1\u773c\u93e1"` (`老花眼鏡`) and `"\u9059\u63a7\u5668"` (`遙控器`): synthetic in-memory BGR `uint8` desk scenes (`480x640x3`) with distinct boxes and timezone-aware UTC timestamps.
     - `known_demo_items(self) -> tuple[str, ...]`: returns `("\u85e5\u888b", "\u8001\u82b1\u773c\u93e1", "\u9059\u63a7\u5668")`.
     - `parse_query(self, text: str) -> Query`: validates `isinstance(text, str)` (`TypeError` otherwise); matches longest alias in `ITEM_SYNONYMS` (case-insensitive for ASCII aliases); returns `Query(item=canonical_or_None, raw_text=text)`.
     - `last_seen(self, item: str) -> tuple[Sighting, np.ndarray] | None`: returns `(sighting, frame_bgr.copy())` if known, else `None`.
     - `describe_location(self, sighting: Sighting) -> str`: validates `isinstance(sighting, Sighting)` (`ValueError` otherwise); returns non-empty zh-TW sentence containing `sighting.snapshot.location`, `sighting.detection.label`, and a clear offline demo-stub notice (`DEMO` / stub indicator).
     - `transcribe_audio(self, audio_path: Path | str | None) -> Transcript`: validates `audio_path is None or isinstance(audio_path, (Path, str))` (`TypeError` otherwise); returns offline `Transcript(text="", language="zh", audio_seconds=0.0, asr_seconds=0.0)`.
     - `load_sample_mode2_image(self) -> np.ndarray`: returns a fresh BGR `uint8` copy of the `"藥袋"` sample image.
   - `AppController`:
     - `__init__(self, *, backend: object | None = None, ocr_fn: Callable[[np.ndarray], str] | None = None) -> None`: defaults `backend` to `DemoBackend()` when `None`; raises `TypeError` if `ocr_fn is not None and not callable(ocr_fn)`.
     - `ask_mode1(self, question_text: str = "", *, audio_path: Path | str | None = None) -> Mode1Answer`: validates `isinstance(question_text, str)` (`TypeError` otherwise). If `not question_text.strip() and audio_path is not None`, transcribes via `backend.transcribe_audio(audio_path).text`. Resolves `query = backend.parse_query(raw)`. If `query.item is None` or `backend.last_seen(query.item) is None`, returns `Mode1Answer` with `sighting=None`, `annotated_bgr=None`, `source_bgr=None`, polite non-empty zh-TW fallback `answer_text`, and `is_stub=bool(backend.is_stub)`. Otherwise returns `Mode1Answer` with `describe_location(sighting)`, `draw_sighting_box(source_bgr, sighting.detection)`, `source_bgr` copy, and `is_stub=bool(backend.is_stub)`.
     - `handoff_to_mode2(self, answer: Mode1Answer, preset_name: str = "cataract", *, zoom: float | None = None, clahe_clip: float | None = None, sharpen_amount: float | None = None, display: str | None = None, denoise: str | None = None, blue_gain: float | None = None, pad_ratio: float = 0.15, zoom_override: float | None = 1.0, output_size: tuple[int, int] | None = None) -> HandoffResult`:
       - Validates `isinstance(answer, Mode1Answer)` and `answer.sighting is not None and answer.source_bgr is not None` (`ValueError` otherwise).
       - Builds `preset = build_preset_from_args(preset_name, zoom=zoom, clahe_clip=clahe_clip, sharpen_amount=sharpen_amount, display=display, denoise=denoise, blue_gain=blue_gain)`.
       - Calls `cropped_bgr, clamped_box = crop_box(answer.source_bgr, answer.sighting.detection.box, pad_ratio=pad_ratio)` and `enhanced_bgr, _ = enhance_roi(answer.source_bgr, answer.sighting.detection.box, preset, pad_ratio=pad_ratio, zoom_override=zoom_override, output_size=output_size)`.
       - Returns `HandoffResult(..., disclaimer=MEDICATION_DISCLAIMER)`.
     - `enhance_mode2(self, image_bgr: np.ndarray, preset_name: str = "cataract", *, zoom: float | None = None, clahe_clip: float | None = None, sharpen_amount: float | None = None, display: str | None = None, denoise: str | None = None, blue_gain: float | None = None, run_ocr: bool = False) -> Mode2Result`:
       - Validates `image_bgr` (`_validate_image`) and `isinstance(run_ocr, bool)` (`TypeError` otherwise).
       - Builds `preset = build_preset_from_args(...)`, runs `enhanced_bgr = enhance(image_bgr, preset)`.
       - If `run_ocr`, runs `self._ocr_fn` (or lazy-imported `eval.ocr.read_text`) on `enhanced_bgr` and formats strictly with `format_ocr_output(raw_ocr, include_disclaimer=True)` (`B-17`). Else `ocr_text = None`.
       - Returns `Mode2Result(enhanced_bgr=enhanced_bgr, preset=preset, ocr_text=ocr_text, disclaimer=MEDICATION_DISCLAIMER)`.
   - `create_demo_controller(*, ocr_fn: Callable[[np.ndarray], str] | None = None) -> AppController`.

3. **`src/findsee/app/main.py`:**
   - Uses `gradio==6.32.0` cleanly: do NOT pass `theme=` or `css=` into `gr.Blocks(...)` constructor (Gradio 6 removed/moved them to `Blocks.launch(...)`); use `gr.Tabs(selected="mode1")` + `gr.Tab(..., id="mode1")` + `gr.Tab(..., id="mode2")`; use `gr.Image(type="numpy", image_mode="RGB")` and convert RGB <-> BGR via `rgb_to_bgr` / `bgr_to_rgb` on every callback boundary.
   - Exact `__all__` (2 symbols): `["build_app", "main"]`.
   - `build_app(controller: AppController | None = None) -> gr.Blocks`: constructs the unified Gradio `Blocks` app (defaulting `controller` via `create_demo_controller()`), wiring Mode 1 ask/quick buttons/boxed image + `"放大看"` handoff -> Mode 2 tab switch + sample loader + preset radio + 6 parameter controls + enhance + `"OCR 辨識"` with permanent `MEDICATION_DISCLAIMER`. Returns the `gr.Blocks` object without calling `.launch()`.
   - `main(argv: list[str] | None = None) -> int`: parses `--host` (default `"127.0.0.1"`), `--port` (int default `7860`; must be in `1..65535` else `parser.error`), `--share` (`action="store_true"`, default `False`), `--no-launch` (`action="store_true"`). Builds `demo = build_app()`. If `args.no_launch`, returns `0` immediately without launching HTTP server; else calls `demo.launch(server_name=args.host, server_port=args.port, share=args.share)` and returns `0`.

4. **`src/findsee/app/__main__.py`:**
   - Standard module entrypoint invoking `raise SystemExit(main())` under `if __name__ == "__main__"`.

### §1.4 Unspecified (do not assert)
- Exact wording of `ValueError`/`TypeError`/`SystemExit` messages or zh-TW UI copy (except exact `MEDICATION_DISCLAIMER`, exact `TARGET_ITEMS`, and presence of a demo/stub notice when `is_stub=True`).
- Private helper names not in `__all__`.
- Exact Gradio internal component layout/IDs beyond `isinstance(demo, gr.Blocks)`, clean construction, and no server start under `--no-launch`.

## §2. Disjoint Write Sets

- **`G7-S1` (`antigravity` / `gemini-4-neon`, `thought_level: medium`, edit-only, no commands/tests):**
  - `src/findsee/types.py`
  - `src/findsee/config.py`
- **`G7-S2` (`antigravity` / `gemini-4-neon`, `thought_level: medium`, edit-only, no commands/tests):**
  - `src/findsee/app/__init__.py`
  - `src/findsee/app/controller.py`
  - `src/findsee/app/main.py`
  - `src/findsee/app/__main__.py`
- **`Lane C10` (Codex peer `D-20261201T0951Z-codex-4c07`, standing thread `freshContext: true`):**
  - `tests/test_config_and_types.py`
  - `tests/app/test_controller.py`
  - `tests/app/test_main.py`
  - `docs/project/ARCHITECTURE.md`
  - `work/codex-main/D-20261201T0951Z-codex-4c07/HANDBACK.md`
  - `change_log/2026-12-01_09-51_part-d-round8-blind-tests-and-arch-sync.md`
  - Last cell of `C10` row on `work/WORKBOARD.md`
- **Lead (`D-20261201T0951Z-gemini-c68b`):**
  - `requirements.txt`
  - `docs/project/ENVIRONMENT.md`
  - `docs/project/MODE2_DEMO_GUIDE.md`
  - `docs/project/DECK_FIXES_AND_USR_DRAFT.md`
  - `work/gemini-main/D-20261201T0951Z-gemini-c68b/**`
  - `change_log/2026-12-01_09-51_part-d-round8-app-shell-config-and-types.md`
  - `PROGRESS.md`, `work/BACKLOG.md`, `work/WORKBOARD.md`
