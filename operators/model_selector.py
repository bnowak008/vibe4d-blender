"""Discovery runs off-thread. Only the current profile can update Blender."""

import threading

import bpy
from bpy.props import EnumProperty, StringProperty

from ..utils.storage import config_storage
from ..llm.models import DEFAULT_MODEL

_cached_models = []
_generation = 0
_status = "Choose model"
_endpoint = None
_items = []  # Blender must retain references to dynamic enum strings.


def _refresh_header():
    from ..ui.advanced.manager import ui_manager
    from ..ui.advanced.ui_factory import ViewState

    ui_manager.factory.views[ViewState.MAIN]._update_model_button_text()
    if ui_manager.state.target_area:
        ui_manager.state.target_area.tag_redraw()


def _identity(cfg):
    return cfg["type"], cfg["base_url"], cfg["api_key"]


def model_supports_tools(cfg, model):
    if _identity(cfg) == _endpoint:
        return next((m.get("supports_tools") for m in _cached_models if m["id"] == model), None)
    return None


def selected_model():
    cfg = config_storage.load_provider_config()
    if cfg["type"] == "openrouter":
        return (cfg["model"] or DEFAULT_MODEL) if cfg["api_key"] else ""
    if cfg["manual_model"]:
        return cfg["model"]
    if _identity(cfg) == _endpoint and cfg["model"] in {
        m["id"] for m in _cached_models
    }:
        return cfg["model"]
    return ""


def model_label():
    model = selected_model()
    if not model:
        return _status
    profile = config_storage.load_provider_config()
    if profile["type"] == "openai_compat":
        return ("Local · Fast · " if profile["fast_response"] else "Local · ") + model
    return "Cloud · " + model


def choose(model, manual=False):
    cfg = config_storage.load_provider_config()
    cfg.update(model=model, manual_model=manual)
    if cfg["type"] == "openrouter":
        cfg["api_key"] = None
    if not config_storage.save_provider_config(cfg):
        raise ValueError("Could not save model selection")
    bpy.context.scene.kiln_model = model
    _refresh_header()


def cancel_discovery():
    global _generation, _endpoint, _cached_models
    _generation += 1
    _endpoint = None
    _cached_models = []


def fetch_models_background():
    global _generation, _cached_models, _status, _endpoint
    from ..api.enhanced_openrouter_client import enhanced_openrouter_client

    cfg = config_storage.load_provider_config()
    _generation += 1
    generation = _generation
    _cached_models = []
    _endpoint = _identity(cfg)
    _status = "Finding models…"
    _refresh_header()
    result = []

    def worker():
        result.append(enhanced_openrouter_client.fetch_models(provider=cfg))

    def publish():
        global _cached_models, _status
        if generation != _generation:
            return None
        if not result:
            return 0.1
        current = config_storage.load_provider_config()
        if _identity(current) != _identity(cfg):
            return None
        ok, models, error = result[0]
        _cached_models = models
        _status = (
            ("Choose model" if models else "No models loaded")
            if ok
            else (error or "Offline")
        )
        if current["type"] == "openai_compat" and not current["manual_model"]:
            ids = [m["id"] for m in models]
            if len(ids) == 1 and current["model"] != ids[0]:
                choose(ids[0])
        if bpy.context.scene:
            bpy.context.scene.kiln_model = selected_model()
        _refresh_header()
        return None

    threading.Thread(target=worker, daemon=True).start()
    bpy.app.timers.register(publish, first_interval=0.05)


def get_model_items(self, context):
    global _items
    _items = [
        (model["id"], model["id"], model["name"] or "", i)
        for i, model in enumerate(_cached_models)
    ]
    return _items


class KILN_OT_SelectModel(bpy.types.Operator):
    bl_idname = "kiln.select_model"
    bl_label = "Find Model"
    bl_property = "model"
    model: EnumProperty(items=get_model_items)

    def invoke(self, context, event):
        context.window_manager.invoke_search_popup(self)
        return {"FINISHED"}

    def execute(self, context):
        if (
            not self.model
            or _identity(config_storage.load_provider_config()) != _endpoint
        ):
            return {"CANCELLED"}
        choose(self.model)
        return {"FINISHED"}


class KILN_OT_EnterModel(bpy.types.Operator):
    bl_idname = "kiln.enter_model"
    bl_label = "Enter Model ID"
    model_id: StringProperty(name="Exact ID")

    def invoke(self, context, event):
        self.model_id = config_storage.load_provider_config()["model"]
        return context.window_manager.invoke_props_dialog(self, width=400)

    def execute(self, context):
        if not self.model_id.strip():
            return {"CANCELLED"}
        choose(self.model_id.strip(), manual=True)
        return {"FINISHED"}


class KILN_OT_RefreshModels(bpy.types.Operator):
    bl_idname = "kiln.refresh_models"
    bl_label = "Refresh Models"

    def execute(self, context):
        fetch_models_background()
        return {"FINISHED"}


class KILN_OT_GenerationSettings(bpy.types.Operator):
    """Configure generation for the active provider. Zero uses the server default"""

    bl_idname = "kiln.generation_settings"
    bl_label = "Generation Settings"

    render_review: bpy.props.BoolProperty(
        name="Refine with camera previews",
        description="Ask to render and send up to six previews depending on detail level per Agent request to this endpoint and vision model. Requires Standard or Unrestricted",
    )
    visual_review: bpy.props.BoolProperty(
        name="Share 3D viewport for visual review",
        description="Allow Agent to send the largest 3D area including overlays to this endpoint and model. Requires vision support",
    )
    fast_response: bpy.props.BoolProperty(
        name="Fast response (disable thinking)",
        description="Ask a compatible local server to skip extended reasoning. May reduce quality on complex tasks",
    )
    use_temperature: bpy.props.BoolProperty(name="Override temperature")
    temperature: bpy.props.FloatProperty(name="Temperature", min=0, max=2, default=0.3)
    max_tokens: bpy.props.IntProperty(name="Output limit (0 = default)", min=0)
    history_token_budget: bpy.props.IntProperty(name="History budget (0 = auto)", min=0)
    timeout: bpy.props.IntProperty(name="Timeout in seconds (0 = auto)", min=0)

    def invoke(self, context, event):
        cfg = config_storage.load_provider_config()
        self.profile = _identity(cfg)
        self.fast_response = cfg["fast_response"]
        self.review_model = selected_model()
        self.render_review = cfg.get("render_review_target") == [cfg["base_url"], self.review_model]
        self.visual_review = cfg.get("vision_target") == [cfg["base_url"],self.review_model]
        self.use_temperature = cfg["temperature"] is not None
        if self.use_temperature:
            self.temperature = cfg["temperature"]
        for key in ("max_tokens", "history_token_budget", "timeout"):
            setattr(self, key, cfg[key] or 0)
        return context.window_manager.invoke_props_dialog(self, width=390)

    def draw(self, context):
        self.layout.label(text=model_label())
        if self.profile[0] == "openai_compat":
            self.layout.prop(self, "render_review")
            self.layout.label(text="Draft off · Standard 2 · High 4 · Ultra 6 approved views max.")
            self.layout.prop(self, "visual_review")
            self.layout.label(text="Sends viewport images to this model. Requires vision.")
            self.layout.prop(self, "fast_response")
            self.layout.label(text="Requires a compatible server, such as Qwen on llama.cpp.")
        self.layout.prop(self, "use_temperature")
        if self.use_temperature:
            self.layout.prop(self, "temperature")
        for key in ("max_tokens", "history_token_budget", "timeout"):
            self.layout.prop(self, key)

    def execute(self, context):
        cfg = config_storage.load_provider_config()
        if getattr(self, "profile", _identity(cfg)) != _identity(cfg):
            return {"CANCELLED"}
        if self.properties.is_property_set("render_review"):
            model = selected_model()
            if self.render_review and (not model or getattr(self,"review_model",model)!=model):
                return {"CANCELLED"}
            cfg["render_review_target"] = [cfg["base_url"], model] if self.render_review else None
        if self.properties.is_property_set("visual_review"):
            model = selected_model()
            if self.visual_review and (not model or getattr(self,"review_model",model)!=model):
                return {"CANCELLED"}
            cfg["vision_target"] = [cfg["base_url"],model] if self.visual_review else None
        cfg.update(
            temperature=self.temperature if self.use_temperature else None,
            fast_response=self.fast_response,
            max_tokens=self.max_tokens,
            history_token_budget=self.history_token_budget,
            timeout=self.timeout,
        )
        if cfg["type"] == "openrouter":
            cfg["api_key"] = None
        if not config_storage.save_provider_config(cfg):
            return {"CANCELLED"}
        _refresh_header()
        return {"FINISHED"}


def show_models():
    def draw(menu, context):
        layout = menu.layout
        layout.label(text=config_storage.load_provider_config()["base_url"])
        layout.label(text=model_label())
        layout.separator()
        layout.operator_context = "INVOKE_DEFAULT"
        if _cached_models:
            layout.operator("kiln.select_model", icon="VIEWZOOM")
        layout.operator("kiln.refresh_models", icon="FILE_REFRESH")
        layout.operator("kiln.enter_model", icon="GREASEPENCIL")
        layout.separator()
        layout.operator("kiln.generation_settings", icon="PREFERENCES")

    bpy.context.window_manager.popup_menu(draw, title="Kiln · Models")


classes = [
    KILN_OT_SelectModel,
    KILN_OT_EnterModel,
    KILN_OT_RefreshModels,
    KILN_OT_GenerationSettings,
]
