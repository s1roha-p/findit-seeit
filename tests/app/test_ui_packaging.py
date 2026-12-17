"""Exercise both packaging paths with synthetic inputs, without building or modifying git."""

import ast  # Read the generated data literal without importing PyInstaller.
from pathlib import Path  # Construct disposable source and bundle layouts.

import pytest  # Supply isolated paths, monkeypatches and exception assertions.

from ci import package_demo  # Desktop spec and post-build validation.
from ci.docker import context  # Tracked-file Docker staging.

# Include a future template to exercise discovery independently of the current git index.
# Keep fonts and their license together in the executable and the Docker build context.
FONTS = ("TaipeiSansTCBeta-Regular.woff2", "TaipeiSansTCBeta-Bold.woff2", "TaipeiSansTC-OFL.txt")
ASSETS = ("header.html", "header.js", "still-life.html", "findsee.css", "ocr-reader.js", "extra.html", *FONTS)
APP = "src/findsee/app"  # Git lists repository paths with forward slashes on every platform.


def _populate(root: Path, names: list[str]) -> None:
    """Create empty stand-ins for the files in one synthetic tree."""
    for name in names:
        # The checks use only file existence and layout, never real UI content.
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()


def test_desktop_ui_layout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Check spec destinations and reject a template misplaced outside the frozen app."""
    # Point the verification step at the same synthetic checkout as the spec generator.
    monkeypatch.setattr(package_demo, "_repo_root", lambda: tmp_path)
    files = [f"{APP}/assets/{name}" for name in ASSETS]
    _populate(tmp_path, ["ci/launch_demo.py", f"{APP}/viewer.js", f"{APP}/assets/.draft.html", *files])
    # Inspect just the data assignment, without running hooks or the freezer.
    spec = package_demo.render_spec(tmp_path)
    assignment = next(line for line in spec.splitlines() if line.startswith("datas = "))
    pairs = ast.literal_eval(assignment.partition(" = ")[2])
    assert set(pairs) == {
        (str(tmp_path / APP / "viewer.js"), "findsee/app"),
        *((str(tmp_path / name), "findsee/app/assets") for name in files),
    }
    # Emulate a complete PyInstaller one-folder layout, including existing Gradio checks.
    bundle = tmp_path / "dist"
    _populate(bundle, ["demo", "gradio/templates/index.html", "gradio_client/types.json"])
    for source, destination in pairs:
        _populate(bundle, [f"_internal/{destination}/{Path(source).name}"])
    package_demo.verify_bundle_assets(bundle, bundle / "demo")
    # An unrelated file of the same name must not mask a packaging failure.
    (bundle / "_internal/findsee/app/assets/extra.html").rename(bundle / "extra.html")
    with pytest.raises(RuntimeError, match="findsee/app/assets/extra.html"):
        package_demo.verify_bundle_assets(bundle, bundle / "demo")


def test_docker_ui_scope(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Stage only tracked UI resources and preserve unrelated source restrictions."""
    # Keep the two Docker filters aligned without requiring a Docker daemon.
    rules = (context.ROOT / "ci/docker/Dockerfile.dockerignore").read_text(encoding="utf-8").splitlines()
    assert {"!src/**/*.js", f"!{APP}/assets/*.html", f"!{APP}/assets/*.css"} <= set(rules)
    assert all(f"!{APP}/assets/{filename}" in rules for filename in FONTS)
    # Model the pending UI additions as tracked while keeping one local template unlisted.
    allowed = [f"{APP}/viewer.js", "eval/ocr.py", *(f"{APP}/assets/{name}" for name in ASSETS)]
    excluded = ["eval/report.html", "src/report.css", f"{APP}/assets/.draft.html",
                f"{APP}/assets/sub/page.html", f"{APP}/assets/notes.txt", f"{APP}/assets/unrelated.woff2"]
    _populate(tmp_path, [*context.FIXED, *allowed, *excluded, f"{APP}/assets/local.html"])
    # Simulate git's NUL-separated index output, leaving the real checkout untouched.
    listed = "\0".join([*allowed, *excluded, ""]).encode("utf-8")
    monkeypatch.setattr(context, "ROOT", tmp_path)
    monkeypatch.setattr(context.subprocess, "check_output", lambda command, cwd: listed)
    destination = tmp_path / "stage"
    assert context.stage(destination) == [*context.FIXED, *allowed]
    assert all((destination / name).is_file() for name in allowed)
