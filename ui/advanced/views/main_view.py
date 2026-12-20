"""
Main view for the AI chat interface.
"""

import json
import logging
import time
import re
from typing import Dict, Any

import bpy

from .base_view import BaseView
from ..components import TextInput
from ..components.icon_button import IconButton
from ..components.scrollview import ScrollView, ScrollDirection
from ..components.chat_controls import (
    ChatButton, SubmitButton, brand, label, px, place,
    PANEL, MUTED, TEXT, LINE, SURFACE, HOVER, ACCENT,
)
from ..theme import get_themed_style
from ..types import Bounds
from ..unified_styles import Styles

logger = logging.getLogger(__name__)


class MainView(BaseView):
    """Main view for the AI chat interface."""

    mode = "Ask"
    PLACEHOLDERS = {
        "Ask": "Ask about your scene…",
        "Plan": "What would you like to plan?",
        "Agent": "Describe an edit to make…",
    }
    STARTERS = {
        "Ask": (
            ("Inspect my selection", "Describe the selected objects, their dimensions and modifiers."),
            ("Explain the scene", "Summarize this scene and suggest one useful improvement."),
            ("Help with lighting", "How could I light the active object for a product shot?"),
        ),
        "Plan": (
            ("Plan a studio setup", "Plan a small product studio with soft lighting and a seamless backdrop."),
            ("Prepare a model for export", "Make an export checklist for the selected objects."),
            ("Design a turntable animation", "Plan a smooth turntable animation of the selection."),
        ),
        "Agent": (
            ("Create a brass sphere", "Create a sphere at [3, 0, 1] with a brass material, metallic 1 and roughness 0.35."),
            ("Double the height", "Double only the selected object's local Z scale."),
            ("Light and frame my selection", "Add a soft area light and a 50 mm camera framing the selected meshes. Keep the render camera."),
        ),
    }
    PERMISSIONS = {"Restricted": "Scene tools only",
                   "Standard": "Review Python first",
                   "Unrestricted": "Auto-run Python"}
    review = None
    continuation = None
    reasoning_card = None
    project_plan = None
    quality = "Standard"
    QUALITY = {"Draft":"Blockout · no preview","Standard":"Complete · up to 2 views","High":"Detail · up to 4 views","Ultra":"Refine · up to 6 views"}
    live_stats = None

    def set_stats(self, stats):
        resize = bool(self.live_stats) != bool(stats)
        self.live_stats=stats
        if resize and self.components and hasattr(self,"_panel_size"):
            self.update_layout(*self._panel_size)


    def set_project_plan(self, plan):
        """Pin the latest model-reported milestone independently of scroll position."""
        if plan == self.project_plan:
            return
        self.project_plan = plan
        if self.components and hasattr(self, "_panel_size"):
            self.update_layout(*self._panel_size)

    @staticmethod
    def latest_project_plan(messages):
        for message in reversed(messages):
            if message.get("role") != "tool":
                continue
            try:
                result = json.loads(message["content"])
            except (KeyError, TypeError, ValueError):
                continue
            if not isinstance(result, dict) or result.get("tool") != "update_plan" or not result.get("success"):
                continue
            data = result.get("data")
            if not isinstance(data, dict):
                continue
            steps, done = data.get("steps"), data.get("completed")
            if (isinstance(steps, list) and 1 <= len(steps) <= 20
                    and all(isinstance(step, str) for step in steps)
                    and type(done) is int and 0 <= done <= len(steps)):
                return data
        return None

    def _plan_height(self, height):
        if height < px(445):
            return 0
        return (px(33) if self.project_plan else 0)+(px(29) if self.live_stats else 0)

    def create_layout(self, viewport_width, viewport_height):
        self.menu_open = False
        self.preference_error = ""
        scroll = ScrollView(0, 0, 1, 1, reverse_y_coordinate=False)
        scroll.style.background_color = (0, 0, 0, 0)
        scroll.style.border_width = 0
        scroll.scroll_direction = ScrollDirection.VERTICAL
        field = TextInput(placeholder=self._prompt_hint(), multiline=True,
                          auto_resize=False, corner_radius=px(8))
        field.style = get_themed_style("input")
        field.style.padding = px(8)
        field.style.font_size = px(13)
        field.style.background_color = field.style.focus_background_color = SURFACE
        field.style.border_width = 0
        field.style.text_color = TEXT
        field.on_image_paste = self._paste_image
        field.on_submit = self.callbacks.get("on_send")
        self.components = c = {
            "model_dropdown": ChatButton("", self._handle_model_button_click, "model"),
            "add_button": ChatButton("+ New", self._handle_add_click),
            "history_button": IconButton("history", on_click=self._handle_history_click),
            "settings_button": IconButton("settings", on_click=self._handle_settings_click),
            "close_button": ChatButton("", self._handle_close_click, "close"),
            "message_scrollview": scroll,
            "text_input": field,
            "attachment": ChatButton("× Image" if self.reference else "+ Image",self._attach_click),
            "send_button": SubmitButton(on_click=field.on_submit),
            "thinking": ChatButton("Thinking", self._toggle_thinking, "thinking"),
            "quality": ChatButton("", self._toggle_quality, "permission"),
            "permission": ChatButton("", self._toggle_permissions, "permission"),
            "continue": ChatButton("Continue", self.resume_rounds, "primary"),
        }
        c["continue"].visible = self.continuation is not None
        for key, text, action in (
            ("approve", "Run once", lambda: self._decide(True)),
            ("decline", "Decline", lambda: self._decide(False)),
            ("previous", "‹ Back", lambda: self._page(-1)),
            ("next", "Next ›", lambda: self._page(1)),
        ):
            c[key] = ChatButton(text, action, "primary" if key == "approve" else "secondary")
            c[key].visible = False
        for key in ("history_button", "settings_button"):
            c[key].style.background_color = PANEL
            c[key].style.focus_background_color = HOVER
            c[key].style.border_width = 0
        for mode in self.STARTERS:
            c[mode] = ChatButton(mode, lambda mode=mode: self._select_mode(mode))
        for i in range(3):
            c[f"starter_{i}"] = ChatButton("", lambda i=i: self._insert_prompt(i), "prompt")
        for level, description in self.PERMISSIONS.items():
            c[level] = ChatButton(level, lambda level=level: self._save_choice(level), "option")
            c[level].description = description
        for level, description in self.QUALITY.items():
            key="quality_"+level
            c[key]=ChatButton(level,lambda key=key:self._save_choice(key),"option")
            c[key].description=description
        self._select_mode(self.mode)
        self._update_model_button_text()
        self._setup_unfocus_handlers(c)
        self.update_layout(viewport_width, viewport_height)
        self._load_existing_chat_history()
        self._restore_unsent_text_for_current_chat()
        self._setup_text_input_change_handler()
        self._sync_starters()
        return {"layouts": {}, "components": c, "all_components": self._get_all_components()}

    reference = None

    def set_reference(self, image):
        if self.reference:
            self.reference.preview.cleanup()
        self.reference=image
        self.preference_error=""
        if self.components:
            self.components["attachment"].set_text("× Image" if image else "+ Image")
            self.components["attachment"].active = bool(image)
            self.components["text_input"].placeholder = self._prompt_hint()
            self.update_layout(*self._panel_size)
            self._redraw_review()

    def _attach_click(self):
        if self.reference:
            self.set_reference(None)
        else:
            bpy.ops.kiln.reference_image("INVOKE_DEFAULT")

    def _paste_image(self):
        from ..reference import paste
        if self.review or not self.components["send_button"].is_send_mode:
            return
        try:
            self.set_reference(paste())
        except Exception as exc:
            logger.info(f"Image paste unavailable: {exc}")
            self.preference_error="Try + Image"
            self._redraw_review()

    def _prompt_hint(self):
        if self.reference:
            return "Describe what to match…" if self.mode == "Agent" else "Ask about the image…"
        return self.PLACEHOLDERS[self.mode]

    def _select_mode(self, mode):
        if not self.components["send_button"].is_send_mode:
            return
        self.mode = mode
        self._close_permissions()
        for name in self.STARTERS:
            self.components[name].active = name == mode
        for i, (title, _) in enumerate(self.STARTERS[mode]):
            self.components[f"starter_{i}"].set_text(title)
        self.components["text_input"].placeholder = self._prompt_hint()
        if hasattr(self,"_panel_size"):
            self.update_layout(*self._panel_size)

    def sync_controls(self):
        c = self.components
        if not c or "thinking" not in c:
            return
        idle = c["send_button"].is_send_mode and not self.review
        c["attachment"].visible = idle
        c["permission"].visible = idle and self.mode == "Agent"
        c["thinking"].visible = idle and getattr(self, "local_provider", False)
        if not c["permission"].visible:
            self.menu_open = False
        c["quality"].visible = c["permission"].visible
        c["quality"].active = self.menu_open=="quality"
        for level in self.QUALITY:
            c["quality_"+level].visible = c["quality"].active
            c["quality_"+level].active = self.quality==level
        c["permission"].active = bool(self.menu_open and self.menu_open!="quality")
        for level in self.PERMISSIONS:
            c[level].visible = c["permission"].active
            c[level].active = level == getattr(self, "permission", None)

    def _close_permissions(self):
        self.menu_open = False
        self.sync_controls()

    def _toggle_permissions(self):
        self.menu_open = not self.components["permission"].active
        self.sync_controls()

    def _toggle_quality(self):
        self.menu_open = False if self.menu_open=="quality" else "quality"
        self.sync_controls()

    def _toggle_thinking(self):
        self._save_choice()

    def _save_choice(self, level=None):
        from ....utils.storage import config_storage
        if not self.components["send_button"].is_send_mode or self.review:
            return
        cfg = config_storage.load_provider_config()
        if level is None:
            if cfg["type"] != "openai_compat":
                return
            cfg["fast_response"] = not cfg["fast_response"]
        elif level.startswith("quality_") and level[8:] in self.QUALITY and self.mode=="Agent":
            cfg["quality"]=level[8:]
        elif level in self.PERMISSIONS and self.mode == "Agent":
            cfg["agent_permission"] = level
        else:
            return
        if cfg["type"] == "openrouter":
            cfg["api_key"] = None
        self.preference_error = "" if config_storage.save_provider_config(cfg) else "Save failed"
        self.menu_open = False
        self._update_model_button_text()

    def _insert_prompt(self, index):
        field = self.components["text_input"]
        if field.get_text().strip():
            return
        prompt = self.STARTERS[self.mode][index][1]
        field.set_text(prompt)
        field.cursor_row, field.cursor_col = 0, len(prompt)
        if field.ui_state:
            field.ui_state.set_focus(field)
        self._sync_starters()

    def _sync_starters(self):
        c = self.components
        show = (not self.review and not self.reference and not c["message_scrollview"].children and not c["text_input"].get_text().strip()
                and c["message_scrollview"].bounds.height >= px(235))
        for i in range(3):
            c[f"starter_{i}"].visible = show
        return show

    def update_layout(self, viewport_width, viewport_height):
        if not self.components:
            return
        c = self.components
        self._panel_size = w, h = viewport_width, viewport_height
        pad = px(16 if w >= px(315) else 10)
        place(c["model_dropdown"], pad, h - px(88), w - 2 * pad, px(32))
        right = w - pad
        for name, width in (("close_button", 26), ("settings_button", 30),
                            ("history_button", 30), ("add_button", 53)):
            right -= px(width)
            place(c[name], right, h - px(42), px(width), px(28))
        compact = h < px(445)
        field_y = px(54)
        field_h = px(42 if compact else 64)
        inset = field_h if self.reference else 0
        place(c["text_input"], pad + px(4) + inset, field_y, w - 2 * pad - px(8)-inset, field_h)
        place(c["send_button"], w - pad - px(39), px(20), px(30), px(30))
        place(c["continue"], w-pad-px(102), field_y+field_h+px(12), px(102), px(27))
        row_y = field_y + field_h + px(11)
        right = w - pad
        place(c["permission"], right-px(109), row_y, px(109), px(27))
        place(c["thinking"], right-px(217), row_y, px(102), px(27))
        narrow=w<px(359)
        place(c["quality"], pad, row_y + (px(32) if narrow else 0), px(120), px(27))
        popup = min(w-2*pad, px(278))
        for i, level in enumerate(self.QUALITY):
            place(c["quality_"+level],pad,row_y+px((65 if narrow else 33)+(3-i)*34),popup,px(34))
        for i, level in enumerate(self.PERMISSIONS):
            place(c[level], right-popup, row_y+px((65 if narrow else 33)+(2-i)*34), popup, px(34))
        image_w = px(65 if w>=px(300) else 54)
        place(c["attachment"], w-pad-px(44)-image_w, px(21), image_w, px(28))
        tab_width = min(px(56), (w - 2 * pad - px(55)-image_w) // len(self.STARTERS))
        for i, name in enumerate(self.STARTERS):
            place(c[name], pad + px(7) + i * tab_width, px(21), tab_width - px(2), px(28))
        scroll = c["message_scrollview"]
        old_width = scroll.bounds.width
        bottom = field_y + field_h + px(42) + (px(32) if narrow and self.mode=="Agent" else 0)
        place(scroll, 0, bottom, w, h - bottom - px(103) - self._plan_height(h))
        center = bottom + scroll.bounds.height // 2
        width = min(px(338), w - 2 * pad)
        for i in range(3):
            place(c[f"starter_{i}"], (w - width) // 2, center - px(14 + i * 45), width, px(37))
        if old_width != w:
            self._reflow_messages(scroll)
        scroll.update_layout()
        self._sync_starters()

    def _reflow_messages(self, scroll):
        # New messages are appended at the bottom. Reflow from newest to oldest.
        margin = px(20)
        width = max(1, scroll.bounds.width - margin * 2 - scroll.scrollbar_width)
        y = 0
        previous = None
        for child in scroll.children:
            if hasattr(child, "auto_resize_to_content"):
                child.auto_resize_to_content(width)
            assistant = child.style.border_width == 0
            if previous is not None:
                y += (Styles.get_same_role_message_gap() if assistant == previous
                      else Styles.get_different_role_message_gap())
            x = margin if assistant else scroll.bounds.width - margin - child.bounds.width
            child.set_position(x, y)
            y += child.bounds.height
            previous = assistant
        scroll._update_content_bounds()

    def draw_panel(self, renderer, width, height, manager):
        c = self.components
        if self.review:
            self._draw_review(renderer, width, height)
            return
        model = c["model_dropdown"].bounds
        pad = model.x
        brand(renderer, pad + px(10), height - px(28))
        if c["add_button"].bounds.x > pad + px(70):
            label(renderer, "Kiln", pad + px(29), height - px(28), 18)
        strip = self._plan_height(height)
        if strip and self.project_plan:
            steps = self.project_plan["steps"]
            done = self.project_plan["completed"]
            status = steps[done] if done < len(steps) else "Plan finished · Review the result"
            y = model.y - px(17)
            label(renderer, f"Agent  {done}/{len(steps)}", pad, y, 11, ACCENT)
            label(renderer, status, pad + px(77), y, 11, TEXT, model.width - px(77))
            renderer.draw_rect(Bounds(pad, y - px(15), model.width, px(2)), LINE)
            if done:
                renderer.draw_rect(Bounds(pad, y - px(15), int(model.width * done / len(steps)), px(2)), ACCENT)
        if strip and self.live_stats:
            st=self.live_stats
            y=model.y-strip+px(8)
            progress=[self.quality, f"{st['ok']} done"]
            if st["views"]:
                progress.append(f"{st['views']} views")
            if st["failed"]:
                progress.append(f"{st['failed']} failed")
            if st["skipped"]:
                progress.append(f"{st['skipped']} skipped")
            label(renderer," · ".join(progress),pad,y,11,MUTED,model.width)
        renderer.draw_rect(Bounds(0, model.y - px(12) - strip, width, 1), LINE)
        field = c["text_input"]
        frame = Bounds(pad, px(12), width - 2 * pad, field.bounds.y + field.bounds.height - px(8))
        renderer.draw_rounded_rect(frame, SURFACE, px(12))
        renderer.draw_rounded_rect_outline(frame, ACCENT if field.focused else LINE, 1, px(12))
        if self.reference:
            thumb=self.reference.preview
            size=field.bounds.height-px(6)
            scale=size/max(thumb.width,thumb.height)
            place(thumb,pad+px(9),field.bounds.y+px(3),thumb.width*scale,thumb.height*scale)
            thumb.render(renderer)
        selected = bpy.context.selected_objects
        summary = "Nothing selected"
        if selected:
            summary = selected[0].name if len(selected) == 1 else f"{len(selected)} selected"
        cy = frame.y + frame.height + px(18)
        if self.continuation:
            label(renderer, f"Paused · {self.continuation[0]} rounds", pad, cy, 11, ACCENT, frame.width-px(108))
        elif manager._is_generating:
            now = time.monotonic()
            elapsed = int(now - manager.generation_started)
            idle = int(now - manager.last_stream_activity)
            phase = manager.stream_phase
            state = {
                "preparing": "Preparing request",
                "connecting": "Contacting server",
                "retry": "Retrying printed tool call",
                "connected": "Server connected",
                "reasoning": "Model reasoning",
                "tool": "Preparing tool call",
                "text": "Responding",
            }.get(phase, "Waiting for model")
            if phase=="reconstructing":
                state="Building reference mesh"
            elif phase=="rendering":
                state="Rendering in Blender"
            elif manager._active_tool_components:
                state = f"Running step {len(manager._conversation_tracking['tool_responses']) + 1}"
            elif idle >= 10 and phase != "connecting":
                state = f"No data for {idle}s"
            label(renderer, f"{state}  ·  {elapsed}s", pad, cy, 11, ACCENT, frame.width - px(75))
            label(renderer, "Esc to stop", width - pad - px(61), cy, 11, MUTED)
        else:
            editable = self.mode == "Agent"
            if not editable:
                label(renderer, "Read only", width-pad-px(60), cy, 11, MUTED)
            right = width - pad - px(115 if editable else 69)
            if c["thinking"].visible:
                c["thinking"].set_position(right-px(102), c["thinking"].bounds.y)
                right -= px(108)
            if editable and width>=px(359):
                pad+=px(127)
            if right-pad > px(40):
                label(renderer, self.preference_error or summary, pad, cy, 11,
                      ACCENT if self.preference_error else MUTED, right-pad)
        if self._sync_starters():
            y = c["starter_0"].bounds.y + px(37)
            title = {"Ask": "Explore your scene", "Plan": "Plan your next steps",
                     "Agent": "Edit your scene"}[self.mode]
            label(renderer, title, width // 2, y + px(60), 21, TEXT, frame.width, True)
            label(renderer, "Pick a prompt to edit before sending.", width // 2,
                  y + px(31), 12, MUTED, frame.width, True)

    def pause_rounds(self, rounds, resume):
        self.end_reasoning()
        self.continuation = (rounds, resume)
        self.components["continue"].visible = True
        self._redraw_review()

    def resume_rounds(self):
        if self.continuation:
            _, resume = self.continuation
            self.clear_pause()
            resume()

    def clear_pause(self):
        self.continuation = None
        if "continue" in self.components:
            self.components["continue"].visible = False

    def receive_reasoning(self, chunk):
        from ..components.chat_detail import ChatDetail
        scroll = self.get_message_scrollview()
        if not scroll:
            return
        card = self.reasoning_card
        if card is None or card not in scroll.children:
            card = self.reasoning_card = ChatDetail(scroll, "Model reasoning", live=True)
            card.append(chunk)
            # The pending reply occupies the bottom row.
            scroll.children.insert(1 if scroll.children else 0, card)
            self._reflow_messages(scroll)
            self._last_reasoning_layout = time.monotonic()
        else:
            card.append(chunk)
            if time.monotonic() - self._last_reasoning_layout >= 0.15:
                card.refresh()
                self._last_reasoning_layout = time.monotonic()

    def end_reasoning(self):
        card, self.reasoning_card = self.reasoning_card, None
        if card and card in card.scroll.children:
            card.live = False
            card.refresh()

    def show_failure(self, result, replace=None):
        from ..components.chat_detail import ChatDetail
        data = result.get("data")
        reason = data.get("result") if isinstance(data, dict) else data
        if result.get("success") or result.get("skipped") or not isinstance(reason, str) or not reason.strip():
            return False
        scroll = self.get_message_scrollview()
        if not scroll:
            return False
        name = result.get("tool", "Tool").replace("_", " ").capitalize()
        card = ChatDetail(scroll, f"{name} failed", reason.strip())
        if replace in scroll.children:
            scroll.children[scroll.children.index(replace)] = card
            replace.cleanup()
        else:
            scroll.children.insert(0, card)
        self._reflow_messages(scroll)
        return True

    def revert_prompt(self, message_id):
        from ....utils import checkpoints
        from ....utils.history_manager import history_manager
        if self.review or not self.components["send_button"].is_send_mode:
            return
        msg = history_manager.get_message_by_id(bpy.context, message_id)
        if not msg or not checkpoints.available(message_id):
            self.preference_error = "Checkpoint unavailable"
            return
        def decide(approved):
            if not approved:
                return
            def apply():
                try:
                    if not self.components or not self.components["send_button"].is_send_mode:
                        return
                    draft = checkpoints.restore(message_id)
                    self.set_reference(None)
                    self._load_existing_chat_history()
                    field = self.components["text_input"]
                    field.set_text(draft)
                    field.cursor_row = draft.count("\n")
                    field.cursor_col = len(draft.split("\n")[-1])
                    if field.ui_state:
                        field.ui_state.set_focus(field)
                except Exception as exc:
                    self.show_review("Revert unavailable", str(exc), lambda _: None)
                    self.components["approve"].set_text("OK")
                    self.components["decline"].visible = False
                self._redraw_review()
            bpy.app.timers.register(apply, first_interval=.01)
        self.show_review("Revert to before this prompt?",
            "Restore Blender to the state before this message. This also undoes later manual edits and changes from other chats. Files already exported stay on disk.\n\n"
            "This prompt and later messages in this chat will be removed. Its text replaces the current draft.\n\n"+msg["content"], decide)
        self.components["approve"].set_text("Revert")

    def show_review(self, title, content, decide):
        if not self.components or self.review:
            raise ValueError("Open Kiln chat to review this action.")
        self.review = (title, content, decide)
        self._review_page = 0
        self._review_size = None
        self._pages = 1
        self._prior_visibility = {k: c.visible for k, c in self.components.items()}
        field = self.components["text_input"]
        if field.ui_state:
            field.ui_state.set_focus(None)
        for key, component in self.components.items():
            component.visible = key in ("approve", "decline")
        self.components["approve"].set_text({
            "Cancel render?":"Cancel render", "Export model?":"Export once",
            "Render still?":"Render once", "Delete objects?":"Delete", "Join meshes?":"Join"
        }.get(title,"Run once"))
        self._redraw_review()

    def _redraw_review(self):
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                if area.type == "VIEW_3D":
                    area.tag_redraw()

    def close_review(self):
        if self.review:
            self.review = None
            self._review_lines = []
            for key, visible in self._prior_visibility.items():
                self.components[key].visible = visible
            self._redraw_review()

    def _decide(self, approved):
        if self.review:
            decide = self.review[2]
            self.close_review()
            decide(approved)

    def _page(self, delta):
        if self.review:
            self._review_page = max(0, min(self._review_page + delta, self._pages - 1))
            self._redraw_review()

    def _draw_review(self, renderer, width, height):
        from ..components.chat_controls import fit, ERROR
        title, content, _ = self.review
        x = px(16)
        w = width - 2*x
        label(renderer, title, x, height-px(30), 17)
        warning = {
            "Review Python":"Python can change files and your scene.",
            "Export model?":"Writes a new file. Undo cannot remove it.",
            "Render still?":"Skips compositor and sequencer.",
            "Render and share preview?":"Sends a camera image to the displayed endpoint.",
            "Revert to before this prompt?":"Later Blender edits will be undone.",
            "Revert unavailable":"The conversation was not trimmed.",
            "Delete objects?":"Removes named objects from the scene.",
            "Join meshes?":"Combines meshes into the first object.",
        }.get(title,"This will stop a render job.")
        label(renderer, warning, x, height-px(60), 11, ERROR, w)
        if not title.startswith("Revert"):
            label(renderer, "Decline stops all remaining steps.", x, height-px(80), 11, MUTED, w)
        renderer.draw_rounded_rect(Bounds(x, px(104), w, max(1, height-px(202))), SURFACE, px(8))
        rows = max(1, (height-px(218)) // px(18))
        if self._review_size != (w, rows):
            self._review_lines = []
            for line in content.split("\n"):
                # Reveal control characters and preserve source indentation.
                line = "".join(ch if ch.isprintable() else ascii(ch)[1:-1] for ch in line)
                if not line:
                    self._review_lines.append("")
                offset = 0
                while offset < len(line):
                    sample = line[offset:offset + 256]
                    part = fit(sample, w-px(20), px(12))
                    count = len(sample) if part == sample else max(1, len(part)-1)
                    self._review_lines.append(sample[:count])
                    offset += count
            self._pages = max(1, (len(self._review_lines)+rows-1)//rows)
            self._review_size = (w, rows)
            self._review_page = 0
        start = self._review_page * rows
        for i, line in enumerate(self._review_lines[start:start+rows]):
            label(renderer, line, x+px(10), height-px(117)-i*px(18), 12)
        c = self.components
        c["previous"].visible = self._review_page > 0
        c["next"].visible = self._review_page < self._pages-1
        place(c["previous"], x, px(66), px(66), px(28))
        place(c["next"], width-x-px(66), px(66), px(66), px(28))
        label(renderer, f"{self._review_page+1} / {self._pages}", width//2, px(80), 11, MUTED, center=True)
        half = (w-px(8))//2
        place(c["decline"], x, px(16), half, px(36))
        place(c["approve"], width-x-half, px(16), half, px(36))

    def get_focused_component(self):
        """Get the component that should be focused by default."""
        return self.components.get('text_input')

    def get_send_text(self) -> str:
        """Get text from the text input component."""
        text_input = self.components.get('text_input')
        if text_input and hasattr(text_input, 'get_text'):
            return text_input.get_text().strip()
        return ""

    def clear_send_text(self):
        """Clear text from the text input component."""
        text_input = self.components.get('text_input')
        if text_input and hasattr(text_input, 'set_text'):
            text_input.set_text("")

    def get_message_scrollview(self):
        """Get the message scrollview component."""
        return self.components.get('message_scrollview')

    def _handle_add_click(self):
        if self.callbacks.get("on_add"):
            self.callbacks["on_add"]()
        scroll = self.get_message_scrollview()
        if scroll and not scroll.children:
            self._show_empty_chat_message(scroll)

    def _handle_history_click(self):
        if self.callbacks.get("on_history"):
            self.callbacks["on_history"]()

    def _handle_settings_click(self):
        if self.callbacks.get("on_settings"):
            self.callbacks["on_settings"]()

    def _handle_close_click(self):
        """Handle close button click - close the overlay."""
        try:
            bpy.ops.kiln.close_advanced_ui()
        except Exception as e:
            logger.error(f"Failed to close UI: {e}")

    def _setup_unfocus_handlers(self, components: Dict[str, Any]):
        """Set up click handlers to unfocus text input for components that don't have specific handlers."""

        def create_unfocus_click_handler():
            """Create a generic unfocus handler that removes focus from text input."""

            def handle_unfocus_click():
                text_input = components.get('text_input')
                if text_input and hasattr(text_input, 'ui_state') and text_input.ui_state:
                    text_input.ui_state.set_focus(None)

            return handle_unfocus_click

        message_scrollview = components.get('message_scrollview')
        if message_scrollview:

            original_handle_event = message_scrollview.handle_event

            def scrollview_handle_event(event):
                try:

                    logger.debug(
                        f"ScrollView: Trying original handler for {event.event_type} at ({event.mouse_x}, {event.mouse_y})")
                    handled = original_handle_event(event)
                    if handled:
                        logger.debug(f"ScrollView: Original handler consumed {event.event_type}")
                        return True

                    from ..types import EventType
                    if (event.event_type == EventType.MOUSE_PRESS and
                            event.data.get('button') == 'LEFT' and
                            message_scrollview.bounds.contains_point(event.mouse_x, event.mouse_y)):

                        content_width = message_scrollview.bounds.width
                        content_height = message_scrollview.bounds.height

                        if message_scrollview.show_scrollbars:
                            from ..components.scrollview import ScrollDirection
                            if (message_scrollview.scroll_direction in [ScrollDirection.VERTICAL,
                                                                        ScrollDirection.BOTH] and
                                    message_scrollview.max_scroll_y > 0):
                                content_width -= message_scrollview.scrollbar_width
                            if (message_scrollview.scroll_direction in [ScrollDirection.HORIZONTAL,
                                                                        ScrollDirection.BOTH] and
                                    message_scrollview.max_scroll_x > 0):
                                content_height -= message_scrollview.scrollbar_width

                        if (event.mouse_x < message_scrollview.bounds.x + content_width and
                                event.mouse_y < message_scrollview.bounds.y + content_height):

                            logger.info(
                                f"ScrollView unfocus handler triggered: click on empty content area at ({event.mouse_x}, {event.mouse_y})")
                            text_input = components.get('text_input')
                            if text_input and hasattr(text_input, 'ui_state') and text_input.ui_state:
                                logger.info("Unfocusing text input via ScrollView empty area click")
                                text_input.ui_state.set_focus(None)
                            return True

                    logger.debug(f"ScrollView: Event {event.event_type} not consumed")
                    return False

                except Exception as e:
                    logger.error(f"Error in scrollview handle_event handler: {e}")
                    import traceback
                    logger.error(traceback.format_exc())
                    return False

            message_scrollview.handle_event = scrollview_handle_event

    @staticmethod
    def tool_detail(result):
        """Render the same Blender observations in live and restored chats."""
        def short(value):
            return " ".join(str(value).replace("[", "(").replace("]", ")").split())[:72]

        name = short(result.get("tool", "Tool")).replace("_", " ").capitalize()
        data = result.get("data")
        if result.get("skipped"):
            return f"[❌ {name} skipped]"
        if not result.get("success"):
            reason = data.get("result") if isinstance(data, dict) else data
            if isinstance(reason, str) and reason.strip():
                return f"[❌ {name} · {short(reason.strip().splitlines()[0])}]"
        if result.get("success") and isinstance(data,dict):
            if result.get("tool")=="render_still" and data.get("visual_review"):
                angle=data.get("angle",0)
                shot=f"Orbit {angle:+}°" if angle else "Main camera"
                saved=" · checkpoint" if data.get("framing",{}).get("undo_checkpoint") else ""
                return f"[✓ {shot} · {data['width']} × {data['height']}{saved}]"
            if result.get("tool") in {"export_model","render_still"}:
                return f"[✓ {name} · {short(data['path'])}]"
            if result.get("tool") in {"manage_object","join_objects"}:
                return f"[✓ {short(data['object'])} · {data['action']}]"
            if result.get("tool")=="render_settings":
                return f"[✓ {data['engine']} · {data['width']} × {data['height']}]"
        if result.get("tool")=="update_plan" and result.get("success") and isinstance(data,dict):
            done = data["completed"]
            steps = data["steps"]
            rows = [f"**Project plan   {done}/{len(steps)}**"]
            for i,step in enumerate(steps):
                mark = "✓" if i<done else "→" if i==done else "○"
                rows.append(f"{mark}  {short(step)}")
            return "\n\n".join(rows)
        if result.get("tool") == "request_python" and isinstance(data, dict) and data.get("reason"):
            return f"[✓ Python requested · {short(data['reason'])}]"
        if result.get("tool") == "inspect_layout" and result.get("success") and isinstance(data, dict):
            if data.get("bounds_separated"):
                return "[✓ Mesh bounds separated]"
            if data.get("surfaces_intersect"):
                return "[✓ Surface intersection detected]"
            return "[✓ Bounds overlap · contact uncertain]"
        if result.get("success") and isinstance(data, dict) and "object" in data:
            obj = short(data["object"])
            if result.get("tool") in {"geometry_pattern", "surface_relief"}:
                return f"[✓ {obj} · Geometry Nodes · {data['vertices']} vertices]"
            if result.get("tool") in {"place_relative","move_object"}:
                return f"[✓ Moved {obj}]"
            if result.get("tool")=="review_mesh":
                issue = " · outside frame" if data.get("bounds_in_frame") is False else ""
                return f"[✓ {obj} · {data['faces']} faces{issue}]"
            if result.get("tool")=="modify_mesh":
                return f"[✓ {obj} · {data['action']} · {data['faces']} faces]"
            if result.get("tool")=="create_curve":
                return f"[✓ {obj} · editable curve]"
            if result.get("tool") in {"create_plant","create_furniture","create_wall","create_grass","create_rock","create_grille","create_sweep","create_organic"}:
                action = "Revised" if data["updated"] else "Created"
                size = " × ".join(f"{value:.3g}" for value in data["dimensions"])
                return f"[✓ {action} {obj} · {size}]"
            if result.get("tool") == "turntable":
                return f"[✓ {obj} · Orbit frames {data['start']}–{data['end']}]"
            if result.get("tool") == "keyframe_transform":
                return f"[✓ {obj} · {data['channel']} at frame {data['frame']}]"
            if result.get("tool") == "bottle_details":
                parts = []
                if "fill_fraction" in data:
                    parts.append(f"{data['fill_fraction']:.0%} {data['drink']} by volume")
                if "droplets" in data:
                    parts.append(f"{data['droplets']} water beads")
                if "cap" in data:
                    parts.append(f"Cap leaning {data['side']} · wall and base contact")
                return "[✓ " + " · ".join(parts) + "]"
            if result.get("tool") == "create_vessel":
                return f"[✓ {obj} · hollow glass]"
            if result.get("tool") == "add_label":
                return f"[✓ {short(data['parent'])} · {short(data['text'])}]"
            if result.get("tool") == "set_material":
                return f"[✓ Applied {short(data['material'])}]"
            if result.get("tool") in ("create_primitive", "create_lathe"):
                return f"[✓ Created {obj} · {data['vertices']} vertices]"
            if result.get("tool") == "add_area_light":
                return f"[✓ {obj} · {data['power']:g} W]"
            if result.get("tool") in ("add_camera","frame_camera"):
                if data.get("selection_bounds_in_frame") is False:
                    return f"[❌ {obj} · check framing]"
                active = " · active" if data["active"] else ""
                return f"[✓ {obj} · {data['lens_mm']:g} mm{active}]"
        if result.get("tool") == "edit_selected" and isinstance(data, dict) and data.get("verified"):
            for key in ("scale", "location", "color"):
                if key in data:
                    values = ", ".join(f"{v:.5g}" for v in data[key])
                    return f"[✓ {short(data['object'])} · {key} ({values})]"
        return None

    def _convert_tool_message_to_block_format(self, content: str) -> str:
        """Convert a simplified tool response message back to block format for proper rendering."""
        try:
            original_content = content
            content_lower = content.lower().strip()

            if not content.strip() or content.strip() in ['{}', '{"status": "success"}', 'null', 'None']:
                return "[Tool completed]"

            try:
                import json
                parsed_json = json.loads(content)
                if isinstance(parsed_json, dict):
                    if "success" in parsed_json:
                        detail = self.tool_detail(parsed_json)
                        if detail:
                            return detail
                        name = parsed_json.get("tool", "Tool").replace("_", " ").capitalize()
                        return f"[✓ {name}]" if parsed_json["success"] else f"[❌ {name} failed]"
                    status = parsed_json.get('status', '')
                    result = parsed_json.get('result', '')

                    if status == 'success':
                        if isinstance(result, str) and result.strip():

                            content_lower = result.lower().strip()
                        else:
                            return "[Tool completed]"
                    elif status == 'error':
                        if isinstance(result, str) and result.strip():

                            content_lower = result.lower().strip()
                        else:
                            return "[Tool failed]"
                    else:

                        if isinstance(result, str) and result.strip():
                            content_lower = result.lower().strip()
                        else:
                            return "[Tool completed]"
            except (json.JSONDecodeError, TypeError):

                pass

            found_pattern = re.search(r'found\s+(\d+)\s+results?', content_lower)
            if found_pattern:
                result_count = found_pattern.group(1)
                logger.debug(f"🔍 Web search pattern matched: 'found {result_count} results' -> '[Found results]'")
                return "[Found results]"

            results_pattern = re.search(r'(\d+)\s+results?\s+found', content_lower)
            if results_pattern:
                result_count = results_pattern.group(1)
                logger.debug(f"🔍 Web search pattern matched: '{result_count} results found' -> '[Found results]'")
                return "[Found results]"

            tool_message_mapping = {

                "code executed successfully": "[Code executed]",
                "code execution completed": "[Code executed]",
                "code executed": "[Code executed]",
                "execution completed": "[Code executed]",
                "code execution failed": "[Code execution failed]",
                "execution failed": "[Code execution failed]",

                "scene read successfully": "[Scene read]",
                "scene data retrieved": "[Scene read]",
                "scene analyzed": "[Scene analyzed]",
                "scene reading failed": "[Scene reading failed]",
                "scene analysis failed": "[Scene analysis failed]",
                "query executed successfully": "[Scene read]",
                "query completed": "[Scene read]",
                "query failed": "[Scene reading failed]",

                "scene context retrieved": "[Scene analyzed]",
                "scene context completed": "[Scene analyzed]",
                "scene context failed": "[Scene analysis failed]",

                "viewport captured successfully": "[Viewport captured]",
                "viewport capture completed": "[Viewport captured]",
                "captured image successfully": "[Viewport captured]",
                "image captured": "[Viewport captured]",
                "viewport capture failed": "[Viewport capture failed]",
                "image capture failed": "[Viewport capture failed]",

                "render captured successfully": "[Render captured]",
                "render completed": "[Render captured]",
                "render capture failed": "[Render failed]",
                "render failed": "[Render failed]",
                "see render completed": "[Render captured]",
                "see render failed": "[Render failed]",

                "render async started": "[Render started]",
                "render async completed": "[Render completed]",
                "render async failed": "[Render failed]",
                "async render completed": "[Render completed]",
                "async render failed": "[Render failed]",
                "render result retrieved": "[Render completed]",
                "render cancelled": "[Render cancelled]",
                "cancel render completed": "[Render cancelled]",

                "web search completed": "[Found results]",
                "search results found": "[Found results]",
                "web search failed": "[Web search failed]",
                "no results found": "[Web search failed]",
                "web search preview completed": "[Found results]",
                "web search preview failed": "[Web search failed]",
                "found results": "[Found results]",
                "search completed": "[Found results]",
                "search successful": "[Found results]",
                "search results retrieved": "[Found results]",
                "web search success": "[Found results]",
                "web search successful": "[Found results]",

                "properties read successfully": "[Properties read]",
                "custom properties retrieved": "[Properties read]",
                "properties reading failed": "[Properties reading failed]",
                "custom props completed": "[Properties read]",
                "custom props failed": "[Properties reading failed]",

                "render settings read successfully": "[Render settings read]",
                "render settings retrieved": "[Render settings read]",
                "render settings reading failed": "[Render settings reading failed]",
                "render settings completed": "[Render settings read]",
                "render settings failed": "[Render settings reading failed]",

                "scene graph analyzed": "[Scene analyzed]",
                "scene graph completed": "[Scene analyzed]",
                "scene graph failed": "[Scene analysis failed]",

                "nodes analyzed successfully": "[Nodes analyzed]",
                "node graph analyzed": "[Nodes analyzed]",
                "nodes analysis failed": "[Nodes analysis failed]",
                "nodes graph completed": "[Nodes analyzed]",
                "nodes graph failed": "[Nodes analysis failed]",

                "image analyzed successfully": "[Image analyzed]",
                "image analysis completed": "[Image analyzed]",
                "image analysis failed": "[Image analysis failed]",

                "tool executed successfully": "[Tool completed]",
                "tool execution completed": "[Tool completed]",
                "tool response received": "[Tool completed]",
                "tool execution failed": "[Tool failed]",
                "tool failed": "[Tool failed]",
                "tool completed": "[Tool completed]",

                "active renders listed": "[Render status]",
                "list active renders completed": "[Render status]",
                "list active renders failed": "[Render status failed]",
            }

            if content_lower in tool_message_mapping:
                result = tool_message_mapping[content_lower]
                logger.debug(f"🔧 Exact tool message match: '{content_lower}' -> '{result}'")
                return result

            for message_pattern, block_format in tool_message_mapping.items():
                if message_pattern in content_lower:
                    logger.debug(
                        f"🔧 Partial tool message match: '{message_pattern}' in '{content_lower}' -> '{block_format}'")
                    return block_format

            if "executed" in content_lower and "code" in content_lower:
                return "[Code executed]" if "success" in content_lower or "completed" in content_lower else "[Code execution failed]"
            elif "captured" in content_lower and ("viewport" in content_lower or "image" in content_lower):
                return "[Viewport captured]" if "success" in content_lower or "completed" in content_lower else "[Viewport capture failed]"
            elif "render" in content_lower:
                if "captured" in content_lower:
                    return "[Render captured]" if "success" in content_lower or "completed" in content_lower else "[Render failed]"
                elif "async" in content_lower or "started" in content_lower:
                    return "[Render started]" if "success" in content_lower or "started" in content_lower else "[Render failed]"
                elif "cancelled" in content_lower:
                    return "[Render cancelled]"
                elif "active" in content_lower or "list" in content_lower:
                    return "[Render status]" if "success" in content_lower or "completed" in content_lower else "[Render status failed]"
                elif "operation" in content_lower and ("completed" in content_lower or "success" in content_lower):
                    return "[Render completed]"
                else:
                    return "[Render completed]" if "success" in content_lower or "completed" in content_lower else "[Render failed]"
            elif "scene" in content_lower and (
                    "read" in content_lower or "analyzed" in content_lower or "context" in content_lower or "graph" in content_lower):
                return "[Scene analyzed]" if "success" in content_lower or "completed" in content_lower else "[Scene analysis failed]"
            elif "query" in content_lower or "querying" in content_lower:
                return "[Scene read]" if "success" in content_lower or "completed" in content_lower else "[Scene reading failed]"
            elif "search" in content_lower and (
                    "web" in content_lower or "found" in content_lower or "results" in content_lower):

                if "found" in content_lower and "results" in content_lower:
                    logger.debug(
                        f"🔍 Web search pattern detected: 'found' + 'results' in '{content_lower}' -> '[Found results]'")
                    return "[Found results]"
                elif "search" in content_lower and ("completed" in content_lower or "success" in content_lower):
                    logger.debug(
                        f"🔍 Web search pattern detected: 'search' + 'completed/success' in '{content_lower}' -> '[Found results]'")
                    return "[Found results]"
                elif "search" in content_lower and ("failed" in content_lower or "error" in content_lower):
                    logger.debug(
                        f"🔍 Web search pattern detected: 'search' + 'failed/error' in '{content_lower}' -> '[Web search failed]'")
                    return "[Web search failed]"
                else:
                    logger.debug(
                        f"🔍 Web search pattern detected: generic search in '{content_lower}' -> '[Found results]'")
                    return "[Found results]" if "success" in content_lower or "completed" in content_lower else "[Web search failed]"
            elif "properties" in content_lower and (
                    "read" in content_lower or "custom" in content_lower or "props" in content_lower):

                if "were read" in content_lower or "read" in content_lower:
                    return "[Properties read]"
                else:
                    return "[Properties read]" if "success" in content_lower or "completed" in content_lower else "[Properties reading failed]"
            elif "nodes" in content_lower and ("analyzed" in content_lower or "graph" in content_lower):

                return "[Nodes analyzed]"
            elif "image" in content_lower and "analyzed" in content_lower:
                return "[Image analyzed]" if "success" in content_lower or "completed" in content_lower else "[Image analysis failed]"
            elif "viewport" in content_lower:
                return "[Viewport captured]" if "success" in content_lower or "completed" in content_lower else "[Viewport capture failed]"
            elif "tool" in content_lower:
                return "[Tool completed]" if "success" in content_lower or "completed" in content_lower else "[Tool failed]"
            elif "error" in content_lower or "failed" in content_lower:
                return "[Tool failed]"
            elif "success" in content_lower or "completed" in content_lower:
                return "[Tool completed]"

            if (content.strip().startswith('{') and content.strip().endswith('}')) or content.strip().startswith(
                    '[') and content.strip().endswith(']'):
                return "[Tool completed]"

            if len(content.strip()) < 5 or content.strip().isdigit():
                return "[Tool completed]"

            logger.debug(f"🔧 No tool message pattern matched for: '{original_content}' -> keeping original")
            return original_content

        except Exception as e:
            logger.error(f"Error converting tool message to block format: {str(e)}")
            return content

    def _load_existing_chat_history(self):
        """Load existing chat messages from the current chat into the message scrollview."""
        if self.reference:
            from ..reference import destination
            if self.reference.target != destination():
                self.set_reference(None)
        try:
            import bpy
            context = bpy.context

            if not context or not context.scene:
                logger.warning("⚠️ No valid scene context found - showing empty chat")
                message_scrollview = self.get_message_scrollview()
                if message_scrollview:
                    message_scrollview.clear_children()
                    self._show_empty_chat_message(message_scrollview)
                return

            scene_name = context.scene.name
            if scene_name == "Scene":

                from ....utils.scene_handler import scene_handler
                file_new_just_happened = scene_handler.check_and_clear_file_new_flag()

                if file_new_just_happened:

                    # Chat history now lives in the config dir, not the .blend:
                    # a new file rehydrates the global history instead of wiping it.
                    from ....utils.history_manager import history_manager

                    history_manager.ensure_loaded(context)

                    if len(context.scene.kiln_chat_messages) == 0:

                        message_scrollview = self.get_message_scrollview()
                        if message_scrollview:
                            message_scrollview.clear_children()
                            self._show_empty_chat_message(message_scrollview)
                        return
                else:

                    current_chat_id = getattr(context.scene, 'kiln_current_chat_id', '')
                    if not current_chat_id:
                        message_scrollview = self.get_message_scrollview()
                        if message_scrollview:
                            message_scrollview.clear_children()
                            self._show_empty_chat_message(message_scrollview)
                        return

            from ....utils.history_manager import history_manager

            current_chat_id = getattr(context.scene, 'kiln_current_chat_id', '')

            if not current_chat_id:
                logger.info(f"📋 No current chat ID in scene {context.scene.name} - showing empty chat")
                message_scrollview = self.get_message_scrollview()
                if message_scrollview:
                    message_scrollview.clear_children()
                    self._show_empty_chat_message(message_scrollview)
                return

            openai_messages = history_manager.get_chat_messages(context)
            self.set_project_plan(self.latest_project_plan(openai_messages))

            message_scrollview = self.get_message_scrollview()
            if not message_scrollview:
                logger.warning("⚠️ No message scrollview found")
                return

            message_scrollview.clear_children()

            if not openai_messages:
                logger.info(
                    f"📋 No messages found for chat {current_chat_id} in scene {context.scene.name} - showing empty chat")
                self._show_empty_chat_message(message_scrollview)

                return

            non_system_messages = [msg for msg in openai_messages if msg.get('role') != 'system']

            ui_manager = None
            if hasattr(self.callbacks.get('on_send'), '__self__'):
                ui_manager = self.callbacks['on_send'].__self__
                if hasattr(ui_manager, 'factory'):
                    factory = ui_manager.factory

                    i = 0
                    while i < len(non_system_messages):
                        current_msg = non_system_messages[i]

                        if current_msg.get('role') == 'user':
                            self._add_message_to_ui(factory, current_msg, is_ai_response=False)
                            i += 1
                            continue


                        elif current_msg.get('role') == 'assistant':
                            tool_calls = current_msg.get('tool_calls', [])
                            assistant_content = self._extract_content_from_message(current_msg)

                            tool_responses = []
                            if tool_calls:

                                for call in tool_calls:
                                    call_id = call.get('id')
                                    if call_id:

                                        for j in range(i + 1, len(non_system_messages)):
                                            response_msg = non_system_messages[j]
                                            if (response_msg.get('role') == 'tool' and
                                                    response_msg.get('tool_call_id') == call_id):
                                                tool_responses.append(response_msg)
                                                break

                            if assistant_content or tool_calls:
                                if assistant_content:
                                    self._add_message_to_ui(factory, current_msg, is_ai_response=True)
                                i += 1

                                for tool_response in tool_responses:
                                    self._add_message_to_ui(factory, tool_response, is_ai_response=True,
                                                            is_tool_message=True)

                                    if tool_response in non_system_messages[i:]:
                                        response_index = non_system_messages.index(tool_response, i)
                                        if response_index < len(non_system_messages):
                                            non_system_messages.pop(response_index)
                                continue
                            else:

                                i += 1
                                continue


                        elif current_msg.get('role') == 'tool':
                            self._add_message_to_ui(factory, current_msg, is_ai_response=True, is_tool_message=True)
                            i += 1
                            continue

                        else:

                            self._add_message_to_ui(factory, current_msg, is_ai_response=True)
                            i += 1
                            continue

                    return

            logger.warning("Factory not available, using fallback method")
            self._load_messages_fallback(non_system_messages, message_scrollview)


        except Exception as e:
            logger.error(f"Failed to load existing chat history: {str(e)}")
            import traceback
            logger.error(traceback.format_exc())

            try:
                message_scrollview = self.get_message_scrollview()
                if message_scrollview:
                    message_scrollview.clear_children()
                    self._show_empty_chat_message(message_scrollview)
                    logger.info("Showed empty chat due to error loading history")
            except:
                pass

    def _restore_unsent_text_for_current_chat(self):
        """Restore unsent text for the current chat."""
        try:
            import bpy
            context = bpy.context
            from ....utils.history_manager import history_manager
            current_chat_id = getattr(context.scene, 'kiln_current_chat_id', '')
            if current_chat_id:
                history_manager.restore_unsent_text(context, current_chat_id)
                draft = history_manager.get_current_text_input(context)
                field = self.components["text_input"]
                field.set_text(draft)
                lines = draft.split("\n")
                field.cursor_row, field.cursor_col = len(lines) - 1, len(lines[-1])
                logger.debug(f"Restored unsent text for current chat: {current_chat_id}")
        except Exception as e:
            logger.debug(f"Could not restore unsent text for current chat: {e}")

    def _setup_text_input_change_handler(self):
        """Set up handler to save unsent text when text changes."""
        try:
            text_input = self.components.get('text_input')
            if text_input and hasattr(text_input, 'on_change'):

                original_on_change = text_input.on_change

                def combined_on_change(text):

                    if original_on_change:
                        original_on_change(text)

                    self._save_unsent_text_on_change(text)

                text_input.on_change = combined_on_change
                logger.debug("Set up text input change handler for unsent text saving")
        except Exception as e:
            logger.debug(f"Could not set up text input change handler: {e}")

    def _save_unsent_text_on_change(self, text):
        """Save unsent text when text input changes."""
        try:
            import bpy
            context = bpy.context
            from ....utils.history_manager import history_manager
            current_chat_id = history_manager.get_current_chat_id(context)
            history_manager.save_unsent_text(context, current_chat_id, text)
            self._sync_starters()
        except Exception as e:
            logger.debug(f"Could not save unsent text on change: {e}")

    def _load_messages_fallback(self, messages: list, message_scrollview):
        """Fallback method for loading messages when factory is not available."""
        try:
            logger.info("Using fallback method to load messages")

            from ..components import Label
            from ..theme import get_themed_style

            for msg in messages:
                is_tool_message = msg.get('role') == 'tool'
                content = msg.get('content', '')

                if is_tool_message:
                    display_content = self._convert_tool_message_to_block_format(content)
                else:
                    display_content = content

                label_height = 40
                label_width = message_scrollview.bounds.width - 40
                label_x = 20
                label_y = len(message_scrollview.children) * (label_height + 10)

                message_label = Label(display_content, label_x, label_y, label_width, label_height)
                message_label.style = get_themed_style("text")
                message_label.set_text_align("left")

                message_scrollview.add_child(message_label)

            message_scrollview._update_content_bounds()

        except Exception as e:
            logger.error(f"Failed to load messages using fallback method: {str(e)}")
            import traceback
            logger.error(traceback.format_exc())

    def _convert_multimodal_to_markdown(self, content_list: list) -> str:
        """Convert multimodal content to markdown for display."""
        try:
            parts = []
            for item in content_list:
                if isinstance(item, dict):
                    if item.get('type') == 'text':
                        parts.append(item.get('text', ''))
                    elif item.get('type') == 'image_url':

                        parts.append('[Image]')
                else:
                    parts.append(str(item))
            return '\n'.join(parts)
        except Exception as e:
            logger.error(f"Failed to convert multimodal content: {str(e)}")
            return str(content_list)

    def _show_empty_chat_message(self, message_scrollview):
        self.set_project_plan(None)
        message_scrollview.show_scrollbars = False
        message_scrollview.scroll_x = message_scrollview.scroll_y = 0
        self._sync_starters()

    def _add_message_to_ui(self, factory, message, is_ai_response=False, is_tool_message=False):
        """Add a single message to the UI using the factory methods."""
        try:
            content = self._extract_content_from_message(message)

            if isinstance(content, list):

                display_content = ""

                for item in content:
                    if isinstance(item, dict):
                        if item.get('type') == 'text':
                            display_content = item.get('text', '')
                        elif item.get('type') == 'image_url':

                            if not display_content:
                                display_content = "[Image captured]"

                content = display_content

            has_image = False
            legacy_image_data = None
            if hasattr(message, 'image_data') and getattr(message, 'image_data'):
                has_image = True
                legacy_image_data = getattr(message, 'image_data')

            if has_image and legacy_image_data:

                factory.add_message_to_scrollview(
                    self.components, content, is_ai_response=is_ai_response
                )
            elif is_tool_message:

                import json
                try:
                    result = json.loads(content)
                    if isinstance(result, dict) and result.get("success") is False and self.show_failure(result):
                        return
                except (ValueError, TypeError):
                    pass
                block_content = self._convert_tool_message_to_block_format(content)
                factory.add_markdown_message_to_scrollview(
                    self.components, block_content, is_ai_response=True
                )
            elif is_ai_response:

                factory.add_markdown_message_to_scrollview(
                    self.components, content, is_ai_response=True
                )
            else:

                factory.add_message_to_scrollview(
                    self.components, content, is_ai_response=False, message_id=message.get("message_id")
                )

        except Exception as e:
            logger.error(f"Failed to add message to UI: {str(e)}")
            import traceback
            logger.error(traceback.format_exc())

    def _extract_content_from_message(self, message):
        """Extract content from a message, handling both dict and object formats."""
        try:

            if isinstance(message, dict):
                return message.get('content', '')


            elif hasattr(message, 'content'):
                return getattr(message, 'content', '')


            else:
                return str(message)

        except Exception as e:
            logger.error(f"Failed to extract content from message: {str(e)}")
            return str(message)

    def _handle_model_button_click(self):
        from ....operators.model_selector import show_models
        show_models()

    def _update_model_button_text(self):
        from ....operators.model_selector import model_label, selected_model
        from ....utils.storage import config_storage
        cfg = config_storage.load_provider_config()
        self.quality = cfg.get("quality","Standard")
        if "quality" in self.components:
            self.components["quality"].set_text("Detail · "+self.quality)
        self.permission = cfg["agent_permission"]
        self.local_provider = cfg["type"] == "openai_compat"
        if "thinking" in self.components:
            self.components["permission"].set_text(self.permission)
            self.components["thinking"].active = not cfg["fast_response"]
            self.sync_controls()
        button = self.components.get("model_dropdown")
        if button:
            button.ready = bool(selected_model())
            button.set_text(model_label())
