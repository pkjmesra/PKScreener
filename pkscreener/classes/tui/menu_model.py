"""Pure selection logic for the arrow-key driven menu list."""
import re
from dataclasses import dataclass

_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def strip_ansi(text):
    return _ANSI.sub("", str(text))


@dataclass
class MenuItem:
    key: str
    label: str
    special: bool = False  # rendered on its own line / highlighted in the classic UI


def items_from_menus(menu_objects):
    """Build items from ``menu`` objects (see MenuOptions.menu)."""
    items = []
    for m in menu_objects:
        label = strip_ansi(getattr(m, "menuText", "")).strip()
        if label.startswith("~"):
            try:
                label = strip_ansi(m.renderSpecial(m.menuKey)).strip()
            except Exception:
                label = label.lstrip("~").strip()
        items.append(MenuItem(str(m.menuKey), " ".join(label.split()), bool(getattr(m, "isException", False))))
    return items


PAGE_SIZE = 4   # menu options per page in the Command window


class MenuList:
    """Highlight + typed-buffer state for one menu prompt, shown ``PAGE_SIZE`` options at a time."""

    def __init__(self, items, default=None, title=""):
        self.items = list(items)
        self.title = title
        self.default = default
        self.buffer = ""
        self.index = 0
        if default is not None:
            self.select_key(default)

    # -------------------------------------------------------------- movement
    def select_key(self, key):
        for i, it in enumerate(self.items):
            if it.key.upper() == str(key).upper():
                self.index = i
                return True
        return False

    def move(self, delta):
        if self.items:
            self.index = (self.index + delta) % len(self.items)
        self.buffer = ""

    def home(self):
        self.index = 0
        self.buffer = ""

    def end(self):
        self.index = max(0, len(self.items) - 1)
        self.buffer = ""

    # ------------------------------------------------------------------ pages
    def page_count(self):
        return max(1, -(-len(self.items) // PAGE_SIZE))

    @property
    def page(self):
        """Page of the highlighted option (0-based)."""
        return self.index // PAGE_SIZE

    def page_span(self, page=None):
        """(start, end) indexes of the options on ``page`` (default: the page of the highlight)."""
        page = self.page if page is None else page
        start = page * PAGE_SIZE
        return start, min(start + PAGE_SIZE, len(self.items))

    def turn_page(self, delta):
        """Show the next/previous page (wrapping); the highlight keeps its place within the page."""
        if not self.items:
            return
        offset = self.index % PAGE_SIZE
        start, end = self.page_span((self.page + delta) % self.page_count())
        self.index = min(start + offset, end - 1)
        self.buffer = ""

    # ----------------------------------------------------------- typed input
    def type_char(self, ch):
        self.buffer += ch
        self._follow_buffer()

    def backspace(self):
        self.buffer = self.buffer[:-1]
        self._follow_buffer()

    def clear_buffer(self):
        self.buffer = ""

    def _follow_buffer(self):
        if not self.buffer:
            return
        want = self.buffer.upper()
        for i, it in enumerate(self.items):
            if it.key.upper() == want:
                self.index = i
                return
        for i, it in enumerate(self.items):
            if it.key.upper().startswith(want):
                self.index = i
                return

    # ---------------------------------------------------------------- result
    @property
    def current(self):
        return self.items[self.index] if self.items else None

    def result(self):
        """Typed text wins (free-form answers keep working); else highlighted key."""
        if self.buffer:
            return self.buffer
        if self.current is not None:
            return self.current.key
        return ""

    @staticmethod
    def window(total, index, height):
        """Return (start, end) of the slice to show so ``index`` stays visible."""
        if height <= 0 or total <= height:
            return 0, total
        start = min(max(0, index - height // 2), total - height)
        return start, start + height


_ITEM = re.compile(r"^\s*([A-Za-z0-9]{1,4})\s*>\s*(\S.*?)\s*$")
_YES_NO = re.compile(r"[\(\[]\s*([Yy])\s*/\s*([Nn])\s*[\)\]]")
_DEFAULT = re.compile(r"default(?:\s+is|\s+menu)?\s*[=:]?\s*([A-Za-z0-9_.\-]+)", re.I)
_CONFIRM = re.compile(r"press\s.*(enter|any\s*key)|<enter>\s*to", re.I)


def is_confirm_prompt(prompt):
    return bool(_CONFIRM.search(strip_ansi(prompt)))


def parse_default(prompt):
    m = _DEFAULT.search(strip_ansi(prompt))
    return m.group(1).rstrip(".)") if m else None


def parse_yes_no(prompt):
    """Return a Yes/No MenuList for prompts such as 'Continue? (Y/N)' or '[Y/n]'."""
    plain = strip_ansi(prompt)
    m = _YES_NO.search(plain)
    if not m:
        return None
    default = "N" if m.group(2) == "N" and m.group(1) == "y" else "Y"
    if m.group(1) == "y" and m.group(2) == "N":
        default = "N"
    dm = parse_default(plain)
    if dm and dm.upper() in ("Y", "N"):
        default = dm.upper()
    return MenuList([MenuItem("Y", "Yes"), MenuItem("N", "No")], default=default, title=plain.strip())


def parse_listed_items(lines, max_back=80):
    """
    Recover ``key > label`` choices that the app printed as plain text just
    before prompting (menus that do not go through ``menus``).  Scans backwards
    from the end for one contiguous block of such lines.
    """
    items, seen_block, blanks_after = [], False, 0
    for raw in reversed(lines[-max_back:]):
        plain = strip_ansi(raw)
        if not plain.strip():
            if seen_block:
                blanks_after += 1
                if blanks_after > 1:
                    break
            continue
        parts = [p for p in plain.split("\t") if p.strip()] or [plain]
        matched = [_ITEM.match(p) for p in parts]
        if all(matched):
            seen_block = True
            blanks_after = 0
            items[:0] = [MenuItem(m.group(1), " ".join(m.group(2).split())) for m in matched]
        elif seen_block:
            break
    return items
