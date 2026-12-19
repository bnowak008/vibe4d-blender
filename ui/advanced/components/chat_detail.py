"""Plain-text disclosure for local model output and tool failures."""

from .base import UIComponent
from .chat_controls import ACCENT, ERROR, MUTED, SURFACE, fit, label, px
from ..types import EventType


class ChatDetail(UIComponent):
    def __init__(self, scroll, title, text="", *, live=False):
        super().__init__()
        self.style.border_width = 0
        self.scroll = scroll
        self.title = title
        self.text = text
        self.live = live
        self.error = not live
        self.expanded = False
        self.lines = []
        self._layout_key = None

    def append(self, chunk):
        self.text = (self.text + chunk)[-64000:]
        self._layout_key = None

    def refresh(self):
        old = self.bounds.height
        self.auto_resize_to_content(self.bounds.width)
        delta = self.bounds.height - old
        if delta:
            children = self.scroll.children
            for older in children[children.index(self) + 1 :]:
                older.bounds.y += delta
            self.scroll._update_content_bounds()

    def auto_resize_to_content(self, width):
        key = (width, self.live, self.expanded)
        if self._layout_key == key:
            return
        self._layout_key = key
        self.lines = []
        if self.expanded or self.live or self.error:
            source = (
                self.text
                if self.expanded
                else (
                    self.text[-800:] if self.live else self.text.splitlines()[0][:512]
                )
            )
            for raw in source.strip().expandtabs(4).splitlines():
                line = raw
                while line:
                    sample = line[:256]
                    part = fit(sample, width - px(24), px(12))
                    n = len(sample) if part == sample else max(1, len(part) - 1)
                    if n < len(line):
                        space = line.rfind(" ", 0, n)
                        if space > n // 2:
                            n = space + 1
                    self.lines.append(line[:n])
                    line = line[n:]
            if not self.expanded:
                self.lines = self.lines[-4:] if self.live else self.lines[:3]
        self.set_size(
            width, px(30) + len(self.lines) * px(17) + (px(8) if self.lines else 0)
        )

    def render(self, renderer):
        b = self.bounds
        renderer.draw_rounded_rect(b, SURFACE, px(7))
        top = b.y + b.height
        action = "Collapse" if self.expanded else "Expand"
        color = ERROR if self.error else ACCENT
        label(
            renderer,
            self.title,
            b.x + px(12),
            top - px(15),
            11,
            color,
            b.width - px(90),
        )
        label(renderer, action, b.x + b.width - px(62), top - px(15), 11, MUTED)
        for i, line in enumerate(self.lines):
            y = top - px(38) - i * px(17)
            if (
                self.scroll.bounds.y - px(12)
                <= y
                <= self.scroll.bounds.y + self.scroll.bounds.height + px(12)
            ):
                label(renderer, line, b.x + px(12), y, 12, MUTED)

    def handle_event(self, event):
        if event.event_type != EventType.MOUSE_PRESS:
            return False
        self.expanded = not self.expanded
        old = self.bounds.height
        self.refresh()
        # Keep the top of the disclosure in view when opening a long trace.
        self.scroll.scroll_to(y=max(0, self.scroll.scroll_y + self.bounds.height - old))
        return True
