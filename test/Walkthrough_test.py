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


def _walk_init(tmp_path):
    original = W.Walkthrough.__init__

    def init(self, path=None, persist=True, clock=None):
        original(self, path=str(tmp_path / "w.json"), persist=persist, clock=clock or Clock())
    return init


def test_first_launch_has_no_file_and_is_remembered_after_the_first_tip(tmp_path):
    w = _walk(tmp_path)
    assert w.first_launch and w.active
    w.on_prompt("login_userid")
    assert "Log in" in w.tip()["lines"][1]
    w.on_answer("login_userid", "123")
    assert not _walk(tmp_path).first_launch                    # the marker file now exists
    assert "login_userid" in _walk(tmp_path).seen              # and the step is not shown again
    assert _walk(tmp_path).tip() is None


def _text(w):
    return " ".join(w.tip()["lines"])


TABLE = [
    "P----K-------S",
    "|Stock |LTP   |%Chng |volume|Breakout(22Prds)    |Trend(22Prds)  |",
    "P=====K=======S",
    "|KIOCL | 319.9|6.0%  |460.4x|BO: 324.95 R: 337.15|Weak Down, t:▼ |",
    "|      |      |      |      |                    |               |",
    "|RML   |1127  |4.9%  |128.04x|BO: 1174.5 R: 1180.0|Strong Up, T:▲|",
]


def test_terms_of_service_gets_the_first_tip_even_as_a_yes_no_menu(tmp_path):
    assert W.classify_prompt("By using this Software, you agree ... Terms Of Service ? (Y/N)", ["Y", "N"]) == "tos"
    w = _walk(tmp_path)
    w.on_prompt("tos")
    assert "not investment advice" in _text(w) and w.tip()["draw_at"] == "main"


def test_each_menu_option_is_explained_the_first_time_it_is_used_with_its_sub_options(tmp_path):
    w = _walk(tmp_path)
    w.on_prompt("menu_main"); w.on_answer("menu_main", "C", "Analyse morning vs close outcomes")
    w.on_prompt("menu_index")
    assert "Intraday analysis" in _text(w) and "all scans, or for one scan" in _text(w)
    w.on_answer("menu_index", "12", "Nifty (All Stocks)")
    w.on_prompt("menu_scan")
    assert "Nifty (All Stocks)" in _text(w) and "morning alerts" in _text(w)
    # a second use of C: already explained -> no tip; but X is new -> its own explanation
    w.on_answer("menu_scan", "9", "Volume gainers")
    w.on_prompt("menu_main"); w.on_answer("menu_main", "C")
    w.on_prompt("menu_index")
    assert w.tip() is None
    w.on_prompt("menu_main"); w.on_answer("menu_main", "X")
    w.on_prompt("menu_index")
    assert "Scanners" in _text(w) and "50+ technical scans" in _text(w)
    w2 = _walk(tmp_path / "p")
    w2.on_prompt("menu_main"); w2.on_answer("menu_main", "P")
    w2.on_prompt("menu_scan")
    assert "chain of scans" in _text(w2)


def test_progress_names_the_scan_and_each_scan_is_explained_once(tmp_path):
    w = _walk(tmp_path)
    w.on_answer("menu_main", "X"); w.on_answer("menu_index", "12", "Nifty (All Stocks)"); w.on_answer("menu_scan", "9", "Volume gainers")
    w.on_scan_start()
    assert w.tip()["step"] == "progress" and "Volume gainers" in _text(w) and "Nifty (All Stocks)" in _text(w)
    w.on_key()
    assert w.tip()["step"] == "side"
    w.on_scan_start()                                   # same menu + scan again: nothing new to explain
    assert w.tip()["step"] == "side" or w.tip() is None
    w.on_answer("menu_scan", "1", "Probable Breakouts")
    w.on_scan_start()
    assert "Probable Breakouts" in _text(w)             # a different scan is a first use


def test_live_line_is_explained_when_the_first_stock_arrives(tmp_path):
    clock = Clock()
    w = _walk(tmp_path, clock)
    w.on_answer("menu_main", "X")
    w.on_scan_start()
    w.on_live_row(1)
    assert w.tip()["step"] == "live" and "Stock (NSE symbol)" in _text(w) and "%Chng" in _text(w)
    w.on_live_row(2)
    w.on_key()
    assert w.tip() is None or w.tip()["step"] != "live"


def test_results_are_walked_through_column_notation_and_use_then_the_waiting_prompt_tip(tmp_path):
    clock = Clock()
    w = _walk(tmp_path, clock)
    w.results_provider = lambda: TABLE
    w.on_answer("menu_main", "X"); w.on_answer("menu_scan", "9", "Volume gainers")
    w.on_scan_start(); w.on_final()
    assert w.tip()["step"] == "final" and w.tip()["draw_at"] == "cmd"
    w.on_prompt("menu_index")                           # the next prompt must wait for the pages (unanswered kind)
    assert w.tip()["step"] == "final"
    seen, pages = [], {}
    for _ in range(12):
        w.advance()
        if w._pages:
            pages = dict(w._pages)   # the pages are cleared once the last one has been shown
        t = w.tip()
        if t is None:
            break
        seen.append(t["step"])
    assert seen[0].startswith("results_cols") and "Stock: NSE symbol" in " ".join(
        pages["results_cols_1"]["text"].split("\n"))
    assert any(s.startswith("results_notation") for s in seen) and "results_use" in seen
    w.advance()
    assert w.tip()["step"] == "menu_index"              # the deferred prompt tip finally shows


def test_result_pages_are_built_from_the_table_on_screen():
    pages = W.result_pages(TABLE, "X", "9")
    cols = " ".join(p["text"] for k, p in pages.items() if k.startswith("results_cols"))
    notes = " ".join(p["text"] for k, p in pages.items() if k.startswith("results_notation"))
    assert "Stock:" in cols and "LTP:" in cols and "Volume" in cols or "volume:" in cols
    assert "BO:" in notes or "Breakout" in cols
    assert "not investment advice" in pages["results_use"]["text"]
    assert "EoD" in W.result_pages(TABLE, "C", "")["results_use"]["text"]
    assert "backtest" in W.result_pages(TABLE, "B", "")["results_use"]["text"]
    assert W.parse_table(["no table here"]) == ([], [])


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
    assert "Replaying the tour" in _text(w)
    w.on_answer("menu_main", "X")
    assert "replay" not in w.choices
    w.on_prompt("menu_index")                                   # X is explained again after the restart
    assert "50+ technical scans" in _text(w)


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
    for step in ("tos", "login_userid", "login_otp", "menu_main", "menu_index", "menu_scan", "input", "progress", "side", "live", "final"):
        tip = W.tip_for(step, {"main": "X", "index": "12", "scan": "9"})
        assert tip["target"] in W.POINTER and tip["title"] and tip["text"]
        assert "F6" not in tip["text"] and "F7" not in tip["text"]      # only keys every terminal and Windows send
    for key in W.MAIN_INFO:
        assert W.tip_for("menu_index", {"main": key})["text"]
    assert any("Quick start" in line for line in W.quick_start_lines())
    assert any("Reading the results" in line for line in W.quick_start_lines())


def test_ui_wiring_shows_tips_and_help_key_toggles_them(tmp_path, monkeypatch):
    from pkscreener.classes.tui.app import PKTui
    # the app builds its own walkthrough (and wires the Final window into it): point that at tmp_path
    monkeypatch.setattr(W.Walkthrough, "__init__", _walk_init(tmp_path))
    ui = PKTui(use_threads=False, persist_layout=False)
    ui.active = True
    ui.walk.on_prompt("menu_main")
    assert ui.walk.tip() is not None
    assert ui.walk.results_provider is not None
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


def test_footer_names_the_keys_each_kind_of_tip_answers_to(tmp_path):
    w = _walk(tmp_path)
    w.on_prompt("menu_main")                      # a prompt tip: a click closes it, N does nothing
    assert "N: next" not in _text(w) and "Click or Esc: close" in _text(w)
    w2 = _walk(tmp_path / "t")
    w2.current, w2._queue = "progress", []
    assert W.FOOTER_TIMED in w2.tip()["lines"]


def test_click_on_a_timed_tip_moves_on_then_closes_after_the_last(tmp_path):
    w = _walk(tmp_path)
    w.current, w._queue = "progress", ["side"]
    assert w.is_moving()
    w.click()
    assert w.current == "side"                   # the queued tip comes next
    w.click()
    assert w.current is None                     # after the last one the tip closes


def test_click_on_a_prompt_tip_dismisses_it_and_remembers_it(tmp_path):
    w = _walk(tmp_path)
    w.on_prompt("login_userid")
    assert not w.is_moving() and w.current == "login_userid"
    w.click()
    assert w.current is None
    assert "login_userid" in w.seen


def test_dismiss_closes_a_result_tour_and_counts_it_as_read(tmp_path):
    w = _walk(tmp_path)
    w.current = "results_1"
    w._pages = {"results_1": "x", "results_2": "y"}
    w._order = ["results_1", "results_2"]
    w.dismiss()
    assert w.current is None and not w._pages
    assert {w.key("results_1"), w.key("results_2")} <= w.seen


def test_dismiss_leaves_unreached_timed_tips_unseen(tmp_path):
    w = _walk(tmp_path)
    w.current, w._queue = "progress", ["side", "live"]
    w.dismiss()
    assert w.current is None and w._queue == []
    assert w.key("progress") in w.seen
    assert w.key("side") not in w.seen and w.key("live") not in w.seen


def test_dismiss_is_a_no_op_when_nothing_is_on_screen(tmp_path):
    w = _walk(tmp_path)
    w.current = None
    w.dismiss()
    w.click()
    assert w.current is None


def test_esc_and_n_are_handled_by_the_app_and_only_while_a_tip_is_up(tmp_path, monkeypatch):
    from pkscreener.classes.tui.app import PKTui
    monkeypatch.setattr(W.Walkthrough, "__init__", _walk_init(tmp_path))
    ui = PKTui(use_threads=False, persist_layout=False)
    ui.active = True
    ui.walk.current, ui.walk._queue = "progress", ["side"]
    ui.mode, ui.focus = "busy", "cmd"
    ui.handle_key("CHAR:n")                      # N moves a running tip on
    assert ui.walk.current == "side"
    ui._walk_overlay = object()                  # a tip is on screen: Esc closes it
    ui.handle_key("ESC")
    assert ui.walk.current is None
