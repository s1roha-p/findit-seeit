# Mode 1 Photo Guide: taking and boxing the team's own item photos (B-01)

Part A needs **20 or more of the team's own photos** of the seven target items, each with a box drawn around
every item, before the Mode 1 detector can get an E1 number (`work/BACKLOG.md` B-01). This guide says what to
shoot, what must never be in a photo, how to split the photos, and the exact commands to box them and run the
evaluation. Chinese version: [`docs/zh-TW/MODE1_PHOTO_GUIDE.md`](../zh-TW/MODE1_PHOTO_GUIDE.md).

Rules it follows: [`DATA_POLICY.md`](DATA_POLICY.md) (privacy, storage) and
[`EVALUATION_PROTOCOL.md`](EVALUATION_PROTOCOL.md) (splits, tiers). Tools: [`scripts/annotate_mode1.py`](../../scripts/annotate_mode1.py)
(boxes) and [`eval/eval_mode1_detect.py`](../../eval/eval_mode1_detect.py) (recall and precision per item).

Photos are not needed to try the app: `python -m findsee.app` accepts an uploaded photo or short video in Mode 1
(see [DEVELOPMENT.md](../../DEVELOPMENT.md)). This guide is only for the measured evaluation.

**Deleting what you uploaded in the app.** Uploaded photos, webcam shots, the frames kept from a video and the demo
scene stay on the computer until the retention window ends, or until you delete them: open 「管理上傳的照片」 in
Mode 1, pick captures in 「已上傳的照片」 (the selected photos, up to 12, are previewed below the list), tick 「確認刪除」 and press 「刪除選取的照片」 (or 「刪除全部上傳」).
The photo and its found items disappear at once, and an item then shows its previous place, if there is one. Fixed-camera captures
are not listed; they expire on their own.

---

## 1. What to photograph

**The seven items** and the label to type for each (`--label` accepts the Chinese name or the English alias):

| Item | `--label` (English) | Notes |
|---|---|---|
| 老花眼鏡 | `glasses` | Folded and open; on a table, on a sofa arm, half under a newspaper |
| 藥袋 | `drug bag` | Use a mock-up or cover every personal field first (section 2) |
| 遙控器 | `remote` | TV and air-conditioner remotes; the current model confuses remotes with phones |
| 鑰匙 | `keys` | A bunch on a ring; small, so include some close and some far |
| 錢包 | `wallet` | Closed only; no cards or ID visible |
| 手機 | `phone` | Screen off or a neutral screen; no messages, photos or names visible |
| 杯子 | `cup` | Mugs, glasses, tea cups |

**How to frame the photos** - imitate the fixed home camera the app is built for:

- Shoot a **room or table overview from about head height or higher**, not a close-up product photo. Items should
  usually fill less than a fifth of the frame.
- Put **1 to 4 target items** in most photos, in places an elder would leave them: table, sofa, bedside, shelf,
  kitchen counter, by the door.
- Include the hard cases the detector misses today: an item **partly covered** by another object, an item at the
  **edge of the frame**, a **remote next to a phone**, dim evening light, a cluttered table.
- Take **a few photos with none of the seven items** (about 1 in 10). They test false alarms.
- Vary rooms, light (daylight, lamp), surfaces and angles. Do not take ten near-identical shots of one table.

**Targets for the first E1 run:** at least 20 photos on the dev split, and at least **5 boxed instances per item**
across them. More is better; 40 photos gives a much less noisy number.

## 2. What must never be in a photo

Check the whole frame before pressing the shutter (`DATA_POLICY.md`):

- **No people:** no faces, bodies, hands, reflections in mirrors, windows or a black TV screen, and no photos of
  people (framed pictures, calendars, magazine covers).
- **No personal information:** names, addresses, ID or health-insurance cards, mail, bills, prescriptions,
  medicine-bag patient fields, phone screens with messages or contacts, computer screens.
- **Drug bags:** prefer a printed mock-up; on a real one, cover every personal field with opaque paper first.
  Digital blurring afterwards does not count.
- Shoot only in your own home, or with the resident's spoken consent. Consent code: `self` or `resident-spoken`.

If anything slips in, delete the photo and retake it. Never upload these photos anywhere except the team's private
drive, and never commit them.

## 3. Sessions and splits

- **One session = one room, one day, one person.** Give it a neutral ASCII id, for example `a01_livingroom`,
  `b02_kitchen` (letters, digits, `_` and `-`; no names).
- Splits go **by session, never by photo**, so near-duplicates never sit on both sides: about **60 % of sessions
  `dev`, 40 % `test`** (`EVALUATION_PROTOCOL.md`).
- Decide which sessions are `test` **when you create them**, before anyone looks at results. Box the test photos
  too, but do not run the evaluation on `test`; it is opened once, for E2, after the threshold and options are
  frozen on `dev`.

## 4. Steps

Run from the repository root with the project environment (`conda run -n findsee --no-capture-output python ...`,
or activate `findsee` first). Paths below use the session `a01_livingroom`; replace it with yours.

1. **Copy the camera photos** into a git-ignored folder, e.g. `data/raw/incoming/a01_livingroom/`.
2. **Strip EXIF/GPS and bake the orientation** (the box tool refuses photos that still carry metadata):

   ```
   python scripts/build_manifest.py sanitize --input-dir data/raw/incoming/a01_livingroom --output-dir data/raw/a01_livingroom --default-session a01_livingroom
   ```

   Then delete the `incoming` copy.
3. **List the photos into a new annotation file** (one file per session keeps edits independent):

   ```
   python scripts/annotate_mode1.py init --images data/raw/a01_livingroom --split dev --session a01_livingroom --out data/private/mode1_ann/a01_livingroom.json
   ```

4. **Draw the boxes** one item at a time. A window opens: drag a rectangle tightly around the visible part of each
   item, press Space or Enter to accept it, and press Esc when that item is done. Boxes already saved are shown
   in grey.

   ```
   python scripts/annotate_mode1.py draw --annotations data/private/mode1_ann/a01_livingroom.json --file data/raw/a01_livingroom/IMG_0001.jpg --label remote
   ```

   Box **every** visible instance of the seven items, including partly hidden ones (box only the visible part).
   Without a screen, `add --box x1,y1,x2,y2` types a box in pixels; `remove --index N` deletes a wrong one.
5. **Check your work.** `status` lists the count per item and the photos with no boxes yet; `preview` writes
   one PNG per photo with its boxes (previews of `data/raw/` photos must go under `data/private/`):

   ```
   python scripts/annotate_mode1.py status --annotations data/private/mode1_ann/a01_livingroom.json
   python scripts/annotate_mode1.py preview --annotations data/private/mode1_ann/a01_livingroom.json --out data/private/mode1_preview/a01_livingroom
   ```

6. **Hand over** the sanitized photos and the annotation JSON through the team's private drive, then tell the
   Part A owner. Part A merges the sessions into one new annotation file (a photo listed twice is refused) and
   runs the evaluation on the dev split only:

   ```
   python scripts/annotate_mode1.py merge --inputs data/private/mode1_ann/a01_livingroom.json data/private/mode1_ann/b02_kitchen.json --out data/private/mode1_ann/all.json
   python eval/eval_mode1_detect.py --annotations data/private/mode1_ann/all.json --split dev --write-record
   python eval/eval_mode1_detect.py --annotations data/private/mode1_ann/all.json --split dev --verify clip --write-record
   ```

   The first gives the E1 recall and precision per item at the current threshold (0.30) plus a threshold sweep;
   the second compares the optional CLIP label re-check, which is off by default in this evaluation script
   (`--verify rescue` and `--verify clip+rescue` are also available; the web app defaults to Small Fused ranking).

## 5. Common questions

- **How tight should a box be?** Tight around the visible pixels of the item; a few pixels of slack is fine.
  A match needs IoU 0.5 or more with the detector's box.
- **Two items overlap?** Box both; each box covers only that item's visible part.
- **An item I am not sure about** (a toy phone, a box that looks like a wallet)? Leave it unboxed and avoid such
  objects in later photos; an unboxed look-alike counts as a false alarm if the detector fires on it.
- **I boxed the wrong label.** Run `preview` to see the object numbers, then `remove --index N`, then draw again.
- **Can I use photos from the internet?** Not for dev or test. Openly licensed web photos are only the `web` E0 set
  in `tests/fixtures/mode1/web/`.
