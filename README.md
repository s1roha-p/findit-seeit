# FindSee — 幫長輩找得到也看得清

**A home assistant that helps older adults find their things and read small print.**
[繁體中文](README.zh-TW.md) · [Developer guide](DEVELOPMENT.md)

FindSee is the final project of *Introduction to Multimedia Technology* (多媒體技術概論). It runs on an ordinary
laptop and has two modes:

- **Mode 1 · 找東西 (find things).** Take or upload photos or short videos of the places where things are usually
  left, and FindSee looks for seven everyday items: reading glasses, medicine bag, remote control, keys, wallet,
  phone and cup. Ask "遙控器在哪裡？" and it tells you where and when it last saw the item and shows the photo with
  the item boxed. **我的物品 (My Items)** learns one particular object from one to three close-up photos. You can
  also ask by voice and hear the answer.
- **Mode 2 · 看得清 (see clearly).** A magnifier that prepares the image for eyes with cataract or macular
  degeneration: crop and zoom, noise removal, local contrast, sharpening, and a high-contrast or color-corrected
  display, for medicine bags, appointment slips and menus. **放大看** sends the boxed item from Mode 1 straight to
  the magnifier.

## Try it

You need Python (3.8 or newer, to run the launcher) and Git. [Miniconda](https://docs.conda.io/en/latest/miniconda.html)
is recommended. From the project folder, in any terminal (Windows, macOS or Linux):

```
python start.py --port 8860
```

The first run sets everything up after asking you once:
- **Environment.** It asks which conda environment to use (press Enter for `findsee`), tells you if it already
  exists, and creates it with Python 3.11 if needed; the choice is remembered. Without conda,
  it creates a `.venv` in the project folder instead.
- **Packages.** It installs the full version: about 2–3 GB, including PyTorch, YOLO-World and CLIP for real photo
  and video detection, plus local speech recognition for voice.
- **Models.** It fetches the speech-recognition model (about 480 MB); the app then downloads the Mode 1 models
  (about 380 MB, checked before use).

Later runs start straight away. Open <http://127.0.0.1:8860>. If that port is taken, choose another.
`python start.py check` shows what it would do and changes nothing; `python start.py --help` lists the options.

- **Mode 1:**
  1. Upload a photo or a short video (up to 60 s) of a place where things are left.
  2. Enter the room and press **偵測並儲存** (or **偵測影片並儲存**).
  3. Type "遙控器在哪裡" and press **查詢位置**, or pick an item from the **快速查詢** list next to it (edit the
     list under **編輯快速查詢**).

  To try it without your own pictures, press **載入示範場景** first. When the boxed photo appears, press **放大看**
  to magnify the item. Uploaded photos can be previewed and deleted under **管理上傳的照片**.
- **Mode 2:** press **載入示範藥袋** (sample medicine bag) or upload a picture, choose a vision mode (**視覺模式**)
  and press **增強影像**. The **⚙ 設定** button next to the vision modes opens the detailed settings.

**Light demo.** `python start.py --mode1 demo --port 8860` installs only a few packages and downloads no models.
Mode 1 then answers from built-in examples and has no upload.

**Voice** is on by default in the full version. In the voice box next to the question box, record or upload a
spoken question such as "遙控器在哪裡" with the text box empty, and FindSee answers aloud; Mode 2 takes spoken
commands such as "放大一點" but never reads text aloud. Voice works only on this computer (`127.0.0.1`); if its
packages or model are missing, the app starts without it and prints why. `python start.py --no-voice --port 8860`
skips it. It has been checked on one
Windows laptop with an uploaded synthetic recording; the live microphone and real older voices are not tested
yet. Details: [Part B voice search](docs/zh-TW/PART_B_VOICE.md) (Traditional Chinese). Manual setup and OCR are
covered in the [developer guide](DEVELOPMENT.md) and the [setup guide](docs/project/ENVIRONMENT.md).

## Privacy and safety

- FindSee processes images on this computer. Keep the default local address (`127.0.0.1`) and leave public
  sharing off. The optional speech recognition and spoken answers also run locally. Before turning on the optional
  photo descriptions, switch off Ollama's cloud features as the setup guide explains.
- Use only pictures you are allowed to use, without people's faces or personal details.
- Mode 2 makes text easier to see. Text recognition can make mistakes, and FindSee does not interpret
  prescriptions or give dosage advice: always check medicine with a pharmacist or doctor.

## Status (2026-12-15)

Both modes and the web app work, with automated tests on Windows, macOS and Linux. Still in progress: measuring
detection and readability with the team's own photos and reader tests, testing voice with a live microphone
and real speakers, and the final presentation. The development log is in [PROGRESS.md](PROGRESS.md).

## Team

賴聲愷 · 潘仲奇 · 廖彥翔 · 邱廷軒. Who builds what: [work split](docs/project/WORK_SPLIT.md).

Developers and coding agents: start with [DEVELOPMENT.md](DEVELOPMENT.md).
