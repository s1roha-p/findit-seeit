# 2026-12-17_02-32_part-d-search-focus — Search accessibility review

- **Status** Codex MAIN, Part D, [PR 15](https://github.com/s1roha-p/findit-seeit/pull/15)
- **Baseline** 4fc0478
- **Commit** Keep keyboard focus and recording locks independent during search motion

## Scope
Move focus from the desktop heading to 「重新查詢」 after an explicit fold. Respect
focus if the user has already moved it. Camera and result navigation retain their
own focus behavior.

The recorder now protects the text field, submit button and quick list directly.
The animation controls their parent rows. A recording state change can no longer
make a faded row interactive. Limit the recorder observer to the audio widget and
its tab so a search animation does not repeatedly refresh idle recording controls.

## Evidence and rollback
The [review checks](../work/codex-main/D-20261216T1856Z-codex-8417/SESSION.md) use the two shipped
scripts with synthetic events. Reverting this commit restores the prior focus and
recording behavior without changing saved data.
