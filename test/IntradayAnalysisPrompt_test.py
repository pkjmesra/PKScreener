"""Interactive "C" menu: ask all-scans vs a specific scan (no network, no scans run)."""
import argparse
from unittest.mock import patch, MagicMock

import pkscreener.globals as g
from pkscreener.classes.MenuOptions import PREDEFINED_PIPED_MENU_ANALYSIS_OPTIONS


def _answers(*values):
    return patch.object(g.OutputControls(), "takeUserInput", side_effect=list(values))


def test_build_options_all_scans():
    assert g.buildIntradayAnalysisOptions(12) == "C:12:"


def test_build_options_x_series():
    assert g.buildIntradayAnalysisOptions(12, "x", "9") == "C:12:9:"
    assert g.buildIntradayAnalysisOptions(12, "X", "abc") is None
    assert g.buildIntradayAnalysisOptions(12, "X", "0") is None


def test_build_options_p_series():
    assert g.buildIntradayAnalysisOptions(12, "P", "1") == PREDEFINED_PIPED_MENU_ANALYSIS_OPTIONS[0]
    assert g.buildIntradayAnalysisOptions(12, "P", "9999") is None


def test_prompt_all_scans_asks_nothing_more():
    with _answers("1") as ask:
        assert g.promptIntradayAnalysisScope(12) == "C:12:"
    assert ask.call_count == 1


def test_prompt_specific_x_scan():
    with _answers("2", "X", "9"), patch.object(g.m2, "renderForMenu"), patch.object(g.m1, "find"):
        assert g.promptIntradayAnalysisScope(12) == "C:12:9:"


def test_prompt_specific_p_scan():
    with _answers("2", "P", "2"):
        assert g.promptIntradayAnalysisScope(12) == PREDEFINED_PIPED_MENU_ANALYSIS_OPTIONS[1]


def test_prompt_back_returns_none():
    with _answers("0"):
        assert g.promptIntradayAnalysisScope(12) is None


def test_menus_are_arrow_key_lists_in_tui():
    ui = MagicMock()
    with patch.object(g.pktui, "is_active", return_value=True), patch.object(g.pktui, "get_ui", return_value=ui), \
         _answers("1"):
        assert g.promptIntradayAnalysisScope(12) == "C:12:"
    title, items = ui.publish_menu.call_args[0]
    assert [i.key for i in items] == ["1", "2", "0"]
    assert ui.publish_menu.call_args[1]["default"] == "1"


def test_classic_console_prints_key_arrow_label_lines():
    printed = []
    with patch.object(g.pktui, "is_active", return_value=False), \
         patch.object(g.OutputControls(), "printOutput", side_effect=lambda *a, **k: printed.append(str(a))), \
         _answers("1"):
        g.promptIntradayAnalysisScope(12)
    assert any("1 > All scans" in line for line in printed)


def test_cli_loop_runs_queued_analysis_and_restores_interactive_args():
    from pkscreener.pkscreenercli import ApplicationRunner
    args = argparse.Namespace(options=None, runintradayanalysis=False, progressstatus="x", pipedmenus="y",
                              pipedtitle="z", pending_intraday="C:12:9:", pending_monitor=False,
                              answerdefault=None)
    runner = ApplicationRunner.__new__(ApplicationRunner)
    runner.args = args
    seen = {}
    runner._run_intraday_analysis = lambda: seen.update(o=args.options, r=args.runintradayanalysis, a=args.answerdefault)
    runner._run_queued_piped_scan(MagicMock())
    assert seen == {"o": "C:12:9:", "r": True, "a": "Y"}
    assert args.answerdefault is None and args.options is None and args.runintradayanalysis is False and args.pending_intraday is None


def test_news_outlook_skipped_for_analysis_and_monitor_only():
    def skip(**kw):
        base = dict(options=None, runintradayanalysis=False, monitor=None)
        base.update(kw)
        with patch.object(g, "userPassedArgs", argparse.Namespace(**base)):
            return g._skipNewsOutlook()
    assert skip(runintradayanalysis=True) and skip(options="C:12:9:") and skip(options="X:12:9:>|C:0:27:")
    assert skip(monitor="X")
    assert not skip(options="X:12:9:") and not skip()


def test_keep_final_results_holds_and_releases_the_flag():
    from pkscreener.classes import tui
    ui = MagicMock(active=True, keep_final=False)
    seen = []
    with patch.object(tui, "get_ui", return_value=ui):
        with tui.keep_final_results():
            seen.append(ui.keep_final)
        seen.append(ui.keep_final)
    assert seen == [True, False]
    ui.emit.assert_called_once_with("clear", "final")


def test_art_text_follows_show_banner_config():
    from pkscreener.classes import ArtTexts as A
    with patch.object(A, "_bannerEnabled", return_value=False):
        assert A.getArtText() == "" and A.getArtText(compact=True) == ""
        forced = A.getArtText(force=True)                     # shareable output keeps the brand terms + UPI id
        assert "| v" in forced and "PKScreener@APL" in forced
    with patch.object(A, "_bannerEnabled", return_value=True):
        assert "| v" in A.getArtText() and "PKScreener@APL" in A.getArtText(compact=True)


def test_repeat_log_filter_drops_identical_records_but_never_errors():
    import logging
    from pkscreener.pkscreenercli import RepeatLogFilter
    f = RepeatLogFilter(window=30)

    def rec(msg, level=logging.DEBUG):
        return logging.LogRecord("pkscreener", level, "a.py", 1, msg, (), None)
    assert f.filter(rec("same")) is True
    assert f.filter(rec("same")) is False          # repeat inside the window
    assert f.filter(rec("other")) is True
    assert f.filter(rec("boom", logging.ERROR)) and f.filter(rec("boom", logging.ERROR))


def test_command_window_gets_inputs_only_status_goes_to_progress():
    from pkscreener.classes.tui.ansi_buffer import AnsiBuffer
    from pkscreener.classes.tui.router import OutputRouter
    bufs = {n: AnsiBuffer() for n in ("cmd", "main", "final", "jit", "logs")}
    r = OutputRouter(bufs)
    r.write("  [+] You chose: Scanners > Nifty\n  [+] Caching Stock Data for future use, Please Wait...\n"
            "  [+] Found 12 Stocks in 4.2 sec\n  [+] Notes:\n  [+] 1.Trend calculation is based on x\n"
            "  [+] 2.Reduce the console font\n  Enter the RSI range\n  » Select option: 3\n")
    cmd = "\n".join(bufs["cmd"].snapshot())
    main = "\n".join(bufs["main"].snapshot())
    for text in ("You chose", "Caching", "Found 12", "Notes", "Trend calculation", "Reduce the console"):
        assert text in main and text not in cmd
    assert "Enter the RSI range" in cmd and "Select option: 3" in cmd


def test_status_line_detection_is_specific():
    from pkscreener.classes.tui.router import is_status_line
    assert is_status_line("\x1b[91m  [+] You chose: X\x1b[0m")
    assert not is_status_line("  1 > All scans")
    assert not is_status_line("  [+] Select option: ")
    assert is_status_line("  [+] 1.Trend", in_notes=True) and is_status_line("  [+] 1.Trend")  # [+] progress


def test_only_menus_questions_and_prompts_stay_in_the_command_window():
    """Every other [+] line is progress: the Command window keeps what the user must read to answer."""
    from pkscreener.classes.tui.ansi_buffer import AnsiBuffer
    from pkscreener.classes.tui.router import OutputRouter, is_input_line
    progress = [
        "  [+] Getting Stock Codes From NASDAQ... ",
        "  [+] Stock shuffling is active.",
        "  [+] Logs will be written to:",
        "  [+] Terminating Script, Please wait...",
        "  [+] Starting download.. Press Ctrl+C to stop!",
        "  [+] You chose: Scanners > Nifty 50",
        "  [+] Found 12 Stocks in 4.2 sec",
    ]
    inputs = [
        "  1 > All scans",
        "  [+] Select option: ",
        "  [+] Would you like to sort the results?",
        "  [+] Press :",
        "  [+] Please enter a valid numeric option & Try Again!",
        "  [+] Enter no. of days/candles in the past as starting candle",
        "  [+] Clean up local user generated reports as well? [Default: N]",
    ]
    for line in progress:
        assert not is_input_line(line), line
    for line in inputs:
        assert is_input_line(line), line
    bufs = {n: AnsiBuffer() for n in ("cmd", "main", "final", "jit", "logs")}
    OutputRouter(bufs).write("\n".join(progress + inputs) + "\n")
    cmd = [l for l in bufs["cmd"].snapshot() if l]
    main = [l for l in bufs["main"].snapshot() if l]
    assert len(cmd) == len(inputs) and len(main) == len(progress)


def test_arrow_lines_are_progress_unless_they_ask_for_input():
    from pkscreener.classes.tui.router import is_status_line
    assert is_status_line("  => Done! Fetched 4120 stock codes.")
    assert is_status_line("  => Failed! Could not fetch stock codes from NASDAQ!")
    assert is_status_line("  [+] P_1_1 => Running P_1_1")
    assert not is_status_line("  Select option => ")
