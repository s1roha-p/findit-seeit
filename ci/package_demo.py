"""Package an unsigned offline FindSee desktop demo and smoke-test the frozen bundle.

This script builds a one-folder (``--onedir``) unsigned PyInstaller bundle for the current
operating system and CPU architecture using a generated ``.spec`` file, verifies that the
required FindSee and Gradio runtime assets were collected, smoke-tests the frozen executable
from an isolated working directory (both ``--no-launch`` and a real loopback HTTP check via
``ci/serve_check.py``), adds a short ``README.txt``, and packs the folder into an archive
(``.zip`` on Windows, ``.tar.gz`` on macOS/Linux so Unix executable bits survive download).

Usage:
    python ci/package_demo.py [--output DIR] [--port N] [--skip-http] [--dry-run]

All source text and console output are strictly 7-bit ASCII.
"""

from __future__ import annotations

import os  # Copy of the environment for the smoke tests (isolated data folder).
import argparse  # CLI argument parsing for output path, port, skip-http, and dry-run modes.
import platform  # Operating system and CPU architecture tags for the archive filename.
import shutil  # Cross-platform zip and gztar archive creation.
import subprocess  # Argument-list process execution (never shell=True).
import sys  # Active Python interpreter path, platform check, and stderr status output.
import time  # Monotonic perf_counter() timing for build and verification stages.
from pathlib import Path  # Cross-platform filesystem paths anchored at the repository root.

# Fixed PyInstaller application/folder name inside dist/ and the output archive.
APP_NAME: str = "FindSeeDemo"

# Default TCP port for the loopback HTTP probe of the frozen executable: 0 = ask the OS for a free port
# (fixed ports can be busy or, on Windows, inside a Hyper-V/WSL reserved range such as 7779-7878).
DEFAULT_HTTP_PORT: int = 0

# Subprocess timeout in seconds for the full PyInstaller freeze step (20 minutes).
PYINSTALLER_TIMEOUT_SECONDS: int = 1200

# Subprocess timeout in seconds for the headless --no-launch construction smoke test (3 minutes).
NO_LAUNCH_TIMEOUT_SECONDS: int = 180

# Subprocess timeout in seconds for the real loopback HTTP smoke test via ci/serve_check.py (4 minutes).
HTTP_CHECK_TIMEOUT_SECONDS: int = 240

# Gradio companion packages whose runtime data files (e.g. version.txt) and metadata are needed
# when present in the active Python environment.
OPTIONAL_GRADIO_DATA_PACKAGES: tuple[str, ...] = ("safehttpx", "groovy")


def _repo_root() -> Path:
    """Return the repository root directory containing ``ci/package_demo.py``."""
    # Resolve this script's location and step up from ci/package_demo.py to the repo root.
    return Path(__file__).resolve().parents[1]


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse and validate CLI arguments for ``ci/package_demo.py``.

    Args:
        argv: optional argument list excluding the program name; defaults to ``sys.argv[1:]``.

    Returns:
        Validated ``argparse.Namespace`` with ``output``, ``port``, ``skip_http``, and ``dry_run``.
    """
    # Compute default output directory under the repository's git-ignored work/tmp/ folder.
    default_output: Path = _repo_root() / "work" / "tmp" / "findsee-native"
    # Build parser with clear help text for local debugging and CI invocation.
    parser = argparse.ArgumentParser(
        prog="package_demo.py",
        description="Build and smoke-test an unsigned one-folder FindSee desktop demo.",
    )
    # --output: fresh directory for the generated .spec, build cache, dist/, probe/, and archive.
    parser.add_argument(
        "--output",
        type=Path,
        default=default_output,
        help=f"Fresh output directory (must not exist yet; default: {default_output}).",
    )
    # --port: loopback TCP port for the real HTTP smoke test via ci/serve_check.py.
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_HTTP_PORT,
        help="Loopback TCP port for the HTTP smoke test (default 0 = pick a free port).",
    )
    # --skip-http: skip the ci/serve_check.py HTTP probe when debugging packaging locally.
    parser.add_argument(
        "--skip-http",
        action="store_true",
        default=False,
        help="Skip the ci/serve_check.py loopback HTTP smoke test (debugging only).",
    )
    # --dry-run: generate the .spec file and print the PyInstaller command without running it.
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Generate the PyInstaller .spec file and print the build command without running it.",
    )
    # Parse caller arguments and enforce valid TCP port bounds.
    options: argparse.Namespace = parser.parse_args(argv)
    if not 0 <= options.port <= 65535:
        parser.error(f"--port must be in 0..65535 (0 = pick a free port), got {options.port}")
    if options.port == 0:
        # Reuse serve_check's OS-assigned free loopback port so the executable and the probe agree.
        sys.path.insert(0, str(_repo_root() / "ci"))
        from serve_check import free_port
        options.port = free_port()
    return options


def _ui_assets(root: Path) -> list[Path]:
    """List required UI inputs and any additional templates relative to findsee/app."""
    # Keep mandatory names even if absent so a missing source fails before PyInstaller runs.
    # A frozen build cannot obtain missing fonts from the internet. Ship both
    # weights and the upstream license next to the stylesheet that uses them.
    required = {"header.html", "header.js", "still-life.html", "findsee.css",
                "TaipeiSansTCBeta-Regular.woff2", "TaipeiSansTCBeta-Bold.woff2", "TaipeiSansTC-OFL.txt"}
    # Collect only visible direct UI files, in stable order for reproducible spec generation.
    directory = root / "src" / "findsee" / "app" / "assets"
    # Reject redirected directories before enumerating their contents.
    if directory.resolve() != directory:
        raise ValueError(f"Untrusted FindSee asset directory: {directory}")
    names = {
        item.name for item in directory.iterdir()
        if not item.name.startswith(".") and item.suffix in {".html", ".css", ".js"} and not item.is_symlink()
        and item.is_file()
    }
    # Preserve the assets subdirectory alongside the existing viewer script.
    return [Path("assets") / name for name in sorted(required | names)]


def render_spec(root: Path, app_name: str = APP_NAME) -> str:
    """Render a PyInstaller 6 one-folder ``.spec`` file for FindSee.

    PyInstaller has no CLI flag for ``module_collection_mode``, which Gradio requires so its
    runtime component introspection can read ``.py`` source files on disk. Generating an explicit
    ``.spec`` file also guarantees the viewer and UI assets are bundled even when ``findsee``
    is imported from ``pathex`` rather than installed into ``site-packages``.

    Args:
        root: absolute path to the FindSee repository root.
        app_name: bundle and executable name (default: ``FindSeeDemo``).

    Returns:
        Pure 7-bit ASCII Python source text for the PyInstaller ``.spec`` file.

    Raises:
        FileNotFoundError: if the launcher, viewer or required UI files are missing.
    """
    # Resolve the entry script, package source tree, and viewer.js asset explicitly.
    entry_script: Path = (root / "ci" / "launch_demo.py").resolve()
    src_dir: Path = (root / "src").resolve()
    repo_dir: Path = root.resolve()
    viewer_js: Path = (src_dir / "findsee" / "app" / "viewer.js").resolve()

    # Fail fast before writing a spec if required repository inputs are absent.
    if not entry_script.is_file():
        raise FileNotFoundError(f"Missing entry script: {entry_script}")
    if not viewer_js.is_file():
        raise FileNotFoundError(f"Missing FindSee viewer asset: {viewer_js}")

    # Format paths via repr() so Windows backslashes are safely escaped in generated Python code.
    entry_literal: str = repr(str(entry_script))
    src_literal: str = repr(str(src_dir))
    repo_literal: str = repr(str(repo_dir))
    # Explicit file pairs avoid recursively shipping unrelated files from the checkout.
    datas = [(str(viewer_js), "findsee/app")]
    for relative in _ui_assets(repo_dir):
        # Refuse links in the asset path before passing a local file to the freezer.
        source = src_dir / "findsee" / "app" / relative
        if source.resolve() != source or not source.is_file():
            raise FileNotFoundError(f"Missing or untrusted FindSee UI asset: {source}")
        datas.append((str(source), "findsee/app/assets"))
    app_name_literal: str = repr(app_name)
    optional_pkgs_literal: str = repr(OPTIONAL_GRADIO_DATA_PACKAGES)

    # Assemble the PyInstaller 6 .spec content (PYZ(a.pure), no legacy a.zipfiles, upx=False).
    lines: list[str] = [
        "# -*- mode: python ; coding: utf-8 -*-",
        "# Generated by ci/package_demo.py for PyInstaller 6.16.0 one-folder packaging.",
        "",
        "import importlib.util",
        "from PyInstaller.utils.hooks import collect_all, collect_data_files, copy_metadata",
        "",
        "# Preserve the relative paths used by the FindSee UI.",
        f"datas = {ascii(datas)}",
        "# Native shared libraries collected from Gradio and its sub-packages.",
        "binaries = []",
        "# Modules loaded dynamically at runtime (lazy OCR import and app entry point).",
        "hiddenimports = ['eval.ocr', 'findsee.app.main']",
        "",
        "# Collect Gradio and gradio_client modules, binaries, templates, types.json, and metadata.",
        "for _pkg in ('gradio', 'gradio_client'):",
        "    _pkg_datas, _pkg_binaries, _pkg_hidden = collect_all(_pkg)",
        "    datas += _pkg_datas",
        "    binaries += _pkg_binaries",
        "    hiddenimports += _pkg_hidden",
        "    datas += copy_metadata(_pkg)",
        "",
        "# Collect data files (e.g. version.txt) and metadata for Gradio helper packages when present.",
        f"for _opt_pkg in {optional_pkgs_literal}:",
        "    if importlib.util.find_spec(_opt_pkg) is not None:",
        "        datas += collect_data_files(_opt_pkg)",
        "        datas += copy_metadata(_opt_pkg)",
        "        hiddenimports.append(_opt_pkg)",
        "",
        "# Analyze ci/launch_demo.py with gradio kept as .py source files for runtime introspection.",
        "a = Analysis(",
        f"    [{entry_literal}],",
        f"    pathex=[{src_literal}, {repo_literal}],",
        "    binaries=binaries,",
        "    datas=datas,",
        "    hiddenimports=hiddenimports,",
        "    hookspath=[],",
        "    hooksconfig={},",
        "    runtime_hooks=[],",
        # pkg_resources is unused by the app; its PyInstaller runtime hook imports setuptools' vendored
        # jaraco.context, which fails on current setuptools ("No module named 'backports'", first hosted run).
        "    excludes=['pkg_resources'],",
        "    noarchive=False,",
        "    module_collection_mode={",
        "        'gradio': 'py',",
        "    },",
        ")",
        "",
        "# Pack remaining pure-Python modules into the PYZ archive (PyInstaller 6 signature).",
        "pyz = PYZ(a.pure)",
        "",
        "# Build the console launcher executable (exclude_binaries=True for --onedir COLLECT).",
        "exe = EXE(",
        "    pyz,",
        "    a.scripts,",
        "    [],",
        "    exclude_binaries=True,",
        f"    name={app_name_literal},",
        "    debug=False,",
        "    bootloader_ignore_signals=False,",
        "    strip=False,",
        "    upx=False,",
        "    console=True,",
        "    disable_windowed_traceback=False,",
        "    argv_emulation=False,",
        "    target_arch=None,",
        "    codesign_identity=None,",
        "    entitlements_file=None,",
        ")",
        "",
        "# Assemble the one-folder distribution directory without legacy a.zipfiles.",
        "coll = COLLECT(",
        "    exe,",
        "    a.binaries,",
        "    a.datas,",
        "    strip=False,",
        "    upx=False,",
        "    upx_exclude=[],",
        f"    name={app_name_literal},",
        ")",
        "",
    ]
    return "\n".join(lines)


def build_pyinstaller_command(spec_path: Path, dist_dir: Path, build_dir: Path) -> list[str]:
    """Construct the argument-list command to invoke PyInstaller against ``spec_path``.

    Args:
        spec_path: path to the generated ``.spec`` file.
        dist_dir: output directory for the assembled one-folder distribution.
        build_dir: temporary work directory for PyInstaller intermediate artifacts.

    Returns:
        List of string arguments suitable for ``subprocess.run(..., shell=False)``.
    """
    # Use sys.executable so the active project environment's PyInstaller is always invoked.
    return [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--distpath",
        str(dist_dir),
        "--workpath",
        str(build_dir),
        str(spec_path),
    ]


def verify_bundle_assets(bundle_dir: Path, executable: Path) -> None:
    """Verify that the frozen bundle contains the executable and required runtime assets.

    Args:
        bundle_dir: path to ``dist/FindSeeDemo``.
        executable: expected path to the frozen launcher executable inside ``bundle_dir``.

    Raises:
        RuntimeError: if the executable, viewer, UI resources, Gradio frontend templates,
            or ``gradio_client/types.json`` are missing from ``bundle_dir``.
    """
    # Collect all missing requirements before raising so a single CI log shows every gap.
    missing: list[str] = []

    # 1. Frozen launcher executable must exist at the top level of the one-folder bundle.
    if not executable.is_file():
        missing.append(f"executable ({executable.name})")

    # 2. FindSee Mode 2 viewer script must sit at findsee/app/viewer.js for Path(__file__).with_name().
    # Locate the actual package directory regardless of PyInstaller's internal folder name.
    app_dirs = [
        candidate.parent
        for candidate in bundle_dir.rglob("viewer.js")
        if candidate.parent.name == "app" and candidate.parent.parent.name == "findsee" and candidate.is_file()
    ]
    if not app_dirs:
        missing.append("findsee/app/viewer.js")
    # A same-named template elsewhere (e.g. in Gradio) cannot satisfy the app's relative lookup.
    for relative in _ui_assets(_repo_root()):
        if not any((directory / relative).is_file() for directory in app_dirs):
            missing.append(f"findsee/app/{relative.as_posix()}")

    # 3. Gradio frontend HTML templates must be present under gradio/templates/.
    has_gradio_templates: bool = any(
        "gradio" in candidate.parts and "templates" in candidate.parts
        for candidate in bundle_dir.rglob("index.html")
    )
    if not has_gradio_templates:
        missing.append("gradio/templates/**/index.html")

    # 4. gradio_client/types.json is required by Gradio's schema and API routes.
    has_client_types: bool = any(
        candidate.parent.name == "gradio_client"
        for candidate in bundle_dir.rglob("types.json")
    )
    if not has_client_types:
        missing.append("gradio_client/types.json")

    if missing:
        joined: str = ", ".join(missing)
        raise RuntimeError(f"Frozen bundle is missing required assets: {joined}")


def render_readme(app_name: str = APP_NAME) -> str:
    """Return short pure-ASCII user documentation placed inside the packaged archive.

    Args:
        app_name: executable and folder name shown in launch examples.

    Returns:
        UTF-8 / 7-bit ASCII README text covering prototype status, data path, and launch steps.
    """
    # Keep instructions concise, honest about unsigned/offline prototype scope, and platform-clear.
    lines: list[str] = [
        f"{app_name} - Unsigned Offline Desktop Prototype",
        "=" * (len(app_name) + 37),
        "",
        "Status",
        "------",
        "- Unsigned prototype built for evaluation and testing.",
        "  Windows SmartScreen or macOS Gatekeeper may warn on first launch.",
        "- Runs completely offline with the Mode 1 demo stub (no real ML weights are",
        "  bundled or downloaded). Mode 2 image enhancement runs locally.",
        "",
        "Network and Data",
        "----------------",
        "- Binds to loopback only (http://127.0.0.1:7860 by default).",
        "- Runtime data and temporary media caches are written under ~/FindSee/data",
        "  (override by setting the FINDSEE_DATA_DIR environment variable).",
        "",
        "How to Start",
        "------------",
        f"- Windows:     {app_name}.exe            (or {app_name}.exe --port 7860)",
        f"- macOS/Linux: ./{app_name}              (or ./{app_name} --port 7860)",
        "- Open http://127.0.0.1:7860 in your browser.",
        "- Press Ctrl+C in the console window to stop the server cleanly.",
        "",
    ]
    return "\n".join(lines)


def _run_smoke_tests(
    root: Path,
    executable: Path,
    probe_dir: Path,
    *,
    port: int,
    skip_http: bool,
) -> tuple[float, float | None]:
    """Smoke-test the frozen executable from a clean directory outside the source checkout.

    Args:
        root: repository root containing ``ci/serve_check.py``.
        executable: absolute path to the frozen ``FindSeeDemo`` executable.
        probe_dir: empty working directory used as ``cwd`` to expose source-tree assumptions.
        port: loopback TCP port passed to ``ci/serve_check.py`` and the executable.
        skip_http: when True, skip the loopback HTTP probe and only run ``--no-launch``.

    Returns:
        Tuple ``(no_launch_seconds, http_seconds)`` where ``http_seconds`` is ``None`` when skipped.

    Raises:
        FileNotFoundError: if ``ci/serve_check.py`` is missing and ``skip_http`` is False.
        subprocess.CalledProcessError: if either smoke test exits non-zero.
    """
    # The frozen launcher defaults its data folder to the user's home (FindSee/data); point the smoke tests
    # at a folder inside the probe directory so a CI or local build never writes into a real user profile.
    smoke_env: dict[str, str] = os.environ.copy()
    smoke_env["FINDSEE_DATA_DIR"] = str(probe_dir / "data")

    # 1. Headless UI construction check from the clean probe directory.
    t0_no_launch: float = time.perf_counter()
    subprocess.run(
        [str(executable), "--no-launch"],
        cwd=probe_dir,
        env=smoke_env,
        check=True,
        timeout=NO_LAUNCH_TIMEOUT_SECONDS,
    )
    no_launch_seconds: float = time.perf_counter() - t0_no_launch

    # Allow debugging builds to skip the live HTTP check when explicitly requested.
    if skip_http:
        return (no_launch_seconds, None)

    # 2. Real loopback HTTP check via ci/serve_check.py (GET / == 200 and GET /config JSON).
    serve_check_script: Path = (root / "ci" / "serve_check.py").resolve()
    if not serve_check_script.is_file():
        raise FileNotFoundError(f"Missing HTTP smoke-test helper: {serve_check_script}")

    http_cmd: list[str] = [
        sys.executable,
        str(serve_check_script),
        "--port",
        str(port),
        "--",
        str(executable),
        "--port",
        str(port),
    ]
    t0_http: float = time.perf_counter()
    subprocess.run(
        http_cmd,
        cwd=probe_dir,
        env=smoke_env,  # Inherited by the frozen server that serve_check.py starts.
        check=True,
        timeout=HTTP_CHECK_TIMEOUT_SECONDS,
    )
    http_seconds: float = time.perf_counter() - t0_http
    return (no_launch_seconds, http_seconds)


def main(argv: list[str] | None = None) -> int:
    """Build, verify, smoke-test, and archive the unsigned one-folder FindSee demo.

    Args:
        argv: optional CLI argument list excluding the program name.

    Returns:
        Exit status ``0`` on success.
    """
    # Record overall wall-clock start time using monotonic perf_counter().
    t0_total: float = time.perf_counter()
    options: argparse.Namespace = _parse_args(argv)
    root: Path = _repo_root()
    work_dir: Path = options.output.resolve()

    # Refuse a reused output directory so stale PyInstaller artifacts never contaminate a build.
    work_dir.mkdir(parents=True, exist_ok=False)

    # Prepare subdirectories and write the generated PyInstaller 6 .spec file in explicit UTF-8.
    dist_dir: Path = work_dir / "dist"
    build_dir: Path = work_dir / "build"
    spec_path: Path = work_dir / f"{APP_NAME}.spec"
    spec_text: str = render_spec(root, app_name=APP_NAME)
    spec_path.write_text(spec_text, encoding="utf-8")

    # Construct the exact PyInstaller invocation command (argument list, no shell).
    pyinstaller_cmd: list[str] = build_pyinstaller_command(spec_path, dist_dir, build_dir)

    # In --dry-run mode, report the generated spec path and command without invoking PyInstaller.
    if options.dry_run:
        print(f"DRY_RUN spec={spec_path}")
        print(f"DRY_RUN cmd={' '.join(pyinstaller_cmd)}")
        return 0

    # Execute PyInstaller to produce dist/FindSeeDemo/.
    t0_build: float = time.perf_counter()
    subprocess.run(
        pyinstaller_cmd,
        cwd=root,
        check=True,
        timeout=PYINSTALLER_TIMEOUT_SECONDS,
    )
    build_seconds: float = time.perf_counter() - t0_build

    # Locate the frozen launcher executable and confirm required runtime assets were bundled.
    bundle_dir: Path = dist_dir / APP_NAME
    exe_suffix: str = ".exe" if sys.platform == "win32" else ""
    executable: Path = bundle_dir / f"{APP_NAME}{exe_suffix}"
    verify_bundle_assets(bundle_dir, executable)

    # Run smoke tests from a clean directory so accidental source-checkout coupling fails fast.
    probe_dir: Path = work_dir / "probe"
    probe_dir.mkdir()
    no_launch_seconds, http_seconds = _run_smoke_tests(
        root,
        executable,
        probe_dir,
        port=options.port,
        skip_http=options.skip_http,
    )

    # Place README.txt inside the bundle root before creating the distributable archive.
    readme_path: Path = bundle_dir / "README.txt"
    readme_path.write_text(render_readme(APP_NAME), encoding="utf-8")

    # Pack the one-folder bundle into .zip on Windows or .tar.gz on POSIX (preserves exec bits).
    archives_dir: Path = work_dir / "archives"
    archives_dir.mkdir()
    archive_tag: str = f"{APP_NAME}-{platform.system()}-{platform.machine()}"
    archive_format: str = "zip" if sys.platform == "win32" else "gztar"
    t0_archive: float = time.perf_counter()
    archive_path_str: str = shutil.make_archive(
        str(archives_dir / archive_tag),
        archive_format,
        root_dir=dist_dir,
        base_dir=bundle_dir.name,
    )
    archive_seconds: float = time.perf_counter() - t0_archive
    total_seconds: float = time.perf_counter() - t0_total

    # Log timing summary to stderr so stdout remains a single clean archive path for callers.
    http_label: str = "skipped" if http_seconds is None else f"{http_seconds:.2f}s"
    print(
        f"package_demo: build={build_seconds:.2f}s no_launch={no_launch_seconds:.2f}s "
        f"http={http_label} archive={archive_seconds:.2f}s total={total_seconds:.2f}s",
        file=sys.stderr,
    )
    # Print the final archive path on stdout.
    print(archive_path_str)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
