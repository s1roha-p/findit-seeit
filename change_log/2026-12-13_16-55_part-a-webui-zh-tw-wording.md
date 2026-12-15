# 2026-12-13_16-55_part-a-webui-zh-tw-wording — Apply Gemini MAIN's zh-TW web UI wording review

- **Status:** DONE
- **Agent / part:** claude / A and D (Mode 1 panels, `app/main.py`, `app/controller.py`)
- **Backlog id:** none (Gemini MAIN handoff `work/gemini-main/A-20261213T1607Z-gemini-opt1/HANDOFF.md` section 5)
- **Commit(s):** the commit that adds this file on `part-a/mode1` (parent 407ab05)
- **Baseline:** 407ab05

## Files
- `src/findsee/app/main.py` — Mode 2 option, slider and button labels, Mode 1 history/handoff wording; handoff and
  Mode 2 failures now show a fixed zh-TW message and log the exception through a new module logger.
- `src/findsee/app/controller.py` — offline-demo tag `【離線示範】`, missing-record message (紀錄, next step).
- `src/findsee/mode1/backend.py` — low-confidence and uploaded-photo answer sentences.
- `src/findsee/mode1/scene.py` — demo-scene example questions without ASCII spaces.
- `src/findsee/mode1/ui.py` — refresh button, table header, privacy notes, detailed-scan button, result messages.
- `src/findsee/mode1/personal_ui.py` — zh-TW only (all "/ English" halves removed), plainer wording.
- `src/findsee/config.py` — 11 new `ITEM_SYNONYMS` keys (existing keys and `TARGET_ITEMS` unchanged).
- `tests/mode1/test_personal.py` — the two English-suffix assertions now check the zh-TW strings.

## What and why
The user asked for exactly the fixes in Gemini MAIN's zh-TW audit (HANDOFF.md 5.2 and 5.3), first alternative where
two were offered. Raw Python exception text no longer reaches the browser (main.py handoff and Mode 2 errors).
All touched files stay pure 7-bit ASCII with `\uXXXX` escapes and LF endings; the frozen medication disclaimer,
`TARGET_ITEMS`, existing synonym keys and the pinned `照片登錄` / `攝影機` / `5 秒後重試` / `2 個物品` strings are unchanged.

### Changed user-facing strings
| file | old | new |
|---|---|---|
| main.py | `色彩預補償 (Color precompensation)` | `減黃補償 (Color precompensation)` |
| main.py | `不降噪 (None)` | `不處理 (None)` |
| main.py | `中值濾波 (Median)` | `去顆粒雜點 (Median)` |
| main.py | `雙邊濾波 (Bilateral)` | `柔化並保留字邊 (Bilateral)` |
| main.py | `非局部平均 (Non-local means, NLM)` | `細緻去雜訊·較慢 (NLM)` |
| main.py | `> **DEMO 離線示範模式**：模式一目前使用內建示範資料。` | `> **離線示範模式**：模式一目前使用內建示範照片。` |
| main.py | `模式一（找東西）與模式二（智慧放大鏡）整合介面` | `模式一（找東西）與模式二（智慧放大鏡）` |
| main.py | label `查詢回答` | `查詢結果` |
| main.py | label `目擊畫面（含標示框）` | `找到的照片（已框出物品）` |
| main.py | label `放大看狀態` | `轉入狀態` |
| main.py | button `上一筆（較早）/ Older` | `上一張（較早）` |
| main.py | button `下一筆（較新）/ Newer` | `下一張（較新）` |
| main.py | `辨識有誤？可查看同一物品最近五張照片，再按「放大看」。` | `找錯了嗎？可查看同一物品最近 5 張照片，再按「放大看」。` |
| main.py | `第 {position}/{count} 筆 · {answer}` | `第 {position}/{count} 張｜{answer}` |
| main.py | button `載入藥袋樣本` | `載入示範藥袋` |
| main.py | radio label `預設模式 (Preset)` | `視覺模式 (Preset)` |
| main.py | `…選取時間後擷取一張影像，再按增強。` | `…選取時間後擷取一張影像，再按「增強影像」。` |
| main.py | `Ctrl + 滾輪縮放，拖曳移動` | `按住 Ctrl + 滾輪可縮放，拖曳可移動畫面` |
| main.py | slider `放大倍率 (zoom)` | `放大倍率` |
| main.py | slider `對比度 (clahe_clip)` | `對比度` |
| main.py | slider `銳利化 (sharpen_amount)` | `字體銳利化` |
| main.py | dropdown `顯示模式 (display)` | `顯示模式` |
| main.py | dropdown `降噪方式 (denoise)` | `去除雜訊` |
| main.py | slider `藍光增益 (blue_gain)` | `減黃補償（白內障適用）` |
| main.py | button `OCR 辨識` | `辨識文字 (OCR)` |
| main.py | label `OCR 辨識結果` | `文字辨識結果 (OCR)` |
| main.py | `Handoff error: {exc}` | `無法轉入智慧放大鏡，請重新查詢後再試。` (exception logged) |
| main.py | `已轉入模式二：{label} －{preset}` | `已轉入模式二：{label}（{preset}）` |
| main.py | `已載入藥袋樣本影像。` | `已載入示範藥袋影像。` |
| main.py | `已擷取影像，請按增強。` | `已擷取影像，請按「增強影像」。` |
| main.py | `請先上傳影像或載入樣本。` | `請先上傳影像或載入示範藥袋。` |
| main.py | `完成：{label}` | `已完成文字辨識（{label}）。` (OCR) / `已完成影像增強（{label}）。` |
| main.py | `Mode 2 error: {exc}` | `影像處理失敗，請確認影像或設定後再試。` (exception logged) |
| controller.py | `[DEMO 示範資料] 最後看到「{label}」的位置在「{loc}」（離線示範模式）。` | `【離線示範】最後看到「{label}」的位置在「{loc}」。` |
| controller.py | prefix `[DEMO 示範模式] ` | `【離線示範】` |
| controller.py | `目前找不到「{item}」的最近記錄，請稍後再試。` | `目前沒有「{item}」的最近紀錄，請先上傳或拍攝照片後再查詢。` |
| backend.py | `{time}「{loc}」可能有「{lbl}」（分數 {s}），請確認標示框。` | `{time} 在「{loc}」可能有「{lbl}」（把握度 {s}），請確認框起來的位置。` |
| backend.py | `{time} 登錄的「{loc}」照片中有…` | `{time} 上傳的「{loc}」照片中有…` |
| scene.py | `…。 可以問：「A在哪裡？」 「B在哪裡？」` | `…。可以問：「A在哪裡？」「B在哪裡？」` |
| ui.py | button `更新紀錄` | `重新整理` |
| ui.py | column `信心分數` | `把握度` |
| ui.py | `請使用已獲同意並遮住個資的照片。照片儲存於本機，保留 {N} 小時。紀錄時間為登錄時間。` | `請確認照片已獲同意並遮住個人資料。照片只會儲存在這台電腦，保留 {N} 小時；紀錄時間以儲存時間為準。` |
| ui.py | button `小物件精細偵測並儲存（較慢）/ Detailed scan` | `精細偵測並儲存（較慢，適合小物品）` |
| ui.py | `偵測失敗，請檢查模型檔案和照片。` | `偵測失敗，請確認照片與模型檔案是否正常。` |
| ui.py | `已儲存，找到：A、B` | `已儲存，找到：A、B。` |
| ui.py | `照片已儲存，這張照片未偵測到目標物品。` | `照片已儲存，但畫面中未偵測到目標物品。` |
| ui.py | `…只保留信心最高的一張登錄。上傳的影片會暫存於本機暫存區（data/runtime），由程式定期清除，不會上傳到網路。請勿拍入人臉或個資。` | `…只保留把握度最高的一張畫面。上傳的影片會暫存在這台電腦，由程式定期清除，不會上傳到網路。請勿拍到人臉或個人資料。` |
| ui.py | `取樣 {n} 張，儲存 {m} 張；{found}。` | `共檢查 {n} 張畫面，儲存 {m} 張；{found}。` |
| personal_ui.py | accordion `我的物品 / My Items` | `我的物品` |
| personal_ui.py | `先登記物品，再上傳場景照片並儲存。參考照不算目擊紀錄。` + English line | `先登記物品，再上傳場景照片並儲存。參考照不算找東西的紀錄。` |
| personal_ui.py | `物品暱稱 / Item name`, placeholder `我的藍色錢包 / Blue wallet` | `物品暱稱`, `我的藍色錢包` |
| personal_ui.py | `類別 / Category`; choices `老花眼鏡 / Glasses` … | `類別`; choices `老花眼鏡` … (values unchanged) |
| personal_ui.py | `上傳一至三張不同角度的近照，讓物品填滿畫面。…` + English line | `上傳一至三張不同角度的近照，讓物品盡量佔滿畫面。請勿包含人物或個資。` |
| personal_ui.py | `參考照 / Reference {i}` | `參考照片 {i}` |
| personal_ui.py | button `登記物品 / Register item` | `登記物品` |
| personal_ui.py | `名稱與影像特徵保留在本機直到刪除，使用此伺服器的人都可存取。` + English line | `物品名稱和照片特徵會存在這台電腦，直到您刪除為止；使用這個網頁的其他人也能看到和使用。` |
| personal_ui.py | `已登記物品 / Registered items`, `重新整理 / Refresh`, `尋找物品 / Find item`, `比對結果 / Match status` | `已登記物品`, `重新整理`, `尋找物品`, `比對結果` |
| personal_ui.py | `可能相符，請確認 / Possible matches, please verify`, `確認刪除選取的物品 / Confirm deletion`, `刪除登記 / Delete registration` | `可能相符，請確認`, `確認刪除選取的物品`, `刪除登記` |
| personal_ui.py | `名稱已使用，請改名。 / Name already used.` | `這個名稱已經用過了，請換一個名稱。` |
| personal_ui.py | `請填寫名稱、類別及至少一張近照。 / Enter a name, category and close-up.` | `請輸入物品名稱、選擇類別，並上傳至少 1 張近照。` |
| personal_ui.py | `最近 20 張場景未找到相似物品。 / No similar item in the last 20 scenes.` | `最近 20 張場景照片中，找不到相似的物品。` |
| personal_ui.py | `已登記 / Registered`, `已刪除登記 / Registration removed`, and six error / status messages | same zh-TW text without the `/ English` half |

New `ITEM_SYNONYMS` keys: 鎖匙→鑰匙; 馬克杯, 保溫杯, 茶杯, mug→杯子; 皮包, 長夾, 短夾→錢包; 電話, 行動電話→手機;
老花→老花眼鏡. None occurs inside another item's alias, so longest-first matching in `LocalBackend.parse_query`
(`_ALIASES`) and `StubMode1Backend.parse_query` stays unambiguous (電話 ⊂ 行動電話 and 老花 ⊂ 老花眼鏡 map to the same item).

### Deviations and skipped items
- Gemini's NLM label used `・` (U+30FB, Japanese katakana middle dot); written as `·` (U+00B7), the Taiwan-usual dot
  already used in this file before the change.
- personal_ui.py 41-42: Gemini asked for "plain language" without giving wording; the sentence above is MAIN's.
- No item was skipped as wrong or ambiguous. Not changed because Gemini did not list them: the pinned `照片登錄`
  source column, scene.py's `已登錄 N 張示範照片`, and ui.py's demo-scene error `請更新紀錄並檢查示範照片與模型`, which
  still says 更新紀錄 although the button is now 重新整理 (follow-up).

## Evidence
| what | before | after | record ids | tier | split, n |
|---|---|---|---|---|---|
| full pytest suite | 407ab05 | 1531 passed, 1 skipped (`test_local.py:184` needs local weights) | none (test run) | E0 | tests/, 1532 |
| new synonym keys via both parse_query paths | n/a | 11/11 resolve to the expected item | none (scratch check) | E0 | 11 questions |

Command: `conda run -n findsee --no-capture-output python -m pytest -q -p no:cacheprovider tests` (conda env
`findsee`, Windows 10). `git diff --check` clean; every touched file is pure ASCII with LF endings.

## Interfaces touched
None. Callback values, API names and the `Mode1Answer` / `HandoffResult` types are unchanged; only display text.
`ITEM_SYNONYMS` gains keys (its values stay inside `TARGET_ITEMS`).

## Rollback
Restore the eight files listed above to 407ab05. README / docs that quote old button names would need the same.

## Platform coverage
Windows 10: pass (CPU). macOS / Linux: untested (text-only change).

## Comment discipline
Each changed block carries an ASCII comment explaining the new wording or behaviour; the new `_LOGGER` and the
synonym block are commented; the controller docstring was updated to the new tag.

## Notes / follow-ups
Applied by Claude MAIN after reviewing the worker's diff:
- `mode1/ui.py` demo-scene error now says 請按「重新整理」 (the button formerly called 更新紀錄).
- `app/controller.py` missing-record message: the local backend says 請先上傳或拍攝照片後再查詢; the offline demo,
  which has no uploads, says 離線示範只有內建的範例物品。
- `README.md` names the accordion **我的物品** (My Items); `docs/zh-TW/MODE2_DEMO_GUIDE.md` says 視覺模式選擇器.
  Other docs use 降噪 / 預設模式 as general technical terms, not UI labels, and were left alone.
- Re-run: full `tests` 1531 passed, 1 skipped; `python -m findsee.app --mode1 demo --no-launch` builds the UI.
