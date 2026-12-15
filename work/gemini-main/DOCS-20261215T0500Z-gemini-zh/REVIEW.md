# Part B PR #3 Documentation & zh-TW Review

Scope: `origin/part-a/mode1...40fc8ca` (`origin/part-b/voice`, inspected at `work/tmp/pb-wt`). Checked against `src/findsee/mode1/__main__.py`, `src/findsee/voice/*`, `src/findsee/app/main.py`, `src/findsee/mode1/ui.py`, `eval/eval_voice.py`, and `requirements-voice.txt`. No tracked files modified; no live engines exercised.

## Findings

### 1. `src/findsee/voice/describe.py:23-24` — Severity: high — Decision: USER
- **Current:**
```python
    "\u7528\u7e41\u9ad4\u4e2d\u6587\u56de\u7b54\u4e00\u500b\u77ed\u53e5\uff0c\u4e0d\u8981\u63a8\u6e2c\u623f\u9593"
    "\u3001\u6642\u9593\u3001\u76ee\u524d\u4f4d\u7f6e\u6216\u6846\u5916\u5167\u5bb9\u3002"
```
  (Decoded: `用繁體中文回答一個短句，不要推測房間、時間、目前位置或框外內容。`)
- **Proposed:**
```python
    "\u7528\u7e41\u9ad4\u4e2d\u6587\u7c21\u77ed\u56de\u7b54\u4f4d\u7f6e\uff08\u4f8b\u5982\u300c\u5728\u9059\u63a7\u5668\u5de6\u908a\u300d\uff09\uff0c\u4e0d\u8981\u63d0\u5230\u7d05\u6846\uff0c"
    "\u4e5f\u4e0d\u8981\u63a8\u6e2c\u623f\u9593\u3001\u6642\u9593\u3001\u76ee\u524d\u4f4d\u7f6e\u6216\u756b\u9762\u5916\u5167\u5bb9\u3002"
```
  (Decoded: `用繁體中文簡短回答位置（例如「在遙控器左邊」），不要提到紅框，也不要推測房間、時間、目前位置或畫面外內容。`; also update line 17 comment `outside the box` → `outside the frame`.)
- **Reason:** `_crop_jpeg` places nearby context objects outside the red box inside the crop, so `框外內容` contradicts lines 21–22 (intended: `畫面外內容` / out-of-frame), and forbidding `紅框` prevents awkward TTS output like `紅框物品在…`.

### 2. `src/findsee/voice/describe.py:123` — Severity: high — Decision: USER
- **Current:**
```python
        answer = f"\u6700\u5f8c\u4e00\u6b21\u5728{time}\u7684{snapshot.location}\u770b\u5230{label}\u3002"
```
  (Decoded: `最後一次在{time}的{snapshot.location}看到{label}。`)
- **Proposed:**
```python
        answer = f"\u6700\u5f8c\u4e00\u6b21\u770b\u5230{label}\uff0c\u662f{time}\u5728{snapshot.location}\u3002"
```
  (Decoded: `最後一次看到{label}，是{time}在{snapshot.location}。`)
- **Reason:** `在<時間>的<地點>` treats the timestamp as an adjective modifying the room and sounds ungrammatical when read aloud by TTS to elderly Taiwanese users.

### 3. `docs/zh-TW/PART_B_VOICE.md:3` — Severity: high
- **Current:**
```markdown
原有的 `findsee.mode1` 加上 `--voice` 後，會顯示麥克風、辨識文字和語音播放器。錄音經本機 Whisper 轉成文字，解析成 Part A 使用的物品名稱，再讀出 SQLite 裡最近一次的目擊紀錄。查到照片時可繼續按「放大看」。套件、模型與參數的完整清單見 [環境設定](ENVIRONMENT.md) 的「Part B 語音找物（選用）」。
```
- **Proposed:**
```markdown
原有的 `findsee.mode1` 加上 `--voice` 後，會顯示麥克風、辨識文字和語音播放器。錄音經本機 Whisper 轉成文字，解析成 Part A 使用的物品名稱，再讀出 SQLite 裡最近一次的目擊紀錄。查到照片時可繼續按「放大看」。目前尚未在組員電腦上實際驗證（還沒有錄音跑過本機 Whisper、麥克風、語音引擎或 Ollama）；安裝並實測後請將版本記錄到 [環境設定](ENVIRONMENT.md) 的機器清單。套件、模型與參數的完整清單亦見該頁的「Part B 語音找物（選用）」。
```
- **Reason:** Standalone team guide omits the unverified-engine warning present in `ENVIRONMENT.md`, risking over-claiming live readiness to teammates.

### 4. `src/findsee/voice/describe.py:116` — Severity: medium — Decision: USER
- **Current:**
```python
    time = f"{local.month:02d}\u6708{local.day:02d}\u65e5 {local.hour:02d}\u9ede{local.minute:02d}\u5206"
```
  (Decoded: `{local.month:02d}月{local.day:02d}日 {local.hour:02d}點{local.minute:02d}分`)
- **Proposed:**
```python
    minute = f"{local.minute:02d}\u5206" if local.minute else "\u6574"
    time = f"{local.month}\u6708{local.day}\u65e5{local.hour}\u9ede{minute}"
```
  (Decoded: `{local.month}月{local.day}日{local.hour}點` + `整` or `{local.minute:02d}分`; requires matching update to `tests/voice/test_voice_startup.py:58`.)
- **Reason:** Leading zeros make zh-TW TTS read `04月05日 08點00分` as unnatural "零四月零五日 零八點零零分" instead of "4月5日8點整".

### 5. `src/findsee/voice/describe.py:139` — Severity: medium — Decision: USER
- **Current:**
```python
    return answer + f"\u7167\u7247\u4e2d\u53ef\u80fd\u662f{detail}\u3002" if detail else answer
```
  (Decoded: `照片中可能是{detail}。`)
- **Proposed:**
```python
    return answer + f"\u7167\u7247\u88e1\u770b\u8d77\u4f86{detail}\u3002" if detail else answer
```
  (Decoded: `照片裡看起來{detail}。`)
- **Reason:** Avoids awkward spoken double-verb joins (`可能是在…` / `可能是位於…`) and matches `照片裡` used on lines 120 and 134.

### 6. `src/findsee/app/main.py:449` — Severity: medium
- **Current:**
```python
                return (*response, spoken, None, "\u8a9e\u97f3\u64ad\u653e\u4e0d\u53ef\u7528\uff0c\u8acb\u6aa2\u67e5\u672c\u6a5f\u8a9e\u97f3\u5f15\u64ce\u3002")
```
  (Decoded: `語音播放不可用，請檢查本機語音引擎。`)
- **Proposed:**
```python
                return (*response, spoken, None, "\u7121\u6cd5\u64ad\u653e\u8a9e\u97f3\uff0c\u8acb\u6aa2\u67e5\u672c\u6a5f\u8a9e\u97f3\u5f15\u64ce\u3002")
```
  (Decoded: `無法播放語音，請檢查本機語音引擎。`)
- **Reason:** Replaces translationese/Mainland-leaning `不可用` with natural Taiwan Mandarin `無法播放語音`, matching `無法轉入` (line 496) and `無法擷取` (line 526).

### 7. `src/findsee/voice/intent.py:11-12` — Severity: medium — Decision: USER
- **Current:**
```python
_ASR_ALIASES = {"\u773c\u955c": "\u773c\u93e1", "\u836f": "\u85e5", "\u836f\u888b": "\u85e5\u888b", "\u836f\u5305": "\u85e5\u5305", "\u9065\u63a7": "\u9059\u63a7",
                "\u9065\u63a7\u5668": "\u9059\u63a7\u5668", "\u94a5\u5319": "\u9470\u5319", "\u94b1\u5305": "\u9322\u5305", "\u624b\u673a": "\u624b\u6a5f"}
```
- **Proposed:**
```python
_ASR_ALIASES = {
    "\u773c\u955c": "\u773c\u93e1", "\u836f": "\u85e5", "\u836f\u888b": "\u85e5\u888b", "\u836f\u5305": "\u85e5\u5305",
    "\u9065\u63a7": "\u9059\u63a7", "\u9065\u63a7\u5668": "\u9059\u63a7\u5668", "\u94a5\u5319": "\u9470\u5319",
    "\u9501\u5319": "\u9396\u5319", "\u94b1\u5305": "\u9322\u5305", "\u76ae\u5939": "\u76ae\u593e",
    "\u957f\u5939": "\u9577\u593e", "\u77ed\u5939": "\u77ed\u593e", "\u624b\u673a": "\u624b\u6a5f",
    "\u7535\u8bdd": "\u96fb\u8a71", "\u9a6c\u514b\u676f": "\u99ac\u514b\u676f", "\u4fdd\u6e29\u676f": "\u4fdd\u6eab\u676f",
}
```
  (Adds `锁匙→鎖匙`, `皮夹→皮夾`, `长夹→長夾`, `短夹→短夾`, `电话→電話`, `马克杯→馬克杯`, `保温杯→保溫杯`.)
- **Reason:** Simplified ASR variants for Taiwan everyday synonyms already in `config.ITEM_SYNONYMS` (`皮夾`, `鎖匙`, `長夾`, `短夾`, `電話`, `馬克杯`, `保溫杯`) are missing, so Whisper outputting Simplified text for them fails to match.

### 8. `docs/zh-TW/PART_B_VOICE.md:17` — Severity: medium
- **Current:**
```markdown
打開 <http://127.0.0.1:8860>。（部分 Windows 電腦保留了 7779–7878 等連接埠，因此這裡用 8860。）先用 Part A 的功能上傳有目標物品的照片，或按「載入示範場景」。要用錄音查詢時，把搜尋文字欄留空，錄下問題，再按「查詢位置」。Windows 語音輸出會選擇已安裝的 `zh-TW` 桌面語音，語速較慢。也支援已安裝的 eSpeak NG 普通話語音。語音輸出不可用時，介面會保留文字和照片。之後只要上傳照片、上傳短片或載入示範場景，舊的辨識文字和語音回答都會清除，避免播放過時的答案。
```
- **Proposed:**
```markdown
開啟 <http://127.0.0.1:8860>。（部分 Windows 電腦保留了 7779–7878 等連接埠，因此這裡用 8860。）先用 Part A 的功能上傳有目標物品的照片，或按「載入示範場景」。要用錄音查詢時，把搜尋文字欄留空，錄下問題，再按「查詢位置」。Windows 語音輸出會選擇已安裝的 `zh-TW` 桌面語音，語速較慢；也支援已安裝的 eSpeak NG 華語（`cmn`）語音。無法輸出語音時，介面會保留文字和照片。之後只要上傳照片、上傳短影片、載入示範場景、點選快速查詢或切換歷史照片，舊的辨識文字和語音回答都會清除，避免播放過時的答案。
```
- **Reason:** Replaces Mainland `普通話` and `不可用` with Taiwan wording (`華語（cmn）`, `無法輸出語音`), aligns `上傳短影片` with `mode1/ui.py:137`, and includes the quick-query and history-browsing resets (`app/main.py:245,461`).

### 9. `docs/zh-TW/PART_B_VOICE.md:38` — Severity: medium
- **Current:**
```markdown
程式輸出字元錯誤率、意圖正確率、地點正確率（回答的地點是否為該物品在示範照片中最新的位置）、查到與查不到的次數、各階段的耗時占比，以及處理到 **WAV 檔產生完成**的中位數與第 90 百分位延遲。語音從何時真正播出還要在瀏覽器量測。紀錄會附上示範照片腳本與標註檔的 SHA-256。目前只開放開發集（`--split dev`）；在具備播放計時的 E2 正式流程完成前，`--split test` 一律拒絕，也不會讀取任何資料。
```
- **Proposed:**
```markdown
程式輸出字元錯誤率（`asr_cer`）、意圖正確率（辨識結果 `intent_accuracy_asr` 與參考逐字稿 `intent_accuracy_reference`）、地點正確率（`location_accuracy`，檢查物品與示範照片中最新地點是否皆相符；示範照片僅涵蓋 7 項中的手機、遙控器、杯子、老花眼鏡，其餘 3 項預期為查無紀錄）、查到與查不到的次數（`lookup_hits`／`lookup_misses`）、各階段耗時占比，以及處理到 **WAV 檔產生完成**的中位數與第 90 百分位延遲。實際開始播放語音的時間仍須在瀏覽器端量測。寫入紀錄時會附上清單、語音權重、示範照片腳本與標註檔的 SHA-256。目前只開放開發集（`--split dev`）；在具備播放計時的 E2 正式流程完成前，`--split test` 一律拒絕，也不會讀取任何資料。
```
- **Reason:** Matches `eval/eval_voice.py:218-236,284-296` (both intent metrics, 4-of-7 seeded fixture scope, SHA-256 fields) and improves naturalness of `語音從何時真正播出`.

### 10. `docs/zh-TW/PART_B_VOICE.md:46` — Severity: medium
- **Current:**
```markdown
| 1:20–2:00 | 按「放大看」，再問一件未收錄的物品，示範找不到時的說法。正式展示前連續試跑三輪。 |
```
- **Proposed:**
```markdown
| 1:20–2:00 | 按「放大看」切到模式二檢視，再切回「模式一：找東西」問一件不在紀錄中的目標物品（例如鑰匙）或未支援的物品，示範找不到時的回應。正式展示前連續試跑三輪。 |
```
- **Reason:** Pressing `放大看` switches to Tab 2 (`app/main.py:506`), so the presenter must switch back to Tab 1; also clarifies `未收錄的物品` (unseeded target vs unsupported item, `controller.py:692-729`).

### 11. `docs/zh-TW/ENVIRONMENT.md:29` — Severity: medium
- **Current:**
```markdown
| 語音回答 | Windows `zh-TW` 桌面（SAPI）語音，或 `PATH` 上的 eSpeak NG 及其普通話（`cmn`）語音 | 優先使用 Windows 語音，eSpeak NG 為備援；兩者皆無時仍會顯示文字與照片 |
```
- **Proposed:**
```markdown
| 語音回答 | Windows `zh-TW` 桌面（SAPI）語音，或 `PATH` 上的 eSpeak NG 及其華語（`cmn`）語音 | 優先使用 Windows 語音，eSpeak NG 為備援；兩者皆無時仍會顯示文字與照片 |
```
- **Reason:** Replaces Mainland term `普通話` with Taiwan Mandarin `華語（cmn）`.

### 12. `docs/project/ARCHITECTURE.md:79-83` — Severity: medium
- **Current:**
```text
  voice/               # Part B
    asr.py             # transcribe()
    intent.py          # parse_query()
    describe.py        # describe_location()  (VLM)
    tts.py             # speak()
```
- **Proposed:**
```text
  voice/               # Part B
    __init__.py        # public voice exports
    asr.py             # transcribe()
    backend.py         # VoiceBackend (LocalBackend subclass with ASR, TTS, optional local VLM)
    describe.py        # describe_location() and check_vision_model() (metadata + optional local Ollama)
    intent.py          # parse_query()
    tts.py             # speak()
```
- **Reason:** Package layout omits `backend.py` (`VoiceBackend`) and `__init__.py` added in PR #3, and labels `describe.py` unconditionally as `(VLM)` though VLM is opt-in.

### 13. `docs/zh-TW/ARCHITECTURE.md:56-60` — Severity: medium
- **Current:**
```text
  voice/               # Part B
    asr.py             # transcribe()
    intent.py          # parse_query()
    describe.py        # describe_location()  (VLM)
    tts.py             # speak()
```
- **Proposed:**
```text
  voice/               # Part B
    __init__.py        # public voice exports
    asr.py             # transcribe()
    backend.py         # VoiceBackend (LocalBackend subclass with ASR, TTS, optional local VLM)
    describe.py        # describe_location() and check_vision_model() (metadata + optional local Ollama)
    intent.py          # parse_query()
    tts.py             # speak()
```
- **Reason:** Mirrors Finding 12 in the zh-TW architecture file so the `voice/` tree matches actual source files.

### 14. `docs/project/ARCHITECTURE.md:117` — Severity: medium
- **Current:**
```text
  eval_voice.py        # Part B dev-split CER, intent accuracy and WAV-ready stage timing
```
- **Proposed:**
```text
  eval_voice.py        # Part B dev-split CER, intent/location accuracy and WAV-ready stage timing
```
- **Reason:** `eval/eval_voice.py:1,229` also computes and reports `location_accuracy` against the isolated fixture store.

### 15. `docs/zh-TW/ARCHITECTURE.md:94` — Severity: medium
- **Current:**
```text
  eval_voice.py        # Part B 開發集 CER、意圖正確率和 WAV 產生時間
```
- **Proposed:**
```text
  eval_voice.py        # Part B 開發集 CER、意圖／地點正確率與 WAV 產生各階段耗時
```
- **Reason:** Omits both `地點正確率` (`eval/eval_voice.py:229`) and `各階段耗時` (`stage timing` in English line 117).

### 16. `docs/project/ARCHITECTURE.md:154` — Severity: medium
- **Current:**
```markdown
| B | `transcribe(audio_path, language="zh") -> Transcript` | local recording → text and timing | local CTranslate2 Whisper weights, CPU int8 |
```
- **Proposed:**
```markdown
| B | `transcribe(audio_path, language="zh", *, model_dir=DEFAULT_MODEL) -> Transcript` | local recording → text and timing | local CTranslate2 Whisper weights (`local_files_only=True`), CPU int8; requires `language="zh"` |
```
- **Reason:** Matches the actual signature and validation in `src/findsee/voice/asr.py:29,32,37-38`.

### 17. `docs/zh-TW/ARCHITECTURE.md:126` — Severity: medium
- **Current:**
```markdown
| B | `transcribe(audio_path, language="zh") -> Transcript` | 本機錄音 → 文字與耗時 | 本機 CTranslate2 Whisper 模型，CPU int8 |
```
- **Proposed:**
```markdown
| B | `transcribe(audio_path, language="zh", *, model_dir=DEFAULT_MODEL) -> Transcript` | 本機錄音 → 文字與耗時 | 本機 CTranslate2 Whisper 模型（`local_files_only=True`），CPU int8；僅接受 `language="zh"` |
```
- **Reason:** Mirrors Finding 16 to match `src/findsee/voice/asr.py:29,32,37-38`.

### 18. `docs/zh-TW/ARCHITECTURE.md:129` — Severity: medium
- **Current:**
```markdown
| B | `speak(text, out_path) -> Path` | 文字 → WAV | 原則上使用較慢的 Windows zh-TW 語音，可由 eSpeak NG 普通話語音備援 |
```
- **Proposed:**
```markdown
| B | `speak(text, out_path) -> Path` | 文字 → WAV 檔 | 優先使用語速較慢的 Windows zh-TW 語音，無法使用時改由 eSpeak NG 華語（`cmn`）離線備援 |
```
- **Reason:** Replaces Mainland `普通話`, restores `離線` (`offline fallback` in English line 157), and replaces awkward `原則上使用…可由…備援`.

### 19. `README.md:17-21` — Severity: medium — Decision: USER
- **Current:**
```markdown
> **Status (2026-12-14, branch `part-a/mode1`):** Mode 1 local photo/video detection, last-seen memory and
> **我的物品** search (`src/findsee/mode1/`), Mode 2 enhancement (`src/findsee/mode2/`), the Gradio 6.32.0 app
> (`src/findsee/app/`) and the evaluation and collection tools (`eval/`, `scripts/`) are implemented. Remaining: Part B
> voice (`src/findsee/voice/`), team photos for evaluation (`B-01`, `B-12`), reader tests (`B-14`) and the final
> slides. See [`PROGRESS.md`](PROGRESS.md) and [`work/BACKLOG.md`](work/BACKLOG.md).
```
- **Proposed:**
```markdown
> **Status (2026-12-15, branch `part-b/voice`):** Mode 1 local photo/video detection, last-seen memory and
> **我的物品** search (`src/findsee/mode1/`), opt-in Part B voice search (`src/findsee/voice/`, contract-tested; live
> engines not yet verified on a team machine), Mode 2 enhancement (`src/findsee/mode2/`), the Gradio 6.32.0 app
> (`src/findsee/app/`) and the evaluation and collection tools (`eval/`, `scripts/`) are implemented. Remaining: live
> Part B engine verification and voice recordings, team photos for evaluation (`B-01`, `B-12`), reader tests (`B-14`)
> and the final slides. See [`PROGRESS.md`](PROGRESS.md) and [`work/BACKLOG.md`](work/BACKLOG.md).
```
  (Also update `README.md:43`: `Mode 1 and Mode 2 evaluation scripts` → `Mode 1, voice (`eval_voice.py`) and Mode 2 evaluation scripts`.)
- **Reason:** Contradicts `README.md:37,42` (updated in PR #3 to list `PART_B_VOICE.md` and implemented `voice/`) while accurately noting live engines are unverified.

### 20. `README.zh-TW.md:22-25` — Severity: medium — Decision: USER
- **Current:**
```markdown
## 目前開發進度（2026-12-14，`part-a/mode1` 分支）

- **已完成：** Mode 1 本機照片／短影片偵測、記憶庫與「我的物品」個人比對（`src/findsee/mode1/`）、Mode 2 低視能影像增強（`src/findsee/mode2/`）、Gradio 6.32.0 整合網頁介面（`src/findsee/app/`），以及評估與資料蒐集工具（`eval/`、`scripts/`）。
- **待完成：** Part B 語音模組（`src/findsee/voice/`）、團隊自拍實測照片（`B-01`、`B-12`）、真人可讀性測試（`B-14`）與期末簡報定稿（詳見 [PROGRESS.md](PROGRESS.md) 與 [work/BACKLOG.md](work/BACKLOG.md)）。
```
- **Proposed:**
```markdown
## 目前開發進度（2026-12-15，`part-b/voice` 分支）

- **已完成：** Mode 1 本機照片／短影片偵測、記憶庫與「我的物品」個人比對（`src/findsee/mode1/`）、選用的 Part B 語音找物模組（`src/findsee/voice/`，已完成契約測試，實際引擎尚未在組員電腦驗證）、Mode 2 低視能影像增強（`src/findsee/mode2/`）、Gradio 6.32.0 整合網頁介面（`src/findsee/app/`），以及評估與資料蒐集工具（`eval/`、`scripts/`）。
- **待完成：** Part B 實際語音引擎驗證與錄音資料、團隊自拍實測照片（`B-01`、`B-12`）、真人可讀性測試（`B-14`）與期末簡報定稿（詳見 [PROGRESS.md](PROGRESS.md) 與 [work/BACKLOG.md](work/BACKLOG.md)）。
```
- **Reason:** Mirrors Finding 19 and resolves the contradiction with the `PART_B_VOICE.md` row added at line 44.

### 21. `src/findsee/voice/asr.py:16` — Severity: low — Decision: USER
- **Current:**
```python
_PROMPT = "\u8acb\u4ee5\u7e41\u9ad4\u4e2d\u6587\u8fa8\u8b58\u3002\u8001\u82b1\u773c\u93e1\u3001\u85e5\u888b\u3001\u9059\u63a7\u5668\u3001\u9470\u5319\u3001\u9322\u5305\u3001\u624b\u6a5f\u3001\u676f\u5b50\u3002"
```
  (Decoded: `請以繁體中文辨識。老花眼鏡、藥袋、遙控器、鑰匙、錢包、手機、杯子。`)
- **Proposed:**
```python
_PROMPT = "\u6211\u7684\u8001\u82b1\u773c\u93e1\u3001\u85e5\u888b\u3001\u9059\u63a7\u5668\u3001\u9470\u5319\u3001\u9322\u5305\u3001\u624b\u6a5f\u3001\u676f\u5b50\u5728\u54ea\u88e1\uff1f"
```
  (Decoded: `我的老花眼鏡、藥袋、遙控器、鑰匙、錢包、手機、杯子在哪裡？`)
- **Reason:** Whisper treats `initial_prompt` as prior transcript text rather than an instruction; a sample zh-TW question biases script and domain terms without risking hallucinating `請以繁體中文辨識`.

### 22. `docs/zh-TW/PART_B_VOICE.md:7` — Severity: low
- **Current:**
```markdown
沿用 Part A/D 已可運作的 Python 環境，專案原先使用 `findsee` Conda 環境與 Python 3.11。啟用該環境或已裝好依賴的專案 `.venv` 後，在儲存庫根目錄執行以下 PowerShell 指令。先確認同一個 Python 能載入 OpenCV 和 Gradio，新環境的安裝方式見 [環境設定](ENVIRONMENT.md)。
```
- **Proposed:**
```markdown
沿用 Part A/D 已可運作的 Python 環境（專案使用 `findsee` Conda 環境與 Python 3.11）。啟用該環境或已裝好相依套件的專案 `.venv` 後，在儲存庫根目錄執行以下 PowerShell 指令。先確認同一個 Python 能載入 OpenCV 和 Gradio，新環境的安裝方式見 [環境設定](ENVIRONMENT.md)。
```
- **Reason:** Replaces Mainland-leaning `依賴` with Taiwan term `相依套件`, matching `docs/zh-TW/ENVIRONMENT.md:11`.

### 23. `docs/zh-TW/PART_B_VOICE.md:19` — Severity: low
- **Current:**
```markdown
預設從拍攝或上傳時間、地點和物品名稱生成回答。若要試用 VLM 描述相對位置，先以停用雲端功能的方式啟動 Ollama（設定 `OLLAMA_NO_CLOUD=1` 後重新啟動，並確認伺服器紀錄顯示已停用雲端），確認已在本機下載支援圖片的模型，再加上 `--vision-model <本機模型名稱>`。程式啟動時就會拒絕含 `cloud`、`/` 或 `@` 的模型名稱，但無法確認伺服器本身已離線，所以使用真實照片前一定要先完成上述設定。啟用時每次有找到紀錄的提問最多送一次框選裁圖到本機 `127.0.0.1:11434`，模型無法回答時系統仍會顯示目擊紀錄。錄音不會傳給 Ollama。[Ollama 雲端設定](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features)
```
- **Proposed:**
```markdown
預設從拍攝或上傳時間、地點和物品名稱組成回答。若要試用 VLM 描述相對位置，先以停用雲端功能的方式啟動 Ollama（設定 `OLLAMA_NO_CLOUD=1` 後重新啟動，並確認伺服器紀錄顯示已停用雲端），確認已在本機下載支援圖片的模型，再加上 `--vision-model <本機模型名稱>`。程式啟動時就會拒絕含 `cloud`、`/` 或 `@` 的模型名稱，但無法確認伺服器本身已離線，所以使用真實照片前一定要先完成上述設定。啟用時每次有找到紀錄的提問最多送一次帶框裁圖到本機 `127.0.0.1:11434`，模型無法回答或連線失敗時，系統仍會保留原本的時間、地點回答與目擊照片。錄音不會傳給 Ollama。[Ollama 雲端設定](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features)
```
- **Reason:** Uses natural zh-TW `組成回答` (for template text), aligns `帶框裁圖` with `ENVIRONMENT.md`/`ARCHITECTURE.md`, and states fallback behaviour more precisely (`describe.py:130-139`).

### 24. `docs/zh-TW/PART_B_VOICE.md:29` — Severity: low
- **Current:**
```markdown
`file` 為相對於 `data/private/` 的路徑，`expected_item` 為共用設定中的物品名，未知或含多個目標的問題留空。逐字稿、音檔及 CSV 留在私人資料夾。
```
- **Proposed:**
```markdown
`file` 為相對於 `data/private/` 的路徑，`expected_item` 須為共用設定（`src/findsee/config.py` 的 `TARGET_ITEMS`）中的標準物品名（`老花眼鏡`、`藥袋`、`遙控器`、`鑰匙`、`錢包`、`手機`、`杯子`），未知或含多個目標的問題留空。逐字稿、音檔及 CSV 留在私人資料夾。
```
- **Reason:** `eval/eval_voice.py:130` rejects any non-empty `expected_item` not in `TARGET_ITEMS`, so listing the 7 exact labels prevents manifest validation errors for teammates.

### 25. `docs/project/ENVIRONMENT.md:56` — Severity: low
- **Current:**
```markdown
With a model set, each answered question sends at most one marked crop to `127.0.0.1:11434` (no proxy, no
```
- **Proposed:**
```markdown
With a model set, each question with a found sighting sends at most one marked crop to `127.0.0.1:11434` (no proxy, no
```
- **Reason:** Matches `docs/zh-TW/ENVIRONMENT.md:39` (`每次有找到紀錄的提問`) and `AppController.ask_mode1` (unmatched or unseen queries still produce an answer without calling `describe_location`).

### 26. `docs/zh-TW/ENVIRONMENT.md:41` — Severity: low
- **Current:**
```markdown
評估程式 `python -m eval.eval_voice --manifest data/private/voice.csv --split dev` 會輸出字元錯誤率（CER）、意圖與地點正確率、查到與查不到的次數，以及 **WAV 檔產生完成**的延遲（答案檔寫好，不是實際開始播放）。它只用 Part A 已提交的固定照片建立全新紀錄來回答，不會讀取家中的歷史紀錄；在具備播放計時的 E2 正式流程完成前，會拒絕 `--split test`。
```
- **Proposed:**
```markdown
評估程式 `python -m eval.eval_voice --manifest data/private/voice.csv --split dev` 會輸出字元錯誤率（CER）、意圖與地點正確率、查到與查不到的次數，以及 **WAV 檔產生完成**的延遲（答案檔寫好，不是實際開始播放）。它只用 Part A 已提交的固定示範照片建立全新紀錄來回答，不會讀取家中的歷史紀錄；在具備播放計時的 E2 正式流程完成前，會拒絕 `--split test`。
```
- **Reason:** `固定照片` is a literal translation of "fixture photos"; `固定示範照片` is clearer and aligns with `docs/zh-TW/PART_B_VOICE.md:36`.

### 27. `docs/zh-TW/ARCHITECTURE.md:128` — Severity: low
- **Current:**
```markdown
| B | `describe_location(sighting, *, model=None) -> str` | 目擊紀錄及選用的帶框裁圖 → 繁體中文回答 | 一次有效查詢最多呼叫一次本機 Ollama |
```
- **Proposed:**
```markdown
| B | `describe_location(sighting, *, model=None) -> str` | 目擊紀錄及選用的帶框裁圖 → 簡短繁體中文回答 | 每次查到紀錄的提問最多呼叫一次本機 Ollama |
```
- **Reason:** Aligns with English line 156 (`short zh-TW answer`, `per matched question`) and the code (`describe_location` is called only when a sighting is found).

---
Summary: 27 findings (3 high, 17 medium, 7 low; 8 marked Decision: USER).
