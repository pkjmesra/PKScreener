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


def test_art_text_follows_show_banner_config_but_can_be_forced():
    from pkscreener.classes import ArtTexts as A
    with patch.object(A, "_bannerEnabled", return_value=False):
        assert A.getArtText() == "" and A.getArtText(compact=True) == ""
        assert "PKScreener@APL" in A.getArtText(force=True)      # shareable images keep the brand terms
    with patch.object(A, "_bannerEnabled", return_value=True):
        assert "| v" in A.getArtText()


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


def test_talib_notice_helper_only_logs(capsys):
    import pkscreener.classes.Pktalib as P
    with patch("PKDevTools.classes.log.default_logger") as logger:
        P._noTaLibNotice("x")
    logger.return_value.warning.assert_called_once_with("x")
    assert capsys.readouterr().out == ""
