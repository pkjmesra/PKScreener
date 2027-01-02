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


@pytest.fixture
def banner_on(monkeypatch):
    """The banner is off unless ``showBanner`` is on; these tests are about the banner itself."""
    monkeypatch.setattr(splash, "_bannerEnabled", lambda: True)


def test_render_has_logo_and_keeps_the_upi_id_visible(banner_on):
    text = splash.render("1.2.3", ansi=False)
    assert "\x1b" not in text and "PKScreener@APL" in text and "v1.2.3" in text and "\u2588" in text
    assert "\x1b[" in splash.render("", ansi=True)


def test_banner_hidden_by_default_renders_nothing(monkeypatch):
    monkeypatch.setattr(splash, "_bannerEnabled", lambda: False)
    assert splash.render("1.2.3", ansi=True) == ""


def test_shown_once_on_an_interactive_terminal(banner_on):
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


def test_build_workflow_builds_onefile_and_zipped_onedir_for_windows_and_linux_with_macos_commented_out():
    import os
    import yaml
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".github", "workflows", "w1-workflow-build-matrix.yml")
    text = open(path, encoding="utf-8").read()
    job = yaml.safe_load(text)["jobs"]["Build"]
    entries = job["strategy"]["matrix"]["include"]
    assert {e["TARGET"] for e in entries} == {"Windows", "Linux"}                    # macOS stays commented out
    assert all(e["ONEDIR_ZIP"].endswith("_onedir.zip") and "ONEDIR_BIN" in e for e in entries)
    assert all("PK_MODE_FLAGS" in e["CMD_BUILD"] and "--onefile" not in e["CMD_BUILD"] for e in entries)
    steps = "\n".join(s.get("name", "") for s in job["steps"])
    assert "(one file)" in steps and "(one directory)" in steps and "Generate the splash image" in steps
    assert "# - os: macos" in text and "#     pyinstaller $PK_MODE_FLAGS" in text


def test_user_guide_is_generated_from_the_menus_and_covers_every_platform_and_piped_scans(tmp_path):
    import importlib.util
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = importlib.util.spec_from_file_location("make_user_guide", os.path.join(root, "scripts", "make_user_guide.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = mod.main(str(tmp_path / "USER_GUIDE.txt"))
    text = open(out, encoding="utf-8").read()
    from pkscreener.classes.MenuOptions import PREDEFINED_SCAN_MENU_VALUES, level2_X_MenuDict
    for needle in ("WINDOWS 10 / 11", "LINUX", "macOS", "pkscreenercli.exe", "chmod +x", "xattr", "Piped scans: what they are",
                   "X:12:9:2.5:>|X:0:31:>|X:0:27:", "Sideways", "Time column", "Deal markers", "NOT INVESTMENT ADVICE"):
        assert needle in text, needle
    assert all(name.split("(")[0].strip()[:20] in text for key, name in level2_X_MenuDict.items() if key not in ("M", "Z"))
    assert len(PREDEFINED_SCAN_MENU_VALUES) >= 30 and PREDEFINED_SCAN_MENU_VALUES[2].split("-o ")[-1].strip("'") in text
    committed = os.path.join(root, "docs", "USER_GUIDE.txt")
    assert open(committed, encoding="utf-8").read() == text, "docs/USER_GUIDE.txt is stale: run scripts/make_user_guide.py"
    wf = open(os.path.join(root, ".github", "workflows", "w1-workflow-build-matrix.yml"), encoding="utf-8").read()
    assert "make_user_guide.py dist_onedir/pkscreenercli/USER_GUIDE.txt" in wf
