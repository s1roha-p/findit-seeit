# FindSee — 幫長輩找得到也看得清

**A home assistant that helps older adults find their things and read small print.**
[繁體中文](README.zh-TW.md) · [Developer guide](DEVELOPMENT.md)

![FindSee on desktop with the search box, quick picks, voice input and live camera option](docs/images/findsee-desktop.png)

FindSee is the final project of *Introduction to Multimedia Technology* (多媒體技術概論). It runs on an ordinary
laptop and has two modes:

- **Mode 1 · 找東西 (find things).** Take or upload photos or short videos of the places where things are usually
  left, and FindSee looks for seven everyday items: reading glasses, medicine bag, remote control, keys, wallet,
  phone and cup. Ask "遙控器在哪裡？" and it shows where and when the item was last seen and draws
  a box around it in the photo. **我的物品 (My Items)** learns one particular object from one to three close-up photos. You can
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

- **找東西 (Mode 1)**
  1. Open **新增照片或拍照** for a photo or **上傳短影片** for a video of up to 60 seconds.
  2. Enter the room and press **偵測並儲存** (or **偵測影片並儲存**).
  3. Type "遙控器在哪裡" and press **查詢位置**, or pick an item from the **快速查詢** list next to it (edit the
     list under **編輯快速查詢**).

  The search card folds on submit or when scrolling down. Scroll back to the top or press **重新查詢**
  to reopen it. Tap outside **快速查詢** to dismiss the list without searching.
  Press **放大看** to magnify the boxed item.
  **載入示範場景** adds sample photos to this computer's search history. Remove them under **管理上傳的照片**.
  To demonstrate live detection on this computer, use **開啟相機**. The browser preview shows numbered boxes
  and a matching legend. It creates no search history. Keep people out of view and press **停止預覽** when done.
- **智慧放大鏡 (Mode 2)** opens a sample with **載入示範藥袋** or accepts a picture. Choose a preset and
  press **增強影像**. On wide screens the presets sit to the left of the bottom action buttons.
  The bottom controls stay visible, take less space as you scroll down and return to full size at the top.
  On phones, tap the up arrow beside the two floating buttons to choose a preset. On desktop,
  choose directly from the visible presets. Tap the gear for six adjustments and their explanations.
  **完成** closes the floating settings. **辨識文字 (OCR)** moves to the result as processing begins.
  Recognized text stays visible in violet. Tap **狀態** for details. Errors open automatically.

**大字** enlarges the text. Choose **使用說明** on desktop or the question mark on mobile for help.
In **全域設定**, choose **淺色**
(light, the default) or **深色** (navy blue). Short transitions follow your device's reduced-motion preference.
Changing the interface theme leaves photos and their colors untouched. Choose automatic layout,
desktop or a phone view that fits the window height. This browser remembers your choices.
Both tabs use the same scrollbar and include Taipei Sans TC for offline use. Opening a section in
**照片與紀錄** closes the previous section and brings its heading just below **重新查詢**.
An uploaded photo moves to the top of the magnifier. Find **載入示範藥袋** below the video option.
On desktop, the buttons stay in pairs
and the selected section opens below both buttons. On phones, the search box and magnifier safety
notice appear directly below the tabs. The question mark opens the instructions.

| Find photos and records in dark mode | Adjust the magnifier on a phone |
| :---: | :---: |
| ![The compact search button and six color-coded sections for photos and records](docs/images/findsee-library.png) | ![The built-in sample with the preset picker open above the enhance and OCR buttons](docs/images/findsee-magnifier.png) |

**Light demo.** `python start.py --mode1 demo --port 8860` installs only a few packages and downloads no models.
Mode 1 then answers from built-in examples and has no upload.

**Voice** runs locally on `127.0.0.1` when its packages and model are present. Tap **語音輸入**, ask
“遙控器在哪裡？”, then tap the red button to stop. Check or correct the words in the search box and
press **查詢位置**. FindSee speaks the short
location summary. The dated sentence stays on screen. **播放語音回答** replays the summary.
**全域設定** lets you disable automatic playback or enable audio file uploads, which are hidden by default.
In the magnifier, press **語音輸入**, say “放大一點” and press again to stop.
Review or edit the command at the top, then choose **執行語音指令** or **取消**.
Commands speak only the operation confirmation. With automatic playback enabled (the default),
pressing **辨識文字 (OCR)** reads the new result aloud after the safety notice. Switch this off in
**全域設定** for manual playback. The speaker beside **文字辨識結果 (OCR)** stops or replays
the reading. The browser needs an installed Mandarin voice. OCR can make mistakes.
Always follow your pharmacist's instructions.
Use `--no-voice` for text only. [Voice testing](docs/zh-TW/PART_B_VOICE.md) used synthetic input.

**GPU acceleration** is automatic. `python start.py` prefers a working NVIDIA CUDA installation and falls
back to CPU. Use `--device cpu` to force CPU or `--device cuda` to require GPU detection.
See [CUDA setup](docs/project/ENVIRONMENT.md#optional-cuda)
and the [developer guide](DEVELOPMENT.md).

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
