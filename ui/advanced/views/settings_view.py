"""Provider setup. Editing a profile never changes the destination of a live turn."""
import threading
import webbrowser

import bpy

from .base_view import BaseView
from ..components import TextInput
from ..components.chat_controls import (
    ChatButton, GREEN, ERROR, MUTED, TEXT, LINE, brand, label, input_style, place, px,
)
from ..types import Bounds
from ....utils.storage import (
    AGENT_PERMISSIONS, config_storage, normalize_provider_base_url, PROVIDER_OPENAI_COMPAT as LOCAL,
    PROVIDER_OPENROUTER as CLOUD, LOCAL_DEFAULT_BASE_URL, OPENROUTER_BASE_URL,
)


class SettingsView(BaseView):
    PRESETS = {"llama.cpp": LOCAL_DEFAULT_BASE_URL, "Ollama": "http://localhost:11434/v1",
               "LM Studio": "http://localhost:1234/v1"}

    def create_layout(self, viewport_width, viewport_height):

        self._probe = None
        self._drafts = {}
        self.components = c = {
            "go_back_button": ChatButton("‹  Chat", self._handle_go_back),
            "local": ChatButton("Local server", lambda: self._switch(LOCAL), "secondary"),
            "cloud": ChatButton("OpenRouter", lambda: self._switch(CLOUD), "secondary"),
            "base_url_input": self._field("http://localhost:8080/v1"),
            "provider_key_input": self._field("Optional API key"),
            "api_key_input": self._field("OpenRouter API key"),
            "clear_key": ChatButton("Clear", self._clear_key),
            "test_connection_button": ChatButton("Test connection", self._handle_test_provider_click, "secondary"),
            "provider_save_button": ChatButton("Save", self._handle_save_provider_click, "primary"),
            "api_key_help": ChatButton("Get a key at openrouter.ai ↗", lambda: webbrowser.open("https://openrouter.ai/keys")),
            "instruction_input": self._field("Preferences for all chats…", multiline=True),
        }
        for level in AGENT_PERMISSIONS:
            c[level] = ChatButton(level, lambda level=level: self._choose_permission(level), "secondary")
        for name, url in self.PRESETS.items():
            c[name] = ChatButton(name, lambda url=url: self._apply_preset(url), "secondary")
        for name in ("provider_key_input", "api_key_input"):
            c[name].mask_text = True
        self.provider_type = config_storage.load_provider_config()["type"]
        self._viewport = viewport_width, viewport_height
        self._load_draft()
        c["instruction_input"].set_text(bpy.context.scene.kiln_custom_instruction)
        c["instruction_input"].on_change = self._save_instruction
        c["base_url_input"].on_change = self._url_changed
        for name in ("provider_key_input", "api_key_input"):
            c[name].on_change = self._key_changed
        return {"components": c, "all_components": self._get_all_components(), "layouts": {}}

    @staticmethod
    def _field(placeholder, multiline=False):
        return input_style(TextInput(placeholder=placeholder, multiline=multiline,
                                     auto_resize=False, corner_radius=px(7)))

    @staticmethod
    def _save_instruction(text):
        from ....utils.instructions_manager import instruction_manager
        bpy.context.scene.kiln_custom_instruction = text
        instruction_manager.force_save_instruction(bpy.context)

    def _handle_go_back(self):
        self.callbacks["on_go_back"]()

    def _switch(self, kind):
        if kind == self.provider_type:
            return
        if self._key.ui_state:
            self._key.ui_state.set_focus(None)
        self._drafts[self.provider_type] = self._draft
        self.provider_type = kind
        self._load_draft()
        self._edited()

    def _load_draft(self):
        self._draft = self._drafts.get(self.provider_type) or config_storage.provider_profile(self.provider_type)
        self._key = self.components["provider_key_input" if self.provider_type == LOCAL else "api_key_input"]
        if self.provider_type == LOCAL and self._draft.get("base_url"):
            self.components["base_url_input"].set_text(self._draft["base_url"])
        self._key.placeholder = ("Saved key • type to replace" if self._draft["api_key"] else
                                 "Optional API key" if self.provider_type == LOCAL else "OpenRouter API key")
        self.provider_status = None
        self.provider_error = ""
        self.provider_ok_endpoint = ""
        self.update_layout(*self._viewport)

    def _edited(self):
        self._probe = None
        self.components["test_connection_button"].set_text("Test connection")
        self.provider_status = "draft"

    def _choose_permission(self, level):
        self._draft["agent_permission"] = level
        self._edited()
        self._highlight_permission()

    def _highlight_permission(self):
        for level in AGENT_PERMISSIONS:
            self.components[level].active = self._draft["agent_permission"] == level

    def _url_changed(self, text):
        if self.provider_type != LOCAL:
            return
        url = normalize_provider_base_url(text)
        if url != self._draft["base_url"]:
            self._draft.update(base_url=url, api_key=None, model="", manual_model=False, fast_response=False,
                               temperature=None, max_tokens=None, timeout=None, history_token_budget=None)
            self._draft["agent_permission"] = "Standard"
            self._highlight_permission()
            self._clear_key()
        self._edited()
        self._highlight_preset()

    def _key_changed(self, text):
        self._draft["api_key"] = text.strip() or None
        self._edited()

    def _clear_key(self):
        self._key.set_text("")
        self._key.placeholder = "Optional API key" if self.provider_type == LOCAL else "OpenRouter API key"
        self._key_changed("")

    def _apply_preset(self, url):
        self.components["base_url_input"].set_text(url)

    def _highlight_preset(self):
        for name, url in self.PRESETS.items():
            self.components[name].active = url == self._draft["base_url"]

    def _provider_draft(self):
        cfg = dict(self._draft)
        if cfg["type"] == LOCAL:
            url = normalize_provider_base_url(self.components["base_url_input"].get_text())
            if not url or url == OPENROUTER_BASE_URL:
                raise ValueError("Enter a local server URL including /v1")
            cfg["base_url"] = url
        elif not cfg["api_key"]:
            raise ValueError("Enter your OpenRouter key")
        return cfg

    def _handle_save_provider_click(self):
        try:
            cfg = self._provider_draft()
        except ValueError as exc:
            self._error(str(exc))
            return
        if cfg["type"] == CLOUD:
            self._probe_models(cfg, activate=True)
        else:
            self._save(cfg)

    def _save(self, cfg):
        from ....operators.model_selector import fetch_models_background
        if cfg["type"] == CLOUD:
            if not config_storage.save_openrouter_api_key(cfg["api_key"]):
                self._error("Could not save key")
                return
            cfg = dict(cfg, api_key=None)
        if not config_storage.save_provider_config(cfg):
            self._error("Could not save settings")
            return
        self._edited()
        self._drafts.pop(self.provider_type, None)
        self._key.on_change = None
        self._key.set_text("")
        self._key.on_change = self._key_changed
        self._load_draft()
        self.provider_status = "saved"
        fetch_models_background()

    def _error(self, message):
        self.provider_status = "error"
        self.provider_error = message

    def _handle_test_provider_click(self):
        try:
            self._probe_models(self._provider_draft(), activate=False)
        except ValueError as exc:
            self._error(str(exc))

    def _probe_models(self, draft, activate):
        from ....api.enhanced_openrouter_client import enhanced_openrouter_client
        if self._probe is not None:
            return
        token = self._probe = object()
        self.components["test_connection_button"].set_text("Checking…")
        self.provider_status = "testing"
        result = []

        def worker():
            result.append(enhanced_openrouter_client.fetch_models(provider=draft))

        def update():
            if self._probe is not token or not self.components:
                return None
            if not result:
                return 0.1
            self._probe = None
            self.components["test_connection_button"].set_text("Test connection")
            ok, models, err = result[0]
            if not ok or not models:
                self._error(err or "Connected, but no models loaded")
            elif activate:
                self._save(draft)
            else:
                self.provider_status = "ok"
                self.provider_ok_endpoint = models[0]["id"] if len(models) == 1 else f"{len(models)} models"
            for window in bpy.context.window_manager.windows:
                for area in window.screen.areas:
                    if area.type == "VIEW_3D":
                        area.tag_redraw()
            return None

        threading.Thread(target=worker, daemon=True).start()
        bpy.app.timers.register(update, first_interval=0.1)

    def update_layout(self, viewport_width, viewport_height):
        if not self.components:
            return
        self._viewport = viewport_width, viewport_height
        c = self.components
        local = self.provider_type == LOCAL
        x = self._pad = px(16)
        width = viewport_width - 2*x
        gap = px(6)
        half = (width - gap)//2
        top = viewport_height
        place(c["go_back_button"], viewport_width - x - px(58), top-px(43), px(58), px(28))
        for i, key in enumerate(("local", "cloud")):
            place(c[key], x+i*(half+gap), top-px(100), half, px(33))
            c[key].active = local == (i == 0)
        for i, name in enumerate(self.PRESETS):
            size = (width - 2*gap)//3
            place(c[name], x+i*(size+gap), top-px(148), size, px(29))
            c[name].visible = local
        self._highlight_preset()
        c["base_url_input"].visible = local
        place(c["base_url_input"], x, top-px(219), width, px(36))
        c["provider_key_input"].visible = local
        c["api_key_input"].visible = not local
        c["api_key_help"].visible = not local
        place(c["api_key_help"], x, top-px(146), width, px(27))
        key_y = self._key_y = top - px(287 if local else 218)
        place(self._key, x, key_y, width-px(49), px(36))
        place(c["clear_key"], x+width-px(47), key_y, px(47), px(36))
        place(c["test_connection_button"], x, key_y-px(53), half, px(35))
        place(c["provider_save_button"], x+half+gap, key_y-px(53), half, px(35))
        c["provider_save_button"].set_text("Save" if local else "Save and use")
        self._highlight_permission()
        size = (width - 2*gap)//3
        for i, level in enumerate(AGENT_PERMISSIONS):
            place(c[level], x+i*(size+gap), key_y-px(162), size, px(30))
        available = key_y-px(253)
        c["instruction_input"].visible = available >= px(48)
        place(c["instruction_input"], x, key_y-px(237)-min(px(128), available),
              width, min(px(128), available))

    def draw_panel(self, renderer, width, height, manager):
        x = self._pad
        w = width - 2*x
        brand(renderer, x+px(10), height-px(28))
        label(renderer, "Settings", x+px(30), height-px(28), 17)
        renderer.draw_rect(Bounds(0, height-px(54), width, 1), LINE)
        if self.provider_type == LOCAL:
            label(renderer, "Server URL", x, height-px(170), 12, TEXT)
        y = self._key_y
        label(renderer, "API key", x, y+px(51), 12)
        status, color = {
            "draft": ("Unsaved changes", MUTED),
            "ok": ("Connected · " + self.provider_ok_endpoint, GREEN),
            "testing": ("Requesting model list…", MUTED),
            "saved": ("Saved · Return to chat to get started", GREEN),
            "error": (self.provider_error, ERROR),
        }.get(self.provider_status, ("Test the connection to find available models.", MUTED))
        label(renderer, status, x, y-px(74), 11, color, w)
        renderer.draw_rect(Bounds(x, y-px(94), w, 1), LINE)
        label(renderer, "Agent permissions", x, y-px(114), 13)
        level = self._draft["agent_permission"]
        hint = {"Standard": "Review each Python script before running.",
                "Restricted": "Scene tools only. Python is disabled.",
                "Unrestricted": "Python runs automatically. Use trusted models."}[level]
        label(renderer, hint, x, y-px(180), 11, ERROR if level == "Unrestricted" else MUTED, w)
        if self.components["instruction_input"].visible:
            renderer.draw_rect(Bounds(x, y-px(197), w, 1), LINE)
            label(renderer, "Custom instructions", x, y-px(217), 13)
            if w > px(245):
                label(renderer, "Auto-saved", x+w-px(65), y-px(217), 11, MUTED)
