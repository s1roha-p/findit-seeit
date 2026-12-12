# Mode 2 評測簡報（`B-12` 前凍結之決策族與資料蒐集計畫）

> **繁體中文閱讀版（僅供組員與訪客參考）**｜[English original](../project/MODE2_EVAL_BRIEF.md)｜[繁體中文入口](../../README.zh-TW.md)｜[文件總覽](README.md)
> 本文件為人工閱讀用之繁體中文翻譯；AI 開發代理（Claude / Codex / Gemini）與自動化工具仍以英文原版為唯一規範來源。

- **範圍：** Part C（Mode 2 影像增強 `B-08`、`B-09`、`B-10`）與 Part D（`eval/` 評測框架 `B-11`、資料蒐集 `B-12`、真人可讀性測試 `B-14`）。
- **狀態：** 於真實 `B-12` / `B-14` 資料蒐集前凍結（使用者已於 2026-11-29 核准 `A-004` 與 `A-006`；已於 2026-11-30 核准 `A-009`（`T-7`）與 `A-007`（`T-5`）；`A-008` GUI 延遲檢查於攝影機離線期間暫緩）。
- **依據：** 依 [`EVALUATION_PROTOCOL.md`](EVALUATION_PROTOCOL.md) 與 [`DATA_POLICY.md`](DATA_POLICY.md)，並根據 Codex Astra 之研究報告 [`T-1`](../../advisor/codex/reports/2026-11-29_T1_mode2-statistical-design.md)、[`T-2`](../../advisor/codex/reports/2026-11-29_T2_low-vision-precomp-hypotheses.md)、[`T-3`](../../advisor/codex/reports/2026-11-29_T3_simulation-and-ocr-proxy.md)、[`T-5`](../../advisor/codex/reports/2026-11-30_T5_binary-dark-speckle-and-strokes.md) 與 [`T-7`](../../advisor/codex/reports/2026-11-30_T7_b12-dev-pilot-stop-go.md)（以上均為英文技術報告），實作統計決策族與資料蒐集配置。

## 1. 主要方向性決策族（`A-004`，族系第一型錯誤率 `<= 0.05`）

主要驗證性決策族針對**凍結後的 `amd` 預設**與其 `v1` 模擬基準進行比較，涵蓋兩項終點指標，各自以單尾 `alpha_endpoint <= 0.025` 檢定（在不假設 OCR 與真人受試者獨立的前提下，採 Bonferroni 校正總和 `<= 0.05`）：

1. **主要終點 1 — 場次層級 OCR 字元錯誤率（CER）（`eval/eval_mode2_ocr.py`）：**
   - **照片配對：** 對每張有效照片 `i`，定義 `D_i = CER(simulate(I_i, "amd", "v1")) - CER(simulate(enhance(I_i, preset), "amd", "v1"))`（`D_i > 0` 表示影像增強降低了編輯錯誤）。
   - **場次估計量（`X_s`）：** 在每個獨立留出（held-out）且包含全部 3 種字級區間（`small`、`medium`、`large`）的測試場次 `s` 中，先計算各區間內的 `D_i` 平均值，再取等權算術平均 `X_s = (mean_small + mean_medium + mean_large) / 3`。
   - **方向性檢定與規則：** 虛無假設 `P(X_s > 0) <= 0.5`。僅將 `X_s > 0` 計為場次勝出（平手計入分母）。對於預先指定的 `S = 6` 個獨立完整測試場次，**僅在 `6 / 6` 場次平均皆為正時**拒絕虛無假設（精確單尾二項尾部機率 `1 / 64 = 0.015625 <= 0.025`）。

2. **主要終點 2 — 配對真人可讀性測試（`eval/legibility.py`）：**
   - **受試者配對：** 將 `R` 位獨立受試者平均分配至對抗平衡（counterbalanced）組別（`sim_first`：A 模擬後 B 增強；`enhanced_first`：A 增強後 B 模擬，兩組人數相差至多 1 人）。
   - **勝／平／敗規則（`T-1` §1）：** 若且唯若 `smallest_enhanced_pt < smallest_sim_pt`，或受試者在模擬圖表上一行皆無法閱讀但在增強圖表上至少讀出一行（`sim = None`，`enhanced != None`），則計為勝出。兩張皆無法閱讀（`None, None`）計為平手；模擬可讀而增強無法閱讀計為落敗。未施測／缺漏圖表（`status="missing"`）須搭配 `missing_reason` 另行記錄，絕不可編碼為無法閱讀。
   - **方向性檢定與規則：** 虛無假設平均勝率 `p <= 0.5`。**僅在 `R in {6, 7, 8, 9}` 時全數勝出**，或 **`R = 10` 時至少 `>= 9 / 10` 嚴格勝出**時拒絕虛無假設（不均分層之保守上尾機率 `<= 10 / 512 = 0.01953 <= 0.025`）。當 `R < 6` 時，僅作描述性報告。

3. **描述性終點與失敗／缺漏規則（`T-1` §3.4）：**
   - 連同主要 AMD 推論，一併完整提供 **`cataract`** 以及各字級區間中位數、勝／平／敗次數、無法閱讀次數與缺漏次數的描述性結果。
   - 若任一預定測試場次缺少字級區間，或任一主要受試者配對缺漏，則保留所有描述性結果、報告敏感度界線（缺漏分別視為落敗與勝出），並**保留（不給出）預先指定的方向性結論**。
   - 非空參考文字對應空 OCR 輸出時，`CER = 1.0`；正規化後為空的參考文字則回傳 `null`（`empty_normalized_reference`），絕不回傳 `0.0`。
   - 未能拒絕虛無假設僅能表述為 `"inconclusive"`（尚無定論），絕不可宣稱等效。在開啟測試集資料後對主要條件、預設參數或決策規則所做的任何變更均屬探索性，並須另立 `split_v2.csv`。

## 2. 資料蒐集配置計畫（`A-006`、`A-009`）

- **將留出測試場次與總場次區分規劃（`B-12`）：** 在 `data/manifests/split.csv` 中規劃 `S >= 6` 個獨立**留出測試**場次（不同房間／日期／拍攝場次），同時維持約 `~60/40` 的開發集／測試集（`dev`/`test`）切分（總計 `>= 15` 個場次），使 `EVALUATION_PROTOCOL.md` 下的 `6/6` 場次勝出仍可達成。新增場次時須配合 `--pinned-dev`（或預先提交之場次對照表），確保已調參的 `dev` 先導場次絕不會被重新分配進 `test`。
- **2 至 4 場次真實 `B-12` 開發集先導試驗停走決策查詢表（`A-009` / `T-7`）：**
  - 先從 `S = 2` 個獨立 **dev** 場次起步，每個場次×字級區間的平衡細格放入 `2` 張不同有效照片（`S = 2` 時共 `12` 張，至 `S = 4` 最多 `24` 張）。驗證性 `test` 規則（§1）與留出測試場次維持不動。
  - 估計量定義（由 `eval/dev_pilot.py` 以零個人識別資訊自動計算）：
    - 各字級區間細格內殘差變異數：`sigma^2_b = SSE_b / nu_b`（`nu_b = sum_s (n_sb - 1)`）；共同變異數替代值 `sigma^2_common = sum_b SSE_b / sum_b nu_b`；等權區間平均 `sigma^2 = sum_b sigma^2_b / 3`。
    - 照片內變異對完整場次分數 `X_s` 之貢獻：`v_s = (1/9) * sum_b (sigma^2_b / n_sb)`、`mean_v = mean_s(v_s)`、各區間項 `V_b = mean_s(sigma^2_b / n_sb)`、小字區間占比 `V_small / sum_b V_b`。
    - 場次間變異數與比率：`tau^2_raw = s^2_X - mean_v`、`tau^2 = max(0, tau^2_raw)`、殘差組內相關係數（ICC）`rho = tau^2 / (tau^2 + sigma^2)`、場次間占比 `B = tau^2 / (tau^2 + mean_v)`。
    - 敏感度（`S >= 3`）：逐一場次留一刪除（leave-one-session-out）檢核；若且唯若 `S >= 3`、每次刪除皆產生有效數值，且每次刪除結果均落在門檻值同一側，該門檻判定始稱為 `"stable"`。
  - 於 `S = 2`、`3` 與 `4` 後依序評估下表（第一列符合條件者決定下一步開發集行動）：

| 順序 | 僅於真實 `dev` 先導試驗量測之觸發條件 | 具界線之行動 |
|---:|---|---|
| 1 | 任一預定名冊列缺席、出現未定義 `paired_diff`、未知的幾何特定 `target_in_crop` 旗標，或場次不完整（任一字級區間為 `0` 組有效配對） | `reconcile_first`：在進行變異數配置前，先核對名冊／參考文字／涵蓋度（保留原始原因） |
| 2 | 在 `>= 2` 張不同照片中確認發生裁切遺失（`target_in_crop == False`），或在任一已知目標數 `known >= 4` 且跨 `>= 2` 場次的區間中占比 `>= 20%` | `prioritize_framing`：在增加資料量前，先於固定預設下對同一允許場景比較原取景與完整保留目標的裁切構圖 |
| 3 | 完整場次少於 `2` 個，或任一完整場次×區間細格少於 `2` 張不同有效照片 | `complete_balanced_layout`：補齊不足細格，使 `>= 2` 場次中每區間皆有 `2` 張不同照片 |
| 4 | 在 `>= 2` 個場次中，`small` 區間基準地板比例（`cer_original_sim == 0`）各自 `>= 75%` 且合併後 `small` 區間地板比例亦 `>= 75%` | `audit_small_band_floor`：確認小字類別／字級涵蓋計畫（不得依 OCR 分數篩選）；若已涵蓋，則標記為改善空間受限（headroom-limited） |
| 5 | `B >= 0.50` 且在每次留一場次刪除中皆維持 `B >= 0.50`（`S >= 3`） | `prioritize_new_session`：將下一筆 `dev` 配置投入新的獨立完整場次 |
| 6 | `B < 0.50` 穩定成立且 `V_small / sum_b V_b >= 0.60` 於所有刪除中皆穩定成立（`S >= 3`） | `add_small_band_photo_per_session`：於現有各 `dev` 場次各增加 1 張不同的小字照片 |
| 7 | 後備條件（`S = 2`、比率未定義、刪除檢核不穩定，或未觸發上述任一精準度條件） | 若 `S < 4` 執行 `continue_next_planned_session`（維持字級區間平衡）；於 `S = 4` 執行 `stop_pilot_retain_representative_mix` |

- **目標 `R = 10` 位對抗平衡受試者（`B-14`）：** 優先招募 10 位獨立受試者（在 `q ~= 0.917` 下以 `>= 9/10` 達到 `80%` 檢定力，可容許 1 次平手／落敗），並使用全部四張生成的測試表（`form_a_sim.png`、`form_b_enhanced_sim.png`、`form_b_sim.png`、`form_a_enhanced_sim.png`）。

## 3. 凍結前 `dev` 預設調參優先順序（`A-001`、`A-007`、`T-2` §3、`T-5` §4）

在預設凍結前維持 `test` 測試集封存。於真實 **dev** 照片上，依優先順序每次僅測試單一因子變更：
1. **保護細筆畫（`B-09`）：** 在真實 AMD `dev` 小字印刷上比較 `bilateral` 與 `median`（固定 `cataract`/`amd` 其餘設定）。
2. **放大可見目標：** 比較 `1x` 與 `2x`（白內障）及 `2x` 與 `3x`（AMD），並明確稽核 `target_in_crop`。
3. **局部對比（`CLAHE`）：** 於乾淨與有紋理的印刷品上比較 `clahe_clip` `2.0` 與 `3.0`。
4. **顯示組合：** 比較 `plain` 與 `binary_dark`（注意色相、亮度與極性會同時改變）。
5. **藍色通道增益：** 彩色模式下比較 `1.0` 與 `1.3`（最後測試；截斷門檻約 `255 / 1.3 ~= 196`）。

**已核准之補充 `binary_dark` 診斷探測（`A-007` / `T-5` §4，零個人識別資訊 `eval/binary_probe.py`）：** 在排定的 `A-001` 雙邊濾波 vs 中值濾波比較*之後*，對前 `2` 張真實 AMD `dev` 小字照片執行，且於檢視各變體結果前預先標記空白紙面與細筆畫框：
1. 計算整數自適應二值化差值（於非銳化遮罩後之灰階平面上 `d = M - y`）落於 `d >= 10`（`C = 10`）、`d in [10, 14)`（在 `C = 14` 時精確消失的像素）與 `d in [6, 10)`（在 `C = 6` 時精確新增的像素）的像素數，並檢核線性可分性 `max_paper_deficit < min_stroke_deficit`。
2. 於相同預先標記的紙面與筆畫區域比較 `--sharpen 0.75` 與 `1.5`。
3. 於密集文字與有陰影的空白紙面上比較自適應區塊大小 `21` / `31` / `45`。
模組常數（`ADAPTIVE_C = 10.0`、`ADAPTIVE_BLOCK_SIZE = 31`）與 `PRESETS` 預設值在獲得明確 `Decision: USER` 核准前均維持凍結。

## 4. 溯源紀錄、隱私防護與先導試驗工具（`A-005`、`A-006`、`A-007`、`A-009`、`A-010`、`A-011`）

每一筆持久化保存的 OCR、真人可讀性、開發集先導試驗與二值化探測紀錄，皆保留重建每組配對比較所需的去識別化溯源欄位，且不儲存個人文字或醫療細節（OCR 數值紀錄完全不含辨識文字；受試者紀錄僅允許代碼）：
- **OCR（`eval/ocr.py`、`eval/eval_mode2_ocr.py`）：** 預設採 `nfkc_no_whitespace` 正規化（於 `config` 記錄 `cer_normalization` 與 `working_max_side: 1280`；僅於 `dev` 檢查 `cer_original` 以排除轉錄誤繕）、標註 `target_box` 時依各變體放大倍率以幾何計算 `target_in_crop`、`session`、`ref_len`、各臂 `edit_distance`、`null_reason`、`paired_diff`、`session_summary`（`equal_band_mean_diff`、`has_all_bands`、`session_win`），以及相對於儲存庫路徑之 `manifest`、`manifest_sha256`、`manifest_git_blob` 與 `session_count`。
- **開發集先導試驗稽核（`eval/dev_pilot.py`）：** 僅接受 `dev` 切分紀錄，執行名冊核對（`absent_files`、`unexpected_files`、`mismatched_metadata_files`）、幾何特定 `target_in_crop` 遺失界線、基準地板計數、附留一場次刪除敏感度的變異數成分，以及決定性的第 `1..7` 列決策。
- **二值化差值探測（`eval/binary_probe.py`）：** 零寫檔之區域差值與預先標記空白紙面／細筆畫框的 `[10, 14)` / `[6, 10)` 轉換像素計數。
- **真人可讀性測試（`eval/legibility.py`）：** 寫入一次式 `generate` 產出全部 4 張對抗平衡測試表與 `answer_key.json` SHA-256 摘要，且 `audit_legibility_scores` 強制驗證 `^R[0-9]{2}$` 受試者代碼、`(reader_id, condition)` 唯一性、固定 `missing_reason` 代碼、僅含數值之白名單 `display_setup` 欄位，以及透過 `--answer-key` 比對實際 `sim_form`/`enhanced_form`、`outcome`、`condition_order` 與 `target_in_crop`。
