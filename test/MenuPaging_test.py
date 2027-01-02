"""Menus in the Command window are shown four options to a page. Offline: a PKTui without a terminal, the
rendered rows read as plain text, and key / wheel / click events go through the same handlers the terminal uses."""
import queue

from pkscreener.classes.tui import panels
from pkscreener.classes.tui.menu_model import PAGE_SIZE, MenuItem, MenuList


def _menu(n=10, title="Choose a scan"):
    return MenuList([MenuItem(key=str(i + 1), label=f"Option {i + 1}") for i in range(n)], title=title)


def _ui():
    from pkscreener.classes.tui.app import PKTui
    ui = PKTui(use_threads=False, persist_layout=False)
    ui.active = True
    ui.focus = "cmd"
    ui.mode = "menu"
    ui._answers = queue.Queue()
    return ui


def _rows(ui, menu, width=60, height=14):
    rows, _ = panels.CommandView(ui)._menu_rows(menu, [], width, height)
    return [r.plain for r in rows]


def test_a_menu_is_split_into_pages_of_four_options():
    menu = _menu(10)
    assert PAGE_SIZE == 4 and menu.page_count() == 3
    assert menu.page_span(0) == (0, 4) and menu.page_span(2) == (8, 10)


def test_arrow_keys_cross_pages_and_the_page_follows_the_highlight():
    menu = _menu(10)
    for _ in range(4):
        menu.move(1)
    assert menu.index == 4 and menu.page == 1
    menu.move(-1)
    assert menu.page == 0


def test_turning_a_page_keeps_the_place_within_the_page_and_wraps():
    menu = _menu(10)
    menu.index = 2
    menu.turn_page(1)
    assert menu.index == 6 and menu.page == 1
    menu.turn_page(1)
    assert menu.index == 9 and menu.page == 2          # offset 2 on the last page (two options): clipped to option 10
    menu.turn_page(1)
    assert menu.page == 0                               # wraps to the first page


def test_typing_a_key_on_another_page_jumps_to_that_page():
    menu = _menu(10)
    assert menu.select_key("9") and menu.page == 2


def test_only_the_current_page_is_drawn_with_a_page_line():
    ui = _ui()
    menu = _menu(10)
    ui.menu = menu
    text = "\n".join(_rows(ui, menu))
    assert "Option 1" in text and "Option 4" in text and "Option 5" not in text
    assert "page 1/3" in text
    menu.turn_page(1)
    text = "\n".join(_rows(ui, menu))
    assert "Option 5" in text and "Option 8" in text and "Option 1 " not in text and "page 2/3" in text


def test_the_page_is_sized_to_its_four_options_not_the_whole_menu():
    ui = _ui()
    ui.menu = _menu(30)
    assert panels.menu_rows_needed(ui.menu, 60) <= 1 + PAGE_SIZE + 1 + 1 + 3   # title, options, page, input, hints


def test_page_keys_move_pages_in_the_command_window():
    ui = _ui()
    ui.menu = _menu(10)
    ui.handle_key("PGDN")
    assert ui.menu.page == 1
    ui.handle_key("PGUP")
    assert ui.menu.page == 0


def test_the_wheel_over_the_command_window_turns_pages():
    ui = _ui()
    ui.menu = _menu(10)
    ui.handle_key("MOUSE:65:5:10:M")                     # wheel down
    assert ui.menu.page == 1
    ui.handle_key("MOUSE:64:5:10:M")                     # wheel up
    assert ui.menu.page == 0


def test_a_click_on_an_option_highlights_it_and_a_second_click_chooses_it():
    ui = _ui()
    menu = _menu(10)
    ui.menu = menu
    _rows(ui, menu)                                      # draw the page: records where each option is
    row = next(r for r, idx in ui.menu_hits["options"] if idx == 2)
    ui._menu_click(4 + row)
    assert menu.index == 2 and ui._answers.empty()
    ui._menu_click(4 + row)
    assert ui._answers.get_nowait() == menu.result()


def test_a_click_on_the_page_line_turns_the_page():
    ui = _ui()
    menu = _menu(10)
    ui.menu = menu
    _rows(ui, menu)
    ui._menu_click(4 + ui.menu_hits["page_row"])
    assert menu.page == 1


def test_a_menu_on_one_page_has_no_page_line():
    ui = _ui()
    menu = _menu(3)
    ui.menu = menu
    _rows(ui, menu)
    assert ui.menu_hits["page_row"] == -1 and "page 1/" not in " ".join(_rows(ui, menu))


def test_time_travel_keys_still_drive_the_time_window_not_the_menu():
    """The time-travel widget reads its own keys (keypress mode): a menu's paging must not take them."""
    ui = _ui()
    ui.menu = _menu(10)
    ui.mode = "keypress"
    ui.menu_hits = {"options": [], "page_row": -1}
    ui.handle_key("PGDN")
    assert ui.menu.page == 0                             # the menu was not turned
