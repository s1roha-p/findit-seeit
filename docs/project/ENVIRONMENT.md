# Environment

**Status: verified for Parts A, C and D (updated 2026-12-14; Part C + `eval/` / PP-OCR + Part D `gradio==6.32.0` pinned in `requirements.txt`; Part A CPU detector verified 2026-12-12).**
`numpy==2.3.5`, `opencv-contrib-python==4.10.0.84` (`cv2` 4.10.0), `pillow==13.0.0`, `pytest==9.2.0`,
`paddlepaddle==3.3.1`, `paddleocr==3.7.0` (`paddlex==3.7.2`), and `gradio==6.32.0` are installed and verified in
conda `findsee` on the Windows 10 laptop below. Part B voice packages (optional, `requirements-voice.txt`) are
verified below with synthetic speech. When a member sets up a machine, record what was actually installed in the
machine table below; package changes are the user's (the guard denies `pip` / `conda` / `uv` package changes from an
agent session, `CLAUDE.md` rule 5.5).

## Mode 1 CPU detector

On 2026-12-12 the Windows laptop imported `torch==2.15.0+cpu`, `torchvision==0.29.2+cpu`,
`ultralytics==8.4.235`, CLIP and OpenCV 4.10.0 together. The CPU NMS check passed.
After installing the base requirements, use these commands in `findsee`. The final command
keeps PaddleOCR's existing `opencv-contrib-python` as the sole provider of `cv2`.

```powershell
python -m pip install torch==2.15.0 torchvision==0.29.2 --index-url https://download.pytorch.org/whl/cpu
python -m pip install matplotlib polars nvidia-ml-py ultralytics-thop ultralytics-platform "git+https://github.com/ultralytics/CLIP.git"
python -m pip install --no-deps ultralytics==8.4.235
```

The two git-ignored weight files (`models/yolov8s-worldv2.pt` from the Ultralytics v8.4.0 release,
`models/clip/ViT-B-32.pt` from the CLIP registry, about 380 MB) are downloaded by `python -m findsee.app` on its
first start and used only if their SHA-256 matches `change_log/2026-12-12_14-47_part-a-mode1.md`
(`src/findsee/mode1/weights.py`). The camera CLI and evaluations never download. To check packages and verify
existing files: `python scripts/fetch_mode1_weights.py --check` (without `--check` it also fetches missing weights).

## Optional CUDA

`python start.py`, `python -m findsee.app` and `python -m findsee.mode1` default to `--device auto`.
The local detector prefers NVIDIA CUDA when torch and torchvision can run GPU non-maximum suppression.
The startup summary reports `device=auto->cuda` or `device=auto->cpu` with the reason for fallback.
`--device cpu` forces CPU throughout. `--device cuda` requires CUDA for detection. In both GPU modes
Whisper and PaddleOCR check their own runtimes independently and can use CPU. The lightweight demo has
no local detector. Standard setup still installs CPU wheels and evaluations keep their CPU defaults.

On the Windows 10 test laptop (Python 3.11, RTX 3060 Laptop, driver 621.01) we used this optional, isolated
pair from the project root in an already configured `findsee` environment. This is a one-time manual install
into an empty ignored target, separate from the CPU wheels and never part of automatic setup.

```powershell
python -m pip --isolated install --disable-pip-version-check --no-deps --no-cache-dir --only-binary=:all: --target .cache/findsee-cu130 --index-url https://download.pytorch.org/whl/cu130 torch==2.14.1+cu130 torchvision==0.29.1+cu130 --timeout 120 --retries 3 --progress-bar off
python start.py --port 8860
```

All three local source-checkout commands detect the complete pair in `.cache/findsee-cu130` automatically.
Use `--device cpu` to skip that folder. No persistent environment or driver changes are made at launch.
We verified YOLO-World, CLIP and synthetic Whisper recognition on CUDA. Installed PaddlePaddle 3.3.1 was
CPU-only. Neither a GPU build of Paddle nor a driver change was required.

## Part B voice search (optional)

`python -m findsee.app` adds a microphone, a transcript (語音辨識結果（你說的話）) and a spoken answer to the
找東西 tab, and spoken commands to 智慧放大鏡, whenever the packages and model below are present (`python start.py`
installs them). Without them, or with `--no-voice`, the app runs text-only and prints the reason. Step-by-step guide (Traditional Chinese):
[Part B voice search](../zh-TW/PART_B_VOICE.md). On Windows 10, conda `findsee` (Python 3.11.18),
faster-whisper 1.2.1 (CTranslate2 4.9.3) recognized a synthetic WAV uploaded in Gradio and Microsoft Hanhan
Desktop (zh-TW) read the answer aloud. The user confirmed sound. Live microphone capture remains unverified.
Use the full local app dependencies first. Keep the default loopback host and omit `--share` and `--mode1 demo`.

| Piece | What to install | Notes |
|---|---|---|
| Speech recognition | `python -m pip install -r requirements-voice.txt` (`faster-whisper==1.2.1`) | Local app tries CUDA, then CPU int8, on first audio input. Evaluations default to CPU. |
| Whisper model | `Systran/faster-whisper-small`, already in CTranslate2 format, into `models/faster-whisper-small/` | must hold `model.bin` and `tokenizer.json`; loaded with `local_files_only=True`, so no hub lookup at run time; another folder via `--whisper-model` |
| Spoken answer | a Windows `zh-TW` desktop (SAPI) voice, or eSpeak NG with its Mandarin (`cmn`) voice on `PATH` | Windows voice first, eSpeak NG as the fallback; without either, the text and photo still appear |
| Relative-position wording | optional local Ollama with a vision model, started with cloud features disabled | `--vision-model <local tag>`; see below |

```powershell
python -m pip install -r requirements-voice.txt
$env:HF_HOME = "$PWD\.cache\huggingface"
python -c "from huggingface_hub import snapshot_download; snapshot_download('Systran/faster-whisper-small', revision='536b0662742c02347bc0e980a01041f333bce120', local_dir='models/faster-whisper-small', token=False)"
$env:PYTHONPATH = 'src;.'
python -m findsee.app --voice --port 8860
```

Open <http://127.0.0.1:8860>. Loading 載入示範場景 adds sample records to local history. Enable
**全域設定 → 顯示語音檔上傳選項** for synthetic Mandarin WAV uploads. Recording is the default.
When the recording finishes or the WAV arrives, the editable search box fills automatically. Correct the
words if necessary, then press 查詢位置. The short spoken reply omits the dated sentence shown below it.
The shared automatic playback setting applies to both tabs. These preferences stay in this browser.

In 智慧放大鏡 press 語音輸入, speak one command and press again to stop, or upload synthetic speech.
Check or edit the text in the panel at the top. Only 執行語音指令 applies a command. 取消 or Escape discards it.
Try 載入示範藥袋 (load sample),
放大三倍 (3× zoom), then 看清楚 (enhance). Adjustments use the same steps and limits as the sliders.
Increasing or decreasing yellow compensation also selects the color compensation display.
**Voice control never runs OCR or reads image, medication or OCR text aloud.** It speaks only control
confirmations and fixed prompts. With automatic playback on (the default), tapping **辨識文字 (OCR)**
reads the new visible result once, starting with 「僅供參考，以藥師說明為準」. The browser must expose
an installed local Mandarin voice. There is no remote speech fallback. The speaker can stop or replay
the result even if automatic playback is off. Switching tabs stops reading.

The web UI includes the regular and bold faces from [Taipei Sans TC Beta](https://drive.google.com/drive/u/0/folders/1OJOOly6jo9RID3EE2f7S3N7T-8ZWPv6N)
as WOFF2, with the [SIL Open Font License](../../src/findsee/app/assets/TaipeiSansTC-OFL.txt).
The server and offline bundles supply the fonts locally. No desktop font installation is needed.

Selecting the magnifier prepares PaddleOCR 3.7.0 on a worker only if the complete project cache is present
in `.cache/paddlex/official_models/`. It uses the two PP-LCNet classifiers, UVDoc and PP-OCRv6 medium
detection and recognition. No image enters this step. The OCR button can still incur setup time if pressed
immediately or if a model is missing. No extra packages are needed for preparation.
On Windows with PaddleOCR 3.7.0, the default `chinese_cht` pipeline reported the same five model
names as the prepared reader. The [local E0 check](../../work/codex-main/D-20261216T1622Z-codex-bde6/SESSION.md)
compared the text on a single synthetic sample. Recheck these names when changing the OCR pin.

For custom weights or optional vision use `python -m findsee.mode1 --voice` with `--whisper-model <folder>`
or `--vision-model <tag>`. Only this entry point accepts those two options. The vision tag
is checked at startup, before the store or camera opens: tags containing `cloud`, `/` or `@` are refused. That check
cannot show that the server is offline. Before using real photos, start Ollama in local-only mode: set
`OLLAMA_NO_CLOUD=1` (or `"disable_ollama_cloud": true` in `~/.ollama/server.json`), restart Ollama, and confirm the
server log reports that cloud is disabled ([Ollama FAQ](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features)).
With a model set, each question with a found sighting sends at most one marked crop to `127.0.0.1:11434` (no proxy, no
redirects); the audio is never sent. If the request fails, the answer falls back to the recorded time and room.

The evaluator `python -m eval.eval_voice --manifest data/private/voice.csv --split dev` reports CER, intent and
location accuracy, lookup hits and misses, and **WAV-ready** latency (answer file written, not audible playback). It
answers from a fresh store seeded with the committed Part A fixture photos, never from the household history, and
refuses `--split test` until a frozen E2 path with playback timing exists. Add `--synthetic` for synthesized input.

## Project environment (critical instruction 3)

Either form satisfies the guard:

- conda env **`findsee`** (activate it before launching the agent, or pin per command: `conda run -n findsee
  --no-capture-output python ...`);
- a virtual environment **inside the project folder**, `.venv/` (activate it, or run `.venv/bin/python ...` /
  `.venv\Scripts\python ...` on Windows, or `uv run ...`).

Python: **3.11** proposed; **3.11.18** verified in conda `findsee` on Windows 10 for Part C and Part D `eval/` / PP-OCR
packages (wheels exist on Windows, macOS, and Linux; confirm the remaining Part B ASR/VLM/TTS wheels when installing).

## Proposed packages (by part)

| Part | Packages (names only; pin the versions you install in `requirements.txt`) |
|---|---|
| all | `numpy`, `opencv-contrib-python` (replaces `opencv-python` cleanly so `cv2/` has one owner alongside `paddleocr`), `pillow`, `pytest` |
| A | `ultralytics` (YOLO / YOLO-World / YOLOE), `torch` + `torchvision` (CPU or the CUDA build matching the machine) |
| B | implemented: `faster-whisper==1.2.1` (`requirements-voice.txt`), the browser's recorder (Gradio), the OS's offline voices (Windows SAPI `zh-TW` or eSpeak NG), optional local Ollama over its HTTP API (no SDK, no cloud VLM); see "Part B voice search" above |
| C | `opencv-contrib-python` (CLAHE, filters, adaptive threshold; replaces `opencv-python`) |
| D | `gradio` (confirmed `gradio==6.32.0`, D6); `paddlepaddle` + `paddleocr` (PP-OCR with Traditional Chinese `chinese_cht` support for `eval/ocr.py`; CPU/Windows verified with `enable_mkldnn=False`) |

Example set-up commands for the user to run (not run by an agent):

```bash
conda create -n findsee python=3.11.18
conda activate findsee
pip install -r requirements.txt
# Then run the "Mode 1 CPU detector" commands above for local Mode 1 detection.
```

## Caches and weights (inside the project, git-ignored)

| What | Where | How |
|---|---|---|
| YOLO / YOLO-World / YOLOE weights | `models/` | pass the path to Ultralytics explicitly |
| faster-whisper model (Part B) | `models/faster-whisper-small/` | default of `findsee.voice.asr.DEFAULT_MODEL`; `--whisper-model` / `--model-dir` |
| Hugging Face cache | `.cache/huggingface/` | `HF_HOME` |
| PyTorch hub cache | `.cache/torch/` | `TORCH_HOME` |
| PaddleX / PP-OCR cache | `.cache/paddlex/` | `PADDLE_PDX_CACHE_HOME` |
| Ultralytics run outputs | `runs/` | default; never commit |

Downloading weights is the user's decision (the guard asks before `curl` / `wget`); a library fetching its own weights
on first use is fine once the user has approved that model.

## Environment variable names (values live in `.env`, which agents never read)

| Name | Purpose |
|---|---|
| `FINDSEE_VLM_PROVIDER` | `cloud` or `local` (review decision D2) |
| `FINDSEE_VLM_MODEL` | the VLM model name |
| `GEMINI_API_KEY` / `OPENAI_API_KEY` | the cloud VLM key, whichever provider is chosen |
| `FINDSEE_DATA_DIR` | optional override of `data/` |
| `HF_HOME`, `TORCH_HOME`, `PADDLE_PDX_CACHE_HOME` | caches above |

## Agent launch variables

| Name | Effect |
|---|---|
| `FINDSEE_AGENT_ROLE=ADVISOR` | Claude session as ADVISOR: writes only `advisor/claude/` (guard R5) |
| `FINDSEE_ALLOW_HARNESS_EDIT=1` | the user permits harness edits for one session (guard R4); never set by an agent |

## Machines

| Member / part | OS | CPU | GPU (VRAM) | Env form | Python | Verified on |
|---|---|---|---|---|---|---|
| *TBD* / A, C, D (dev laptop; D7 open) | Windows 10 Home 10.0.19045 (AMD64), 16 GB RAM | Intel Core i7-11370H @ 3.30 GHz (4C / 8T) | Intel Iris Xe Graphics (active); NVIDIA GeForce RTX 3060 Laptop GPU (6144 MiB, driver 621.01, CUDA verified 2026-12-16 with the isolated pair above) | conda `findsee` (`requirements.txt`: `numpy==2.3.5`, `opencv-contrib-python==4.10.0.84`, `pillow==13.0.0`, `pytest==9.2.0`, `paddlepaddle==3.3.1`, `paddleocr==3.7.0`, `gradio==6.32.0`; Part A: `torch==2.15.0+cpu`, `torchvision==0.29.2+cpu`, `ultralytics==8.4.235`, CLIP) | 3.11.18 | 2026-12-14 (`1531 passed, 1 skipped` on `part-a/mode1`); Part A CPU detector 2026-12-12; `gradio==6.32.0` 2026-12-01 |
| *Other members TBD* | | | | | | |
