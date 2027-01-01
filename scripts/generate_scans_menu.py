#!/usr/bin/python3
"""
Regenerates the menu data embedded in scans/index.html from
pkscreener/classes/MenuOptions.py so the web page offers the same choices as
the CLI. Run from the repository root:

    python3 scripts/generate_scans_menu.py

The data lives between the /*MENU_DATA_START*/ and /*MENU_DATA_END*/ markers.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
HTML = os.path.join(ROOT, "scans", "index.html")

from pkscreener.classes import MenuOptions as M  # noqa: E402


def items(d, skip=("M", "Z", "0")):
    """dict -> [[key, label], ...] without navigation keys."""
    return [[k, re.sub(r"\s+", " ", str(v)).strip()] for k, v in d.items() if k not in skip]


def build():
    cs = {k: v for k, v in M.CANDLESTICK_DICT.items() if k.isnumeric() and k != "0"}
    # Sub-menu "levels" each scan asks, in the order the CLI asks them.
    ma_signal = items(M.level4_X_ChartPattern_MASignalMenuDict)
    chart = {
        "label": "Chart pattern",
        "options": items(M.level3_X_ChartPattern_MenuDict),
        "then": {
            "3": [{"label": "Confluence type", "options": items(M.level4_X_ChartPattern_Confluence_MenuDict)}],
            "6": [{"label": "TTM squeeze", "options": items(M.level4_X_ChartPattern_BBands_SQZ_MenuDict)}],
            "7": [{"label": "Candlestick pattern", "options": items(cs, skip=())}],
            "9": [{"label": "MA signal", "options": ma_signal}],
        },
    }
    reversal = {
        "label": "Reversal type",
        "options": items(M.level3_X_Reversal_MenuDict),
        "then": {"7": [{"label": "Lorentzian signal", "options": items(M.level4_X_Lorenzian_MenuDict)}]},
    }
    scans = {}
    for k, v in M.level2_X_MenuDict.items():
        if k in ("M", "Z", "50"):  # 50 replays the previous (local) scan: meaningless on a fresh runner
            continue
        scans[k] = {"label": re.sub(r"\s+", " ", v).strip(), "tier": M.SCAN_TIERS.get(k, ""), "levels": []}
    scans["6"]["levels"] = [reversal]
    scans["7"]["levels"] = [chart]
    scans["21"]["levels"] = [{"label": "Popular stocks", "options": items(M.level3_X_PopularStocks_MenuDict)}]
    scans["22"]["levels"] = [{"label": "Horizon", "options": items(M.level3_X_StockPerformance_MenuDict)}]
    scans["33"]["levels"] = [{"label": "Setup", "options": items(M.level3_X_PotentialProfitable_MenuDict)}]
    scans["51"]["levels"] = [{"label": "Outlook", "options": items(M.level3_X_NewsOutlook_MenuDict)}]
    scans["40"]["levels"] = [
        {"label": "Price crosses", "options": items(M.PRICE_CROSS_SMA_EMA_DIRECTION_MENUDICT)},
        {"label": "Moving average", "options": items(M.PRICE_CROSS_SMA_EMA_TYPE_MENUDICT)},
    ]
    scans["41"]["levels"] = [
        {"label": "Pivot level", "options": items(M.PRICE_CROSS_PIVOT_POINT_TYPE_MENUDICT)},
        {"label": "Price crosses", "options": items(M.PRICE_CROSS_SMA_EMA_DIRECTION_MENUDICT)},
    ]
    indices = [[k, re.sub(r"\s+", " ", v).strip()]
               for k, v in M.level1_X_MenuDict.items()
               if k.isnumeric() and int(k) > 0]  # W (watchlist) and 0 (typed names) need local input
    return {
        "indices": indices,
        "scans": scans,
        "predefined": [[str(i + 1), re.sub(r"\s+", " ", t).strip()]
                       for i, t in enumerate(M.PREDEFINED_SCAN_MENU_TEXTS)],
        "profitable": items(M.level2_P_Profitable_MenuDict),
    }


def main():
    data = json.dumps(build(), indent=1, ensure_ascii=False)
    with open(HTML, encoding="utf-8") as f:
        html = f.read()
    pat = re.compile(r"/\*MENU_DATA_START\*/.*?/\*MENU_DATA_END\*/", re.S)
    if not pat.search(html):
        sys.exit("markers not found in " + HTML)
    html = pat.sub(lambda _m: "/*MENU_DATA_START*/ const MENU = " + data + "; /*MENU_DATA_END*/", html)
    with open(HTML, "w", encoding="utf-8") as f:
        f.write(html)
    print("menu data written to", HTML)


if __name__ == "__main__":
    main()
