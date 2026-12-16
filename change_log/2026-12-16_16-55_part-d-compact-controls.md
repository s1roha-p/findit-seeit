# 2026-12-16_16-55_part-d-compact-controls — Keep magnifier controls visible while reading

- **Status:** DONE
- **Agent / part:** Codex MAIN / D
- **Backlog id:** B-13
- **Commit(s):** This change, `Keep magnifier actions visible and smooth responsive controls`
- **Baseline:** 558d597

## Files
- `src/findsee/app/assets/{header.html,findsee.css,search.js,tuning.js}` for the header and both floating panels.
- `tests/app/test_quick_items.py` for interaction contracts. The README pair covers desktop and phone behavior.

## What and why
The user asked for a bottom equivalent of the floating search bar that keeps the actions visible.
Use the magnifier's own scroll position to reduce vertical spacing until the user returns to the top.
Both desktop groups stay anchored. A measured reserve keeps wrapped labels clear of the image and results.
The header uses pale colors. Desktop shows 使用說明 beside a question mark. Phone layouts show only the icon.
Motion is brief and optional. A folded search card leaves enough scroll room on short desktop pages.

## Evidence
| Check | Before | After | Record | Tier | Split, n |
|---|---|---|---|---|---|
| Scroll down and back, large desktop text | Fixed height | 76 → 58 → 76 px | [Session](../work/codex-main/D-20261216T1622Z-codex-bde6/SESSION.md) | E0 | 1060×725 |
| Scroll down and back, phone | Fixed height | 72 → 58 → 72 px | same | E0 | 390×844 and 320×700 |
| Help | Text on mobile | Caption on desktop, icon on phone, both open guide | same | E0 | desktop, phone preview and narrow window |
| Motion | Immediate | Intermediate sizes verified, reduced motion skips transitions | same | E0 | no data |

## Interfaces touched
Client-side presentation only.

## Rollback
Revert this change to retain the preceding full-height action bar.

## Platform coverage
Windows 10, conda findsee, Edge and synthetic input. Other platforms untested.

## Comment discipline
Scrolling, focus, motion and safe areas have explanatory comments.

## Notes / follow-ups
The browser defaults to reduced motion on this host. Both preference states were tested without changing Windows settings.
