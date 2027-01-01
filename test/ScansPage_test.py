"""
    The MIT License (MIT)

    Copyright (c) 2023 pkjmesra
"""
# Offline checks for the static /scans/ page: its embedded menu must match the CLI menus.
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
HTML = os.path.join(ROOT, "scans", "index.html")


def _embedded():
    html = open(HTML, encoding="utf-8").read()
    m = re.search(r"/\*MENU_DATA_START\*/ const MENU = (.*?); /\*MENU_DATA_END\*/", html, re.S)
    assert m, "menu markers missing in scans/index.html"
    return json.loads(m.group(1))


def test_embedded_menu_is_in_sync_with_cli_menus():
    import generate_scans_menu
    assert _embedded() == json.loads(json.dumps(generate_scans_menu.build())), \
        "scans/index.html is stale: run python3 scripts/generate_scans_menu.py"


def test_menu_covers_expected_entries():
    data = _embedded()
    assert "12" in [k for k, _ in data["indices"]]
    assert {"0", "9", "7", "40"} <= set(data["scans"])
    assert "50" not in data["scans"]
    assert data["predefined"] and data["profitable"]


def test_logo_shipped_next_to_page():
    assert os.path.getsize(os.path.join(ROOT, "scans", "logo.png")) > 0
