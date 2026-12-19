"""Searchable conversation history for the active scene."""
import bpy

from .base_view import BaseView
from ..components import TextInput
from ..components.chat_controls import (
    ChatButton, LINE, MUTED, ACCENT, TEXT, SURFACE, HOVER,
    brand, input_style, label, place, px,
)
from ..components.scrollview import ScrollView, ScrollDirection
from ..types import Bounds
from ....utils.history_manager import history_manager


class ChatRow(ChatButton):
    def __init__(self, session, action):
        super().__init__(session["title"], action)
        self.chat_id = session["chat_id"]
        self.date = session["last_message_time"][:10]

    def render(self, renderer):
        b = self.bounds
        renderer.draw_rounded_rect(b, HOVER if self.is_pressed else SURFACE, px(8))
        label(renderer, self.text, b.x + px(12), b.y + px(39), 13, TEXT, b.width - px(24))
        current = self.chat_id == bpy.context.scene.kiln_current_chat_id
        detail = ("Current  ·  " if current else "") + self.date
        label(renderer, detail, b.x + px(12), b.y + px(16), 11, ACCENT if current else MUTED)


class HistoryView(BaseView):
    def create_layout(self, viewport_width, viewport_height):
        self.sessions = history_manager.get_all_chats(bpy.context)
        # Index human-readable conversation text once per visit. Exclude tool payloads.
        self.index = {}
        for message in bpy.context.scene.kiln_chat_messages:
            if message.role in ("user", "assistant"):
                self.index.setdefault(message.chat_id, []).append(message.content.casefold())
        search = input_style(TextInput(placeholder="Search conversations…", multiline=False,
                                       auto_resize=False, corner_radius=px(7)))
        search.on_change = self._filter
        scroll = ScrollView(0, 0, 1, 1, reverse_y_coordinate=True)
        scroll.scroll_direction = ScrollDirection.VERTICAL
        scroll.style.background_color = (0, 0, 0, 0)
        scroll.style.border_width = 0
        self.components = {
            "go_back_button": ChatButton("‹  Chat", self.callbacks["on_go_back"]),
            "new_chat_button": ChatButton("+ New", self._new, "secondary"),
            "search": search,
            "history_scrollview": scroll,
        }
        self.update_layout(viewport_width, viewport_height)
        self._filter("")
        return {"layouts": {}, "components": self.components, "all_components": self._get_all_components()}

    def get_focused_component(self):
        return self.components.get("search")

    def _new(self):
        history_manager.create_new_chat(bpy.context)
        self.callbacks["on_go_back"]()

    def _open(self, chat_id):
        history_manager.switch_to_chat(bpy.context, chat_id)
        self.callbacks["on_go_back"]()

    def _filter(self, query):
        scroll = self.components["history_scrollview"]
        scroll.clear_children()
        query = query.strip().casefold()
        for session in self.sessions:
            key = session["chat_id"]
            if query and not any(query in part for part in self.index.get(key, ())):
                continue
            row = ChatRow(session, lambda key=key: self._open(key))
            place(row, 0, len(scroll.children) * px(63), scroll.bounds.width - px(10), px(56))
            scroll.add_child(row)
        scroll.scroll_to_top()

    def update_layout(self, viewport_width, viewport_height):
        if not self.components:
            return
        c = self.components
        w, h = viewport_width, viewport_height
        place(c["go_back_button"], w - px(70), h - px(42), px(55), px(28))
        place(c["new_chat_button"], w - px(79), h - px(102), px(63), px(34))
        place(c["search"], px(16), h - px(102), w - px(103), px(34))
        scroll = c["history_scrollview"]
        place(scroll, px(16), px(12), w - px(22), h - px(136))
        for child in scroll.children:
            child.set_size(scroll.bounds.width - px(10), px(56))
        scroll._update_content_bounds()

    def draw_panel(self, renderer, width, height, manager):
        brand(renderer, px(26), height - px(28))
        label(renderer, "History", px(46), height - px(28), 17)
        renderer.draw_rect(Bounds(0, height - px(54), width, 1), LINE)
        if not self.components["history_scrollview"].children:
            text = "No matching conversations" if self.sessions else "No conversations yet"
            label(renderer, text, width // 2, height // 2, 14, MUTED, width - px(32), True)
