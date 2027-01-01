"""Free text -> bot command mapping. Pure functions plus the handler routing with mocks: no network, no Telegram."""
import re
from unittest.mock import MagicMock

import pytest

from pkscreener.classes import NaturalLanguageCommands as NL

FREE = [("/X_12_14", "Some regular scan"), ("/P_1_5_12", "Some piped scan")]


def _top(text, **kw):
    r = NL.interpret(text, free_scans=FREE, **kw)
    return r, (r.suggestions[0].command if r.suggestions else None)


@pytest.mark.parametrize("text, command", [
    ("show me high volume breakouts in nifty 50", "/X_1_9"),
    ("volume gainers", "/X_12_9"),
    ("stocks with unusual volume today", "/X_12_9"),
    ("vcp stocks in f&o", "/X_14_7_4"),
    ("stocks near 52 week high", "/X_12_49"),
    ("52 week low breakout", "/X_12_15"),
    ("bullish reversal", "/X_12_6_1"),
    ("short sell candidates", "/X_12_37"),
    ("bolinger squeeze", "/X_12_7_6"),                 # a misspelling still finds it
    ("hammer candlestick", "/X_12_7_7"),
    ("top gainers", "/X_12_42"),
    ("confluence golden cross", "/X_12_7_3"),
    ("pivot points", "/X_12_41"),
    ("stocks consolidating in midcap", "/X_11_3"),
    ("dividend yield stocks", "/X_12_21_4"),
    ("ipo stocks gap up", "/X_13_28"),
    ("rsi between 30 and 40", "/X_12_5"),
    ("volume 3x average in midcap", "/X_11_9"),
])
def test_scans_are_mapped_to_the_right_command_and_index(text, command):
    r, top = _top(text)
    assert top == command and r.confident and r.kind == "scan"


def test_stock_analysis_and_reverse_lookup():
    assert _top("analyse RELIANCE and TCS")[1] == "/X_0 RELIANCE,TCS"
    assert _top("analyse reliance")[1] == "/X_0 RELIANCE"                 # lower case after an analysis verb
    assert _top("how is M&M looking")[1] == "/X_0 M&M"
    r, top = _top("which scanners have INFY")
    assert top == "/F_0 INFY" and r.kind == "reverse"


@pytest.mark.parametrize("text, command", [
    ("how do I subscribe?", "/start"), ("what are your plans and pricing", "/start"), ("send me an otp", "/otp"),
    ("I want to login", "/otp"), ("I have paid, utr 123456", "/check"), ("hello", "/start"), ("help", "/help"),
])
def test_bot_functions(text, command):
    r, top = _top(text)
    assert top == command and r.kind == "info" and r.confident


def test_free_scan_of_the_day_phrase_returns_todays_free_scans():
    r, _ = _top("what is the free scan today?")
    assert [s.command for s in r.suggestions] == ["/X_12_14", "/P_1_5_12"]
    assert NL.interpret("what is the free scan today?").kind != "info"    # without free scans configured: a normal request


def test_ambiguous_requests_offer_the_closest_matches_instead_of_guessing():
    r, _ = _top("breakout")
    assert not r.confident and 2 <= len(r.suggestions) <= 3
    assert {"/X_12_1", "/X_12_2", "/X_12_23"} <= {s.command for s in r.suggestions}
    r, _ = _top("best stocks to buy")
    assert not r.confident and len(r.suggestions) >= 2


def test_things_that_are_not_about_scanning_are_not_mapped():
    for text in ("what is the weather", "tell me a joke", "asdfgh qwerty", "", "   ", "/X_12_9"):
        assert not NL.interpret(text, free_scans=FREE).understood


def test_values_a_command_cannot_carry_are_said_out_loud():
    r, _ = _top("volume 3x average")
    assert any("volume ratio" in n for n in r.notes)
    r, _ = _top("rsi between 30 and 40")
    assert any("RSI" in n for n in r.notes)
    r, _ = _top("bank nifty breakout")
    assert any("no command for that index" in n for n in r.notes) and r.index_name == "Nifty (All Stocks)"


def test_only_commands_the_bot_has_registered_are_suggested():
    allowed = {"x_12_9", "x_12_2"}
    r = NL.interpret("volume gainers", is_valid=lambda name: name in allowed)
    assert [s.command for s in r.suggestions] == ["/X_12_9"]
    r = NL.interpret("pivot points", is_valid=lambda name: name in allowed)
    assert not r.understood                                               # exists in the menus, not as a bot command


def test_every_suggested_command_has_the_shape_of_a_bot_command():
    shapes = re.compile(r"^/(?:X_\d+_\d+(?:_\d+)?|P_1_\d+_\d+)$")
    for text in ("volume", "breakout", "momentum", "reversal", "patterns", "news", "sell", "buy", "rsi", "atr", "gap", "ipo",
                 "mutual fund", "squeeze", "candlestick", "trailing stop", "intraday", "nifty 100 momentum", "smallcap breakout"):
        for s in NL.interpret(text).suggestions:
            assert shapes.match(s.command), (text, s.command)


def test_same_text_always_gives_the_same_answer():
    first = NL.interpret("high momentum and breaking out now and atr cross")
    assert first.suggestions and all(NL.interpret("high momentum and breaking out now and atr cross").suggestions[i].command
                                     == s.command for i, s in enumerate(first.suggestions))


def test_reply_html_is_safe_and_tappable():
    r = NL.interpret("vcp stocks in f&o")
    html = NL.reply_html(r)
    assert "/X_14_7_4" in html and "F&amp;O" in html and "<script" not in html
    unsure = NL.reply_html(NL.interpret("breakout"))
    assert "not completely sure" in unsure and unsure.count("/X_12_") >= 2
    assert NL.reply_html(NL.interpret("what is the weather")) == ""


# ---------------------------------------------------------------- the bot handler
@pytest.fixture
def bot(monkeypatch):
    from pkscreener import pkscreenerbot as b
    monkeypatch.setattr(b, "_shouldAvoidResponse", lambda update: False)
    monkeypatch.setattr(b, "sendAnalytics", lambda *a, **k: None)
    monkeypatch.setattr(b, "isRegisteredCommand", lambda name: True)
    monkeypatch.setattr(b, "help_command", MagicMock(return_value="HELP"))
    b.user_states.clear()
    return b


def _update(text, user_id=42):
    update = MagicMock()
    update.effective_message.text = text
    update.effective_message.from_user.id = user_id
    return update, update.effective_message


def test_handler_answers_with_the_understood_scan_and_does_not_run_it(bot):
    update, message = _update("show me volume gainers in nifty 50")
    bot.natural_language_handler(update, MagicMock())
    sent = message.reply_text.call_args[0][0]
    assert "/X_1_9" in sent and "Volume gainers" in sent and message.reply_text.call_args[1]["parse_mode"] == "HTML"
    bot.help_command.assert_not_called()


def test_handler_falls_back_to_help_when_nothing_matches(bot):
    update, message = _update("what is the weather")
    bot.natural_language_handler(update, MagicMock())
    assert "couldn't match" in message.reply_text.call_args[0][0]
    bot.help_command.assert_called_once()


def test_handler_leaves_a_pending_multi_step_entry_to_help_command(bot):
    bot.user_states[42] = "UUB_awaiting_input_1"
    update, message = _update("volume gainers")
    bot.natural_language_handler(update, MagicMock())
    bot.help_command.assert_called_once()
    message.reply_text.assert_not_called()
    bot.user_states.clear()


def test_handler_never_raises_into_the_dispatcher(bot, monkeypatch):
    from pkscreener.classes import NaturalLanguageCommands as module
    monkeypatch.setattr(module, "interpret", MagicMock(side_effect=RuntimeError("boom")))
    update, _ = _update("volume gainers")
    bot.natural_language_handler(update, MagicMock())
    bot.help_command.assert_called_once()


# ---------------------------------------------------------------- against the commands the bot really registers
@pytest.fixture(scope="module")
def registered():
    """Run the bot's own registration code on a fake dispatcher and keep the command names."""
    from telegram.ext import CommandHandler
    from pkscreener import pkscreenerbot as b

    class FakeDispatcher:
        def __init__(self):
            self.handlers = {0: []}

        def add_handler(self, handler, group=0):
            self.handlers[0].append(handler)

    fake = FakeDispatcher()
    b.addCommandsForMenuItems(fake)
    names = {c.lower() for h in fake.handlers[0] if isinstance(h, CommandHandler) for c in h.command}
    yield b, fake, names
    b._command_application, b._registered_commands = None, None


def test_is_registered_command_reads_the_dispatcher(registered):
    b, fake, names = registered
    assert b.isRegisteredCommand("x_12_9") and b.isRegisteredCommand("P_1_9_12") and b.isRegisteredCommand("x_0")
    assert not b.isRegisteredCommand("x_12_999") and not b.isRegisteredCommand("rm_rf")


def test_every_scan_in_the_catalog_that_the_bot_registers_is_suggestible(registered):
    """The mapper's command shapes match the bot's: each catalog entry either maps to a registered command or is one
    the bot has no command for (and is then dropped by ``is_valid``, never shown)."""
    b, fake, names = registered
    catalog = NL._catalog()["entries"]
    mapped = [NL._command(e, "12").lstrip("/").lower() for e in catalog]
    hit = [m for m in mapped if m in names]
    assert len(hit) >= 0.8 * len(mapped)                       # the vast majority are real bot commands
    assert {"x_12_9", "x_12_7_4", "x_12_6_1", "p_1_9_12", "x_12_21_4"} <= set(hit)
    assert {"x_0", "f_0"} <= names                             # the stock commands used for analysis / reverse look-up
    for text in ("volume gainers", "vcp stocks in f&o", "high momentum atr trailing stop", "dividend yield", "bullish reversal"):
        for s in NL.interpret(text, is_valid=b.isRegisteredCommand).suggestions:
            assert s.command.lstrip("/").split()[0].lower() in names, s.command
