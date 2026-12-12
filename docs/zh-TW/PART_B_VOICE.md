# Part B 語音找物

在 `part-b/voice` 上，原有 `findsee.mode1` 加上 `--voice` 就會顯示麥克風、辨識結果和語音播放器。錄音經本機 Whisper 轉成文字，解析成 Part A 使用的物品名稱，再讀出 SQLite 裡最近一次的目擊紀錄。查到照片時可繼續按「放大看」。

## Windows 設定和操作

沿用 Part A/D 已可運作的 Python 環境，專案原先使用 `findsee` Conda 環境與 Python 3.11。啟用該環境或已裝好依賴的專案 `.venv` 後，在儲存庫根目錄執行以下 PowerShell 指令。先確認同一個 Python 能載入 OpenCV 和 Gradio，新環境的安裝方式見 [環境設定](ENVIRONMENT.md)。

```powershell
python -c "import sys, cv2, gradio; print(sys.executable); print(cv2.__version__)"
python -m pip install -r requirements-voice.txt
python -c "from huggingface_hub import snapshot_download; snapshot_download('Systran/faster-whisper-small', local_dir='models/faster-whisper-small')"
$env:PYTHONPATH = 'src;.'
python -m findsee.mode1 --voice --port 7864
```

打開 <http://127.0.0.1:7864>。先用 Part A 的功能登錄有目標物品的照片。要用錄音查詢時，把搜尋文字欄留空，錄下問題，再按「查詢位置」。Windows 語音輸出會選擇已安裝的 `zh-TW` 桌面語音，語速較慢。也支援已安裝的 eSpeak NG 普通話語音。語音輸出不可用時，介面會保留文字和照片。

預設從登錄時間、地點和物品名稱生成回答。若要試用 VLM 描述相對位置，先關閉 Ollama 的雲端功能，重啟並確認已在本機載入支援圖片的模型，再加上 `--vision-model <本機模型名稱>`。Ollama 可透過 `OLLAMA_NO_CLOUD=1` 停用雲端功能。啟用時每次命中的查詢最多送一次框選裁圖到本機 `127.0.0.1:11434`，模型無法回答時系統仍會顯示目擊紀錄。語音不傳給 Ollama。 [Ollama 雲端設定](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features)

## 評估

按專案資料政策取得同意後，錄製至少 30 則國語問題，包含慢速和電視背景音。按錄音 session 分割資料，避免同一時段進入兩個集合。把音檔和評估 CSV 放到 Git 忽略的 `data/private/`，並沿用試驗鎖定的 session 分割。CSV 欄位如下。

```csv
file,session,split,sha256,reference,expected_item
```

`file` 為相對於 `data/private/` 的路徑，`expected_item` 為共用設定中的物品名，未知或含多個目標的問題留空。逐字稿、音檔及 CSV 留在私人資料夾。

```powershell
$env:PYTHONPATH = 'src;.'
python -m eval.eval_voice --manifest data/private/voice.csv --split dev --write-record
```

程式輸出字元錯誤率、意圖正確率、各階段的耗時占比，以及處理到 WAV 檔可播放的中位數與第 90 百分位延遲。語音從何時真正播出還要在瀏覽器量測。若啟用 VLM，請使用預先準備且不包含個資的目擊照片，並記錄當次模型與硬體。正式 E2 仍需凍結設定並依專案評估規約另外驗證。

## 兩分鐘展示與簡報草稿

| 時間 | 展示 |
| --- | --- |
| 0:00–0:30 | 先登錄桌面照片，點出畫面上的手機和遙控器紀錄。 |
| 0:30–1:20 | 依序問「我的手機在哪裡？」和「找不到遙控」，確認辨識文字、語音回答和框選照片。 |
| 1:20–2:00 | 按「放大看」，再問一件未收錄的物品，示範找不到時的說法。正式展示前連續試跑三輪。 |

- 投影片一「從語音問題到最近目擊紀錄」可放 Whisper、物品名稱解析、SQLite 查詢與語音播放的流程。畫面搭配一個實際查詢及框選照片。
- 投影片二「語音找物怎麼評估」可放 CER、意圖正確率和從問題結束到開始播放的時間定義，並註明辨識和語音播放在本機執行。取得 E2 紀錄後再填數字。
