"""Build a zero-context patch with only this session's hunks from shared files (read-only git diff).

Usage: python select_hunks.py <out.patch> <file>=<old_start>[,<old_start>...] ...
A hunk is kept when its old-file start line (from "@@ -<start>[,<n>]") is listed for that file; every other
hunk (the preserved Gemini Round 12 edits) stays unstaged. The caller applies the patch with
`git apply --cached --unidiff-zero` in its own shell so the guard sees that command.
"""

import re  # Parse hunk headers.
import subprocess  # Read-only `git diff`.
import sys  # Arguments.

out_path = sys.argv[1]  # Patch file to write.
chunks = []  # Patch text pieces in order.
for spec in sys.argv[2:]:
    name, starts = spec.split("=")
    keep = {int(s) for s in starts.split(",")}  # Old-file start lines of the hunks to keep.
    diff = subprocess.run(["git", "diff", "-U0", "--", name], capture_output=True, check=True).stdout.decode("utf-8")
    lines = diff.splitlines(keepends=True)
    first_hunk = next(i for i, line in enumerate(lines) if line.startswith("@@"))
    chunks.append("".join(lines[:first_hunk]))  # diff --git / index / --- / +++ header.
    current = None  # Whether the hunk being read is kept.
    kept = set()  # Starts actually found, to catch typos.
    for line in lines[first_hunk:]:
        if line.startswith("@@"):
            start = int(re.match(r"@@ -(\d+)", line).group(1))
            current = start in keep
            if current:
                kept.add(start)
        if current:
            chunks.append(line)
    if kept != keep:
        raise SystemExit(f"{name}: hunks {sorted(keep - kept)} not found")
with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
    fh.write("".join(chunks))
print("ok", out_path)
