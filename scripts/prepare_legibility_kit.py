"""Prepare a B-14 proctor kit for paired human legibility under simulated vision.

The kit contains four chart PNGs and a proctor answer key per condition, a
counterbalanced administration guide, an audit-ready JSON score template, and a
manifest with portable sheet paths and SHA-256 digests. Use deidentified reader
codes and record observations only when the charts are administered. Run this
script directly with ``--out-dir`` to prepare a kit outside the repository's
``data/`` folder.
"""

from __future__ import annotations

import argparse  # Standalone kit CLI and argument errors.
from collections.abc import Mapping, Sequence  # Validate public API containers.
from contextlib import redirect_stdout  # Keep generator JSON out of kit CLI output.
from html import escape  # Protect reader codes and filenames inside Markdown cells.
from io import StringIO  # Receive the generator's per-condition stdout in memory.
import json  # Load answer keys and serialize kit metadata.
import pathlib  # Cross-platform paths for the kit layout.
import sys  # Bootstrap imports when the script runs directly.

# Add the repository root for eval and src/ for findsee before local imports.
_REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
for _search_path in (str(_REPO_ROOT / "src"), str(_REPO_ROOT)):
    if _search_path not in sys.path:
        sys.path.insert(0, _search_path)

from eval import legibility  # Canonical chart generator, schedule, and score audit.
from eval.simulate import DEFAULT_PARAMS_VERSION, get_simulation_params  # Simulation preflight.
from findsee.mode2.presets import get_preset  # Validate preset names before any writes.

__all__ = [
    "DEFAULT_CONDITIONS",
    "DEFAULT_READER_COUNT",
    "build_reader_ids",
    "build_scores_template",
    "render_proctor_guide",
    "prepare_legibility_kit",
    "main",
]

# AMD is the primary endpoint. Cataract is included for descriptive reporting.
DEFAULT_CONDITIONS: tuple[str, ...] = ("amd", "cataract")
DEFAULT_READER_COUNT: int = 10  # Planned reader count from the Mode 2 evaluation brief.

# Kit-level names shared by preparation, the overwrite guard, and the guide.
_TEMPLATE_FILENAME = "reader_scores_template.json"
_GUIDE_FILENAME = "PROCTOR_GUIDE.md"
_MANIFEST_FILENAME = "kit_manifest.json"
_ANSWER_KEY_FILENAME = "answer_key.json"

# The generator has a fixed output layout with no public filename constants.
# List its files here so even a lone PNG is protected before a generation call.
_CHART_FILENAMES = (
    "form_a_sim.png",
    "form_b_enhanced_sim.png",
    "form_b_sim.png",
    "form_a_enhanced_sim.png",
)
_ARM_ORDERS = ("sim_first", "enhanced_first")  # Both orders must exist in every answer key.


def build_reader_ids(count: int = DEFAULT_READER_COUNT, *, prefix: str = "R") -> list[str]:
    """Return sequential deidentified reader codes padded to at least two digits."""
    # Reject bool explicitly because it is a subclass of int.
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("reader count must be a positive integer")
    if not isinstance(prefix, str) or not prefix.strip():
        raise ValueError("reader prefix must be a non-blank string")
    clean_prefix = prefix.strip()  # Ignore surrounding whitespace in caller-provided prefixes.
    if any(character.isspace() for character in clean_prefix):
        raise ValueError("reader prefix must not contain internal whitespace")

    # Keep all IDs the same width so roster order also sorts lexically.
    width = max(2, len(str(count)))
    return [f"{clean_prefix}{idx:0{width}d}" for idx in range(1, count + 1)]


def _validate_conditions(conditions: Sequence[str]) -> tuple[str, ...]:
    """Return the requested condition order after checking membership and uniqueness."""
    if isinstance(conditions, (str, bytes, bytearray)) or not isinstance(conditions, Sequence):
        raise ValueError("conditions must be a non-empty sequence of condition names")
    if not conditions:
        raise ValueError("conditions must not be empty")

    # Use the generator's accepted condition names and preserve the caller's order.
    selected = tuple(conditions)
    for condition in selected:
        if not isinstance(condition, str) or condition not in legibility.SUPPORTED_CONDITIONS:
            raise ValueError(f"conditions must be from {legibility.SUPPORTED_CONDITIONS}; got {condition!r}")
    if len(set(selected)) != len(selected):
        raise ValueError("conditions must be unique")
    return selected


def _administration_schedule(
    reader_ids: Sequence[str], conditions: tuple[str, ...]
) -> list[dict[str, object]]:
    """Keep canonical arm/form assignments and put each reader's rows in display order."""
    schedule = legibility.make_reader_schedule(reader_ids, conditions=conditions)
    condition_count = len(conditions)  # Canonical rows are contiguous blocks of this size.
    ordered_rows: list[dict[str, object]] = []

    # Apply the same condition-order label to every row for a given reader.
    for reader_index, start in enumerate(range(0, len(schedule), condition_count)):
        reader_rows = schedule[start : start + condition_count]
        if reader_index % 2:
            reader_rows.reverse()
        if condition_count == 1:
            condition_order = f"{conditions[0]}_only"
        else:
            condition_order = "_then_".join(str(row["condition"]) for row in reader_rows)
        for row in reader_rows:
            row["condition_order"] = condition_order
        ordered_rows.extend(reader_rows)
    return ordered_rows


def _section(value: object, label: str) -> Mapping[str, object]:
    """Require a JSON object at the named answer-key location."""
    if not isinstance(value, Mapping):
        raise ValueError(f"{label} must be a mapping")
    return value


def _answer_key_metadata(
    answer_keys: Mapping[str, Mapping[str, object]],
    conditions: tuple[str, ...],
    *,
    include_presentation: bool = False,
) -> dict[str, tuple[dict[str, dict[str, str]], dict[str, str]]]:
    """Index each condition's schedule fields and file digests by their actual PNG names."""
    keys = _section(answer_keys, "answer_keys_by_condition")
    fields = ("sim_sheet", "enhanced_sheet")
    if include_presentation:
        # Guide rows also require the generator's first and second display filenames.
        fields += ("first_sheet", "second_sheet")
    metadata = {}
    for condition in conditions:
        label = f"{condition} answer key"
        answer_key = _section(keys.get(condition), label)
        sheet_sections = _section(answer_key.get("sheets"), f"{label} sheets")
        schedule_sections = _section(answer_key.get("schedules"), f"{label} schedules")

        # The generator's sheet labels are metadata keys. Order records refer to filenames.
        digests: dict[str, str] = {}
        for sheet in sheet_sections.values():
            sheet_meta = _section(sheet, f"{label} sheet metadata")
            filename = sheet_meta.get("file")
            digest = sheet_meta.get("sha256")
            if not isinstance(filename, str) or not filename.strip() or filename in digests:
                raise ValueError(f"{label} requires non-blank, unique sheet filenames")
            if not isinstance(digest, str) or not digest.strip():
                raise ValueError(f"{label} is missing the SHA-256 digest for {filename!r}")
            digests[filename] = digest

        # Resolve both arm orders even if the requested roster uses only the first order.
        schedules: dict[str, dict[str, str]] = {}
        for order in _ARM_ORDERS:
            schedule = _section(schedule_sections.get(order), f"{label} {order}")
            files: dict[str, str] = {}
            for field in fields:
                filename = schedule.get(field)
                if not isinstance(filename, str) or filename not in digests:
                    raise ValueError(f"{label} {order} {field} must reference a listed sheet file")
                files[field] = filename
            schedules[order] = files
        metadata[condition] = (schedules, digests)
    return metadata


def build_scores_template(
    reader_ids: Sequence[str],
    answer_keys_by_condition: Mapping[str, Mapping[str, object]],
    *,
    conditions: Sequence[str] = DEFAULT_CONDITIONS,
) -> list[dict[str, object]]:
    """Build score rows in administration order with every pair marked unadministered."""
    selected = _validate_conditions(conditions)
    schedule = _administration_schedule(reader_ids, selected)
    metadata = _answer_key_metadata(answer_keys_by_condition, selected)
    entries: list[dict[str, object]] = []

    for row in schedule:
        schedules, digests = metadata[str(row["condition"])]
        files = schedules[str(row["order"])]
        # Keep arm digests independent of which arm was displayed first.
        entries.append(
            {
                **row,
                "smallest_sim_pt": None,
                "smallest_enhanced_pt": None,
                "sim_status": "missing",
                "enhanced_status": "missing",
                "missing_reason": "not_yet_administered",
                "target_in_crop": True,
                "chart_sha256": {
                    "sim": digests[files["sim_sheet"]],
                    "enhanced": digests[files["enhanced_sheet"]],
                },
                # Keep numeric-only whitelisted setup metadata so zero free text enters persisted records (A-006).
                "display_setup": {
                    "viewing_distance_cm": None,
                    "screen_dpi": None,
                    "zoom_percent": 100,
                    "ambient_lux": None,
                },
            }
        )

    legibility.audit_legibility_scores(entries)  # Check the same schema used after administration.
    return entries


def render_proctor_guide(
    reader_ids: Sequence[str],
    answer_keys_by_condition: Mapping[str, Mapping[str, object]],
    *,
    conditions: Sequence[str] = DEFAULT_CONDITIONS,
    scores_filename: str = _TEMPLATE_FILENAME,
) -> str:
    """Render the Markdown administration schedule, score instructions, and scoring command."""
    selected = _validate_conditions(conditions)
    schedule = _administration_schedule(reader_ids, selected)
    metadata = _answer_key_metadata(answer_keys_by_condition, selected, include_presentation=True)
    sizes = ", ".join(str(size) for size in legibility.DEFAULT_FONT_SIZES)

    # Use the same display order as the JSON template and preserve the actual filenames.
    table_rows = []
    for row in schedule:
        schedules, _ = metadata[str(row["condition"])]
        files = schedules[str(row["order"])]
        cells = (
            row["reader_id"], row["condition_order"], row["condition"], row["order"],
            files["first_sheet"], files["second_sheet"],
        )
        # Custom reader codes can contain Markdown punctuation or line breaks.
        escaped_cells = [
            escape(str(cell)).replace("|", "&#124;").replace("\r", " ").replace("\n", " ")
            for cell in cells
        ]
        table_rows.append("| " + " | ".join(escaped_cells) + " |")
    table = "\n".join(table_rows)

    # Show a runnable PowerShell example using the suggested filled copy and answer keys.
    allowed_reasons = ", ".join(legibility.VALID_MISSING_REASONS)
    allowed_keys = ", ".join(legibility.ALLOWED_DISPLAY_SETUP_KEYS)
    answer_key_flags = " ".join(f"--answer-key {cond}/answer_key.json" for cond in selected)
    return f"""# B-14 human legibility proctor guide

This kit schedules {len(reader_ids)} counterbalanced readers under simulated vision.
AMD is the primary endpoint. Cataract is descriptive.
Use only coded `R01`-style reader IDs (`{legibility.READER_ID_PATTERN}`) and keep answer keys proctor-only.

## Set up and administer

1. Open each PNG at 100% actual pixel scale. Disable fit-to-window resizing.
2. Keep viewing distance and room lighting fixed. Record positive numeric measurements
   only (`{allowed_keys}`) in `display_setup` (zero free text or names).
3. Follow the rows in order for each reader. Open both sheets from the directory
   named in the `condition` column. Show one sheet at a time and check the lines
   against that condition's `answer_key.json` without giving accuracy feedback.

| reader_id | condition_order | condition | order | first_sheet | second_sheet |
| --- | --- | --- | --- | --- | --- |
{table}

## Score each arm

Copy `{scores_filename}` to `reader_scores_filled.json` and enter responses in the copy.
Match the simulated-only sheet to `sim_status` and `smallest_sim_pt`, and the
enhanced-then-simulated sheet to `enhanced_status` and `smallest_enhanced_pt`.

- `read`: At least one line was read accurately. Record the smallest accurately
  read line in `smallest_*_pt` using one of {{{sizes}}}.
- `unreadable`: The reader attempted the chart and read zero lines accurately.
  Use `null` for the threshold.
- `missing`: The chart was skipped or unadministered. Use `null` for the threshold
  and set a coded `missing_reason` from {{{allowed_reasons}}}. Keep skipped charts coded as `missing`.
- Delete `missing_reason` once both arms are `read` or `unreadable`.

## Validate and score

From the repository root, run the following PowerShell command for a completed
evaluation. Use the path to your filled JSON and answer keys if saved elsewhere.

```powershell
conda run -n findsee --no-capture-output python eval/legibility.py score --input reader_scores_filled.json --tier E2 --write-record {answer_key_flags}
```
"""


def _check_output_paths(
    out_path: pathlib.Path, conditions: tuple[str, ...], *, overwrite: bool
) -> None:
    """Check the entire destination layout for protected or occupied artifact paths."""
    # Check both directory and file destinations, including their resolved link targets.
    data_dir = _REPO_ROOT / "data"
    chart_dirs = [out_path / condition for condition in conditions]
    files = [out_path / name for name in (_TEMPLATE_FILENAME, _GUIDE_FILENAME, _MANIFEST_FILENAME)]
    for chart_dir in chart_dirs:
        files.extend(chart_dir / name for name in (_ANSWER_KEY_FILENAME, *_CHART_FILENAMES))

    for path in (out_path, *chart_dirs, *files):
        if path.resolve().is_relative_to(data_dir):
            raise ValueError("legibility kit output must be outside the repository's data directory")

    for directory in (out_path, *chart_dirs):
        if directory.exists() and not directory.is_dir():
            raise FileExistsError(f"kit directory is occupied by a file: {directory}")
    for path in files:
        # A file link or a directory at an artifact name is never a writable kit file.
        if path.is_symlink() or path.is_dir() or (path.exists() and not overwrite):
            raise FileExistsError(f"legibility kit output already exists: {path}")


def prepare_legibility_kit(
    out_dir: pathlib.Path | str,
    *,
    reader_count: int = DEFAULT_READER_COUNT,
    reader_ids: Sequence[str] | None = None,
    conditions: Sequence[str] = DEFAULT_CONDITIONS,
    preset_map: Mapping[str, str] | None = None,
    simulate_version: str = DEFAULT_PARAMS_VERSION,
    seed: int = 0,
    overwrite: bool = False,
) -> dict[str, object]:
    """Generate sheets and an audited proctor kit for the specified deidentified readers.

    Custom ``reader_ids`` replace the generated roster. ``preset_map`` supplies a
    registered preset per selected condition, defaulting to the condition name.
    The returned summary contains the roster, output paths, and missing-pair count.
    """
    out_path = pathlib.Path(out_dir)  # Keep output paths relative if the caller supplied them that way.
    selected = _validate_conditions(conditions)
    requested_ids = build_reader_ids(reader_count) if reader_ids is None else reader_ids
    roster = legibility.make_reader_schedule(requested_ids, conditions=selected)
    # Use canonical stripped IDs consistently in the manifest, template, and summary.
    resolved_reader_ids = [str(row["reader_id"]) for row in roster[::len(selected)]]

    # Validate all conditions before generation so an invalid later preset leaves no partial kit.
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    if preset_map is not None and not isinstance(preset_map, Mapping):
        raise ValueError("preset_map must map each selected condition to a registered preset")
    presets = {condition: condition for condition in selected} if preset_map is None else preset_map
    selected_presets: dict[str, str] = {}
    for condition in selected:
        preset = presets[condition]
        get_preset(preset)
        get_simulation_params(condition, simulate_version)
        selected_presets[condition] = preset
    _check_output_paths(out_path, selected, overwrite=overwrite)

    # Generate via the existing CLI and reserve stdout for the kit's single summary object.
    answer_keys: dict[str, Mapping[str, object]] = {}
    condition_dirs = {condition: out_path / condition for condition in selected}
    for condition, chart_dir in condition_dirs.items():
        # Clear only the 5 known kit chart artifacts on explicit overwrite before exclusive generate (A-016).
        if overwrite and chart_dir.is_dir():
            for artifact_name in (_ANSWER_KEY_FILENAME, *_CHART_FILENAMES):
                artifact_path = chart_dir / artifact_name
                if artifact_path.exists():
                    artifact_path.unlink()
        with redirect_stdout(StringIO()):
            legibility.main(
                [
                    "generate", "--condition", condition, "--preset", selected_presets[condition],
                    "--out-dir", str(chart_dir), "--simulate-version", simulate_version,
                    "--seed", str(seed),
                ]
            )
        answer_keys[condition] = json.loads((chart_dir / _ANSWER_KEY_FILENAME).read_text(encoding="utf-8"))

    # Check that the template carries no completed outcomes before writing kit-level artifacts.
    entries = build_scores_template(resolved_reader_ids, answer_keys, conditions=selected)
    audit = legibility.audit_legibility_scores(entries)
    missing_pairs = audit["overall"]["missing_pairs"]
    if missing_pairs != len(entries):
        raise ValueError("every template score pair must start as missing")
    guide = render_proctor_guide(resolved_reader_ids, answer_keys, conditions=selected)

    # Keep manifest paths relative to the kit root so the proctor can move the kit together.
    metadata = _answer_key_metadata(answer_keys, selected)
    sheets = {
        condition: [
            {"path": f"{condition}/{filename}", "sha256": digest}
            for filename, digest in metadata[condition][1].items()
        ]
        for condition in selected
    }
    manifest = {
        "conditions": list(selected),
        "reader_ids": resolved_reader_ids,
        "reader_count": len(resolved_reader_ids),
        "entry_count": len(entries),
        "sheet_count": sum(len(condition_sheets) for condition_sheets in sheets.values()),
        "sheets": sheets,
        "template_audit_missing_pairs": missing_pairs,
    }

    # Write the manifest last with the paths and hashes for the complete kit.
    template_path = out_path / _TEMPLATE_FILENAME
    guide_path = out_path / _GUIDE_FILENAME
    manifest_path = out_path / _MANIFEST_FILENAME
    template_path.write_text(json.dumps(entries, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    guide_path.write_text(guide, encoding="utf-8")
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")

    return {
        "out_dir": str(out_path),
        "conditions": list(selected),
        "reader_ids": resolved_reader_ids,
        "entry_count": len(entries),
        "template_path": str(template_path),
        "guide_path": str(guide_path),
        "manifest_path": str(manifest_path),
        "condition_dirs": {condition: str(chart_dir) for condition, chart_dir in condition_dirs.items()},
        "template_audit_missing_pairs": missing_pairs,
    }


def main(argv: list[str] | None = None) -> int:
    """Parse kit options, report input errors, and print one ASCII JSON summary."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("--out-dir", required=True, help="Directory for the generated proctor kit")
    parser.add_argument("--readers", type=int, default=DEFAULT_READER_COUNT, help="Number of generated reader codes")
    parser.add_argument("--reader-ids", help="Comma-separated deidentified reader codes")
    parser.add_argument("--conditions", default=",".join(DEFAULT_CONDITIONS), help="Comma-separated conditions")
    parser.add_argument("--simulate-version", default=DEFAULT_PARAMS_VERSION, help="Simulation parameter version")
    parser.add_argument("--seed", type=int, default=0, help="Non-negative chart noise seed")
    parser.add_argument("--overwrite", action="store_true", help="Replace existing kit files")
    args = parser.parse_args(argv)

    # Preserve blank CSV items for the shared validators to reject.
    reader_ids = None if args.reader_ids is None else [item.strip() for item in args.reader_ids.split(",")]
    conditions = [item.strip() for item in args.conditions.split(",")]
    try:
        summary = prepare_legibility_kit(
            args.out_dir, reader_count=args.readers, reader_ids=reader_ids,
            conditions=conditions, simulate_version=args.simulate_version, seed=args.seed,
            overwrite=args.overwrite,
        )
    except (ValueError, KeyError, FileExistsError, FileNotFoundError) as exc:
        parser.error(str(exc))
    print(json.dumps(summary, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
