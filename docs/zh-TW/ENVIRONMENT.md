# 開發與執行環境

> **繁體中文閱讀版（僅供組員與訪客參考）**｜[English original](../project/ENVIRONMENT.md)｜[繁體中文入口](../../README.zh-TW.md)｜[文件總覽](README.md)
> 本文件為人工閱讀用之繁體中文翻譯；AI 開發代理（Claude / Codex / Gemini）與自動化工具仍以英文原版為唯一規範來源。

**狀態：Part A、C、D 已驗證（2026-12-14 更新；Part C + `eval/` / PP-OCR + Part D `gradio==6.32.0` 已於 `requirements.txt` 鎖定版本；Part A CPU 偵測器於 2026-12-12 驗證）。**
`numpy==2.3.5`、`opencv-contrib-python==4.10.0.84`（`cv2` 4.10.0）、`pillow==13.0.0`、`pytest==9.2.0`、`paddlepaddle==3.3.1`、`paddleocr==3.7.0`（`paddlex==3.7.2`）與 `gradio==6.32.0` 已於下方 Windows 10 筆電的 conda `findsee` 環境中安裝並驗證。Part B 語音套件（選用，`requirements-voice.txt`）已用合成語音驗證，詳見下文。組員完成本機環境建置後，請於下方機器清單記錄實際安裝內容；套件異動由使用者自行執行（保護機制會拒絕 AI 代理工作階段執行 `pip` / `conda` / `uv` 套件變更，`CLAUDE.md` 規則 5.5）。

## 模式一 CPU 偵測器

2026-12-12 已在 Windows 筆電同時匯入 `torch==2.15.0+cpu`、`torchvision==0.29.2+cpu`、`ultralytics==8.4.235`、CLIP 與 OpenCV 4.10.0，並通過 CPU NMS 檢查。安裝基本相依套件後，在 `findsee` 執行下列指令。最後一行保留 PaddleOCR 使用的 `opencv-contrib-python` 作為唯一的 `cv2` 來源。

```powershell
python -m pip install torch==2.15.0 torchvision==0.29.2 --index-url https://download.pytorch.org/whl/cpu
python -m pip install matplotlib polars nvidia-ml-py ultralytics-thop ultralytics-platform "git+https://github.com/ultralytics/CLIP.git"
python -m pip install --no-deps ultralytics==8.4.235
```

兩個不納入 git 的權重檔（`models/yolov8s-worldv2.pt` 取自 Ultralytics v8.4.0 版本，`models/clip/ViT-B-32.pt` 取自 CLIP 官方模型庫，共約 380 MB）會在 `python -m findsee.app` 第一次啟動時自動下載，且只有 SHA-256 與 `change_log/2026-12-12_14-47_part-a-mode1.md` 相符才會使用（`src/findsee/mode1/weights.py`）。攝影機 CLI 與評估程式不會自動下載。檢查套件並驗證既有檔案：`python scripts/fetch_mode1_weights.py --check`（不加 `--check` 時也會下載缺少的權重）。

## 選用 CUDA 加速

`python start.py`、`python -m findsee.app` 和 `python -m findsee.mode1` 預設為 `--device auto`，
優先使用可用的 NVIDIA GPU。啟動摘要會顯示 `device=auto->cuda`，或 `device=auto->cpu` 與改用 CPU 的原因。
加上 `--device cpu` 可指定所有功能只使用 CPU。一般安裝仍使用 CPU 版套件，評估也保留 CPU 預設值。
`--device cuda` 要求本機物品偵測器使用 CUDA，會先檢查 torch、torchvision 和 GPU 非極大值抑制運算。
兩個選項都讓語音辨識和文字辨識各自判斷能否使用 GPU，不支援時仍可用 CPU。輕量示範不載入物品偵測器。

本次在 Windows 10、Python 3.11、RTX 3060 Laptop（驅動程式 621.01）上實測。已完成基本安裝後，在專案根目錄、
已啟用的 `findsee` 環境中執行以下選用指令。首次安裝時請使用空的目標資料夾。這兩個套件只放在專案忽略的目錄，
啟動器不會自動安裝，也不會替換環境中的 CPU 版本。

```powershell
python -m pip --isolated install --disable-pip-version-check --no-deps --no-cache-dir --only-binary=:all: --target .cache/findsee-cu130 --index-url https://download.pytorch.org/whl/cu130 torch==2.14.1+cu130 torchvision==0.29.1+cu130 --timeout 120 --retries 3 --progress-bar off
python start.py --port 8860
```

在專案內執行上面三個本機指令時，都會自動尋找 `.cache/findsee-cu130` 中的完整套件組合。
使用 `--device cpu` 會略過這個目錄。啟動時不會更改原本的環境或驅動程式。
已在 GPU 上驗證 YOLO-World、CLIP 及 Whisper 的合成語音辨識。原有的 PaddlePaddle 3.3.1
只支援 CPU，未更動顯示卡驅動程式。

## Part B 語音找物（選用）

兩個分頁預設只顯示「語音輸入」。按一次開始，再按一次停止。辨識後可先修改文字，再按「查詢位置」或「執行語音指令」。
要測試合成語音檔，請到「全域設定」勾選「顯示語音檔上傳選項」。自動播放也可在這裡切換，兩項偏好都由瀏覽器記住。
找東西只念簡短地點，原本的時間說明留在畫面上。智慧放大鏡的語音指令只念操作確認。辨識結果旁的喇叭使用瀏覽器提供的本機中文語音，沒有本機語音時不會改用網路服務。

只要已安裝以下套件與模型（`python start.py` 會自動安裝），`python -m findsee.app` 的「找東西」分頁就會多出麥克風、「語音辨識結果（你說的話）」與語音回答，模式二也能用語音下指令。缺少它們或加上 `--no-voice` 時，應用程式只用文字執行並顯示原因。逐步說明見 [Part B 語音找物](PART_B_VOICE.md)。Windows 10 筆電的 conda `findsee`（Python 3.11.18）已用 faster-whisper 1.2.1、CTranslate2 4.9.3 辨識瀏覽器上傳的合成 WAV，並以 Microsoft Hanhan Desktop（zh-TW）回答。使用者確認聽到聲音。尚未測試真人錄音。

模式二可用語音調整控制項、載入示範藥袋或增強影像。按「語音輸入」，一次說一個指令，再按一次停止。在畫面上方確認或修改文字，按「執行語音指令」才會套用。按「取消」或 Esc 可放棄這次指令。語音指令不會啟動 OCR 或朗讀。開啟自動播放時，按「辨識文字 (OCR)」後，瀏覽器會先念出「僅供參考，以藥師說明為準」，再朗讀當次辨識結果。按辨識結果右側的喇叭可停止或重播。切換分頁也會停止朗讀。

介面內建[台北黑體 Taipei Sans TC Beta](https://drive.google.com/drive/u/0/folders/1OJOOly6jo9RID3EE2f7S3N7T-8ZWPv6N)的標準體和粗體，隨附 [SIL 開放字型授權](../../src/findsee/app/assets/TaipeiSansTC-OFL.txt)。兩個字重都由本機提供，無須另外安裝字型。

開啟智慧放大鏡時，若 `.cache/paddlex/official_models/` 內已有 PaddleOCR 3.7.0 所需的五個完整模型，系統會在背景準備辨識引擎，不會送出圖片。若隨即按下「辨識文字」或模型不齊，第一次辨識仍需等待載入。
在 Windows 上核對過 `chinese_cht` 預設的五個模型名稱，皆與預先載入的模型一致。兩種載入方式在一張合成範例上得到相同文字。[本機檢查紀錄](../../work/codex-main/D-20261216T1622Z-codex-bde6/SESSION.md)列出限制。更新 PaddleOCR 版本時應重新核對模型名稱。

| 項目 | 安裝內容 | 說明 |
|---|---|---|
| 語音辨識 | `python -m pip install -r requirements-voice.txt`（`faster-whisper==1.2.1`） | 本機程式首次收到語音時優先嘗試 CUDA，無法使用時改用 CPU int8。評估預設使用 CPU。 |
| Whisper 模型 | `Systran/faster-whisper-small`（已是 CTranslate2 格式），放在 `models/faster-whisper-small/` | 須含 `model.bin` 與 `tokenizer.json`；以 `local_files_only=True` 載入，執行時不連線查詢模型庫；其他資料夾用 `--whisper-model` 指定 |
| 語音回答 | Windows `zh-TW` 桌面（SAPI）語音，或 `PATH` 上的 eSpeak NG 及其華語（`cmn`）語音 | 優先使用 Windows 語音，eSpeak NG 為備援；兩者皆無時仍會顯示文字與照片 |
| 相對位置描述 | 選用：本機 Ollama 加上支援圖片的模型，並以停用雲端功能的方式啟動 | `--vision-model <本機模型名稱>`，詳見下文 |

```powershell
python -m pip install -r requirements-voice.txt
$env:HF_HOME = "$PWD\.cache\huggingface"
python -c "from huggingface_hub import snapshot_download; snapshot_download('Systran/faster-whisper-small', revision='536b0662742c02347bc0e980a01041f333bce120', local_dir='models/faster-whisper-small', token=False)"
$env:PYTHONPATH = 'src;.'
python -m findsee.app --voice --port 8860
```

主程式請沿用預設的本機位址，不可搭配 `--share` 或 `--mode1 demo`。以下兩個選項僅限 `python -m findsee.mode1` 使用。`--whisper-model <資料夾>` 與 `--vision-model <模型名稱>` 都必須搭配 `--voice`。模型名稱會在啟動時、開啟紀錄或攝影機之前檢查，含 `cloud`、`/` 或 `@` 的名稱一律拒絕。這項檢查無法確認伺服器本身已離線。使用真實照片前，請以僅限本機的方式啟動 Ollama：設定 `OLLAMA_NO_CLOUD=1`（或在 `~/.ollama/server.json` 設定 `"disable_ollama_cloud": true`），重新啟動 Ollama，並確認伺服器紀錄顯示已停用雲端（[Ollama 常見問題](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features)）。設定模型後，每次有找到紀錄的提問最多送出一張帶框裁圖到 `127.0.0.1:11434`（不經代理伺服器、不跟隨轉址），錄音一律不會送出。請求失敗時，回答會改用紀錄的時間與地點。

評估程式 `python -m eval.eval_voice --manifest data/private/voice.csv --split dev` 會輸出字元錯誤率（CER）、意圖與地點正確率、查到與查不到的次數，以及 **WAV 檔產生完成**的延遲（答案檔寫好，不是實際開始播放）。它只用 Part A 已提交的固定示範照片建立全新紀錄來回答，不會讀取家中的歷史紀錄；在具備播放計時的 E2 正式流程完成前，會拒絕 `--split test`。合成語音評估請加 `--synthetic`。

## 專案環境（關鍵指示 3）

以下任一形式皆符合保護機制規範：

- conda 環境 **`findsee`**（啟動代理前先啟用，或於每道指令中鎖定：`conda run -n findsee --no-capture-output python ...`）；
- 位於**專案資料夾內**的虛擬環境 `.venv/`（啟用後執行，或直接執行 `.venv/bin/python ...`／Windows 上的 `.venv\Scripts\python ...`，或使用 `uv run ...`）。

Python 版本：建議 **3.11**；Windows 10 上 conda `findsee` 的 **3.11.18** 已針對 Part C 與 Part D `eval/` / PP-OCR 套件完成驗證（Windows、macOS 與 Linux 皆有對應 wheel；安裝其餘 Part B ASR／VLM／TTS 套件時請再次確認 wheel 支援狀況）。

## 建議套件（依部分區分）

| 部分 | 套件（僅列名稱；實際安裝版本請鎖定於 `requirements.txt`） |
|---|---|
| 全體 | `numpy`、`opencv-contrib-python`（乾淨取代 `opencv-python`，使 `cv2/` 與 `paddleocr` 共存時只有單一維護來源）、`pillow`、`pytest` |
| A | `ultralytics`（YOLO / YOLO-World / YOLOE）、`torch` + `torchvision`（依機器選用 CPU 或對應 CUDA 版本） |
| B | 已實作：`faster-whisper==1.2.1`（`requirements-voice.txt`）、瀏覽器錄音（Gradio）、作業系統的離線語音（Windows SAPI `zh-TW` 或 eSpeak NG）、選用的本機 Ollama HTTP API（不需 SDK，不使用雲端 VLM）；見上方「Part B 語音找物」 |
| C | `opencv-contrib-python`（CLAHE、濾波器、自適應二值化；取代 `opencv-python`） |
| D | `gradio`（已確定採用 `gradio==6.32.0`，D6）；`paddlepaddle` + `paddleocr`（供 `eval/ocr.py` 使用支援繁體中文 `chinese_cht` 之 PP-OCR；Windows CPU 環境已驗證須搭配 `enable_mkldnn=False`） |

供使用者自行執行的環境建置範例指令（切勿由 AI 代理執行）：

```bash
conda create -n findsee python=3.11.18
conda activate findsee
pip install -r requirements.txt
# 若需使用本機模式一偵測，請再執行上方「模式一 CPU 偵測器」的三行指令。
```

## 快取與模型權重（位於專案內，受 git 忽略）

| 項目 | 路徑 | 指定方式 |
|---|---|---|
| YOLO / YOLO-World / YOLOE 權重 | `models/` | 明確將路徑傳入 Ultralytics |
| faster-whisper 模型（Part B） | `models/faster-whisper-small/` | `findsee.voice.asr.DEFAULT_MODEL` 的預設值；以 `--whisper-model`／`--model-dir` 指定 |
| Hugging Face 快取 | `.cache/huggingface/` | `HF_HOME` |
| PyTorch hub 快取 | `.cache/torch/` | `TORCH_HOME` |
| PaddleX / PP-OCR 快取 | `.cache/paddlex/` | `PADDLE_PDX_CACHE_HOME` |
| Ultralytics 執行輸出 | `runs/` | 預設路徑；絕不提交至 git |

下載模型權重由使用者決定（保護機制於 `curl` / `wget` 前會先詢問）；一旦使用者同意採用該模型，函式庫於首次使用時自行抓取權重是可以接受的。

## 環境變數名稱（實際數值存放於 `.env`，AI 代理絕不讀取）

| 名稱 | 用途 |
|---|---|
| `FINDSEE_VLM_PROVIDER` | `cloud` 或 `local`（審查決策 D2） |
| `FINDSEE_VLM_MODEL` | VLM 模型名稱 |
| `GEMINI_API_KEY` / `OPENAI_API_KEY` | 雲端 VLM API 金鑰（依所選服務商設定） |
| `FINDSEE_DATA_DIR` | 選填，覆寫預設 `data/` 路徑 |
| `HF_HOME`, `TORCH_HOME`, `PADDLE_PDX_CACHE_HOME` | 上表所列之各項快取路徑 |

## AI 代理啟動變數

| 名稱 | 作用 |
|---|---|
| `FINDSEE_AGENT_ROLE=ADVISOR` | 將 Claude 工作階段設為 ADVISOR：僅能寫入 `advisor/claude/`（保護機制 R5） |
| `FINDSEE_ALLOW_HARNESS_EDIT=1` | 由使用者於單次工作階段中允許編輯 harness（保護機制 R4）；AI 代理絕不可自行設定 |

## 機器清單

| 組員 / 部分 | 作業系統（OS） | CPU | GPU（VRAM） | 環境形式 | Python | 驗證日期 |
|---|---|---|---|---|---|---|
| *待定（TBD）* / A, C, D（開發用筆電；D7 尚待決定） | Windows 10 Home 10.0.19045 (AMD64), 16 GB RAM | Intel Core i7-11370H @ 3.30 GHz (4C / 8T) | Intel Iris Xe Graphics（啟用中）；NVIDIA GeForce RTX 3060 Laptop GPU（6144 MiB，驅動程式 621.01，2026-12-16 以獨立套件驗證 CUDA） | conda `findsee`（`requirements.txt`：`numpy==2.3.5`, `opencv-contrib-python==4.10.0.84`, `pillow==13.0.0`, `pytest==9.2.0`, `paddlepaddle==3.3.1`, `paddleocr==3.7.0`, `gradio==6.32.0`；Part A：`torch==2.15.0+cpu`, `torchvision==0.29.2+cpu`, `ultralytics==8.4.235`, CLIP） | 3.11.18 | 2026-12-14（`part-a/mode1` 測試 `1531 passed, 1 skipped`）；Part A CPU 偵測器 2026-12-12；`gradio==6.32.0` 2026-12-01 |
| *其他組員待定（TBD）* | | | | | | |
