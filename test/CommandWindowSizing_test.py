"""Command (input) window: auto-sized for the question, menu options wrap to its width, and the sizes follow
resizes. Offline and fast: a PKTui built without a terminal, rendered rows read as plain text."""
import re

import pytest

from pkscreener.classes.tui import panels
from pkscreener.classes.tui.menu_model import MenuItem, MenuList


def _items(n=3, label=None):
    labels = label or ["Scanners for Nifty 50 and other indices: breakout and momentum studies"] * n
    return [MenuItem(key=str(i + 1), label=labels[i]) for i in range(n)]


def _ui():
    from pkscreener.classes.tui.app import PKTui
    ui = PKTui(use_threads=False, persist_layout=False)
    ui.active = True
    ui.focus = "main"           # these tests are about the unfocused sizing rules; focus has its own tests below
    return ui


def _plain(rows):
    return [r.plain for r in rows]


def test_option_labels_wrap_inside_the_width_and_keep_every_word():
    menu = MenuList(_items(2, ["Volume gainers in the last twenty sessions with strict filters"] * 2), title="Pick")
    blocks = panels.menu_option_blocks(menu, 30)
    assert len(blocks[0]) > 1                       # wrapped, not cropped
    keyw = panels.menu_key_width(menu)
    assert all(len(line) <= 30 - (keyw + 5) for b in blocks for line in b)
    assert " ".join(blocks[0]).split() == menu.items[0].label.split()


def test_narrower_width_wraps_more_and_wider_width_needs_fewer_rows():
    menu = MenuList(_items(4), title="Pick")
    narrow = panels.menu_rows_needed(menu, 24)
    wide = panels.menu_rows_needed(menu, 120)
    assert narrow > wide >= 1 + 4 + 1 + 2           # title + one row per option + input line + hints


def test_command_window_rows_show_the_whole_menu_when_sized_to_it():
    ui = _ui()
    menu = MenuList(_items(3), title="Choose a scan")
    ui.menu, ui.mode = menu, "menu"
    cols = ui._input_cols()
    assert cols >= 22
    rows = panels.CommandView(ui)._menu_rows(menu, [], cols - 4, ui._input_rows(cols - 4) - 2)[0]
    text = " ".join(_plain(rows))
    for it in menu.items:
        assert " ".join(it.label.split()) in " ".join(text.split())


def test_auto_size_is_half_the_width_at_most_and_40_percent_of_height_at_most():
    ui = _ui()
    ui.menu = MenuList(_items(30), title="Choose")
    ui.mode = "menu"
    for width, height in [(160, 48), (100, 30), (220, 60)]:
        m = ui.metrics(width, height)
        assert m["cmd_w"] <= int(width * 0.50)
        assert m["top_h"] <= max(6, int(height * 0.40))


def test_short_menu_gets_only_the_width_it_needs():
    ui = _ui()
    ui.menu = MenuList(_items(2, ["Exit", "Help"]), title="Menu")
    ui.mode = "menu"
    m = ui.metrics(200, 60)
    assert m["cmd_w"] == max(22, ui._menu_cols() + 4)
    assert m["cmd_w"] < int(200 * 0.50)


def test_text_prompt_is_auto_sized_and_busy_is_not():
    ui = _ui()
    ui.mode = "busy"
    busy = ui.metrics(160, 48)["cmd_w"]
    assert busy == 30
    ui.mode = "text"
    ui.text = type("T", (), {"prompt": "Enter the stock code you want to look at today", "buffer": "",
                             "default": None, "confirm": False})()
    assert ui.metrics(160, 48)["cmd_w"] <= 80


def test_a_manual_resize_of_the_command_window_wins_until_the_next_question():
    ui = _ui()
    ui.menu, ui.mode = MenuList(_items(2, ["Exit", "Help"]), title="Menu"), "menu"
    ui.metrics(200, 60)                             # the screen is drawn once, then the user resizes
    ui._cmd_manual, ui.cmd_w_user = True, 45
    assert ui.metrics(200, 60)["cmd_w"] == 45
    ui.mode = "busy"
    ui.metrics(200, 60)                             # a scan is running: the question is over
    assert ui._cmd_manual is False


def test_long_menu_scrolls_in_rows_and_keeps_the_selected_option_visible():
    blocks = [["row"] * 3 for _ in range(10)]
    start, end = panels.window_blocks(blocks, 7, 9)
    assert start <= 7 < end and sum(len(b) for b in blocks[start:end]) <= 9


def test_a_question_after_the_results_is_sized_like_any_other_question():
    """Results collapse the banner row, but the legend / Excel questions that follow them still get the room."""
    ui = _ui()
    ui.menu, ui.mode = MenuList(_items(3), title="Save to Excel?"), "menu"
    ui.results_mode = True
    cols = ui._input_cols()
    m = ui.metrics(160, 48)
    assert m["cmd_w"] == min(max(22, cols), 80)
    assert m["top_h"] == min(ui._input_rows(m["cmd_w"] - 4), max(6, int(48 * 0.40)))


def test_completed_status_line_goes_to_progress_even_with_its_press_enter_hint():
    from pkscreener.classes.tui.router import is_status_line
    line = ("  [+] Screening Completed. Strict Mode: False. Found 12 results in 4.2 sec. for 12 Jan 2027. "
            "Queue Wait Time:0s! Press Enter to Continue..")
    assert is_status_line(line)
    assert not is_status_line("  Select option: ")


def test_a_scrolled_list_fills_the_rows_around_the_selected_option():
    blocks = [["a1", "a2"], ["b"], ["c"]]
    assert panels.window_blocks(blocks, 0, 4) == (0, 3)      # all three fit: 2 + 1 + 1 rows
    assert panels.window_blocks(blocks, 2, 3) == (1, 3)      # the selected option stays visible, the rest is trimmed


def test_focused_command_window_grows_to_show_every_option_in_full():
    ui = _ui()
    labels = ["Scanners for Nifty 50 with breakout and momentum studies over twenty sessions"] * 3
    ui.menu, ui.mode = MenuList(_items(3, labels), title="Choose"), "menu"
    ui.focus = "cmd"
    m = ui.metrics(200, 60)
    assert m["cmd_w"] >= max(len(l) for l in labels) + 7 + 4       # one line per option, no wrapping
    assert m["top_h"] >= ui._input_rows(m["cmd_w"] - 4)              # every row of the list fits
    assert m["cmd_w"] + m["main_w"] + m["side_w"] == 200


def test_focused_final_results_take_the_space_and_the_command_window_shrinks_to_two_lines():
    ui = _ui()
    ui.menu, ui.mode = MenuList(_items(30), title="Choose"), "menu"
    ui.focus = "final"
    m = ui.metrics(160, 48)
    assert m["top_h"] == 4                                           # two lines of text plus its border
    assert m["final_h"] == 48 - 4 - 3 - 1 and m["final_cols"] == 156 # the rest of the screen, full width


def test_focus_returns_the_layout_to_the_question_when_focus_moves_back():
    ui = _ui()
    ui.menu, ui.mode = MenuList(_items(3), title="Choose"), "menu"
    ui.focus = "final"
    assert ui.metrics(160, 48)["top_h"] == 4
    ui.focus = "cmd"
    assert ui.metrics(160, 48)["top_h"] > 4
