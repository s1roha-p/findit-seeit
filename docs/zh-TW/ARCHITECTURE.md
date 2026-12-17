# 系統架構與介面規格

> **繁體中文閱讀版（僅供組員與訪客參考）**｜[English original](../project/ARCHITECTURE.md)｜[繁體中文入口](../../README.zh-TW.md)｜[文件總覽](README.md)
> 本文件為人工閱讀用之繁體中文翻譯；AI 開發代理（Claude / Codex / Gemini）與自動化工具仍以英文原版為唯一規範來源。

**目前狀態。** 模式二處理流程、即時攝影機檢視、展示用 CLI、攝影機效能基準測試與評估工具均已實作完成。Part D Round 8 新增了共用設定與資料型別，以及含離線模式一展示後端的 Gradio 整合網頁介面，並接通模式二影像增強、ROI 銜接與符合用藥安全的 OCR 路徑。Part A 已支援本機文字查詢、單次或定時拍攝、YOLO-World 偵測與 SQLite 最後目擊紀錄查詢。Part B 另提供可選用的本機語音查詢（`--voice`，見下方資料流）。

在專案根目錄開啟 PowerShell，啟用 conda `findsee` 後設定 `$env:PYTHONPATH='src;.'`，再執行 `python -m findsee.mode1 --port 7863` 查詢本機紀錄。上傳已取得同意的照片或透過瀏覽器拍照，填寫地點後按「偵測並儲存」。上傳照片使用上傳時間。可用 `tests/fixtures/mode1/desk.png` 查詢「手機」或「遙控器」，再將裁切影像傳至模式二。沒有攝影機時，可在「上傳短影片」上傳短片（每秒取一張、只讀前 60 秒，每種物品只儲存最佳一張；上傳的影片只暫存在本機 `data/runtime/` 的 Gradio 暫存區，由程式定期清除）。

加上 `--camera 0 --location desk` 可在開啟介面前拍攝一張已取得同意的照片。若要在伺服器運作期間重複拍攝，可再加上 `--interval-seconds 60`，此例會在每次處理完畢後等候 60 秒。偵測功能需要 `models/yolov8s-worldv2.pt` 和 `models/clip/ViT-B-32.pt`。系統會在啟動、拍攝與查詢時清除過期照片。

依使用者於 2026-12-13 的決定，為方便團隊展示測試，`python -m findsee.app` 暫時預設使用 `--mode1 local`（搭配 Small Fused 排序與同義詞提示詞：`--mode1-model small --mode1-rescue on`，CLIP 開啟時排序預設為 `fused`、提示詞預設為 `synonyms`），提供本機照片／短影片偵測、「載入示範場景」、「精細偵測並儲存」與「我的物品」個人比對。執行 `python -m findsee.app --mode1 demo` 可使用不需權重的離線示範。本機模式首次啟動會自動下載缺少的權重檔（約 380 MB，經 SHA-256 驗證），離線或驗證失敗時才會回報錯誤，且禁止 `--share`。啟動時會顯示要求與實際使用的後端及模式一選項。

兩種模式都可在模式二上傳短影片。選擇前 60 秒內的時間並按「擷取影像」，系統會取該時間點或之後的第一張可用影格，長邊上限為 1280 像素，並清除舊的增強結果及 OCR 文字。Gradio 會在本機暫存上傳檔案。模式二不會新增目擊紀錄，按下「增強影像」後才執行原有的單張影像處理流程。

當程式碼與本文件不一致時，一律以程式碼為準並回頭修正本文件（`CLAUDE.md` 規則 5.13）。

## 資料流

`python -m findsee.mode1 --voice` 在原有找物分頁啟用語音查詢與回答，沿用 Part A 目擊紀錄及「放大看」功能。Whisper 和語音合成在本機執行。預設用紀錄回答位置，也可選擇由停用雲端功能的本機 Ollama 讀取帶框裁圖。操作與評估詳見 [Part B 語音找物](PART_B_VOICE.md)。

完整版本在本機且具備語音套件及模型時會自動啟用語音，輕量示範則使用內建範例。瀏覽器相機預覽每次只送一張畫面給本機偵測器，回傳編號方框和清單，預覽本身不會存檔或新增目擊紀錄。定時攝影機則顯示最近一次擷取的結果。只有定時拍攝、指定拍攝或明確儲存才會寫入紀錄。裝置設定見[環境設定](ENVIRONMENT.md)。

兩個分頁都會在錄音完成後於本機辨識語音，使用者可修改文字再送出。「找東西」顯示簡短地點和原本的時間說明，查到物品時只朗讀前者。「智慧放大鏡」的語音指令只念固定操作確認與提示。開啟自動播放時，使用者按下「辨識文字 (OCR)」後，瀏覽器會用本機中文語音先朗讀安全提醒，再念出當次辨識結果。切換分頁、更換圖片或關閉自動播放會取消朗讀。喇叭按鈕可手動播放或停止。朗讀不會把文字送回伺服器。視覺模式和調整項目在原位與浮動面板共用一組控制項。模式二可接收上傳照片或來自模式一的裁切區域。

兩個分頁共用瀏覽器捲軸。應用程式以唯讀路徑提供台北黑體的兩個字重和授權文件，無須連線下載字型。

開啟智慧放大鏡時，若本機已有完整的五個模型，系統會先準備辨識引擎。這個步驟不接收圖片，按「辨識文字」後才會開始處理圖片。

```
Mode 1 (find)                                                   Mode 2 (see)
camera ──► capture (A) ──► detect (A) ──► MemoryStore (A)       camera / photo ──► enhance(image, preset) (C)
                                              │                                         │
mic ──► asr (B) ──► intent (B) ──► last_seen(item) (A)                                  ▼
                                              │                                   display (D)
                                              ▼                                         ▲
                              describe_location (B, VLM, one call)                      │
                                              │                 "放大看" handoff (D): crop of the sighting box
                                              ▼                                         │
                                 tts (B) ──► speaker; boxed photo ──► app (D) ─────────┘
```

## 套件目錄結構

```
src/findsee/
  __init__.py
  config.py            # repository-relative paths, item labels and aliases, defaults, and data directory lookup
  types.py             # shared frozen records and Mode 2 Preset
  mode1/               # Part A
    __init__.py        # public Mode 1 exports
    __main__.py        # python -m findsee.mode1 (local viewer; optional --camera / --interval-seconds)
    backend.py         # LocalBackend: photo/video indexing, history browsing, text queries
    capture.py         # take_snapshot(), save_web_frame(), read_snapshot()
    detect.py          # Detector.detect() (YOLO-World; CLIP rescue, fused ranking, synonym prompts)
    memory.py          # MemoryStore (SQLite WAL, JPEG retention and orphan pruning)
    personal.py        # PersonalItems: local close-up registration and ORB/color matching
    personal_ui.py     # "我的物品" Gradio panel
    scene.py           # index_demo_scene() for "載入示範場景"
    ui.py              # Mode 1 local photo/video/history Gradio panel
    weights.py         # SHA-256 verified Mode 1 weight list and download helper
  voice/               # Part B (opt-in: python -m findsee.mode1 --voice)
    __init__.py        # package marker
    asr.py             # transcribe()
    backend.py         # VoiceBackend (LocalBackend subclass with ASR, TTS, optional local VLM)
    describe.py        # describe_location(), check_vision_model() (metadata + optional local Ollama)
    intent.py          # parse_query()
    tts.py             # speak()
  mode2/               # Part C
    __init__.py        # public enhancement, region-of-interest, preset, and medication disclaimer exports
    __main__.py        # python -m findsee.mode2
    cli.py             # photo enhancement and live camera commands
    live.py            # live camera view, size fitting, FPS measurements, and preset controls
    pipeline.py        # enhance()
    presets.py         # PRESETS, get_preset(), and make_custom() (Preset is in types.py)
    roi.py             # crop and enhance a Mode 1 detection box for the Mode 2 handoff
    safety.py          # medication disclaimer and OCR output formatting
  app/                 # Part D
    __init__.py        # public controller, result records, and Gradio app builder exports
    __main__.py        # python -m findsee.app
    controller.py      # offline demo backend, boxed answers, ROI handoff, enhancement, and OCR formatting
    main.py            # Gradio 6.32.0 UI builder and command-line launcher
    video.py           # still-frame extraction from a short uploaded video (Mode 2)
    viewer.js          # browser zoom/pan controls for the enhanced image
eval/                  # Part D (harness) + each part's evaluation script
  __init__.py          # evaluation package
  bench_mode2_camera.py # webcam throughput and optional records
  bench_mode2_fps.py    # synthetic-image enhancement throughput and optional records
  binary_probe.py      # paper and stroke deficits before adaptive thresholding
  dev_pilot.py         # roster and CER audit, variance estimates, and dev allocation
  eval_mode2_ocr.py     # three-arm CER evaluation, denoiser comparison, and session summaries
  legibility.py        # counterbalanced reader charts, schedules, score summaries, and paired audit
  manifest.py          # session splits, consent and hash validation, and manifest writing
  mode1_ap.py          # Mode 1 pooled/macro AP50 on E0 fixtures
  mode2_diagnostics.py # crop coverage, blue saturation, and binary speckle summaries
  mode2_visuals.py     # synthetic cards and comparison grids
  ocr.py               # PaddleOCR adapter, character error rate, and edit counts
  records.py           # result record writer (work/results/)
  simulate.py          # cataract / AMD simulation filters (versioned parameters)
  eval_mode1_detect.py # Mode 1 per-item detection recall/precision at IoU 0.5 (B-01); --verify clip
  eval_mode1_lastseen.py # Mode 1 last-seen accuracy on a scripted capture/question sequence (demo script)
  eval_voice.py        # Part B 開發集 CER、意圖／地點正確率與 WAV 產生各階段耗時
tests/                 # pytest; fixtures are small, consented, committed images/audio under tests/fixtures/
```

## 共用資料型別（`src/findsee/types.py`）

所有紀錄型別皆為不可變（frozen）。建立五種模式一與語音紀錄時，若欄位無效會拋出 `ValueError`。

| 型別 | 欄位 | 說明 |
|---|---|---|
| `Snapshot` | `path: Path`, `taken_at: datetime`, `location: str`, `camera_id: str` | 須含具時區資訊的時間戳記（timezone-aware）與非空白之地點及攝影機 ID。拍攝快照存放於 git 忽略的 `data/runtime/snapshots/`。 |
| `Detection` | `label: str`, `score: float`, `box: tuple[int, int, int, int]` | 非空白標籤，且信心分數為介於 [0, 1] 的有限浮點數。半開區間像素邊界框 `(x1, y1, x2, y2)` 須為整數座標，且寬高皆須大於零。 |
| `Sighting` | `snapshot: Snapshot`, `detection: Detection` | 將具型別的 `Snapshot` 與 `Detection` 配對封裝。 |
| `Transcript` | `text: str`, `language: str = "zh"`, `audio_seconds: float = 0.0`, `asr_seconds: float = 0.0` | 空字串代表靜音。`language` 不得為空白，且各時間長度須為非負的有限數值。 |
| `Query` | `item: str \| None`, `raw_text: str` | 成功比對時 `item` 為非空白字串；未比對到時 `item=None` 並保留原始文字。 |
| `Preset` | `name: str`, `zoom: float`, `denoise: str`, `clahe_clip: float`, `clahe_tile: int`, `sharpen_amount: float`, `display: str` ("binary_dark" \| "color_precomp" \| "plain"), `blue_gain: float` | 定義於 `types.py` 的類別（經欄位驗證且不可變）；具名預設組則定義於 `src/findsee/mode2/presets.py`。 |

## 共用設定（`src/findsee/config.py`）

- `REPO_ROOT` 錨定預設的資料、模型與快取路徑。資料路徑涵蓋 `raw/`、`runtime/`、`runtime/snapshots/`、`manifests/` 與 `presets.json`。匯入此模組不會建立任何資料夾或檔案。
- `TARGET_ITEMS` 存放分工規劃中的七個標準物品標籤。`ITEM_SYNONYMS` 為唯讀對應表，將標準標籤、繁體中文同義詞與小寫英文別名對應至標準標籤。
- 預設值為：快照保留 24 小時、快照拍攝間隔 300 秒、偵測分數門檻值 0.30。
- `ENV_VAR_NAMES` 列出環境變數設定名稱。`get_data_dir()` 於呼叫時僅讀取 `FINDSEE_DATA_DIR`，去除前後空白後，若有設定則回傳該路徑，否則回傳程式碼儲存庫中的 `data/` 路徑；其餘衍生路徑輔助函式（`get_raw_data_dir()`、`get_runtime_data_dir()`、`get_snapshots_dir()`、`get_manifests_dir()`、`get_private_data_dir()`、`get_presets_file()`）與 `ensure_safe_derived_output()` 皆由 `get_data_dir()` 推導。詳見[資料政策](DATA_POLICY.md)。

## 函式契約

| 部分 | 函式 | 輸入 → 輸出 | 規則 |
|---|---|---|---|
| A | `take_snapshot(camera_id, location) -> Snapshot` | 攝影機 → 儲存為 JPEG | 絕不覆寫既有檔案；檔名為 `<UTC stamp>_<camera>.jpg` |
| A | `Detector(items).detect(image, *, score_threshold=None, detailed=False) -> list[Detection]` | BGR `uint8` HxWx3 → `score >= score_threshold` 的偵測清單 | 物品清單以文字傳入（開放詞彙偵測）；`None` 使用 `config.DEFAULT_DETECTION_SCORE_THRESHOLD`（0.30）；其他值須為 (0, 1] 內的有限數（否則 `ValueError`）；評估程式以較低下限執行一次，再依各門檻篩選；`detailed=True`（「精細偵測並儲存」）改用較細的輸入網格偵測小物品 |
| A | `MemoryStore.record(snapshot, detections)`; `.last_seen(item) -> Sighting \| None`; `.prune(older_than)` | | 以最新一次目擊為準；保留期限依 `DATA_POLICY.md` 執行 |
| A | `MemoryStore.uploads() -> list[Upload]`；`.delete(names) -> int`；`LocalBackend.uploaded_captures()`；`.delete_uploads(names=None) -> int`；`.upload_previews(names) -> list[(RGB uint8, 說明)]`（最多 12 張，邊長不超過 480 px） | 只限手動加入的照片（`camera == "web"`：照片、網路攝影機、影片畫面、示範場景） | 立即隱藏（`pending_delete`），檔案與紀錄當下刪除；檔案被鎖住時由下次清除完成；攝影機定時拍的照片只會依保留期限過期 |
| A | `LocalBackend.index_photo(frame, location, *, detailed=False)`；`.index_video(path, location) -> VideoIndexResult` | 上傳的照片或短片 | 影片：每秒一張、前 60 秒、畫面縮至 1280 px，每種物品存最佳一張；可選 `Detector(..., verifier=ClipVerifier(items))`，CLIP 機率 >= 0.9 時改標（預設關閉） |
| B | `transcribe(audio_path, language="zh", *, model_dir=DEFAULT_MODEL) -> Transcript` | 本機錄音 → 文字與耗時 | 本機 CTranslate2 Whisper 模型（`local_files_only=True`），CPU int8；僅接受 `language="zh"` |
| B | `parse_query(text) -> Query` | 文字 → 物品 | 沿用共用別名並支援簡體轉錄，提及多種不同物品時回傳 `None` |
| B | `describe_location(sighting, *, model=None) -> str` | 目擊紀錄及選用的帶框裁圖 → 簡短繁體中文回答 | 每次查到紀錄的提問最多呼叫一次本機 Ollama |
| B | `speak(text, out_path) -> Path` | 文字 → WAV 檔 | 優先使用語速較慢的 Windows zh-TW 語音，無法使用時改由 eSpeak NG 華語（`cmn`）離線備援 |
| C | `enhance(image, preset) -> image` | BGR `uint8` HxWx3（H, W >= 8）→ 同形狀之 BGR `uint8`；`preset` 可為 `Preset` 或名稱字串 | 純函式、無 I/O；相同輸入與預設組具決定性；無效影像拋出 `ValueError`，未知預設組名稱拋出 `KeyError` |
| C | `crop_box(image, box)`; `enhance_roi(image, box, preset)` | BGR `uint8` 影格 + 偵測框 → BGR `uint8` 裁切圖或增強後裁切圖，附來源邊界 | 邊界框為半開區間 `(x1, y1, x2, y2)`。裁切會外擴邊距並夾限於影像範圍內。增強函式接受選填之縮放倍率與輸出尺寸覆寫。 |
| D | `AppController.ask_mode1(question_text="", *, audio_path=None) -> Mode1Answer` | 文字提問或離線音訊備案 → 解析後查詢與回答 | 找到物品時包含目擊紀錄、框選圖與獨立的原始 BGR 影像；未比對到或未曾目擊時回傳文字備案。 |
| D | `AppController.handoff_to_mode2(answer, preset_name="cataract", ...) -> HandoffResult` | 模式一回答 → 目擊紀錄、夾限邊界框、裁切圖、增強影像、預設組與免責聲明 | 從原始 BGR 影像裁切。預設外擴邊距為 0.15，預設 ROI 縮放覆寫為 1.0。缺少目擊紀錄或來源影像時拋出 `ValueError`。 |
| D | `AppController.enhance_mode2(image_bgr, preset_name="cataract", ..., run_ocr=False) -> Mode2Result` | BGR 照片 → 增強後 BGR 影像、預設組、選填 OCR 文字與免責聲明 | OCR 透過注入的可呼叫物件或 `eval.ocr.read_text` 於**符合 `preset.zoom` 的未增強原始中心裁切圖**上執行（僅於邊長低於 `MIN_SIDE` 時放大，絕不使用二值化／銳化影像）。每筆 OCR 輸出皆須經過 `format_ocr_output`。 |
| D | `app.main.build_app(controller=None) -> gr.Blocks` | 控制器或預設展示控制器 → Gradio 應用程式 | 建立兩個分頁但不啟動伺服器。BGR 處理與 RGB 顯示於回呼函式邊界轉換。使用者上傳、輸入或清除來源影像時清除過期增強預覽與 OCR 文字框而不影響模式一轉入；離線展示模式或後端不支援語音時隱藏 `mode1_audio`；`GRADIO_CACHE` 指向 `data/runtime/`。 |
| D | `app.main.main(argv=None, *, controller=None) -> int` | 命令列參數 → 結束狀態碼 | 預設綁定 `127.0.0.1:7860`。接受連接埠 1–65535。連接非 `stub` 真實後端時拒絕 `--share`、將 `GRADIO_TEMP_DIR` 設於 `data/runtime/` 並於退出時清除；`--no-launch` 僅建構介面而不啟動 HTTP 伺服器。 |

Gradio 應用程式會顯示已框選的模式一目擊影像（預設使用本機模式一後端，`--mode1 demo` 則使用離線示範）。按下「放大看」會切換至模式二，並帶入原始目擊裁切圖與其增強結果。模式二亦可載入示範藥袋、上傳圖片或從短影片擷取畫面，提供白內障與老年性黃斑部病變視覺模式，以及放大倍率、對比度、字體銳利化、顯示模式、去除雜訊與減黃補償（白內障適用）等控制項。用藥安全提示於模式二中常駐顯示，並隨附於所有 OCR 輸出文字。

## 評估契約

[模式二評估簡報](MODE2_EVAL_BRIEF.md)在資料蒐集開始前即凍結了主要 AMD 決策規則、開發集與測試集場次配置、對抗平衡（counterbalanced）受測者閱讀計畫與稽核欄位。其內容遵循[評估協定](EVALUATION_PROTOCOL.md)與[資料政策](DATA_POLICY.md)。

- `eval/simulate.py` 提供 `simulate(image, condition, params_version) -> image`。每筆紀錄皆標明參數表中的版本號。
- `eval/ocr.py` 提供 `read_text(image) -> str`，於每筆紀錄中具名固定之 OCR 引擎與語言設定。`compute_cer_details(reference, hypothesis, *, ignore_whitespace=True, normalization=DEFAULT_CER_NORMALIZATION)` 回傳 `cer`、`ref_len`、`edit_distance` 與 `null_reason`（預設 `nfkc_no_whitespace`）。若正規化後的參考文字為空，則 CER 與編輯距離皆為 `null`，原因為 `empty_normalized_reference`。`compute_cer(...)` 僅回傳 CER 數值。
- `eval/eval_mode2_ocr.py` 先透過 `eval/manifest.py` 驗證整份清單（`validate_manifest`、`utf-8-sig`、多欄拒絕、代碼化同意、中性 ASCII 路徑、零 EXIF），再於計算三臂前將過大影像以 `--working-max-side 1280`（`INTER_AREA`）縮放、依 `target_box` 計算各變體縮放倍率之幾何 `target_in_crop`、記錄每張照片各比較組（arm）的編輯次數與配對 CER 差值並產出 `session_summary`（`summarize_by_session`）。於 `--split dev` 下（`--split test` 與 `--tier E2` 嚴格禁止），`evaluate_sweep()`／`--sweep-json` 可在單一行程中以結構基準重用及記憶體內像素 SHA-256 OCR 記憶化一次評估多組變體（維持 CER 與稽核輸出逐位元一致，並輸出不含個人隱私資料之 `"timing"` 遙測）。`--split test` 嚴格限定 `--tier E2 --write-record` 與已凍結預設組（禁止覆寫、`--sweep-json` 與 `--denoisers`），且要求乾淨的 git 提交（`get_git_revision` 無 `+dirty`）、乾淨的 `manifest_git_blob` 與重跑 `--supersedes`。`--ground-truth-sidecar` 用以解析真實藥袋之 `sha256:...` 指標。
- `eval/bench_mode2_fps.py` 與 `eval/bench_mode2_camera.py` 分別量測模式二跨預設組與降噪器之合成 CPU 影格率（E0）與攝影機迴圈影格率（E1），並支援選用之 `stage_breakdown=True`／`--stage-breakdown`（預設關閉）以歸因 `validate_copy`、`crop`、`denoise`、`clahe`、`upscale`、`unsharp` 與 `display`（以及攝影機 `fit` 與 `draw_status`）之中位數、p90 延遲與占比。
- `eval/dev_pilot.py` 拒絕 `test` 切分紀錄與含多餘欄位之名冊列；接收 E1 `dev` OCR 指標與選填計畫清冊，依序檢查前導規則並回傳第 `1..7` 列之確定性開發集配置行動，輸出 ASCII JSON 且不寫入任何檔案。
- `eval/binary_probe.py` 於顯示轉換前的增強灰階平面上，量測高斯局部平均減去像素強度之差值。針對標記好的紙面與筆畫框回報門檻值跨越比例與可分離截斷區間。其 CLI 可對實際影像或合成測試卡掃描降噪、銳化與區塊大小組合，輸出 ASCII JSON 且不寫入任何檔案。
- `eval/mode2_diagnostics.py` 輸出 ASCII JSON，包含中心裁切邊界、保留面積比例與亮度統計；針對色彩預補償附加藍光通道飽和指標，針對黑底二值化輸出則附加連通元件數量。可接受影像檔案或合成測試卡，且不寫入任何檔案。
- `eval/legibility.py generate` 以僅寫入一次（若已存在則拋出 `FileExistsError`）產生四張測試表與 `answer_key.json`。`audit_legibility_scores(entries, *, answer_keys=None)` 強制檢查 `^R[0-9]{2}$` 受試者代碼、`(reader_id, condition)` 唯一性、固定 `VALID_MISSING_REASONS`、僅含數值之 `ALLOWED_DISPLAY_SETUP_KEYS`、選填 `--answer-key` 驗證及 `read`/`unreadable`/`missing` 區分；`score --tier E2 --write-record` 要求乾淨的 git 工作樹。
- `eval/records.py` 提供獨占建立的 `write_record(dict) -> Path`（`"x"`，E2 拒絕 `unknown`／`+dirty`）與 `get_git_revision()`／`get_git_blob_sha()`。`work/results/` 底下的結果紀錄皆不可變。
