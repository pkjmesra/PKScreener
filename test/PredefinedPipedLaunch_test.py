"""Fast, network-free tests for the command a predefined (P:) scan launches."""
from types import SimpleNamespace

import pytest

from pkscreener.classes.MainLogic import _let_child_prompt_when_interactive as strip

CMD = "--systemlaunched -a y -e -o \"X:12:9:2.5:>|X:0:31:>|X:0:27:\""


def args(**kw):
    base = dict(answerdefault=None, systemlaunched=False, monitor=None, telegram=False)
    base.update(kw)
    return SimpleNamespace(**base)


def test_interactive_session_lets_child_prompt():
    out = strip(CMD, args())
    assert " -a " not in out
    assert out == "--systemlaunched -e -o \"X:12:9:2.5:>|X:0:31:>|X:0:27:\""


@pytest.mark.parametrize("kw", [
    dict(answerdefault="Y"),          # user passed -a Y: keep skipping prompts
    dict(systemlaunched=True),        # bot / scheduled launch
    dict(monitor="X:12:9"),           # monitor dashboard
    dict(telegram=True),
])
def test_non_interactive_sessions_keep_default_answer(kw):
    assert strip(CMD, args(**kw)) == CMD


def test_no_args_leaves_command_untouched():
    assert strip(CMD, None) == CMD


def test_only_the_answer_flag_is_removed():
    cmd = "--systemlaunched -A Y -e -o \"X:12:9:2.5:\" --backtestdaysago 3"
    assert strip(cmd, args()) == "--systemlaunched -e -o \"X:12:9:2.5:\" --backtestdaysago 3"
