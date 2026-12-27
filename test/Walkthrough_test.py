"""First-run walkthrough: pure logic, no terminal, no network, no real disk (tmp files only)."""
import json
from unittest.mock import MagicMock, patch

import pytest

from pkscreener.classes.tui import walkthrough as W


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def _walk(tmp_path, clock=None):
    return W.Walkthrough(path=str(tmp_path / "w.json"), clock=clock or Clock())


def test_first_launch_has_no_file_and_is_remembered_after_the_first_tip(tmp_path):
    w = _walk(tmp_path)
    assert w.first_launch and w.active
    w.on_prompt("login_userid")
    assert "Log in" in w.tip()["lines"][1]
    w.on_answer("login_userid", "123")
    assert not _walk(tmp_path).first_launch                    # the marker file now exists
    assert "login_userid" in _walk(tmp_path).seen              # and the step is not shown again
    assert _walk(tmp_path).tip() is None


def test_tips_follow_the_menu_choices(tmp_path):
    w = _walk(tmp_path)
    w.on_prompt("menu_main"); w.on_answer("menu_main", "C")
    w.on_prompt("menu_index")
    assert "all scans or for one scan" in " ".join(w.tip()["lines"])
    w.on_answer("menu_index", "12")
    w.on_prompt("menu_scan")
    assert "index 12" in " ".join(w.tip()["lines"]) and "end of the day" in " ".join(w.tip()["lines"])
    w2 = _walk(tmp_path / "other")
    w2.on_prompt("menu_main"); w2.on_answer("menu_main", "P")
    w2.on_prompt("menu_scan")
    assert "chain of scans" in " ".join(w2.tip()["lines"])


def test_scan_tips_are_timed_then_keys_move_on_then_final(tmp_path):
    clock = Clock()
    w = _walk(tmp_path, clock)
    w.on_scan_start()
    assert w.tip()["step"] == "progress" and w.tip()["draw_at"] == "final"
    clock.t = W.STAY_PROGRESS_SECONDS + 1
    assert w.tip()["step"] == "side"                            # the timer hands over to the next tip
    w.on_key()                                                  # any key dismisses a timed tip
    assert w.tip() is None
    w.on_final()
    assert w.tip()["step"] == "final" and w.tip()["draw_at"] == "cmd"
    w.on_prompt("menu_main")                                    # the next prompt replaces it
    assert w.tip()["step"] == "menu_main"


def test_opening_the_side_window_completes_that_tip(tmp_path):
    w = _walk(tmp_path)
    w.on_scan_start()
    w.on_key()                                                  # progress seen -> side shown
    assert w.current == "side"
    w.side_opened()
    assert w.tip() is None and "side" in w.seen


def test_stop_toggle_and_restart_behave_like_a_first_launch(tmp_path):
    w = _walk(tmp_path)
    w.on_prompt("menu_main"); w.on_answer("menu_main", "X")
    assert w.toggle() is False and w.tip() is None             # off
    w.on_prompt("menu_index")
    assert w.tip() is None
    assert w.toggle() is True
    w.restart()                                                 # Help menu: again, from scratch
    assert w.seen == set() and w.active
    w.on_prompt("menu_main")
    assert "Replaying the walkthrough" in " ".join(w.tip()["lines"])
    w.on_answer("menu_main", "X")
    assert "replay" not in w.choices


def test_classification_of_prompts_and_menus():
    assert W.classify_prompt("Your UserID from telegram: (Default: 1)") == "login_userid"
    assert W.classify_prompt("OTP received on telegram") == "login_otp"
    assert W.classify_prompt("Press <Enter> to continue...") is None
    assert W.classify_prompt("Enter the RSI range") == "input"
    assert W.classify_prompt("", ["X", "P", "C", "H"]) == "menu_main"
    assert W.classify_prompt("", [str(n) for n in range(0, 16)]) == "menu_index"
    assert W.classify_prompt("", [str(n) for n in range(1, 52)]) == "menu_scan"
    assert W.classify_prompt("", ["Y", "N"]) is None


def test_corrupt_or_unwritable_state_never_raises(tmp_path):
    bad = tmp_path / "w.json"
    bad.write_text("{not json")
    w = W.Walkthrough(path=str(bad))
    assert w.first_launch
    w2 = W.Walkthrough(path=str(tmp_path / "no" / "such" / "dir" / "w.json"))
    with patch("os.makedirs", side_effect=OSError("read-only")):
        w2.on_answer("input", "x")                              # must not raise
    assert "input" in w2.seen


def test_every_step_has_text_and_only_portable_keys_are_mentioned():
    for step in W.ORDER:
        target, title, text = W.steps_for(step, {})
        assert target in W.POINTER and title and text
        assert "F6" not in text and "F7" not in text            # only keys every terminal and Windows send
    assert any("Quick start" in line for line in W.quick_start_lines())


def test_ui_wiring_shows_tips_and_help_key_toggles_them(tmp_path):
    from pkscreener.classes.tui.app import PKTui
    ui = PKTui(use_threads=False, persist_layout=False)
    ui.walk = _walk(tmp_path)
    ui.active = True
    ui.walk.on_prompt("menu_main")
    assert ui.walk.tip() is not None
    ui.show_help = True
    ui.handle_key("CHAR:t")
    assert not ui.walk.active
    ui.handle_key("CHAR:T")
    assert ui.walk.active
    ui.show_help = False
    ui.mode = "busy"
    ui.begin_scan(10)
    assert ui.walk.current == "progress"
    ui.begin_final()
    assert ui.walk.current == "final"


def test_help_menu_replays_and_classic_prints_text(capsys, tmp_path, monkeypatch):
    import pkscreener.globals as g
    monkeypatch.setenv(W.ENV_PATH, str(tmp_path / "h.json"))
    with patch.object(g, "_askFromList", return_value="N"):
        assert g.offerWalkthrough() is False
    printed = []
    with patch.object(g, "_askFromList", return_value="Y"), patch.object(g.pktui, "restart_walkthrough", return_value=False), \
         patch.object(g.OutputControls(), "printOutput", side_effect=lambda *a, **k: printed.append(str(a))):
        assert g.offerWalkthrough() is True
    assert any("Quick start" in line for line in printed)
    with patch.object(g, "_askFromList", return_value="Y"), patch.object(g.pktui, "restart_walkthrough", return_value=True) as r:
        assert g.offerWalkthrough() is True
    r.assert_called_once()


def test_classic_quick_start_only_for_interactive_first_launch(tmp_path, monkeypatch):
    import argparse
    from pkscreener import pkscreenercli as cli
    monkeypatch.setenv(W.ENV_PATH, str(tmp_path / "c.json"))
    args = argparse.Namespace(options=None, answerdefault=None)
    with patch.object(cli.sys.stdin, "isatty", return_value=False):
        assert cli._classic_quick_start(args, environ={}) is False           # scripted/piped: never
    with patch.object(cli.sys.stdin, "isatty", return_value=True):
        assert cli._classic_quick_start(argparse.Namespace(options="X:12:9:", answerdefault=None), environ={}) is False
        assert cli._classic_quick_start(args, environ={}) is True            # first launch: printed once
        assert cli._classic_quick_start(args, environ={}) is False           # ... and remembered
