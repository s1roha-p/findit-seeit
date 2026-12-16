"""Tests for the root launcher ``start.py`` (setup planning, the setup record, environment choice, launching).

Nothing here installs packages or starts the app: every subprocess call is replaced by a fake that records the
command, and the setup record is written to pytest's tmp_path.
"""

import __future__  # Verify the launcher defers type annotations even before handing off to Python 3.11.
import ast  # Check syntax against the oldest supported bootstrap interpreter.
import json  # build fake "conda env list --json" output and read the setup record
import os  # os.pathsep for the PYTHONPATH check
import subprocess  # CompletedProcess for fake conda results
import sys  # sys.executable for the "current" environment
from pathlib import Path  # temporary folders

import pytest

import start  # the launcher module at the project root (pyproject puts "." on sys.path)


# ---------------------------------------------------------------------------------------------------------------
# Profiles
# ---------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("app_args", "expected"),
    [
        ([], {"full", "voice"}),  # plain start = full version with voice (the README default)
        (["--port", "8860"], {"full", "voice"}),
        (["--mode1", "demo"], {"demo"}),  # split form
        (["--mode1=demo", "--port", "8860"], {"demo"}),  # joined form
        (["--mode1", "local"], {"full", "voice"}),
        (["--no-voice"], {"full"}),  # voice left out on request
        (["--voice"], {"full", "voice"}),
        (["--mode1", "demo", "--voice"], {"demo", "voice"}),
    ],
)
def test_requested_profiles_follow_app_arguments(app_args, expected):
    """The app's own --mode1 / --voice options decide which package lists are needed."""
    assert start.requested_profiles(app_args) == expected


def test_full_covers_demo():
    """The full package list contains the demo list, so a full setup satisfies a demo launch, not the reverse."""
    assert start.satisfied({"full"}, {"demo"})
    assert not start.satisfied({"demo"}, {"full"})
    assert not start.satisfied({"full"}, {"full", "voice"})
    assert start.normalize({"demo", "full", "voice"}) == {"full", "voice"}


# ---------------------------------------------------------------------------------------------------------------
# Setup record
# ---------------------------------------------------------------------------------------------------------------


def _fake_root(tmp_path: Path) -> Path:
    """A project folder with the three requirement files (content only matters for the digests)."""
    (tmp_path / "ci").mkdir()
    (tmp_path / "ci" / "runtime.txt").write_text("-c ../requirements.txt\ngradio\n", encoding="utf-8")
    (tmp_path / "requirements.txt").write_text("gradio==6.32.0\n", encoding="utf-8")
    (tmp_path / "requirements-voice.txt").write_text("faster-whisper==1.2.1\n", encoding="utf-8")
    return tmp_path


def test_record_round_trip_and_staleness(tmp_path):
    """A written record is current until a requirement file changes, the python vanishes or more is requested."""
    root = _fake_root(tmp_path)
    python = tmp_path / "python.exe"  # stands in for the environment's interpreter
    python.write_bytes(b"")
    record_path = tmp_path / ".cache" / "findsee-setup.json"
    start.write_record("conda", str(python), {"full"}, path=record_path, root=root)
    record = start.read_record(record_path)
    assert record["profiles"] == ["full"] and record["env"] == "conda"
    assert start.record_is_current(record, {"full"}, "auto", root)
    assert start.record_is_current(record, {"demo"}, "auto", root)  # full covers demo
    assert not start.record_is_current(record, {"full", "voice"}, "auto", root)  # voice not installed yet
    assert not start.record_is_current(record, {"full"}, "venv", root)  # explicit other environment
    (root / "requirements.txt").write_text("gradio==6.33.0\n", encoding="utf-8")  # pins changed
    assert not start.record_is_current(record, {"full"}, "auto", root)
    python.unlink()
    assert not start.record_is_current(record, {"demo"}, "auto", root)


def test_unreadable_record_means_setup(tmp_path):
    """Missing or broken JSON is treated as "never set up", not as an error."""
    assert start.read_record(tmp_path / "missing.json") is None
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    assert start.read_record(broken) is None
    assert not start.record_is_current(None, {"demo"}, "auto")


# ---------------------------------------------------------------------------------------------------------------
# Environment choice
# ---------------------------------------------------------------------------------------------------------------


def _conda_list(envs):
    """Fake subprocess.run returning "conda env list --json" output with these env folders."""

    def run(cmd, **kwargs):
        assert cmd[1:] == ["env", "list", "--json"]
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps({"envs": envs}), stderr="")

    return run


def test_find_conda_order(tmp_path):
    """$CONDA_EXE wins, then PATH, then a default install folder in the home directory, else None."""
    exe = tmp_path / "conda.exe"
    exe.write_bytes(b"")
    assert start.find_conda({"CONDA_EXE": str(exe)}, which=lambda _: "other", home=tmp_path) == str(exe)
    assert start.find_conda({}, which=lambda _: "/usr/bin/conda", home=tmp_path) == "/usr/bin/conda"
    home_conda = tmp_path / "miniconda3" / "Scripts" / "conda.exe"
    home_conda.parent.mkdir(parents=True)
    home_conda.write_bytes(b"")
    assert start.find_conda({}, which=lambda _: None, home=tmp_path) == str(home_conda)
    assert start.find_conda({}, which=lambda _: None, home=tmp_path / "empty") is None


def test_choose_env_prefers_existing_conda_env(tmp_path):
    """Outside the project env, conda with an existing "findsee" env uses that env's interpreter."""
    env_dir = tmp_path / "envs" / "findsee"
    env = start.choose_env("auto", environ={}, which=lambda _: "conda", run=_conda_list([str(env_dir)]),
                           prefix=str(tmp_path / "base"), root=tmp_path, platform_name="win32")
    assert env.kind == "conda" and not env.create
    assert env.python == str(env_dir / "python.exe")


def test_choose_env_creates_conda_env_when_missing(tmp_path):
    """Conda without a "findsee" env plans "conda create" from conda-forge with Python 3.11."""
    env = start.choose_env("auto", environ={}, which=lambda _: "conda", run=_conda_list([str(tmp_path / "x")]),
                           prefix=str(tmp_path / "base"), root=tmp_path)
    assert env.kind == "conda" and env.create and env.python is None
    step = start.create_step(env)
    assert step[:5] == ["conda", "create", "-y", "-n", "findsee"]
    assert "conda-forge" in step and "python=3.11" in step


def test_choose_env_falls_back_to_venv_without_conda(tmp_path, monkeypatch):
    """No conda anywhere: the project's .venv (created with the running Python)."""
    monkeypatch.setattr(start.Path, "home", staticmethod(lambda: tmp_path / "nohome"))
    env = start.choose_env("auto", environ={}, which=lambda _: None, prefix=str(tmp_path / "sys"), root=tmp_path,
                           platform_name="linux")
    assert env.kind == "venv" and env.create
    assert env.python == str(tmp_path / ".venv" / "bin" / "python")


def test_choose_env_uses_running_project_env(tmp_path):
    """Already inside conda env "findsee" (has conda-meta): install into this interpreter, no conda calls."""
    prefix = tmp_path / "envs" / "findsee"
    (prefix / "conda-meta").mkdir(parents=True)

    def no_run(*args, **kwargs):  # conda must not be asked
        raise AssertionError("conda should not run")

    env = start.choose_env("auto", environ={}, which=lambda _: "conda", run=no_run, prefix=str(prefix), root=tmp_path)
    assert env.kind == "current" and env.python == sys.executable


def test_explicit_conda_without_conda_is_an_error(tmp_path, monkeypatch):
    """--env conda on a machine without conda stops with an instruction instead of silently using a venv."""
    monkeypatch.setattr(start.Path, "home", staticmethod(lambda: tmp_path))
    with pytest.raises(start.SetupError):
        start.choose_env("conda", environ={}, which=lambda _: None, prefix=str(tmp_path / "sys"), root=tmp_path)


# ---------------------------------------------------------------------------------------------------------------
# Install plan
# ---------------------------------------------------------------------------------------------------------------


def test_pip_steps_full_windows_uses_cpu_index_and_ultralytics_last():
    """Full = requirements.txt, CPU torch, detector extras, then ultralytics --no-deps (one cv2 source)."""
    steps = start.pip_steps("py", {"full"}, platform_name="win32")
    assert all(step[:4] == ["py", "-m", "pip", "install"] for step in steps)
    assert steps[0][-1].endswith("requirements.txt")
    assert "torch==2.15.0" in steps[1] and start.TORCH_CPU_INDEX in steps[1]
    assert any("CLIP.git" in part for part in steps[2])
    assert steps[-1][-2:] == ["--no-deps", "ultralytics==8.4.235"]


def test_pip_steps_macos_demo_and_voice():
    """macOS takes torch from PyPI; demo installs only ci/runtime.txt; voice adds requirements-voice.txt."""
    full = start.pip_steps("py", {"full"}, platform_name="darwin")
    assert start.TORCH_CPU_INDEX not in full[1]
    demo = start.pip_steps("py", {"demo", "voice"}, platform_name="win32")
    assert len(demo) == 2
    assert demo[0][-1].endswith("runtime.txt") and demo[1][-1].endswith("requirements-voice.txt")


def test_preflight_needs_git_for_full():
    """CLIP comes from a git URL, so the full version without git stops before anything is installed."""
    env = start.Env("current", sys.executable)
    with pytest.raises(start.SetupError):
        start.preflight(env, {"full"}, which=lambda _: None)
    assert start.preflight(env, {"demo"}, which=lambda _: None) == []


# ---------------------------------------------------------------------------------------------------------------
# main(): dry run, refusal without a terminal, launching
# ---------------------------------------------------------------------------------------------------------------


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    """Point the record at tmp_path and make the running interpreter the chosen environment."""
    monkeypatch.setattr(start, "RECORD", start.ROOT / ".cache" / "test-findsee-setup-ignored.json")
    monkeypatch.setattr(start, "read_record", lambda path=None: None)  # never set up
    # **kw: main() may pass env_name= when it re-plans a conda env after the name prompt.
    monkeypatch.setattr(start, "choose_env", lambda choice, **kw: start.Env("current", sys.executable))
    monkeypatch.setattr(start.shutil, "which", lambda name: "git")  # preflight passes
    calls = []  # every command a fake subprocess.call received

    def fake_call(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return 0

    monkeypatch.setattr(start.subprocess, "call", fake_call)
    return calls


def test_dry_run_changes_nothing(isolated, capsys):
    """--dry-run prints the plan and runs no command."""
    assert start.main(["--dry-run", "--port", "8860"]) == 0
    out = capsys.readouterr().out
    assert "setup plan" in out and "dry run" in out and "torch==2.15.0" in out
    assert isolated == []


def test_check_changes_nothing(isolated, capsys):
    """The check command reports and plans without running anything."""
    assert start.main(["check"]) == 0
    assert "setup needed" in capsys.readouterr().out
    assert isolated == []


def test_non_interactive_without_yes_refuses(isolated, monkeypatch, capsys):
    """A run without a terminal never installs unless --yes is given."""
    monkeypatch.setattr(start.sys, "stdin", None)
    assert start.main(["--port", "8860"]) == 1
    assert "--yes" in capsys.readouterr().out
    assert isolated == []


def test_yes_installs_verifies_records_and_launches(isolated, monkeypatch):
    """--yes: pip steps, import check, record, then python -m findsee.app with the pass-through arguments."""
    written = []
    monkeypatch.setattr(start, "write_record", lambda *args, **kwargs: written.append(args))
    assert start.main(["--yes", "--mode1", "demo", "--port", "8860"]) == 0
    commands = [cmd for cmd, _ in isolated]
    assert commands[0][1:4] == ["-m", "pip", "install"] and commands[0][-1].endswith("runtime.txt")
    assert commands[1][1] == "-c" and "gradio" in commands[1][2]  # import check
    assert commands[-1][1:] == ["-m", "findsee.app", "--mode1", "demo", "--port", "8860"]
    assert written and written[0][2] == {"demo"}
    env = isolated[-1][1]["env"]
    assert env["PYTHONPATH"].split(os.pathsep)[:2] == [str(start.ROOT / "src"), str(start.ROOT)]


def test_demo_flag_is_forwarded(isolated, monkeypatch):
    """--demo becomes --mode1 demo for the app, since the launcher consumed it."""
    monkeypatch.setattr(start, "write_record", lambda *args, **kwargs: None)
    assert start.main(["--yes", "--demo", "--port", "8860"]) == 0
    assert isolated[-1][0][3:] == ["--port", "8860", "--mode1", "demo"]


def test_voice_installs_fetches_model_and_is_forwarded(isolated, monkeypatch, tmp_path):
    """--voice: full + voice packages, the pinned Whisper download with HF_HOME in .cache/, then --voice to the app."""
    monkeypatch.setattr(start, "write_record", lambda *args, **kwargs: None)
    monkeypatch.setattr(start, "WHISPER_DIR", tmp_path / "faster-whisper-small")  # empty: download needed
    assert start.main(["--yes", "--voice", "--port", "8860"]) == 0
    commands = [cmd for cmd, _ in isolated]
    assert any(cmd[-1].endswith("requirements-voice.txt") for cmd in commands)
    fetch = [(cmd, kw) for cmd, kw in isolated if cmd[1] == "-c" and "snapshot_download" in cmd[2]]
    assert len(fetch) == 1 and start.WHISPER_REVISION in fetch[0][0][2] and "token=False" in fetch[0][0][2]
    assert fetch[0][1]["env"]["HF_HOME"].endswith("huggingface")
    assert isolated[-1][0][3:] == ["--port", "8860", "--voice"]


def test_whisper_step_skips_present_model(tmp_path):
    """No download when model.bin is already in the target folder."""
    (tmp_path / "model.bin").write_bytes(b"")
    assert start.whisper_step("py", tmp_path) is None
    assert start.whisper_step("py", tmp_path / "missing")[1] == "-c"


def test_voice_with_demo_is_refused_before_installing(isolated, capsys):
    """The app refuses --voice with --mode1 demo, so the launcher stops first (exit 2, nothing run)."""
    assert start.main(["--yes", "--demo", "--voice"]) == 2
    assert "full version" in capsys.readouterr().err
    assert isolated == []


def test_setup_command_does_not_launch(isolated, monkeypatch):
    """"setup" installs and records but never starts the app."""
    monkeypatch.setattr(start, "write_record", lambda *args, **kwargs: None)
    assert start.main(["setup", "--yes", "--demo"]) == 0
    assert all("findsee.app" not in cmd for cmd, _ in isolated)


@pytest.mark.parametrize("relative", ["start.py", "src/findsee/__init__.py", "src/findsee/accelerator.py"])
def test_launch_imports_defer_annotations_on_python38(relative):
    """The default device path imports both source modules before selecting the app interpreter."""
    # Parsing alone accepts expressions like Path | None, which fail when evaluated on Python 3.8.
    source = (Path(start.__file__).parent / relative).read_text(encoding="utf-8")
    tree = ast.parse(source, filename=relative, feature_version=(3, 8))
    code = compile(tree, relative, "exec", dont_inherit=True)
    assert code.co_flags & __future__.annotations.compiler_flag


@pytest.mark.parametrize("flags,enabled", [
    ([], True), (["--device", "cuda"], True), (["--device=auto"], True),
    (["--device=cpu"], False), (["--mode1", "demo"], False),
    (["--device=cuda", "--device", "cpu"], False),
])
def test_local_cuda_pair_is_automatic_and_child_only(tmp_path, monkeypatch, flags, enabled):
    """Prefer a complete local torch pair unless the last flag forces CPU or the app uses demo mode."""
    monkeypatch.setattr(start, "ROOT", tmp_path)
    monkeypatch.setenv("PYTHONPATH", "inherited")
    overlay = tmp_path / ".cache" / "findsee-cu130"
    for package in ("torch", "torchvision"):
        (overlay / package).mkdir(parents=True)
        (overlay / package / "__init__.py").touch()
        if package == "torch":
            assert str(overlay) not in start.app_environment(use_cuda=True)["PYTHONPATH"]

    def check_child(cmd, *, cwd, env):
        """Capture the launch contract without starting Python or installing packages."""
        assert cmd == ["python", "-m", "findsee.app", *flags] and cwd == str(tmp_path)
        paths = env["PYTHONPATH"].split(os.pathsep)
        assert paths[2:] == ([str(overlay), "inherited"] if enabled else ["inherited"])
        return 0

    assert start.launch("python", flags, call=check_child) == 0
    assert os.environ["PYTHONPATH"] == "inherited"


def test_direct_cli_cuda_pair_is_optional_and_idempotent(tmp_path, monkeypatch):
    """A direct module can use the same pair without adding duplicate paths or importing torch."""
    from findsee import accelerator  # Real discovery with a temporary source tree and mock wheels.

    monkeypatch.setattr(accelerator, "__file__", str(tmp_path / "src" / "findsee" / "accelerator.py"))
    monkeypatch.setattr(accelerator.sys, "path", ["entry", "packages"])  # Isolate any process-wide edits.
    (tmp_path / "start.py").touch()
    overlay = tmp_path / ".cache" / "findsee-cu130"
    for package in ("torch", "torchvision"):
        accelerator.enable_local_cuda("auto")  # Missing and partial installations preserve the CPU path.
        assert accelerator.sys.path == ["entry", "packages"]
        (overlay / package).mkdir(parents=True)
        (overlay / package / "__init__.py").touch()
    accelerator.enable_local_cuda("cpu")
    assert accelerator.sys.path == ["entry", "packages"]
    accelerator.enable_local_cuda("auto")
    accelerator.enable_local_cuda("cuda")
    assert accelerator.sys.path == ["entry", str(overlay), "packages"]


def test_current_record_launches_directly(tmp_path, monkeypatch, capsys):
    """With a current record the app starts at once with the recorded interpreter, no setup."""
    python = tmp_path / "python.exe"
    python.write_bytes(b"")
    record = {"python": str(python), "profiles": ["full"], "env": "conda"}
    monkeypatch.setattr(start, "read_record", lambda path=None: record)
    monkeypatch.setattr(start, "record_is_current", lambda *args: True)
    calls = []
    monkeypatch.setattr(start.subprocess, "call", lambda cmd, **kw: calls.append(cmd) or 0)
    assert start.main(["--port", "8860"]) == 0
    assert calls == [[str(python), "-m", "findsee.app", "--port", "8860"]]
    # The command still reaches the subprocess, but a shared terminal reveals no path or arguments.
    assert capsys.readouterr().out == "[start] Starting FindSee...\n"


def test_failed_step_stops_with_exit_2(isolated, monkeypatch, capsys):
    """A failing pip command stops setup (no record, no launch) with exit code 2 and the command shown."""
    monkeypatch.setattr(start.subprocess, "call", lambda cmd, **kw: 1)
    assert start.main(["--yes", "--mode1", "demo"]) == 2
    assert "command failed" in capsys.readouterr().err


# ---------------------------------------------------------------------------------------------------------------
# Conda environment name: asked at the first setup, then recorded
# ---------------------------------------------------------------------------------------------------------------


class _Tty:
    """Stand-in stdin that reports an interactive terminal (the prompt only runs on one)."""

    def isatty(self):
        """Always interactive."""
        return True


def test_ask_env_name_default_custom_and_retry(capsys):
    """Enter keeps the default; a typed name is used; invalid names and "base" are asked again."""
    answers = iter(["", "my-env", "bad name", "base", "ok_env"])  # consumed one per prompt, in order

    def ask(prompt):
        """Fake input(): next scripted answer."""
        return next(answers)

    assert start.ask_env_name("findsee", stdin=_Tty(), input_fn=ask) == "findsee"  # Enter
    assert start.ask_env_name("findsee", stdin=_Tty(), input_fn=ask) == "my-env"
    assert start.ask_env_name("findsee", stdin=_Tty(), input_fn=ask) == "ok_env"  # after two rejections
    assert "not 'base'" in capsys.readouterr().out


def test_ask_env_name_gives_up_and_skips_without_terminal():
    """Three invalid answers stop setup; --yes or no terminal takes the default without asking."""
    with pytest.raises(start.SetupError):
        start.ask_env_name("findsee", stdin=_Tty(), input_fn=lambda prompt: "-bad")

    def never(prompt):
        """Fails the test if the prompt is shown."""
        pytest.fail("must not prompt")

    assert start.ask_env_name("findsee", assume_yes=True, stdin=_Tty(), input_fn=never) == "findsee"
    assert start.ask_env_name("findsee", stdin=None, input_fn=never) == "findsee"


def test_custom_env_name_is_looked_up_and_created(tmp_path):
    """choose_env finds the env by the chosen name, and conda create uses that name."""
    envs = [str(tmp_path / "envs" / "findsee"), str(tmp_path / "envs" / "fs2")]  # fake conda env folders
    found = start.choose_env("auto", environ={}, which=lambda _: "conda", run=_conda_list(envs),
                             prefix=str(tmp_path / "base"), root=tmp_path, platform_name="linux", env_name="fs2")
    assert found.name == "fs2" and not found.create
    assert found.python == str(tmp_path / "envs" / "fs2" / "bin" / "python")
    new = start.choose_env("auto", environ={}, which=lambda _: "conda", run=_conda_list([]),
                           prefix=str(tmp_path / "base"), root=tmp_path, env_name="other")
    assert new.create and start.create_step(new)[:5] == ["conda", "create", "-y", "-n", "other"]


def test_first_conda_setup_asks_name_and_records_it(isolated, monkeypatch, capsys):
    """A first conda setup asks the name, plans that env, notes an existing env, and records the name."""
    seen = []  # env names choose_env was asked for, in call order

    def fake_choose(choice, **kw):
        """An existing conda env with the requested name, using this interpreter."""
        name = kw.get("env_name", "findsee")
        seen.append(name)
        return start.Env("conda", sys.executable, conda="conda", name=name)

    recorded = {}  # keyword arguments write_record received
    monkeypatch.setattr(start, "choose_env", fake_choose)
    monkeypatch.setattr(start, "ask_env_name", lambda default, assume_yes: "team-fs")
    monkeypatch.setattr(start, "write_record", lambda *args, **kw: recorded.update(kw))
    assert start.main(["--yes", "--mode1", "demo"]) == 0
    assert seen == ["findsee", "team-fs"]
    assert recorded["conda_env"] == "team-fs"
    assert "conda env 'team-fs' already exists" in capsys.readouterr().out


def test_record_keeps_conda_env_name(tmp_path):
    """write_record stores the name; read_record returns it for later runs."""
    root = _fake_root(tmp_path)
    record_path = tmp_path / "rec.json"
    start.write_record("conda", "py", {"demo"}, path=record_path, root=root, conda_env="team-fs")
    assert start.read_record(record_path)["conda_env"] == "team-fs"


def test_plan_only_runs_never_prompt(isolated, monkeypatch):
    """check and --dry-run plan with the default name and never ask."""
    monkeypatch.setattr(start, "choose_env",
                        lambda choice, **kw: start.Env("conda", None, conda="conda", create=True))
    monkeypatch.setattr(start, "ask_env_name", lambda *a, **k: pytest.fail("must not prompt"))
    assert start.main(["check"]) == 0
    assert start.main(["--dry-run"]) == 0
