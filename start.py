#!/usr/bin/env python3
"""FindSee one-command setup and launcher (run from any Python 3.8+ interpreter).

Usage, from the project folder:

    python start.py --port 8860                    # full version with voice: set up on first run, then launch
    python start.py --no-voice --port 8860         # full version without the voice packages and Whisper model
    python start.py --mode1 demo --port 8860       # light demo: small package list, no model download, no voice
    python start.py setup [--demo] [--no-voice]    # set up only, do not launch
    python start.py check                          # show what would be used; change nothing

Everything after the launcher's own options is passed unchanged to ``python -m findsee.app``.

What the first run does (and every later run when a requirements file changed):
1. Picks the environment: the project environment it is already running in (conda env ``findsee`` or the project's
   ``.venv``); otherwise conda, asking once for the environment name (Enter keeps ``findsee``; recorded for later
   runs) and using or creating that env (Python 3.11); otherwise, without conda, a
   ``.venv`` in the project folder made with the Python that runs this script (fallback).
2. Shows the plan and asks once (``--yes`` skips the question; a non-interactive run without ``--yes`` stops).
3. Installs the package lists of ``docs/project/ENVIRONMENT.md`` with ``pip`` inside that environment, checks that
   the key packages import, and records the result in ``.cache/findsee-setup.json`` (git-ignored).
Later runs read that record and launch straight away. The Mode 1 weights (about 380 MB) are downloaded and
SHA-256-checked by the app itself on its first full start, not by this script.

The script is named ``start.py``, not ``findsee.py``: a root module called ``findsee`` would shadow the
``src/findsee`` package whenever ``python -m findsee.app`` runs from the project folder.
Standard library only, so it runs before anything is installed. Console output is ASCII.
"""

from __future__ import annotations  # allows "list[str]" style annotations on Python 3.8

import argparse  # launcher options; unknown options are passed through to the app
import hashlib  # SHA-256 of the requirement files, to notice when setup must run again
import json  # the setup record and the output of "conda env list --json"
import os  # environment variables (CONDA_EXE, PYTHONPATH) and os.pathsep
import re  # validates a conda environment name typed at the setup prompt
import shutil  # shutil.which to find conda and git on PATH
import subprocess  # argument-list child processes (never shell=True)
import sys  # sys.executable, sys.prefix, sys.platform, sys.version_info
import time  # UTC timestamp for the setup record
from pathlib import Path  # cross-platform paths

# ---------------------------------------------------------------------------------------------------------------
# Fixed facts. Keep these in step with docs/project/ENVIRONMENT.md ("Mode 1 detector" install block).
# ---------------------------------------------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parent  # the project folder (this file lives at its root)
RECORD = ROOT / ".cache" / "findsee-setup.json"  # setup record; .cache/ is git-ignored
ENV_NAME = "findsee"  # default conda environment name, used by the whole team (CLAUDE.md section 9)
# A typed name must be a plain conda env name: letters, digits, '_', '.', '-'; 1-64 chars; not starting with
# '.' or '-' (conda would read it as an option); 'base' is refused because packages must not go into it.
_ENV_NAME_PATTERN = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}")
ENV_NAME_TRIES = 3  # invalid answers accepted before setup stops with an error
PYTHON_VERSION = "3.11"  # Python version the pinned packages were verified with (ENVIRONMENT.md)
MIN_VENV_PYTHON = (3, 10)  # oldest Python accepted for the .venv fallback (older ones lack the pinned wheels)
PLAN_VERSION = 1  # bump when the install steps below change, so existing setups run again

# Requirement files per profile, relative to ROOT. "demo" = the visitor quick start (ci/runtime.txt is a subset of
# requirements.txt and constrains its versions with "-c ../requirements.txt"); "full" = everything Mode 1 and
# Mode 2 need; "voice" = the optional Part B speech recognition. Their SHA-256 digests go into the setup record.
PROFILE_FILES = {
    "demo": ["ci/runtime.txt", "requirements.txt"],
    "full": ["requirements.txt"],
    "voice": ["requirements-voice.txt"],
}

# The Mode 1 detector stack (PyTorch CPU build, CLIP, Ultralytics) as in ENVIRONMENT.md. Ultralytics is installed
# last with --no-deps so it does not pull opencv-python next to opencv-contrib-python (one cv2 source only).
TORCH_PINS = ["torch==2.15.0", "torchvision==0.29.2"]  # CPU wheels verified on 2026-12-12
TORCH_CPU_INDEX = "https://download.pytorch.org/whl/cpu"  # CPU-only wheel index (Windows and Linux)
DETECTOR_EXTRAS = [  # Ultralytics' runtime dependencies plus OpenAI CLIP from the Ultralytics fork (needs git)
    "matplotlib",
    "polars",
    "nvidia-ml-py",
    "ultralytics-thop",
    "ultralytics-platform",
    "git+https://github.com/ultralytics/CLIP.git",
]
ULTRALYTICS_PIN = "ultralytics==8.4.235"  # YOLO-World runtime version verified on 2026-12-12

# Part B speech recognition model (faster-whisper "small", CTranslate2 int8 on CPU). findsee.voice.asr loads it
# from models/faster-whisper-small with local_files_only=True, so setup fetches it once with huggingface_hub
# (installed by faster-whisper). Revision pinned to the snapshot verified on 2026-12-15 (Codex
# B-20261215T1833Z-codex-7be4); no token is sent. The Hugging Face cache stays inside the project (.cache/).
WHISPER_REPO = "Systran/faster-whisper-small"  # model repository id
WHISPER_REVISION = "536b0662742c02347bc0e980a01041f333bce120"  # 40-hex commit of the verified snapshot
WHISPER_DIR = ROOT / "models" / "faster-whisper-small"  # git-ignored target folder read by findsee.voice.asr
WHISPER_MARKER = "model.bin"  # weights file; its presence means the model is already in place

# Import names checked after installing, per profile (module names, not package names). OCR (paddleocr) is left
# out on purpose: it is optional at run time and slow to import.
VERIFY_IMPORTS = {
    "demo": ["numpy", "cv2", "PIL", "gradio"],
    "full": ["numpy", "cv2", "PIL", "gradio", "torch", "torchvision", "ultralytics", "clip"],
    "voice": ["faster_whisper"],
}


class SetupError(RuntimeError):
    """A setup step cannot continue; the message tells the user what to do (ASCII, one or two lines)."""


# ---------------------------------------------------------------------------------------------------------------
# Profiles and the setup record
# ---------------------------------------------------------------------------------------------------------------


def requested_profiles(app_args: list[str], demo: bool = False, voice: bool = False) -> set[str]:
    """Return the profiles needed for these app arguments.

    ``--mode1 demo`` (or ``--mode1=demo``) or ``demo=True`` needs only "demo"; anything else needs "full".
    Voice is part of the full version by default (the app turns it on when available, user request
    2026-12-15), so "full" also gets "voice" unless ``--no-voice`` is among the app arguments. ``--voice``
    (or ``voice=True``) always adds it; the light demo has no voice unless asked (and then main() refuses).
    """
    wants_demo = demo  # True when the caller asked for the light profile explicitly (setup --demo)
    for index, arg in enumerate(app_args):  # scan the pass-through arguments for the Mode 1 choice
        if arg == "--mode1=demo":  # joined form
            wants_demo = True
        elif arg == "--mode1" and index + 1 < len(app_args) and app_args[index + 1] == "demo":  # split form
            wants_demo = True
    profiles = {"demo" if wants_demo else "full"}  # exactly one base profile
    if voice or "--voice" in app_args:  # voice packages on explicit request
        profiles.add("voice")
    elif not wants_demo and "--no-voice" not in app_args:  # full version: voice included by default
        profiles.add("voice")
    return profiles


def normalize(profiles: set[str]) -> set[str]:
    """Drop "demo" when "full" is present: the full package list contains the demo list."""
    result = set(profiles)  # copy; the caller's set is left alone
    if "full" in result:
        result.discard("demo")
    return result


def satisfied(installed: set[str], requested: set[str]) -> bool:
    """True if every requested profile is covered by the installed ones ("full" covers "demo")."""
    covered = set(installed)  # profiles that are really installed
    if "full" in covered:
        covered.add("demo")  # the full list is a superset of the demo list
    return set(requested) <= covered


def file_digests(profiles: set[str], root: Path = ROOT) -> dict[str, str]:
    """SHA-256 hex digest of every requirement file the profiles use, keyed by its root-relative path."""
    digests: dict[str, str] = {}  # relative path -> 64-char lowercase hex digest
    for profile in sorted(profiles):
        for rel in PROFILE_FILES[profile]:
            data = (root / rel).read_bytes()  # raises FileNotFoundError for a broken checkout (clear enough)
            digests[rel] = hashlib.sha256(data).hexdigest()
    return digests


def read_record(path: Path = RECORD) -> dict | None:
    """Return the setup record, or None if it is missing or unreadable (then setup simply runs again)."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # missing file, permission problem, or broken JSON
        return None


def record_is_current(record: dict | None, requested: set[str], env_choice: str, root: Path = ROOT) -> bool:
    """True if the record says the requested profiles are installed and nothing changed since.

    Checks: same plan version; the recorded interpreter still exists; the profiles cover the request; the
    requirement files have the recorded digests; and an explicit ``--env`` choice matches the recorded one.
    """
    if not record or record.get("plan_version") != PLAN_VERSION:
        return False
    python = record.get("python")  # absolute path of the environment's interpreter
    if not python or not Path(python).exists():
        return False
    installed = set(record.get("profiles", []))  # profiles completed by the last setup
    if not satisfied(installed, requested):
        return False
    if env_choice != "auto" and record.get("env") != env_choice:  # the user asked for another environment
        return False
    if "voice" in requested and not (WHISPER_DIR / WHISPER_MARKER).is_file():  # model folder deleted since
        return False
    try:
        return record.get("digests") == file_digests(installed, root)
    except OSError:  # a requirement file vanished: set up again (and fail there with a clear message)
        return False


def write_record(env_kind: str, python: str, profiles: set[str], path: Path = RECORD, root: Path = ROOT,
                 conda_env: str | None = None) -> None:
    """Write the setup record after a successful setup (UTF-8 JSON, creates .cache/ if needed).

    ``conda_env`` is the conda environment name chosen at the setup prompt (None for a .venv or the current
    interpreter); later runs launch from the recorded interpreter and never ask for the name again.
    """
    record = {
        "plan_version": PLAN_VERSION,  # which install plan produced this setup
        "env": env_kind,  # "current", "conda" or "venv"
        "python": python,  # interpreter used for installing and launching
        "conda_env": conda_env,  # conda environment name chosen at setup, or null outside conda
        "profiles": sorted(profiles),  # e.g. ["full", "voice"]
        "digests": file_digests(profiles, root),  # requirement file digests at install time
        "completed_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),  # ISO-8601 UTC
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------------------------------------------
# Environment detection
# ---------------------------------------------------------------------------------------------------------------


def conda_python(prefix: Path, platform_name: str = sys.platform) -> Path:
    """Interpreter inside a conda env folder: python.exe at the env root on Windows, bin/python elsewhere."""
    if platform_name.startswith("win"):
        return prefix / "python.exe"
    return prefix / "bin" / "python"


def venv_python(root: Path = ROOT, platform_name: str = sys.platform) -> Path:
    """Interpreter path of the project's .venv (it may not exist yet)."""
    prefix = root / ".venv"
    if platform_name.startswith("win"):
        return prefix / "Scripts" / "python.exe"
    return prefix / "bin" / "python"


def in_project_env(prefix: str = sys.prefix, root: Path = ROOT) -> bool:
    """True if this script already runs inside conda env "findsee" or the project's .venv."""
    here = Path(prefix).resolve()  # the running interpreter's environment folder
    is_conda_findsee = here.name == ENV_NAME and (here / "conda-meta").is_dir()  # a conda env named findsee
    is_project_venv = here == (root / ".venv").resolve()  # the project's own venv
    return is_conda_findsee or is_project_venv


def find_conda(environ: dict | None = None, which=None, home: Path | None = None) -> str | None:
    """Return a conda executable, or None.

    Order: $CONDA_EXE (set by "conda init" shells), then conda on PATH, then the usual install folders in the
    home directory (Miniconda, Anaconda, Miniforge, Mambaforge), so it also works from a plain terminal.
    """
    environ = os.environ if environ is None else environ  # injectable for tests
    which = which or shutil.which  # resolved now, so tests can replace shutil.which
    candidate = environ.get("CONDA_EXE")  # absolute path of conda's own executable
    if candidate and Path(candidate).exists():
        return candidate
    on_path = which("conda")  # conda.bat / conda.exe on Windows, conda elsewhere
    if on_path:
        return on_path
    home = Path.home() if home is None else home
    for folder in ("miniconda3", "anaconda3", "miniforge3", "mambaforge"):  # default install folder names
        for rel in ("Scripts/conda.exe", "condabin/conda.bat", "bin/conda"):  # Windows first, then POSIX
            path = home / folder / rel
            if path.exists():
                return str(path)
    return None


def conda_env_prefix(conda: str, run=None, name: str = ENV_NAME) -> Path | None:
    """Return the folder of the conda env called ``name`` (default "findsee"), or None if there is none."""
    run = run or subprocess.run  # resolved at call time (tests replace it)
    result = run([conda, "env", "list", "--json"], capture_output=True, text=True, check=False)
    if result.returncode != 0:  # conda itself is broken: say so instead of guessing
        raise SetupError(f"'conda env list' failed (exit {result.returncode}); fix conda or use --env venv")
    try:
        envs = json.loads(result.stdout).get("envs", [])  # absolute env folders
    except ValueError as exc:
        raise SetupError("could not read 'conda env list --json' output; use --env venv") from exc
    for env in envs:
        if Path(env).name == name:  # env folders are named after the environment
            return Path(env)
    return None


class Env:
    """The environment setup will use.

    kind: "current" (this interpreter), "conda" or "venv". python: interpreter path (for a conda env still to be
    created it is filled in after "conda create"). conda: conda executable for kind "conda". create: True if the
    environment must be created first. name: conda environment name (kind "conda" only).
    """

    def __init__(self, kind: str, python: str | None, conda: str | None = None, create: bool = False,
                 name: str = ENV_NAME):
        self.kind = kind  # "current" | "conda" | "venv"
        self.python = python  # absolute interpreter path, or None until a new conda env exists
        self.conda = conda  # conda executable path (kind "conda" only)
        self.create = create  # environment does not exist yet
        self.name = name  # conda environment name (asked at the first setup, then recorded)

    def describe(self) -> str:
        """One ASCII line for the plan."""
        if self.kind == "current":
            return f"this Python environment ({self.python})"
        if self.kind == "conda":
            state = "will be created with Python " + PYTHON_VERSION if self.create else "exists"
            return f"conda env '{self.name}' ({state}; conda: {self.conda})"
        state = "will be created" if self.create else "exists"
        return f"project .venv ({state}; {self.python})"


def choose_env(choice: str, environ: dict | None = None, which=None, run=None,
               prefix: str = sys.prefix, root: Path = ROOT, platform_name: str = sys.platform,
               env_name: str = ENV_NAME) -> Env:
    """Pick the environment for ``--env auto|current|conda|venv`` (see the module docstring for "auto").

    ``env_name`` is the conda environment to use or create (asked at the first setup, default "findsee").
    """
    if choice == "current" or (choice == "auto" and in_project_env(prefix, root)):
        return Env("current", sys.executable)
    if choice in ("auto", "conda"):
        conda = find_conda(environ, which)
        if conda:
            env_prefix = conda_env_prefix(conda, run, env_name)
            if env_prefix is None:
                return Env("conda", None, conda=conda, create=True, name=env_name)
            return Env("conda", str(conda_python(env_prefix, platform_name)), conda=conda, name=env_name)
        if choice == "conda":
            raise SetupError("conda was not found; install Miniconda or use --env venv")
    venv = venv_python(root, platform_name)  # fallback: the project's own .venv
    return Env("venv", str(venv), create=not venv.exists())


# ---------------------------------------------------------------------------------------------------------------
# Install plan
# ---------------------------------------------------------------------------------------------------------------


def pip_steps(python: str, profiles: set[str], platform_name: str = sys.platform) -> list[list[str]]:
    """pip commands (argument lists) installing the profiles into ``python``'s environment, in order."""
    steps: list[list[str]] = []
    pip = [python, "-m", "pip", "install"]  # always pip of the target interpreter, never a global pip
    profiles = normalize(profiles)
    if "demo" in profiles:
        steps.append(pip + ["-r", str(ROOT / "ci" / "runtime.txt")])
    if "full" in profiles:
        steps.append(pip + ["-r", str(ROOT / "requirements.txt")])
        torch = pip + TORCH_PINS
        if not platform_name.startswith("darwin"):  # macOS wheels on PyPI are already CPU/MPS builds
            torch += ["--index-url", TORCH_CPU_INDEX]
        steps.append(torch)
        steps.append(pip + DETECTOR_EXTRAS)
        steps.append(pip + ["--no-deps", ULTRALYTICS_PIN])  # last, see the DETECTOR_EXTRAS note
    if "voice" in profiles:
        steps.append(pip + ["-r", str(ROOT / "requirements-voice.txt")])
    return steps


def create_step(env: Env) -> list[str] | None:
    """Command creating the environment, or None if it exists."""
    if not env.create:
        return None
    if env.kind == "conda":
        # conda-forge only: newer Anaconda/Miniconda installs refuse the default channels in a non-interactive
        # run until their terms of service are accepted; Python itself is all this env needs from conda.
        return [env.conda, "create", "-y", "-n", env.name, "--override-channels", "-c", "conda-forge",
                f"python={PYTHON_VERSION}"]
    if env.kind == "venv":
        return [sys.executable, "-m", "venv", str(ROOT / ".venv")]
    return None


def preflight(env: Env, profiles: set[str], which=None) -> list[str]:
    """Problems that would make setup fail or surprise; raises SetupError for blockers, returns warnings."""
    which = which or shutil.which  # resolved at call time (tests replace it)
    warnings: list[str] = []
    if "full" in normalize(profiles) and not which("git"):  # CLIP is installed from its git repository
        raise SetupError("git is needed to install CLIP for the full version; install Git, or run the light demo "
                         "with: python start.py --mode1 demo")
    if env.kind == "venv" and env.create:
        if sys.version_info[:2] < MIN_VENV_PYTHON:
            raise SetupError(f"Python {sys.version_info[0]}.{sys.version_info[1]} is too old for the .venv; "
                             f"run this script with Python {PYTHON_VERSION}")
        if sys.version_info[:2] != (3, 11):
            warnings.append(f"the .venv will use Python {sys.version_info[0]}.{sys.version_info[1]}; the pinned "
                            f"packages were tested with {PYTHON_VERSION} and may fail to install")
    return warnings


# ---------------------------------------------------------------------------------------------------------------
# Running
# ---------------------------------------------------------------------------------------------------------------


def show(cmd: list[str]) -> str:
    """Printable ASCII form of a command (quotes arguments with spaces)."""
    parts = [f'"{part}"' if " " in part else part for part in cmd]
    return " ".join(parts).encode("ascii", "backslashreplace").decode("ascii")


def shown_path(path: Path) -> str:
    """Path for messages: relative to the project folder when inside it, else absolute (forward slashes)."""
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:  # outside the project (only in tests that point the folder elsewhere)
        return path.as_posix()


def whisper_step(python: str, model_dir: Path | None = None) -> list[str] | None:
    """Command fetching the pinned faster-whisper model into ``model_dir``, or None if its weights are present."""
    model_dir = WHISPER_DIR if model_dir is None else model_dir  # resolved now so tests can pass a temp folder
    if (model_dir / WHISPER_MARKER).is_file():
        return None
    code = ("from huggingface_hub import snapshot_download; "  # huggingface_hub ships with faster-whisper
            f"snapshot_download({WHISPER_REPO!r}, revision={WHISPER_REVISION!r}, "
            f"local_dir={str(model_dir)!r}, token=False)")  # token=False: never send a stored credential
    return [python, "-c", code]


def hf_environment(environ: dict | None = None) -> dict:
    """Copy of the environment with HF_HOME in the project's git-ignored .cache/ (keeps the download local)."""
    env = dict(os.environ if environ is None else environ)
    env["HF_HOME"] = str(ROOT / ".cache" / "huggingface")
    return env


def run_step(cmd: list[str], call=None, env: dict | None = None) -> None:
    """Run one setup command in the project folder; raise SetupError on a non-zero exit.

    ``env`` replaces the child's environment when given (the Whisper download sets HF_HOME); None inherits it.
    """
    call = call or subprocess.call  # resolved at call time (tests replace it)
    print(f"[setup] {show(cmd)}", flush=True)
    code = call(cmd, cwd=str(ROOT)) if env is None else call(cmd, cwd=str(ROOT), env=env)
    if code != 0:
        raise SetupError(f"command failed with exit code {code}: {show(cmd)}")


def verify(python: str, profiles: set[str], call=None) -> None:
    """Import the key packages with the target interpreter; raise SetupError if any import fails."""
    call = call or subprocess.call  # resolved at call time (tests replace it)
    modules: list[str] = []  # ordered, without duplicates
    for profile in sorted(normalize(profiles)):
        for name in VERIFY_IMPORTS[profile]:
            if name not in modules:
                modules.append(name)
    code = "import " + ", ".join(modules)  # one interpreter start for all modules
    print(f"[setup] checking imports: {', '.join(modules)}", flush=True)
    if call([python, "-c", code], cwd=str(ROOT)) != 0:
        raise SetupError("the packages installed but an import failed (see the error above)")


def ask_env_name(default: str = ENV_NAME, assume_yes: bool = False, stdin=None, input_fn=None) -> str:
    """Ask once which conda environment to use; Enter keeps ``default``.

    ``--yes`` or a non-interactive stdin takes the default without asking. An invalid name (see
    ``_ENV_NAME_PATTERN``) or "base" is asked again, at most ``ENV_NAME_TRIES`` times, then SetupError.
    """
    stdin = sys.stdin if stdin is None else stdin
    if assume_yes or not stdin or not stdin.isatty():
        return default
    input_fn = input_fn or input  # injectable for tests
    for _ in range(ENV_NAME_TRIES):
        answer = input_fn(f"[setup] conda environment name (Enter = {default}): ").strip() or default
        if _ENV_NAME_PATTERN.fullmatch(answer) and answer.lower() != "base":
            return answer
        print("[setup] use letters, digits, '_', '.' or '-' (not 'base'), up to 64 characters", flush=True)
    raise SetupError("no valid conda environment name given")


def confirm(question: str, assume_yes: bool, stdin=None) -> bool:
    """Ask a yes/no question once; ``--yes`` answers yes; a non-interactive stdin without ``--yes`` is a no."""
    if assume_yes:
        return True
    stdin = sys.stdin if stdin is None else stdin
    if not stdin or not stdin.isatty():
        print("[setup] not an interactive terminal; rerun with --yes to install without asking", flush=True)
        return False
    answer = input(f"{question} [y/N] ").strip().lower()
    return answer in ("y", "yes")


def setup(env: Env, profiles: set[str], assume_yes: bool, dry_run: bool, call=None,
          run=None) -> str | None:
    """Show the plan, ask, install, verify and record. Return the interpreter path, or None if declined/dry run."""
    profiles = normalize(profiles)
    warnings = preflight(env, profiles)
    creating = create_step(env)
    print("[setup] FindSee setup plan", flush=True)
    print(f"[setup]   environment: {env.describe()}", flush=True)
    print(f"[setup]   profiles: {', '.join(sorted(profiles))}", flush=True)
    if creating:
        print(f"[setup]   1. {show(creating)}", flush=True)
    python_shown = env.python or f"<python of conda env {env.name}>"  # placeholder until the env exists
    for number, step in enumerate(pip_steps(python_shown, profiles), start=2 if creating else 1):
        print(f"[setup]   {number}. {show(step)}", flush=True)
    fetch_whisper = "voice" in profiles and whisper_step(python_shown) is not None  # model not in place yet
    if fetch_whisper:
        print(f"[setup]   then: download {WHISPER_REPO} (about 480 MB, revision {WHISPER_REVISION[:12]}) into "
              f"{shown_path(WHISPER_DIR)}", flush=True)
    if "full" in profiles:
        print("[setup]   The app downloads the Mode 1 weights (about 380 MB) on its first full start.", flush=True)
    if env.kind == "conda" and not env.create:  # the user may not know this env already exists
        print(f"[setup]   note: conda env '{env.name}' already exists; the packages will be installed into it",
              flush=True)
    for warning in warnings:
        print(f"[setup] warning: {warning}", flush=True)
    if dry_run:
        print("[setup] dry run: nothing was changed", flush=True)
        return None
    if not confirm("Install now? This downloads about 2-3 GB for the full version.", assume_yes):
        print("[setup] cancelled; nothing was changed", flush=True)
        return None
    if creating:
        run_step(creating, call)
        if env.kind == "conda":  # the new env's folder is only known now
            env_prefix = conda_env_prefix(env.conda, run, env.name)
            if env_prefix is None:
                raise SetupError(f"conda reported success but env '{env.name}' is missing")
            env.python = str(conda_python(env_prefix))
    for step in pip_steps(env.python, profiles):
        run_step(step, call)
    verify(env.python, profiles, call)
    if "voice" in profiles:
        fetch = whisper_step(env.python)  # re-checked: another run may have fetched it meanwhile
        if fetch:
            run_step(fetch, call, env=hf_environment())
    write_record(env.kind, env.python, profiles, conda_env=env.name if env.kind == "conda" else None)
    print(f"[setup] done; recorded in {RECORD.relative_to(ROOT).as_posix()}", flush=True)
    return env.python


def app_environment(environ: dict | None = None, *, use_cuda: bool = False) -> dict:
    """Prepare only the child process, leaving the launcher's environment and CPU packages alone."""
    env = dict(os.environ if environ is None else environ)
    parts = [str(ROOT / "src"), str(ROOT)]  # findsee package first, then the root (eval/ and ci/ imports)
    # The launcher runs before src is on PYTHONPATH. This helper and findsee.__init__ are stdlib-only.
    if use_cuda:
        from src.findsee.accelerator import local_cuda_pair

        overlay = local_cuda_pair(ROOT)  # Normal installations use the environment's own wheels.
        if overlay is not None:
            parts.append(str(overlay))
    if env.get("PYTHONPATH"):
        parts.append(env["PYTHONPATH"])  # keep what the user already had, after ours
    env["PYTHONPATH"] = os.pathsep.join(parts)
    return env


def launch(python: str, app_args: list[str], call=None) -> int:
    """Run ``python -m findsee.app <app_args>`` in the project folder; return its exit code (130 on Ctrl+C)."""
    call = call or subprocess.call  # resolved at call time (tests replace it)
    cmd = [python, "-m", "findsee.app"] + list(app_args)
    # Give immediate feedback during imports without exposing the interpreter path or forwarded arguments.
    print("[start] Starting FindSee...", flush=True)
    try:
        # Resolve the last forwarded device flag exactly as the app does, including --device=auto.
        device_parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
        device_parser.add_argument("--device", default="auto")  # Match the local app's GPU-first default.
        device_parser.add_argument("--mode1", default="local")  # Keep the model-free demo independent.
        options, _ = device_parser.parse_known_args(app_args)
        use_cuda = options.mode1 == "local" and options.device in ("auto", "cuda")
        return call(cmd, cwd=str(ROOT), env=app_environment(use_cuda=use_cuda))
    except KeyboardInterrupt:  # Ctrl+C stops the app; exit like a shell would
        return 130


def build_parser() -> argparse.ArgumentParser:
    """Launcher options. Unknown options (for example --port) are passed through to the app."""
    parser = argparse.ArgumentParser(
        prog="python start.py",
        description="Set up FindSee on first run, then launch the web app. Options the launcher does not know "
                    "(for example --port 8860 or --mode1 demo) are passed to 'python -m findsee.app'. "
                    "Local mode prefers CUDA automatically. Use --device cpu to force CPU, or --device cuda "
                    "to require GPU detection.",
        allow_abbrev=False,  # never swallow an app option by prefix matching
        # The command word is read by main() before parsing (a positional would swallow app values like 8860).
        usage="python start.py [setup | check] [launcher options] [app options]",
        epilog="Commands (first word only): setup = install, do not launch; check = show the state and the plan, "
               "change nothing.",
    )
    parser.add_argument("--env", choices=("auto", "current", "conda", "venv"), default="auto",
                        help="environment to use (default auto: current project env, else conda, else .venv)")
    parser.add_argument("--demo", action="store_true", help="setup: light demo packages only")
    parser.add_argument("--voice", action="store_true",
                        # The full version installs voice anyway (requested_profiles); --voice only matters for
                        # the app, where it turns a missing model into an error instead of a text-only start.
                        help="require voice (passed to the app as --voice: an error if voice is unavailable); "
                             "the full version installs voice by default, --no-voice skips it")
    parser.add_argument("--yes", "-y", action="store_true", help="install without asking")
    parser.add_argument("--reinstall", action="store_true", help="run setup again even if the record is current")
    parser.add_argument("--dry-run", action="store_true", help="print the setup plan and change nothing")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point: parse, set up if needed, launch. Returns the process exit code."""
    parser = build_parser()
    argv = list(sys.argv[1:] if argv is None else argv)  # copy; the command word is removed below
    command = argv.pop(0) if argv and argv[0] in ("setup", "check") else None  # only as the first word
    args, app_args = parser.parse_known_args(argv)  # app_args: everything for findsee.app, in order
    args.command = command  # None = launch the app (after setup if needed)
    launching = command is None  # "setup" and "check" never start the app
    if launching and args.demo and requested_profiles(app_args) != {"demo"}:
        app_args += ["--mode1", "demo"]  # --demo means the light demo: the app must not expect the detector
    if launching and args.voice:
        app_args.append("--voice")  # the launcher consumed --voice; the app needs it to turn voice on
    profiles = requested_profiles(app_args, demo=args.demo, voice=args.voice)  # what this run needs
    if {"demo", "voice"} <= profiles:  # the app refuses --voice with --mode1 demo; stop before installing
        print("[setup] error: voice needs the full version; drop --demo / --mode1 demo", file=sys.stderr, flush=True)
        return 2
    record = read_record()  # last successful setup, or None
    current = record_is_current(record, profiles, args.env) and not args.reinstall  # can launch directly
    rel_record = RECORD.relative_to(ROOT).as_posix()  # ".cache/findsee-setup.json" for messages
    try:
        if current:
            python = record["python"]  # interpreter of the recorded setup
            if args.command == "check" or args.dry_run:
                conda_env = record.get("conda_env")  # recorded conda env name, if setup used conda
                where = f"conda env '{conda_env}', " if conda_env else ""
                print(f"[check] setup is current ({rel_record}): {where}{python}, "
                      f"profiles {', '.join(record['profiles'])}")
                return 0
        else:
            reuse = (record and args.env == "auto" and not args.reinstall and record.get("python")
                     and Path(record["python"]).exists())  # an earlier setup whose environment still exists
            if reuse:
                # Keep that environment and install the union of the old and new profiles there.
                env = Env(record.get("env", "current"), record["python"],
                          name=record.get("conda_env") or ENV_NAME)  # keep the recorded env name
                profiles = profiles | set(record.get("profiles", []))
            else:
                env = choose_env(args.env)
                planning_only = args.dry_run or args.command == "check"  # never prompt for a plan-only run
                if env.kind == "conda" and not planning_only:
                    # First setup through conda: ask which environment to use (Enter keeps "findsee").
                    name = ask_env_name(env.name, args.yes)
                    if name != env.name:
                        env = choose_env(args.env, env_name=name)  # look up / plan that env instead
            if args.command == "check":
                print(f"[check] setup needed ({rel_record} missing, outdated or not covering this run)")
            python = setup(env, profiles, args.yes, args.dry_run or args.command == "check")
            if python is None:  # dry run, check, or the user said no
                return 0 if (args.dry_run or args.command == "check") else 1
        if not launching:
            return 0
        return launch(python, app_args)
    except SetupError as exc:
        print(f"[setup] error: {exc}", file=sys.stderr, flush=True)
        return 2
    except KeyboardInterrupt:  # Ctrl+C during setup: pip leaves the environment usable; setup reruns next time
        print("[setup] interrupted; run the same command again to finish", file=sys.stderr, flush=True)
        return 130


if __name__ == "__main__":
    sys.exit(main())
