# Environment

**Status: partially verified (2026-11-29; Part C + `eval/` / PP-OCR packages pinned in `requirements.txt`).**
`numpy==2.3.5`, `opencv-contrib-python==4.10.0.84` (`cv2` 4.10.0), `pillow==13.0.0`, `pytest==9.2.0`,
`paddlepaddle==3.3.1`, and `paddleocr==3.7.0` (`paddlex==3.7.2`) are installed and verified in conda `findsee` on the
Windows 10 laptop below. Part A (`ultralytics`, `torch`), Part B (ASR/VLM/TTS), and Part D UI (`gradio` / `streamlit`)
packages remain unverified proposals. When a member sets up a machine, record what was actually installed in the
machine table below; package changes are the user's (the guard denies `pip` / `conda` / `uv` package changes from an
agent session, `CLAUDE.md` rule 5.5).

## Project environment (critical instruction 3)

Either form satisfies the guard:

- conda env **`findsee`** (activate it before launching the agent, or pin per command: `conda run -n findsee
  --no-capture-output python ...`);
- a virtual environment **inside the project folder**, `.venv/` (activate it, or run `.venv/bin/python ...` /
  `.venv\Scripts\python ...` on Windows, or `uv run ...`).

Python: **3.11** proposed; **3.11.18** verified in conda `findsee` on Windows 10 for Part C and Part D `eval/` / PP-OCR
packages (wheels exist on Windows, macOS, and Linux; confirm remaining Part A / B / UI wheels when installing).

## Proposed packages (by part)

| Part | Packages (names only; pin the versions you install in `requirements.txt`) |
|---|---|
| all | `numpy`, `opencv-contrib-python` (replaces `opencv-python` cleanly so `cv2/` has one owner alongside `paddleocr`), `pillow`, `pytest` |
| A | `ultralytics` (YOLO / YOLO-World / YOLOE), `torch` + `torchvision` (CPU or the CUDA build matching the machine) |
| B | `faster-whisper` or `openai-whisper`, `sounddevice` or the UI's recorder, one TTS package, the VLM provider's SDK if a cloud VLM is chosen |
| C | `opencv-contrib-python` (CLAHE, filters, adaptive threshold; replaces `opencv-python`) |
| D | `gradio` or `streamlit`; `paddlepaddle` + `paddleocr` (PP-OCR with Traditional Chinese `chinese_cht` support for `eval/ocr.py`; CPU/Windows verified with `enable_mkldnn=False`) |

Example set-up commands for the user to run (not run by an agent):

```bash
conda create -n findsee python=3.11
conda activate findsee
pip install numpy opencv-python pillow pytest ultralytics faster-whisper gradio
pip freeze > requirements.txt   # then trim to the packages above and commit
```

## Caches and weights (inside the project, git-ignored)

| What | Where | How |
|---|---|---|
| YOLO / YOLO-World / YOLOE weights | `models/` | pass the path to Ultralytics explicitly |
| Whisper / faster-whisper models | `models/whisper/` | `download_root` / model path argument |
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
| *TBD* / C (dev laptop; D7 open) | Windows 10 Home 10.0.19045 (AMD64), 16 GB RAM | Intel Core i7-11370H @ 3.30 GHz (4C / 8T) | Intel Iris Xe Graphics (active); NVIDIA GeForce RTX 3060 Laptop GPU (present, PnP status Unknown / `nvidia-smi` permission denied, VRAM unverified; CPU-only runs so far) | conda `findsee` (`requirements.txt`: `numpy==2.3.5`, `opencv-contrib-python==4.10.0.84`, `pillow==13.0.0`, `pytest==9.2.0`, `paddlepaddle==3.3.1`, `paddleocr==3.7.0`) | 3.11.18 | 2026-11-29 (317/317 `tests/mode2` + `tests/eval` pass; E0 PP-OCR synthetic smoke CER=0.0; E1 live 1080p webcam B-10; E0 synthetic 720p CPU bench 2026-11-22) |
| *Other members TBD* | | | | | | |
