# 開發與執行環境

> **繁體中文閱讀版（僅供組員與訪客參考）**｜[English original](../project/ENVIRONMENT.md)｜[繁體中文入口](../../README.zh-TW.md)｜[文件總覽](README.md)
> 本文件為人工閱讀用之繁體中文翻譯；AI 開發代理（Claude / Codex / Gemini）與自動化工具仍以英文原版為唯一規範來源。

**狀態：Part A、C、D 已驗證（2026-12-14 更新；Part C + `eval/` / PP-OCR + Part D `gradio==6.32.0` 已於 `requirements.txt` 鎖定版本；Part A CPU 偵測器於 2026-12-12 驗證）。**
`numpy==2.3.5`、`opencv-contrib-python==4.10.0.84`（`cv2` 4.10.0）、`pillow==13.0.0`、`pytest==9.2.0`、`paddlepaddle==3.3.1`、`paddleocr==3.7.0`（`paddlex==3.7.2`）與 `gradio==6.32.0` 已於下方 Windows 10 筆電的 conda `findsee` 環境中安裝並驗證。Part B（ASR／VLM／TTS）套件目前仍為尚未驗證之建議清單。組員完成本機環境建置後，請於下方機器清單記錄實際安裝內容；套件異動由使用者自行執行（保護機制會拒絕 AI 代理工作階段執行 `pip` / `conda` / `uv` 套件變更，`CLAUDE.md` 規則 5.5）。

## 模式一 CPU 偵測器

2026-12-12 已在 Windows 筆電同時匯入 `torch==2.15.0+cpu`、`torchvision==0.29.2+cpu`、`ultralytics==8.4.235`、CLIP 與 OpenCV 4.10.0，並通過 CPU NMS 檢查。安裝基本相依套件後，在 `findsee` 執行下列指令。最後一行保留 PaddleOCR 使用的 `opencv-contrib-python` 作為唯一的 `cv2` 來源。

```powershell
python -m pip install torch==2.15.0 torchvision==0.29.2 --index-url https://download.pytorch.org/whl/cpu
python -m pip install matplotlib polars nvidia-ml-py ultralytics-thop ultralytics-platform "git+https://github.com/ultralytics/CLIP.git"
python -m pip install --no-deps ultralytics==8.4.235
```

兩個不納入 git 的權重檔（`models/yolov8s-worldv2.pt` 取自 Ultralytics v8.4.0 版本，`models/clip/ViT-B-32.pt` 取自 CLIP 官方模型庫，共約 380 MB）會在 `python -m findsee.app` 第一次啟動時自動下載，且只有 SHA-256 與 `change_log/2026-12-12_14-47_part-a-mode1.md` 相符才會使用（`src/findsee/mode1/weights.py`）。攝影機 CLI 與評估程式不會自動下載。檢查套件並驗證既有檔案：`python scripts/fetch_mode1_weights.py --check`（不加 `--check` 時也會下載缺少的權重）。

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
| B | `faster-whisper` 或 `openai-whisper`、`sounddevice` 或 UI 內建錄音元件、一套 TTS 套件；若選用雲端 VLM 則另安裝對應服務商 SDK |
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
| Whisper / faster-whisper 模型 | `models/whisper/` | 透過 `download_root` 或模型路徑參數指定 |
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
| *待定（TBD）* / A, C, D（開發用筆電；D7 尚待決定） | Windows 10 Home 10.0.19045 (AMD64), 16 GB RAM | Intel Core i7-11370H @ 3.30 GHz (4C / 8T) | Intel Iris Xe Graphics（啟用中）；NVIDIA GeForce RTX 3060 Laptop GPU（已偵測，PnP 狀態 Unknown / `nvidia-smi` 權限遭拒，VRAM 未驗證；目前皆為 CPU-only 執行） | conda `findsee`（`requirements.txt`：`numpy==2.3.5`, `opencv-contrib-python==4.10.0.84`, `pillow==13.0.0`, `pytest==9.2.0`, `paddlepaddle==3.3.1`, `paddleocr==3.7.0`, `gradio==6.32.0`；Part A：`torch==2.15.0+cpu`, `torchvision==0.29.2+cpu`, `ultralytics==8.4.235`, CLIP） | 3.11.18 | 2026-12-14（`part-a/mode1` 測試 `1531 passed, 1 skipped`）；Part A CPU 偵測器 2026-12-12；`gradio==6.32.0` 2026-12-01 |
| *其他組員待定（TBD）* | | | | | | |
