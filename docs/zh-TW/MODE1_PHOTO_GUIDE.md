# 模式一拍照指南：團隊自拍物品照片與框選（B-01）

模式一的偵測器要拿到 E1 數字，Part A 需要**團隊自己拍的 20 張以上照片**，照片中每一個目標物品都要框好（`work/BACKLOG.md` B-01）。本指南說明要拍什麼、照片裡絕對不能出現什麼、照片怎麼分組，以及框選與執行評估的完整指令。英文版：[`docs/project/MODE1_PHOTO_GUIDE.md`](../project/MODE1_PHOTO_GUIDE.md)。

依循的規則：[`DATA_POLICY.md`](DATA_POLICY.md)（隱私、存放）與 [`EVALUATION_PROTOCOL.md`](EVALUATION_PROTOCOL.md)（分組、證據等級）。工具：[`scripts/annotate_mode1.py`](../../scripts/annotate_mode1.py)（框選）與 [`eval/eval_mode1_detect.py`](../../eval/eval_mode1_detect.py)（各物品召回率與精確率）。

只是想試用 App 不需要拍照：`python -m findsee.app` 的模式一可以直接上傳照片或短影片（見[開發者指南](DEVELOPMENT.md)）。本指南只用於正式量測。

**刪除在 App 上傳的內容。** 上傳的照片、網路攝影機拍的照片、影片中保留的畫面和示範場景，會存在這台電腦直到保留時間結束，或由您手動刪除：在模式一打開「管理上傳的照片」，在「已上傳的照片」選取要刪除的項目（清單下方會預覽選取的照片，最多 12 張），勾選「確認刪除」，再按「刪除選取的照片」（或「刪除全部上傳」）。照片和找到的物品紀錄會立刻消失，物品會改顯示前一次看到的位置（如果有）。攝影機定時拍的照片不在清單中，會依保留時間自動清除。

---

## 1. 要拍什麼

**七種物品**與對應標籤（`--label` 可填中文名稱或英文別名）：

| 物品 | `--label`（英文） | 說明 |
|---|---|---|
| 老花眼鏡 | `glasses` | 摺起與打開都拍；放桌上、沙發扶手、半壓在報紙下 |
| 藥袋 | `drug bag` | 用模擬藥袋，或先遮住所有個人欄位（第 2 節） |
| 遙控器 | `remote` | 電視、冷氣遙控器；目前模型常把遙控器和手機搞混 |
| 鑰匙 | `keys` | 一串鑰匙；體積小，遠近都要拍一些 |
| 錢包 | `wallet` | 只拍闔起的錢包；不可露出卡片或證件 |
| 手機 | `phone` | 螢幕關閉或顯示中性畫面；不可露出訊息、照片或姓名 |
| 杯子 | `cup` | 馬克杯、玻璃杯、茶杯 |

**構圖方式**——模擬 App 設計所用的家中固定攝影機：

- 從**約頭部高度或更高處拍房間或桌面全景**，不要拍商品特寫。物品通常佔畫面不到五分之一。
- 多數照片放 **1 到 4 個目標物品**，放在長輩平常會隨手放的地方：桌上、沙發、床頭、櫃子、廚房檯面、門邊。
- 刻意拍目前偵測器會漏掉的困難情況：物品**被其他東西部分遮住**、物品在**畫面邊緣**、**遙控器放在手機旁**、傍晚昏暗光線、雜亂的桌面。
- 拍**幾張完全沒有這七種物品的照片**（約十張中一張），用來測誤報。
- 變換房間、光線（日光、檯燈）、桌面材質與角度。不要對同一張桌子拍十張幾乎一樣的照片。

**第一次 E1 的目標：** dev 組至少 20 張照片，且**每種物品至少有 5 個框**。越多越好；40 張照片得到的數字穩定得多。

## 2. 照片裡絕對不能出現的東西

按下快門前檢查整個畫面（`DATA_POLICY.md`）：

- **不可有人：** 臉、身體、手，以及鏡子、窗戶或黑色電視螢幕裡的倒影；也不可有人物照片（相框、月曆、雜誌封面）。
- **不可有個人資料：** 姓名、地址、身分證或健保卡、信件、帳單、處方箋、藥袋上的病人欄位、顯示訊息或聯絡人的手機畫面、電腦螢幕。
- **藥袋：** 優先使用列印的模擬藥袋；真實藥袋要先用不透光的紙遮住所有個人欄位。事後再用軟體模糊不算數。
- 只在自己家拍攝，或取得住戶口頭同意。同意代碼：`self` 或 `resident-spoken`。

若不小心拍進上述內容，刪除照片重拍。照片只能放在團隊的私人雲端硬碟，絕不上傳到其他地方，也絕不提交到 git。

## 3. 拍攝場次與分組

- **一個場次 = 一個房間、一天、一個人。** 取一個中性的 ASCII 代號，例如 `a01_livingroom`、`b02_kitchen`（英數字、`_` 與 `-`；不可含姓名）。
- 分組**以場次為單位，不以單張照片為單位**，避免相似照片同時出現在兩組：約 **60% 的場次為 `dev`，40% 為 `test`**（`EVALUATION_PROTOCOL.md`）。
- **建立場次時就決定**哪些是 `test`，在任何人看到結果之前。test 的照片也要框，但不可對 `test` 執行評估；它只會在 dev 上凍結門檻與選項後，為 E2 開啟一次。

## 4. 步驟

在專案根目錄、使用專案環境執行（`conda run -n findsee --no-capture-output python ...`，或先啟用 `findsee`）。以下以場次 `a01_livingroom` 為例，請換成你的場次。

1. **把相機照片複製**到 git 忽略的資料夾，例如 `data/raw/incoming/a01_livingroom/`。
2. **移除 EXIF/GPS 並固定方向**（框選工具會拒絕仍含中繼資料的照片）：

   ```
   python scripts/build_manifest.py sanitize --input-dir data/raw/incoming/a01_livingroom --output-dir data/raw/a01_livingroom --default-session a01_livingroom
   ```

   完成後刪除 `incoming` 的副本。
3. **把照片列入新的標註檔**（每個場次一個檔案，彼此獨立編輯）：

   ```
   python scripts/annotate_mode1.py init --images data/raw/a01_livingroom --split dev --session a01_livingroom --out data/private/mode1_ann/a01_livingroom.json
   ```

4. **一次框一種物品。** 會開啟一個視窗：沿物品可見部分拖出緊貼的矩形，按 Space 或 Enter 確認，該物品框完後按 Esc。已存的框以灰色顯示。

   ```
   python scripts/annotate_mode1.py draw --annotations data/private/mode1_ann/a01_livingroom.json --file data/raw/a01_livingroom/IMG_0001.jpg --label remote
   ```

   七種物品中**每一個**可見的都要框，包括被部分遮住的（只框可見部分）。沒有螢幕時可用 `add --box x1,y1,x2,y2` 直接輸入像素座標；框錯可用 `remove --index N` 刪除。
5. **檢查。** `status` 列出各物品的數量與尚未框選的照片；`preview` 為每張照片輸出一張畫上框的 PNG（`data/raw/` 照片的預覽必須放在 `data/private/` 下）：

   ```
   python scripts/annotate_mode1.py status --annotations data/private/mode1_ann/a01_livingroom.json
   python scripts/annotate_mode1.py preview --annotations data/private/mode1_ann/a01_livingroom.json --out data/private/mode1_preview/a01_livingroom
   ```

6. **交件：** 把處理過的照片與標註 JSON 放到團隊私人雲端硬碟，並通知 Part A 負責人。Part A 會把各場次合併成一個新的標註檔（同一張照片出現兩次會被拒絕），並只對 dev 組執行評估：

   ```
   python scripts/annotate_mode1.py merge --inputs data/private/mode1_ann/a01_livingroom.json data/private/mode1_ann/b02_kitchen.json --out data/private/mode1_ann/all.json
   python eval/eval_mode1_detect.py --annotations data/private/mode1_ann/all.json --split dev --write-record
   python eval/eval_mode1_detect.py --annotations data/private/mode1_ann/all.json --split dev --verify clip --write-record
   ```

   第一行得到目前門檻（0.30）下各物品的 E1 召回率與精確率，以及門檻掃描；第二行比較此評估腳本中預設關閉的 CLIP 標籤複查（亦可測試 `--verify rescue` 或 `--verify clip+rescue`；網頁 App 預設則採 Small Fused 排序）。

## 5. 常見問題

- **框要多緊？** 緊貼物品的可見像素；留幾個像素的空隙沒關係。與偵測框的 IoU 達 0.5 以上才算命中。
- **兩個物品重疊？** 兩個都框，各自只框自己的可見部分。
- **不確定是不是目標物品**（玩具手機、看起來像錢包的盒子）？不要框，之後拍照避開這類東西；未框的相似物若被偵測到會算成誤報。
- **標籤框錯了。** 用 `preview` 查看物件編號，再 `remove --index N`，然後重新框。
- **可以用網路上的照片嗎？** dev 與 test 都不行。開放授權的網路照片只用於 `tests/fixtures/mode1/web/` 的 `web` E0 組。
