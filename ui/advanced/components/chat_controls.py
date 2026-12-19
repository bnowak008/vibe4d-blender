"""Small drawing and layout primitives shared by the Kiln views."""
import blf

from ..coordinates import CoordinateSystem
from ..types import Bounds
from .button import Button
from .send_button import SendButton

px = CoordinateSystem.scale_int
PANEL = (0.109, 0.113, 0.128, 1)
SURFACE = (0.156, 0.163, 0.183, 1)
HOVER = (0.205, 0.216, 0.242, 1)
LINE = (0.255, 0.264, 0.292, 1)
TEXT = (0.942, 0.941, 0.94, 1)
MUTED = (0.686, 0.708, 0.761, 1)
ACCENT = (1.0, 0.63, 0.39, 1)
ACTIVE = (0.32, 0.222, 0.17, 1)
GREEN = (0.44, 0.81, 0.64, 1)
ERROR = (1.0, 0.49, 0.46, 1)


def place(component, x, y, width, height):
    component.set_position(int(x), int(y))
    component.set_size(max(1, int(width)), max(1, int(height)))


def fit(text, width, size):
    """Measure the actual Blender font, including wide glyphs in model IDs."""
    blf.size(0, size)
    if blf.dimensions(0, text)[0] <= width:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if blf.dimensions(0, text[:mid] + "…")[0] <= width:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo] + "…" if lo else ""


def label(renderer, text, x, cy, size=12, color=TEXT, width=None, center=False):
    font = px(size)
    if width is not None:
        text = fit(text, width, font)
    if center:
        x -= int(renderer.get_text_dimensions(text, font)[0] / 2)
    renderer.draw_text(text, int(x), int(cy - font * .35), font, color)


def path(renderer, x, y, points, color):
    for a, b in zip(points, points[1:]):
        renderer.draw_line(x + px(a[0]), y + px(a[1]), x + px(b[0]), y + px(b[1]), color)


def brand(renderer, x, y):
    for offset in (0, -5):
        path(renderer, x, y + px(offset), [(-9, 0), (0, -5), (9, 0)], ACCENT)
    path(renderer, x, y, [(-9, 5), (0, 10), (9, 5), (0, 0), (-9, 5)], ACCENT)


class ChatButton(Button):
    """Keep Blender overlay input handling while drawing a compact button."""
    def __init__(self, text, action, kind="plain"):
        super().__init__(text, on_click=action)
        self.kind = kind
        self.active = False
        self.ready = False

    def render(self, renderer):
        b = self.bounds
        mid = b.y + b.height // 2
        cx = b.x + b.width // 2
        color = ACCENT if self.active else TEXT
        if self.kind in ("thinking", "permission"):
            renderer.draw_rounded_rect(b, HOVER if self.is_hovered else SURFACE, px(7))
            if self.kind == "thinking":
                label(renderer, "Thinking", b.x+px(9), mid, 11, TEXT)
                track = Bounds(b.x+b.width-px(34), mid-px(7), px(26), px(14))
                renderer.draw_rounded_rect(track, ACCENT if self.active else LINE, px(7))
                knob = track.x + px(14 if self.active else 2)
                renderer.draw_rounded_rect(Bounds(knob, mid-px(5), px(10), px(10)),
                                           PANEL if self.active else MUTED, px(5))
            else:
                label(renderer, self.text, b.x+px(9), mid, 11, ERROR if self.text == "Unrestricted" else ACCENT,
                      b.width-px(30))
                path(renderer, b.x+b.width-px(13), mid, [(-4,-2),(0,2),(4,-2)] if self.active
                     else [(-4,2),(0,-2),(4,2)], MUTED)
            return
        if self.kind == "option":
            renderer.draw_rounded_rect(b, HOVER if self.is_hovered else SURFACE, px(5))
            label(renderer, self.text, b.x+px(10), mid, 12, ACCENT if self.active else TEXT)
            label(renderer, self.description, b.x+px(103), mid, 11, MUTED, b.width-px(110))
            return
        if self.kind == "primary":
            renderer.draw_rounded_rect(b, TEXT if self.is_hovered else ACCENT, px(7))
            label(renderer, self.text, cx, mid, color=PANEL, width=b.width - px(8), center=True)
            return
        if self.active or self.is_hovered or self.kind in ("model", "prompt", "secondary"):
            fill = ACTIVE if self.active else HOVER if self.is_hovered else SURFACE
            renderer.draw_rounded_rect(b, fill, px(7))
        if self.kind == "model":
            renderer.draw_rounded_rect(Bounds(b.x + px(12), mid - px(3), px(7), px(7)),
                                       GREEN if self.ready else ACCENT, px(3))
            label(renderer, self.text, b.x + px(27), mid, width=b.width - px(56))
            path(renderer, b.x + b.width - px(16), mid, [(-4, 2), (0, -2), (4, 2)], MUTED)
        elif self.kind == "prompt":
            label(renderer, self.text, b.x + px(13), mid, width=b.width - px(49))
            path(renderer, b.x + b.width - px(19), mid, [(-4, -4), (4, 4), (-3, 4)], ACCENT)
            path(renderer, b.x + b.width - px(19), mid, [(4, 4), (4, -3)], ACCENT)
        elif self.kind == "close":
            for direction in (-1, 1):
                path(renderer, cx, mid, [(-5, -5 * direction), (5, 5 * direction)], MUTED)
        else:
            label(renderer, self.text, cx, mid, color=color if self.active or self.is_hovered else MUTED,
                  width=b.width - px(5), center=True)


class SubmitButton(SendButton):
    def render(self, renderer):
        b = self.bounds
        x, y = b.x + b.width // 2, b.y + b.height // 2
        fill = ACCENT if self.is_send_mode else ERROR
        renderer.draw_rounded_rect(b, TEXT if self.is_hovered else fill, px(9))
        if self.is_send_mode:
            renderer.draw_rect(Bounds(x - px(1), y - px(7), px(2), px(14)), PANEL)
            for offset in (0, -1):
                path(renderer, x, y + offset, [(-6, 1), (0, 7), (6, 1)], PANEL)
        else:
            renderer.draw_rounded_rect(Bounds(x - px(5), y - px(5), px(10), px(10)), PANEL, px(2))


def input_style(field):
    field.style.padding = px(8)
    field.style.font_size = px(13)
    field.style.background_color = field.style.focus_background_color = SURFACE
    field.style.border_color = LINE
    field.style.focus_border_color = ACCENT
    field.style.border_width = 1
    field.style.text_color = TEXT
    return field
