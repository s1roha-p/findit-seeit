"""Check the Part D Gradio entry points without starting a server."""

import asyncio
import os  # Compare the launch-time upload directory with each component's output cache.
from pathlib import Path
import runpy
import socket
from unittest.mock import Mock

import gradio as gr
import pytest

import findsee.app as app
import findsee.app.main as app_main
from findsee.app.controller import AppController, DemoBackend, create_demo_controller
from findsee.config import get_runtime_data_dir


@pytest.fixture
def guarded_build(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Record and block attempts to launch, bind or connect during construction."""
    in_self_pipe = 0
    orig_bind = socket.socket.bind
    orig_connect = socket.socket.connect
    orig_connect_ex = socket.socket.connect_ex
    orig_socketpair = socket.socketpair

    def _wrapped_socketpair(*args: object, **kwargs: object) -> tuple[socket.socket, socket.socket]:
        # Allow stdlib Windows ProactorEventLoop._make_self_pipe() local wakeup socket pairs.
        nonlocal in_self_pipe
        in_self_pipe += 1
        try:
            return orig_socketpair(*args, **kwargs)
        finally:
            in_self_pipe -= 1

    def _guard_socket(orig_fn):
        def _checked(self: socket.socket, *args: object, **kwargs: object) -> object:
            if in_self_pipe > 0:
                return orig_fn(self, *args, **kwargs)
            raise AssertionError("UI construction attempted network I/O")

        return _checked

    # Separate the launch guard from socket checks so a failure shows its source.
    launch = Mock(side_effect=AssertionError("UI construction attempted to launch"))
    monkeypatch.setattr(gr.Blocks, "launch", launch)
    monkeypatch.setattr(socket, "socketpair", _wrapped_socketpair)
    monkeypatch.setattr(socket.socket, "bind", _guard_socket(orig_bind))
    monkeypatch.setattr(socket.socket, "connect", _guard_socket(orig_connect))
    monkeypatch.setattr(socket.socket, "connect_ex", _guard_socket(orig_connect_ex))
    yield launch
    # Close any thread-default event loop created by Gradio safe_get_lock() during construction.
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = None
    if loop is not None and not loop.is_running() and not loop.is_closed():
        loop.close()
        asyncio.set_event_loop(None)


def test_main_public_exports() -> None:
    """Expose the two main-module functions and forward the builder from the package."""
    assert app_main.__all__ == ["build_app", "main"]
    assert app.build_app is app_main.build_app


def test_build_default_app_without_launch(guarded_build: Mock) -> None:
    """Construct the default Gradio Blocks through the public entry point."""
    demo = app_main.build_app()
    assert isinstance(demo, gr.Blocks)
    guarded_build.assert_not_called()


def test_build_with_injected_controller(guarded_build: Mock) -> None:
    """Accept a controller with fake OCR and leave OCR idle during construction."""
    ocr = Mock(return_value="SAMPLE")
    demo = app_main.build_app(controller=create_demo_controller(ocr_fn=ocr))
    assert isinstance(demo, gr.Blocks)
    ocr.assert_not_called()
    guarded_build.assert_not_called()


def test_ocr_library_error_does_not_expose_paths(guarded_build: Mock, caplog) -> None:
    """An unavailable native library returns a status so the busy panel can finish without leaking paths."""
    import numpy as np  # Synthetic pixels only.

    broken = Mock(side_effect=OSError("private/path/shm.dll"))
    demo = app_main.build_app(controller=create_demo_controller(ocr_fn=broken))
    handler, = [event.fn for event in demo.fns.values() if getattr(event.fn, "__name__", "") == "_on_ocr_mode2"]
    frame = np.zeros((50, 50, 3), dtype=np.uint8)
    image, text, status = handler(frame, "cataract", 2, 3, 1, "color_precomp", "bilateral", 1.3)
    assert image is None and text == "" and status
    assert "OSError" in caplog.text and "private" not in caplog.text + status


def test_no_launch_returns_success(guarded_build: Mock) -> None:
    """Build through the CLI's headless path and exit without opening a server."""
    # Keep this construction smoke independent of the optional local weights.
    assert app_main.main(["--mode1", "demo", "--no-launch"]) == 0
    guarded_build.assert_not_called()


@pytest.mark.parametrize("port", ["0", "70000"])
def test_invalid_cli_port_exits_before_build(monkeypatch: pytest.MonkeyPatch, port: str) -> None:
    """Reject both sides of the permitted port interval before any UI work."""
    build = Mock()
    monkeypatch.setattr(app_main, "build_app", build)
    with pytest.raises(SystemExit) as error:
        app_main.main(["--port", port])
    assert isinstance(error.value.code, int) and error.value.code != 0
    build.assert_not_called()


@pytest.mark.parametrize(
    ("argv", "host", "port", "share"),
    [
        ([], "127.0.0.1", 7860, False),  # Loopback and opt-in sharing by default.
        (["--host", "192.0.2.10", "--port", "65535", "--share"], "192.0.2.10", 65535, True),
        (["--port", "1"], "127.0.0.1", 1, False),
    ],
)
def test_cli_passes_host_port_and_share_to_gradio(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, argv: list[str], host: str, port: int, share: bool
) -> None:
    """Observe parsed arguments at the launch boundary without binding a socket."""
    # Keep simulated launches independent of any demo server running on this machine.
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path))
    launch = Mock()
    monkeypatch.setattr(gr.Blocks, "launch", launch)
    # Only the demo backend allows the share case in this argument matrix.
    assert app_main.main(["--mode1", "demo", *argv]) == 0
    # Preserve native container queries. Gradio's selector scoping otherwise drops the phone preview.
    assert "@container findsee" in app_main.PAGE_HEAD and app_main.RESPONSIVE_CSS in app_main.PAGE_HEAD
    launch.assert_called_once_with(server_name=host, server_port=port, share=share, head=app_main.PAGE_HEAD,
                                   app_kwargs={"routes": [app_main._FONT_ROUTE]}, footer_links=[], run_history=False)


def test_sample_file_uses_server_cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Exercise Gradio's image serialization and file route within the CLI launch scope."""
    from fastapi.testclient import TestClient  # In-process HTTP requests need no listening port.
    from PIL import Image  # Confirm the served bytes decode as the original sample dimensions.
    from io import BytesIO  # Decode the HTTP response in memory.

    # Model a pre-existing Gradio temp setting and isolate all test artifacts.
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path))
    previous = tmp_path / "previous"
    monkeypatch.setenv("GRADIO_TEMP_DIR", str(previous))
    served_files: list[Path] = []

    def check_launch(demo: gr.Blocks, **kwargs: object) -> None:
        """Follow the real sample callback through Gradio postprocessing and download."""
        # Client-only focus and playback handlers intentionally have no Python callable.
        sample = next(fn for fn in demo.fns.values() if getattr(fn.fn, "__name__", None) == "_on_load_sample")
        result = asyncio.run(demo.process_api(sample, inputs=[]))
        file_data = result["data"][0]
        image_path = Path(file_data["path"])
        served_files.append(image_path)
        # A successful callback alone cannot reveal a forbidden image download.
        client = TestClient(demo.app)
        with client:
            response = client.get(file_data["url"])
            assert response.status_code == 200, response.text[:200]
            with Image.open(BytesIO(response.content)) as image:
                assert image.size == sample.fn()[0].shape[1::-1]
        assert image_path.is_relative_to(get_runtime_data_dir())
        assert image_path.is_relative_to(Path(os.environ["GRADIO_TEMP_DIR"]))

    monkeypatch.setattr(gr.Blocks, "launch", check_launch)
    # Exercise the built-in sample cache without initializing the local detector.
    assert app_main.main(["--mode1", "demo"]) == 0
    assert len(served_files) == 1 and not served_files[0].exists()
    assert os.environ["GRADIO_TEMP_DIR"] == str(previous)


def test_module_entrypoint_propagates_main_exit_code(monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise the package module entry point with a fake main and no UI work."""
    main = Mock(return_value=23)
    monkeypatch.setattr(app_main, "main", main)
    # run_name models python -m findsee.app without invoking a new process.
    with pytest.raises(SystemExit) as error:
        runpy.run_module("findsee.app", run_name="__main__")
    assert error.value.code == 23
    main.assert_called_once_with()


def test_local_font_route() -> None:
    """Check the actual bundled files and reject unrelated assets without opening a port."""
    from starlette.requests import Request  # Exercise the runtime route with a synthetic ASGI scope.

    def request_file(name: str):
        """Pass a single route parameter as Starlette does after resolving the request."""
        scope = {"type": "http", "path_params": {"name": name}}
        return asyncio.run(app_main._font_asset(Request(scope)))

    for weight in ("Regular", "Bold"):
        name = f"TaipeiSansTCBeta-{weight}.woff2"
        response = request_file(name)
        assert response.media_type == "font/woff2" and response.headers["cache-control"].startswith("public")
        with response.path.open("rb") as font:
            assert font.read(4) == b"wOF2"
        assert f"./findsee-fonts/{name}" in app_main.PAGE_HEAD
    assert "SIL OPEN FONT LICENSE" in request_file("TaipeiSansTC-OFL.txt").path.read_text(encoding="utf-8")
    assert all(request_file(name).status_code == 404 for name in ("header.js", "../main.py", "unknown.woff2"))


def test_source_image_reset_and_sample_load_clear_outputs_without_change_hook(
    guarded_build: Mock,
) -> None:
    """Loading sample or editing/clearing source image clears enhanced preview and OCR box (A-012)."""
    demo = app_main.build_app()
    fns = list(demo.fns.values())

    # Identify the sample-button click and interactive source-image reset callbacks.
    sample_fns = [fn for fn in fns if getattr(fn.fn, "__name__", "") == "_on_load_sample"]
    reset_fns = [fn for fn in fns if getattr(fn.fn, "__name__", "") == "_on_source_image_reset"]
    assert len(sample_fns) == 1
    assert len(reset_fns) == 3

    sample_fn = sample_fns[0]
    assert len(sample_fn.outputs) == 4
    sample_out = sample_fn.fn()
    assert sample_out[0] is not None and sample_out[1] is None and sample_out[2] == ""

    # Confirm interactive events use input/upload/clear (never .change) and include enhanced+OCR outputs.
    triggers = {t[1] for fn in reset_fns for t in fn.targets}
    assert triggers == {"input", "upload", "clear"}
    for fn in reset_fns:
        assert [type(comp).__name__ for comp in fn.outputs] == ["Image", "Textbox", "Textbox"]
        assert fn.fn(None) == (None, "", "")

    # Confirm clicking handoff switches tabs without a .change reset destroying enhanced handoff.
    handoff_fns = [fn for fn in fns if getattr(fn.fn, "__name__", "") == "_on_handoff"]
    assert len(handoff_fns) == 1
    assert not any(
        getattr(comp, "label", "") and "Mode 2" in getattr(comp, "label", "")
        and any(t[1] == "change" for t in fn.targets)
        for fn in fns
        for comp in fn.inputs
    )
    guarded_build.assert_not_called()


def test_privacy_cache_scoping_audio_visibility_and_share_gate(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Scope Gradio cache under data/runtime, hide stub mic, and gate --share on non-stub (A-014)."""
    monkeypatch.setenv("FINDSEE_DATA_DIR", str(tmp_path / "data"))

    stub_demo = app_main.build_app(controller=create_demo_controller())
    assert stub_demo.GRADIO_CACHE == str(get_runtime_data_dir() / "gradio_cache")
    assert not Path(stub_demo.GRADIO_CACHE).exists()  # Construction creates no dirs on disk.
    stub_audio = [comp for comp in stub_demo.blocks.values() if isinstance(comp, gr.Audio)]
    assert len(stub_audio) == 1 and stub_audio[0].visible is False

    real_backend = DemoBackend()
    real_backend.is_stub = False
    real_controller = AppController(backend=real_backend)
    real_demo = app_main.build_app(controller=real_controller)
    real_audio = [comp for comp in real_demo.blocks.values() if isinstance(comp, gr.Audio)]
    assert len(real_audio) == 1 and real_audio[0].visible is True

    # Non-stub backend must reject --share before launching Gradio.
    launch = Mock()
    monkeypatch.setattr(gr.Blocks, "launch", launch)
    with pytest.raises(SystemExit) as share_err:
        app_main.main(["--share"], controller=real_controller)
    assert share_err.value.code != 0
    launch.assert_not_called()

    # Non-stub without --share succeeds cleanly and cleans temporary upload directory on exit.
    assert app_main.main([], controller=real_controller) == 0
    launch.assert_called_once()
    assert not (get_runtime_data_dir() / "gradio_tmp").exists()
