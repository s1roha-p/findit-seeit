# Part B 語音找物

`findsee.app` 在已安裝語音套件與模型時預設開啟語音（`--no-voice` 可關閉），`findsee.mode1` 則需加上 `--voice`。開啟後會顯示麥克風、「語音辨識結果（你說的話）」和語音播放器。錄音經本機 Whisper 轉成文字，解析成 Part A 使用的物品名稱，再讀出 SQLite 裡最近一次的目擊紀錄。查到照片時可繼續按「放大看」。Windows 10 筆電已實測瀏覽器上傳合成 WAV、本機 Whisper 辨識及 SAPI 回答，使用者確認聽到聲音。尚未驗證麥克風收音或 Ollama，詳見[環境設定](ENVIRONMENT.md)。套件、模型與參數的完整清單亦見該頁的「Part B 語音找物（選用）」。

## Windows 設定和操作

沿用 Part A/D 已可運作的 Python 環境（專案使用 `findsee` Conda 環境與 Python 3.11）。啟用該環境或已裝好相依套件的專案 `.venv` 後，在儲存庫根目錄執行以下 PowerShell 指令。先確認同一個 Python 能載入 OpenCV 和 Gradio，新環境的安裝方式見 [環境設定](ENVIRONMENT.md)。

```powershell
python -c "import sys, cv2, gradio; print(sys.executable); print(cv2.__version__)"
python -m pip install -r requirements-voice.txt
$env:HF_HOME = "$PWD\.cache\huggingface"
python -c "from huggingface_hub import snapshot_download; snapshot_download('Systran/faster-whisper-small', revision='536b0662742c02347bc0e980a01041f333bce120', local_dir='models/faster-whisper-small', token=False)"
$env:PYTHONPATH = 'src;.'
python -m findsee.app --voice --port 8860
```

開啟 <http://127.0.0.1:8860>。（部分 Windows 電腦保留了 7779–7878 等連接埠，因此這裡用 8860。）先用 Part A 的功能上傳有目標物品的照片，或按「載入示範場景」。搜尋文字優先，請先清空文字欄。按語音輸入區的「Upload file」再選合成 WAV，等波形出現後按「查詢位置」。若看到「No microphone found」仍可上傳。首次查詢需等待模型載入。要使用麥克風，請先取得在場者同意並允許瀏覽器使用麥克風。Windows 語音輸出會選擇已安裝的 `zh-TW` 桌面語音，語速較慢；也支援已安裝的 eSpeak NG 華語（`cmn`）語音。無法輸出語音時，介面會保留文字和照片。之後只要上傳照片、上傳短影片、載入示範場景、點選快速查詢或切換歷史照片，舊的「語音辨識結果（你說的話）」和語音回答都會清除，避免播放過時的答案。

預設從拍攝或上傳時間、地點和物品名稱組成回答。主程式請使用預設本機位址，不可搭配 `--mode1 demo` 或 `--share`。若要試用 VLM 描述相對位置，請改用 `python -m findsee.mode1 --voice --port 8860`，先以停用雲端功能的方式啟動 Ollama（設定 `OLLAMA_NO_CLOUD=1` 後重新啟動，並確認伺服器紀錄顯示已停用雲端），確認已在本機下載支援圖片的模型，再加上 `--vision-model <本機模型名稱>`。程式啟動時就會拒絕含 `cloud`、`/` 或 `@` 的模型名稱，但無法確認伺服器本身已離線，所以使用真實照片前一定要先完成上述設定。啟用時每次有找到紀錄的提問最多送一次帶框裁圖到本機 `127.0.0.1:11434`，模型無法回答或連線失敗時，系統仍會保留原本的時間、地點回答與目擊照片。錄音不會傳給 Ollama。[Ollama 雲端設定](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features)

## 模式二：用語音控制智慧放大鏡

開啟語音後，切到模式二，錄製或上傳一則華語指令，按「執行語音指令」。一次說一個操作。
先說「載入示範藥袋」，再說「放大三倍」，最後說「看清楚」。前兩步載入原圖、調整設定，最後一步才產生增強影像。
若沒聽懂，程式會提示可用的指令，並保留目前設定。

| 操作 | 指令範例 | 效果 |
|---|---|---|
| 視覺模式 | 白內障模式、黃斑部病變、AMD | 套用該模式的六項設定 |
| 放大倍率 | 放大一點、縮小、放大兩點五倍 | 1 至 4 倍，每次 0.25 倍 |
| 對比度 | 對比高一點、對比低一點 | 0.5 至 8，每次 0.5 |
| 字體銳利化 | 銳利度高一點、銳利度低一點 | 0 至 3，每次 0.25 |
| 顯示模式 | 一般模式、高對比、黑底黃字、減黃補償 | 高對比即黑底黃字 |
| 去除雜訊 | 關閉去雜訊、去顆粒雜點、柔化並保留字邊、細緻去雜訊 | 選擇濾鏡 |
| 減黃補償 | 減黃補償高一點、減黃補償低一點 | 1 至 2.5，每次 0.1，自動切換為減黃補償顯示 |
| 影像操作 | 載入示範藥袋、增強影像、看清楚 | 載入範例或依目前設定增強原圖 |

**語音只用來操作控制項。系統只會說出操作確認與固定提示，絕不朗讀 OCR 結果、藥袋或影像中的文字。**
語音指令不會啟動 OCR。「辨識文字 (OCR)」按鈕只在畫面上顯示結果，僅供參考，以藥師說明為準。

## 評估

僅使用合成語音時，評估指令請加 `--synthetic`，結果無法代表長者語音。若要評估真人語音，請先按專案資料政策取得同意，再錄製至少 30 則國語問題，包含慢速和電視背景音。按錄音 session 分割資料，避免同一時段進入兩個集合；同一段錄音（內容完全相同的檔案）即使改名或放在不同 session，也只能出現一次。把音檔和評估 CSV 放到 Git 忽略的 `data/private/`，並沿用試驗鎖定的 session 分割。CSV 欄位如下。

```csv
file,session,split,sha256,reference,expected_item
```

`file` 為相對於 `data/private/` 的路徑，`expected_item` 須為共用設定（`src/findsee/config.py` 的 `TARGET_ITEMS`）中的標準物品名（`老花眼鏡`、`藥袋`、`遙控器`、`鑰匙`、`錢包`、`手機`、`杯子`），未知或含多個目標的問題留空。逐字稿、音檔及 CSV 留在私人資料夾。

```powershell
$env:PYTHONPATH = 'src;.'
python -m eval.eval_voice --manifest data/private/voice.csv --split dev --write-record
```

評估不會使用這台電腦的找物紀錄：每次執行都另建一份暫時的紀錄，只放入 Part A 已提交、可公開使用的示範照片（`tests/fixtures/mode1/lastseen_demo.json`），結束後刪除。因此結果不受家中近期紀錄影響，啟用 VLM 時也只會送出這些示範照片的裁圖。

程式輸出字元錯誤率（`asr_cer`）、意圖正確率（辨識結果 `intent_accuracy_asr` 與參考逐字稿 `intent_accuracy_reference`）、地點正確率（`location_accuracy`，物品與示範照片中最新地點都要相符；示範照片只涵蓋 7 項中的手機、遙控器、杯子、老花眼鏡，其餘 3 項預期查無紀錄）、查到與查不到的次數（`lookup_hits`／`lookup_misses`）、各階段耗時占比，以及處理到 **WAV 檔產生完成**的中位數與第 90 百分位延遲。實際開始播放語音的時間仍須在瀏覽器端量測。寫入紀錄時會附上清單、語音模型權重、示範照片腳本與標註檔的 SHA-256。目前只開放開發集（`--split dev`）；在具備播放計時的 E2 正式流程完成前，`--split test` 一律拒絕，也不會讀取任何資料。

## 兩分鐘展示與簡報草稿

| 時間 | 展示 |
| --- | --- |
| 0:00–0:30 | 先上傳桌面照片或載入示範場景，點出畫面上的手機和遙控器紀錄。 |
| 0:30–1:20 | 依序問「我的手機在哪裡？」和「找不到遙控」，確認「語音辨識結果（你說的話）」、語音回答和框選照片。 |
| 1:20–2:00 | 按「放大看」切到模式二檢視，再切回「模式一：找東西」問一件沒有紀錄的物品（例如鑰匙），示範找不到時的回應。正式展示前連續試跑三輪。 |

- 投影片一「從語音問題到最近目擊紀錄」可放 Whisper、物品名稱解析、SQLite 查詢與語音播放的流程。畫面搭配一個實際查詢及框選照片。
- 投影片二「語音找物怎麼評估」可放 CER、意圖正確率、地點正確率和從問題結束到開始播放的時間定義，並註明辨識和語音播放在本機執行。取得 E2 紀錄後再填數字。
