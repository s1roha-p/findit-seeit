# Final Presentation Wording & USR Slide Checklist (`B-15`, `B-16`)

Actionable checklist prepared by Part D under [`PROPOSAL_REVIEW.md`](PROPOSAL_REVIEW.md) (items `L1`, `L2`, `H3`–`H5`) and Codex Astra [`T-3` / `A-002`](../../advisor/codex/reports/2026-11-29_T3_simulation-and-ocr-proxy.md) so the team can update the slides directly when editing the deck.

---

## 1. Deck Wording Fixes (`B-16`)

| Location / topic | Current deck text (to replace) | Required fix & rationale |
|---|---|---|
| Terminology typo (`L2`) | `抗躁性` | **`抗噪性`** (noise robustness, not agitation) |
| Mode 2 architecture heading (`L2`, `H5`) | `模型介紹` | **`系統設計`** (Mode 2 is an explicit image-processing pipeline: crop → denoise → CLAHE → bicubic upscale → unsharp → display, not a learned neural model) |
| Voice/VLM architecture slide (`L2`, `H2`, `H4`) | `VLM+TTS 雙模態模型` | Describe cleanly as two separate stages: **VLM（單次問答、僅上傳裁切圖）+ TTS（語音合成）**, stating the chosen provider (`D2`) and retention/privacy rule (`24h` / no continuous snapshot upload) |
| ASR language claim (`H3`, `D3`) | `Whisper 對台語有很好的相容性` | State **Mandarin primary** via Whisper / faster-whisper; list **Taigi（Breeze-ASR-26）** strictly as a **stretch goal** requiring GPU |
| Mode 2 evaluation claims (`A-002`, `EVALUATION_PROTOCOL.md`) | Any broad "elders can read X" claim backed only by OCR | Match endpoint wording to the E2 record: cite **OCR CER** on simulated vision (`ocr_engine`, condition, `v1`) explicitly as an **OCR proxy**, and cite **paired human readers (`B-14`, `eval/legibility.py`)** separately for smallest-readable-font claims |

---

## 2. USR Stakeholder & Measurable Benefit Slide Template (`B-15`, `L1`)

Fill in once a concrete partner / relative (with spoken/written consent per [`DATA_POLICY.md`](DATA_POLICY.md)) completes a dry run, replacing generic benefit prose:

- **Target stakeholder (`誰`):** `[填寫具體場域或對象：例如社區關懷據點長輩／組員家中長輩（已同意參與測試）]`
- **Before vs After Mode 1 (`找得到`):** `[記錄尋物時間或回答正確率，例如：3 項指定物品尋獲與語音定位正確率 X / Y，端到端延遲中位數 / p90]`
- **Before vs After Mode 2 (`看得清`):** `[記錄 E2 成績與真人可讀字級對照：例如在 AMD / 白內障模擬下，藥袋小字 OCR 字元錯誤率由 A 降至 B，且真人可讀字級測試 N 位中 K 位提升，並附註「僅供參考，以藥師說明為準」]`
- **Honest limitation note (`E2`):** Explicitly state dataset split (`>= 6` held-out test sessions, `6–10` paired readers), offline/stub boundaries (if any module ran on recorded clips), and zero retention of personal drug-bag fields.
