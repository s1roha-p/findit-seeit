# FindSee — 幫長輩找得到也看得清

**A home assistant that helps older adults find their things and read small print.**
[繁體中文](README.zh-TW.md) · [Developer guide](DEVELOPMENT.md)

FindSee is the final project of *Introduction to Multimedia Technology* (多媒體技術概論). It runs on an ordinary
laptop and has two modes:

- **Mode 1 · 找東西 (find things).** Take or upload photos or short videos of the places where things are usually
  left, and FindSee looks for seven everyday items: reading glasses, medicine bag, remote control, keys, wallet,
  phone and cup. Ask "遙控器在哪裡？" and it tells you where and when it last saw the item and shows the photo with
  the item boxed. **我的物品 (My Items)** learns one particular object from one to three close-up photos. An
  optional voice version takes a spoken question and answers aloud.
- **Mode 2 · 看得清 (see clearly).** A magnifier that prepares the image for eyes with cataract or macular
  degeneration: crop and zoom, noise removal, local contrast, sharpening, and a high-contrast or color-corrected
  display, for medicine bags, appointment slips and menus. **放大看** sends the boxed item from Mode 1 straight to
  the magnifier.

## Try it

These steps use conda and Python 3.11. For the built-in demo and the magnifier, install only the small package
list below. In Windows PowerShell, from the project folder:

```powershell
conda create -n findsee python=3.11
conda activate findsee
python -m pip install -r ci/runtime.txt
$env:PYTHONPATH = "src;."
python -m findsee.app --mode1 demo --port 7860
```

Open <http://127.0.0.1:7860>. The `demo` option uses built-in Mode 1 examples and needs no model download.
On macOS or Linux, use `export PYTHONPATH=src:.` instead. If the port is taken or reserved (some Windows laptops
reserve 7779–7878), choose another, for example `--port 8860`.

- **Mode 1:** press a quick-query button such as **快速查詢：遙控器**, or type "遙控器在哪裡" and press
  **查詢位置**. When the boxed photo appears, press **放大看** to magnify the item.
- **Mode 2:** press **載入示範藥袋** (sample medicine bag) or upload a picture, choose a vision mode (**視覺模式**)
  and press **增強影像**.

The full version needs `python -m pip install -r requirements.txt` plus the Mode 1 detector (PyTorch, YOLO-World
and CLIP, about 380 MB of weights downloaded on first start) for real photo and video detection, and for the
optional text recognition (OCR, which may download its own models on first use); see
[the setup guide](docs/project/ENVIRONMENT.md). The voice version is described in
[Part B voice search](docs/zh-TW/PART_B_VOICE.md) (Traditional Chinese).

## Privacy and safety

- The demo above processes images on this computer. Keep the default local address (`127.0.0.1`) and leave public
  sharing off. The optional speech recognition and spoken answers also run locally. Before turning on the optional
  photo descriptions, switch off Ollama's cloud features as the setup guide explains.
- Use only pictures you are allowed to use, without people's faces or personal details.
- Mode 2 makes text easier to see. Text recognition can make mistakes, and FindSee does not interpret
  prescriptions or give dosage advice: always check medicine with a pharmacist or doctor.

## Status (2026-12-15)

Both modes and the web app work, with automated tests on Windows, macOS and Linux. Still in progress: measuring
detection and readability with the team's own photos and reader tests, checking the voice version on team
computers, and the final presentation. The development log is in [PROGRESS.md](PROGRESS.md).

## Team

賴聲愷 · 潘仲奇 · 廖彥翔 · 邱廷軒. Who builds what: [work split](docs/project/WORK_SPLIT.md).

Developers and coding agents: start with [DEVELOPMENT.md](DEVELOPMENT.md).
