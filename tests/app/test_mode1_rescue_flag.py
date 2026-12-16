"""The web app's ``--mode1-rescue`` option reaches the detector (user decision 2026-12-12: on by default).

No model is loaded: ``Detector`` is replaced by a Mock (as in ``test_upload_modes.py``) and
``Detector(rescue=True)`` is checked separately with a fake CLIP classifier.
"""

from pathlib import Path  # tmp_path type.
from unittest.mock import Mock  # Detector stand-in.

import gradio as gr  # Block launches.
import numpy as np  # Fake model output arrays.
import pytest  # Fixtures and parametrization.
from types import SimpleNamespace  # Fake ultralytics result objects.

import findsee.app.main as app_main  # CLI under test.
from findsee.mode1 import detect  # Detector, ClipRescue and the CLIP loader seam.


@pytest.fixture
def detector(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Mock:
    """Isolate runtime storage, forbid launches and intercept the detector constructor."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path))  # Never touch real sightings.
    monkeypatch.setattr(gr.Blocks, "launch", pytest.fail)  # --no-launch must not start a server.
    factory = Mock()  # Records constructor keyword arguments.
    factory.return_value.device = "cuda"  # Deterministic successful probe for the startup summary.
    factory.return_value.device_reason = None
    monkeypatch.setattr(detect, "Detector", factory)
    return factory


def test_voice_preserves_detector(detector: Mock, monkeypatch: pytest.MonkeyPatch) -> None:
    """The main CLI mounts the real speech backend with the configured detector, without inference."""
    from findsee.voice.backend import VoiceBackend  # Real type, no model import at construction.

    builder = Mock()  # Inspect the controller passed to the UI without opening a browser.
    monkeypatch.setattr(app_main, "build_app", builder)
    monkeypatch.setattr(app_main, "_voice_unavailable_reason", lambda: None)  # ASR package and model "present"
    assert app_main.main(["--voice", "--no-launch"]) == 0
    backend = builder.call_args.kwargs["controller"].backend
    assert isinstance(backend, VoiceBackend)
    assert backend._detector is detector.return_value  # Reuse the detector already checked at startup.
    assert backend.vision_model is None


@pytest.mark.parametrize("requested,auxiliary", [("cpu", "cpu"), ("cuda", "auto"), ("auto", "auto")])
def test_device_policy_reaches_local_engines(detector: Mock, monkeypatch, requested, auxiliary) -> None:
    """CUDA may be available to torch while the independent OCR or speech engine is CPU-only."""
    builder = Mock()
    monkeypatch.setattr(app_main, "build_app", builder)
    monkeypatch.setattr(app_main, "_voice_unavailable_reason", lambda: None)
    assert app_main.main(["--voice", "--device", requested, "--no-launch"]) == 0
    controller = builder.call_args.kwargs["controller"]
    assert detector.call_args.kwargs["device"] == requested
    assert controller.backend.device == auxiliary and controller._ocr_device == auxiliary


def test_cuda_failure_is_actionable(detector: Mock, capsys) -> None:
    """A strict request stops before opening the app and keeps the safe recovery hint."""
    detector.side_effect = detect.CudaUnavailableError("CUDA unavailable. Try auto or cpu.")
    with pytest.raises(SystemExit) as error:
        app_main.main(["--device=cuda", "--no-launch"])
    assert error.value.code == 2 and "Try auto or cpu" in capsys.readouterr().err


def test_browser_gpu_does_not_open_camera(monkeypatch, tmp_path) -> None:
    """The camera CLI can preload a detector for browser uploads without capturing a single frame."""
    import findsee.mode1.__main__ as cli

    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path))
    factory, launch = Mock(), Mock(return_value=0)
    monkeypatch.setattr(cli, "Detector", factory)
    monkeypatch.setattr(cli, "launch_app", launch)
    monkeypatch.setattr(cli.LocalBackend, "capture_once", lambda *args: pytest.fail("camera opened"))
    assert cli.main(["--device", "cuda"]) == 0
    factory.assert_called_once_with(device="cuda")
    assert launch.call_args.kwargs["controller"].backend._detector is factory.return_value


@pytest.mark.parametrize("flags", [[], ["--voice"], ["--device", "cpu"]])
def test_browser_detector_waits_for_first_frame(flags, monkeypatch, tmp_path) -> None:
    """A browser-only launch defers GPU probing until first use and shares the detector thereafter."""
    import findsee.mode1.__main__ as cli
    import findsee.mode1.backend as backend

    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path))
    factory, launch = Mock(), Mock(return_value=0)  # No real camera, browser or weights needed.
    factory.return_value.detect.return_value = []
    monkeypatch.setattr(cli, "Detector", factory)
    monkeypatch.setattr(backend, "Detector", factory)
    monkeypatch.setattr(cli, "launch_app", launch)
    assert cli.main(flags) == 0
    factory.assert_not_called()
    controller = launch.call_args.kwargs["controller"]
    expected = "cpu" if "cpu" in flags else "auto"
    assert controller._ocr_device == expected
    if "--voice" in flags:
        assert controller.backend.device == expected
    for _ in range(2):  # Confirm subsequent frames do not reload the model.
        controller.backend.preview_frame(np.zeros((64, 64, 3), dtype=np.uint8))
    factory.assert_called_once_with(device=expected)


def test_voice_is_default_when_available(detector: Mock, monkeypatch: pytest.MonkeyPatch, caplog) -> None:
    """No flag: voice turns on when available and shares a single log record with detector settings."""
    from findsee.voice.backend import VoiceBackend

    builder = Mock()  # Captures the controller instead of building the UI.
    monkeypatch.setattr(app_main, "build_app", builder)
    monkeypatch.setattr(app_main, "_voice_unavailable_reason", lambda: None)
    assert app_main.main(["--no-launch"]) == 0
    controller = builder.call_args.kwargs["controller"]
    assert isinstance(controller.backend, VoiceBackend)
    assert detector.call_args.kwargs["device"] == controller.backend.device == controller._ocr_device == "auto"
    # Ignore third-party library messages when checking the complete startup record.
    assert [record.message for record in caplog.records if record.name == app_main.__name__] == [
        "Mode 1 requested=local effective=local | YOLO-World=small ranking=fused prompts=synonyms "
        "CLIP-rescue=on device=auto->cuda | Voice requested=auto effective=on"
    ]


def test_default_voice_falls_back_with_reason(detector: Mock, monkeypatch: pytest.MonkeyPatch, caplog) -> None:
    """No flag and no ASR model: the text-only backend starts and logs the reason."""
    from findsee.voice.backend import VoiceBackend

    builder = Mock()
    monkeypatch.setattr(app_main, "build_app", builder)
    monkeypatch.setattr(app_main, "_voice_unavailable_reason", lambda: "Whisper model missing")
    assert app_main.main(["--no-launch"]) == 0
    assert not isinstance(builder.call_args.kwargs["controller"].backend, VoiceBackend)
    assert "Voice requested=auto effective=off (Whisper model missing)" in caplog.text


def test_demo_summary_skips_detector_settings(detector: Mock, caplog) -> None:
    """Offline demo reports its own backend and voice fallback without suggesting a model loaded."""
    assert app_main.main(["--mode1", "demo", "--no-launch"]) == 0
    detector.assert_not_called()  # Demo stays offline even when the default local options are present.
    assert "Mode 1 requested=demo effective=demo | Voice requested=auto effective=off (offline demo)" in caplog.messages


def test_missing_weights_hide_paths(detector: Mock, capsys) -> None:
    """A handled startup failure preserves the cause and offline hint without exposing a private path."""
    detector.side_effect = FileNotFoundError("private-folder/model.pt")  # Synthetic path only.
    with pytest.raises(SystemExit) as error:
        app_main.main(["--no-launch"])
    stderr = capsys.readouterr().err  # argparse reports usage errors to stderr.
    assert error.value.code == 2 and "FileNotFoundError" in stderr and "--mode1 demo" in stderr
    assert "private-folder" not in stderr and "Traceback" not in stderr


def test_forced_voice_without_model_is_an_error(detector: Mock, monkeypatch: pytest.MonkeyPatch) -> None:
    """--voice never silently degrades: a missing ASR piece stops startup with exit code 2."""
    monkeypatch.setattr(app_main, "_voice_unavailable_reason", lambda: "faster-whisper not installed")
    with pytest.raises(SystemExit) as error:
        app_main.main(["--voice", "--no-launch"])
    assert error.value.code == 2


@pytest.mark.parametrize("options", [["--no-voice"], ["--host", "0.0.0.0"]])
def test_no_voice_and_public_host_stay_text_only(detector: Mock, monkeypatch: pytest.MonkeyPatch,
                                                  options: list[str]) -> None:
    """--no-voice, or a non-loopback host without --voice, starts the text-only backend (no error)."""
    from findsee.voice.backend import VoiceBackend

    builder = Mock()
    monkeypatch.setattr(app_main, "build_app", builder)
    monkeypatch.setattr(app_main, "_voice_unavailable_reason", lambda: None)  # would be available otherwise
    assert app_main.main(["--no-launch", *options]) == 0
    assert not isinstance(builder.call_args.kwargs["controller"].backend, VoiceBackend)


@pytest.mark.parametrize("options", [["--mode1", "demo"], ["--share"], ["--host", "0.0.0.0"]])
def test_voice_is_local_only(detector: Mock, options: list[str]) -> None:
    """Refuse incompatible speech options before any detector download or database access."""
    with pytest.raises(SystemExit) as error:
        app_main.main(["--voice", "--no-launch", *options])
    assert error.value.code == 2
    detector.assert_not_called()


@pytest.mark.parametrize("argv, expected", [([], True), (["--mode1-rescue", "on"], True),
                                            (["--mode1-rescue", "off"], False)])
def test_rescue_option_reaches_detector(detector: Mock, caplog, argv: list[str], expected: bool) -> None:
    """Default and explicit values are passed as Detector(rescue=...) and logged as the effective option."""
    assert app_main.main(["--no-launch", *argv]) == 0
    kwargs = detector.call_args.kwargs  # Keyword arguments of the single construction.
    assert kwargs["rescue"] is expected and kwargs["download_weights"] is True
    assert f"CLIP-rescue={'on' if expected else 'off'}" in caplog.text


@pytest.mark.parametrize("argv, fused", [
    ([], True), (["--mode1-ranking", "standard"], False),
    (["--mode1-rescue", "off"], False), (["--mode1-ranking", "fused"], True),
])
def test_local_ranking_default_and_overrides(detector: Mock, caplog, argv: list[str], fused: bool) -> None:
    """Keep the temporary Small Fused default reversible and preserve detector-only commands."""
    assert app_main.main(["--no-launch", *argv]) == 0
    options = detector.call_args.kwargs
    assert options["medium"] is False and options["fused"] is fused
    assert f"ranking={'fused' if fused else 'standard'}" in caplog.text


def test_detector_rescue_true_builds_clip_rescue(monkeypatch: pytest.MonkeyPatch) -> None:
    """rescue=True builds a ClipRescue over the detector's items; False and None leave it off."""
    # Accept the resolved backend in the same position as the actual classifier factory.
    monkeypatch.setattr(detect, "_clip_classifier",
                        lambda prompts, device="cpu": (lambda crop: np.ones(len(prompts)) / len(prompts)))
    model = Mock()  # Injected model: no weights read.
    model.predict.return_value = [SimpleNamespace(boxes=SimpleNamespace(
        xyxy=np.zeros((0, 4)), conf=np.zeros(0), cls=np.zeros(0)))]
    built = detect.Detector(model=model, rescue=True)
    # Standalone and evaluation callers must continue to opt in explicitly.
    assert not built.fused and not detect.Detector(model=model).fused
    assert isinstance(built.rescue, detect.ClipRescue) and built.rescue.items == built.items
    assert detect.Detector(model=model, rescue=False).rescue is None
    assert detect.Detector(model=model).rescue is None


@pytest.mark.parametrize("argv, synonyms", [
    ([], True), (["--mode1-prompts", "synonyms"], True), (["--mode1-prompts", "single"], False),
    (["--mode1-rescue", "off"], False), (["--mode1-ranking", "standard"], False),
])
def test_prompt_option_reaches_detector(detector: Mock, caplog, argv: list[str], synonyms: bool) -> None:
    """Synonyms are the fused default, single prompts remain available, and standard ranking never uses them."""
    assert app_main.main(["--no-launch", *argv]) == 0
    assert detector.call_args.kwargs["synonyms"] is synonyms
    assert f"prompts={'synonyms' if synonyms else 'single'}" in caplog.text


def test_synonym_prompts_require_fused_ranking(detector: Mock) -> None:
    """Standard ranking has no synonym prompts: an explicit conflict is a usage error before any loading."""
    with pytest.raises(SystemExit):
        app_main.main(["--no-launch", "--mode1-ranking", "standard", "--mode1-prompts", "synonyms"])
    detector.assert_not_called()
