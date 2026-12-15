# Mode 1 web reference photos - sources and licenses

Openly licensed photos from Wikimedia Commons with no people in them, used only as E0 reference images for
`eval/eval_mode1_detect.py --split web` (LANES 1S of session `A-20261212T1526Z-claude-08d5`). They are not
B-01 dev or test data. Modifications: scaled so the longer side is at most 1280 px and re-encoded as JPEG
quality 90 (metadata dropped). Ground-truth boxes were drawn by hand on the pixels, not by the detector.
Photos with hands or people (two candidates) and one with an ambiguous second device were excluded.
CC BY-SA files remain under CC BY-SA in their modified form.

| File | Author | License | Source | Size (original -> fixture) |
|---|---|---|---|---|
| `phone_01.jpg` | MartinThoma | CC0 | <https://commons.wikimedia.org/wiki/File:Glass-smartphone-table-2.jpg> | 1200x900 -> 1200x900 |
| `phone_02.jpg` | Santeri Viinamäki | CC BY-SA 4.0 | <https://commons.wikimedia.org/wiki/File:Smartphone_with_case_cover_on_table.jpg> | 1280x961 -> 1280x961 |
| `phone_04.jpg` | www.Pixel.la Free Stock Photos | CC0 | <https://commons.wikimedia.org/wiki/File:Apple-iphone-smartphone-desk_(24243796611).jpg> | 1280x854 -> 1280x854 |
| `phone_05.jpg` | www.Pixel.la Free Stock Photos | CC0 | <https://commons.wikimedia.org/wiki/File:Apple-iphone-smartphone-desk-1_(24217686692).jpg> | 1280x821 -> 1280x821 |
| `phone_06.jpg` | www.Pixel.la Free Stock Photos | CC0 | <https://commons.wikimedia.org/wiki/File:Apple-iphone-smartphone-desk-3_(24031206970).jpg> | 1280x848 -> 1280x848 |
| `phone_08.jpg` | JESHOOTS.COM jeshoots | CC0 | <https://commons.wikimedia.org/wiki/File:White_work_table_with_notes,_smartphone_and_laptop_(Unsplash).jpg> | 1280x853 -> 1280x853 |
| `remote_02.jpg` | Dmitry Makeev | CC BY-SA 4.0 | <https://commons.wikimedia.org/wiki/File:Television_remote_control_-_black_colour.jpg> | 1280x2200 -> 745x1280 |
| `remote_03.jpg` | Raimond Spekking | CC BY-SA 4.0 | <https://commons.wikimedia.org/wiki/File:Television_remote_control_-_unbranded-4028.jpg> | 1280x1280 -> 1280x1280 |
| `remote_04.jpg` | Nenad Stojkovic | CC BY 2.0 | <https://commons.wikimedia.org/wiki/File:Remote_control_and_popcorn_on_brown_table_closeup.jpg> | 1280x1917 -> 855x1280 |
