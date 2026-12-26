"""Start-up splash: console logo on every platform, native window closed when ready. No network."""
import importlib.util
import io
import os
import sys
import types

import pytest

from pkscreener import splash


class Tty(io.StringIO):
    def isatty(self):
        return True


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setattr(splash, "_shown", False)
    monkeypatch.setattr(splash, "_closed", False)
    monkeypatch.delenv("PKSCREENER_NO_SPLASH", raising=False)
    monkeypatch.delenv("RUNNER", raising=False)


def test_render_has_logo_and_keeps_the_upi_id_visible():
    text = splash.render("1.2.3", ansi=False)
    assert "\x1b" not in text and "PKScreener@APL" in text and "v1.2.3" in text and "\u2588" in text
    assert "\x1b[" in splash.render("", ansi=True)


def test_shown_once_on_an_interactive_terminal():
    out = Tty()
    assert splash.show("9", stream=out, environ={}) is True
    assert "PKScreener@APL" in out.getvalue()
    assert splash.show("9", stream=out, environ={}) is False       # never twice


@pytest.mark.parametrize("env", [{"PKSCREENER_NO_SPLASH": "1"}, {"RUNNER": "1"}])
def test_silent_when_switched_off_or_in_ci(env):
    out = Tty()
    assert splash.show(stream=out, environ=env) is False and out.getvalue() == ""


def test_silent_when_output_is_redirected():
    out = io.StringIO()                                            # not a tty: a pipe or a file
    assert splash.show(stream=out, environ={}) is False and out.getvalue() == ""


def test_silent_in_worker_processes(monkeypatch):
    monkeypatch.setattr(splash, "_is_main_process", lambda: False)
    out = Tty()
    assert splash.show(stream=out, environ={}) is False and out.getvalue() == ""


def test_ansi_detection_per_platform():
    assert splash._supports_ansi(None, platform="linux", environ={})
    assert not splash._supports_ansi(None, platform="linux", environ={"NO_COLOR": "1"})
    assert splash._supports_ansi(None, platform="win32", environ={"WT_SESSION": "x"})


def test_native_splash_is_closed_once_and_updates_never_raise(monkeypatch):
    calls = []
    fake = types.SimpleNamespace(close=lambda: calls.append("close"), update_text=lambda t: calls.append(t))
    monkeypatch.setitem(sys.modules, "pyi_splash", fake)
    monkeypatch.setenv("_PYI_SPLASH_IPC", "1")
    monkeypatch.setattr(splash, "_closed", False)
    splash.update_text("loading")
    assert splash.close() is True and splash.close() is False
    assert calls == ["loading", "close"]


def test_close_and_update_are_harmless_outside_a_binary(monkeypatch):
    monkeypatch.setitem(sys.modules, "pyi_splash", None)            # import fails, as it does from source
    splash.update_text("x")
    assert splash.close() is False


def _args_module():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "pyi_splash_args.py")
    spec = importlib.util.spec_from_file_location("pyi_splash_args", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_build_flag_only_where_pyinstaller_can_show_it(tmp_path):
    mod = _args_module()
    img = tmp_path / "s.png"
    img.write_bytes(b"x")
    assert mod.splash_arg(platform="win32", has_tk=True, image=str(img)).startswith("--splash=")
    assert mod.splash_arg(platform="linux", has_tk=True, image=str(img)).startswith("--splash=")
    assert mod.splash_arg(platform="darwin", has_tk=True, image=str(img)) == ""    # PyInstaller: no macOS splash
    assert mod.splash_arg(platform="linux", has_tk=False, image=str(img)) == ""    # no Tk: build still works
    assert mod.splash_arg(platform="linux", has_tk=True, image=str(tmp_path / "none.png")) == ""


def test_the_splash_image_exists_and_is_a_reasonable_size():
    from PIL import Image
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "screenshots", "splash.png")
    assert Image.open(path).size == (640, 300)


def test_pyi_splash_is_never_imported_without_the_bootloader_variable(monkeypatch):
    """Importing pyi_splash without _PYI_SPLASH_IPC prints a traceback (seen in Windows --tui child processes)."""
    monkeypatch.delenv("_PYI_SPLASH_IPC", raising=False)
    monkeypatch.setattr(splash, "_closed", False)
    boom = types.SimpleNamespace(close=lambda: (_ for _ in ()).throw(AssertionError("imported")),
                                 update_text=lambda t: (_ for _ in ()).throw(AssertionError("imported")))
    monkeypatch.setitem(sys.modules, "pyi_splash", boom)
    splash.update_text("x")
    assert splash.close() is False
