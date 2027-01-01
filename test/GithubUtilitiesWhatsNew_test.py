import importlib.util
import os
import sys
from unittest.mock import patch, MagicMock

import pytest

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".github", "workflows", "githubutilities.py")


def _load():
    spec = importlib.util.spec_from_file_location("githubutilities_under_test", PATH)
    mod = importlib.util.module_from_spec(spec)
    # the script always looks up the latest release URL at import time: keep that off the network
    with patch.object(sys, "argv", ["githubutilities.py"]), patch("requests.get", side_effect=ConnectionError("offline")), \
         patch("requests.Session.get", side_effect=ConnectionError("offline")), \
         patch("requests.Session.request", side_effect=ConnectionError("offline")):
        spec.loader.exec_module(mod)
    return mod


GOOD = "badge\n\n## What's New?\n1. [v0.46.1.2] release\n* a fix `x`\n## Older Releases\n* old"


def test_extract_rejects_non_release_text_instead_of_crashing():
    m = _load()
    assert m.extractWhatsNew("429: Too Many Requests") is None      # was: IndexError in the build
    assert m.extractWhatsNew("") is None
    out = m.extractWhatsNew(GOOD)
    assert out.startswith("1. [v0.46.1.2] release") and "- a fix x" in out and "old" not in out


def test_falls_back_to_local_release_md_when_remote_is_bad():
    m = _load()
    bad = MagicMock(status_code=429, text="429: Too Many Requests")
    with patch.object(m.requests, "get", return_value=bad), patch("time.sleep"), \
         patch.object(m, "bset_multiline_output"):
        txt = m.whatsNew()
    assert "[" in txt and txt.endswith("\n")        # came from the checked-out pkscreener/release.md


def test_fails_with_a_clear_message_when_nothing_is_usable():
    m = _load()
    with patch.object(m, "_fetchWhatsNewText", return_value="garbage"):
        with pytest.raises(SystemExit):
            m.whatsNew()
