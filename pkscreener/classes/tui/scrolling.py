"""Scroll position of one window (pure logic, no rich)."""


class ScrollState:
    """
    Vertical position is ``top`` (first visible line).  Tail windows (banner/progress, logs, live
    results) stay pinned to the newest line until the user scrolls up; the final-results window is
    *top anchored* so a freshly printed table is read from its first row.  The view reports the
    geometry back (``total``/``height``/``width``/``max_width``) so key handling can clamp.
    """

    def __init__(self, follow_tail=True):
        self.follow_tail = follow_tail
        self.following = follow_tail
        self.top = 0
        self.hscroll = 0
        self.total = 0
        self.height = 0
        self.width = 0
        self.max_width = 0

    # ------------------------------------------------------------ geometry
    @property
    def max_top(self):
        return max(0, self.total - self.height)

    @property
    def max_h(self):
        return max(0, self.max_width - self.width)

    def resolve(self, total, height, width, max_width):
        """Called by the view while rendering; returns the first visible line."""
        self.total, self.height, self.width, self.max_width = total, height, width, max_width
        self.top = self.max_top if self.following else min(max(0, self.top), self.max_top)
        self.hscroll = min(max(0, self.hscroll), self.max_h)
        return self.top

    # ------------------------------------------------------------- actions
    def scroll_v(self, delta):
        """delta > 0 scrolls down (towards newer lines)."""
        self.top = min(max(0, self.top + delta), self.max_top)
        self.following = self.follow_tail and self.top >= self.max_top

    def page(self, direction):
        """direction: -1 page up, +1 page down."""
        self.scroll_v(direction * max(1, self.height - 1))

    def scroll_h(self, delta):
        self.hscroll = min(max(0, self.hscroll + delta), self.max_h)

    def to_top(self):
        self.top, self.hscroll, self.following = 0, 0, False

    def to_bottom(self):
        self.top, self.hscroll, self.following = self.max_top, 0, self.follow_tail

    def reset(self):
        """Window was cleared: start again from the top (final) / pinned to the tail (others)."""
        self.top, self.hscroll, self.following = 0, 0, self.follow_tail

    def handle_key(self, key):
        """Standard window keys; returns True if the key was consumed."""
        if key == "UP":
            self.scroll_v(-1)
        elif key == "DOWN":
            self.scroll_v(1)
        elif key == "LEFT":
            self.scroll_h(-8)
        elif key == "RIGHT":
            self.scroll_h(8)
        elif key == "PGUP":
            self.page(-1)
        elif key == "PGDN":
            self.page(1)
        elif key == "HOME":
            self.to_top()
        elif key == "END":
            self.to_bottom()
        else:
            return False
        return True

    def describe(self):
        """Short position text for the window border, e.g. ``3-22/80 ◂8``."""
        if self.total <= 0:
            return ""
        last = min(self.total, self.top + self.height)
        h = f" ◂{self.hscroll}" if self.hscroll else ""
        more_r = " ▸" if self.hscroll < self.max_h else ""
        return f"{self.top + 1}-{last}/{self.total}{h}{more_r}"
