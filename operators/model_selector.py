"""
Model selector operator using native Blender UI.
"""

import bpy
from bpy.props import StringProperty, EnumProperty
import logging
import threading

logger = logging.getLogger(__name__)

_cached_models = []
_is_fetching = False

# Fallback enum item shown when a local server's model list is not available
# yet (selecting it just reports an error instead of writing a bogus model id).
_NO_MODELS_ITEM_ID = "__kiln_no_models__"


def _get_provider_type() -> str:
    """Effective provider type ("openrouter" | "openai_compat"); local-first."""
    try:
        from ..utils.storage import secure_storage
        return secure_storage.load_provider_config().get('type', 'openai_compat')
    except Exception:
        return 'openrouter'


def get_model_items(self, context):
    """Dynamic enum items callback for model selection."""
    global _cached_models

    provider_type = _get_provider_type()

    if _cached_models:
        items = []
        current_provider = None
        for i, model in enumerate(_cached_models):
            supports_tools = model.get('supports_tools', False)
            # Local /models never advertises tool support — filtering on it
            # would empty the list (plan 3.3: show all, hint only).
            if provider_type == 'openrouter' and not supports_tools:
                continue

            model_id = model.get('id', '')
            provider = model.get('provider', '')

            if provider and provider != current_provider:
                current_provider = provider

            hint = f"Provider: {provider}" if provider else ""
            if supports_tools is None:
                hint = (hint + " | ").strip(" |") if hint else ""
                hint += "tool support: unknown (per-model)"
            elif supports_tools is False and provider_type != 'openrouter':
                hint = (hint + " | ").strip(" |") if hint else ""
                hint += "no tool calling"

            items.append((
                model_id,
                model_id,
                hint,
                i
            ))
        
        if items:
            return items
    
    if provider_type == 'openai_compat':
        # A stale OpenRouter id list is useless for a local server; show the
        # current model (so the enum has a valid value) or a refresh hint.
        current_model = getattr(context.scene, 'kiln_model', '') or ''
        if current_model and not _cached_models:
            return [(current_model, current_model,
                     "Current model — use 'Enter Model' or 'Refresh Models'", 0)]
        return [(_NO_MODELS_ITEM_ID, "No models — refresh first",
                 "Start your local server and run Refresh Models, or use Enter Model", 0)]

    from ..llm.models import OPENROUTER_MODELS
    return [
        (m['id'], m['id'], "", i)
        for i, m in enumerate(OPENROUTER_MODELS)
        if m.get('supports_tools', True)
    ]


def fetch_models_background():
    """Fetch models from OpenRouter in background."""
    global _cached_models, _is_fetching
    
    if _is_fetching:
        return
    
    _is_fetching = True
    
    def fetch():
        global _cached_models, _is_fetching
        try:
            from ..utils.storage import secure_storage
            from ..api.enhanced_openrouter_client import enhanced_openrouter_client
            
            provider = secure_storage.load_provider_config()
            api_key = provider.get('api_key')
            if provider.get('type') == 'openrouter' and not api_key:
                _is_fetching = False
                return
            
            # For openai_compat the key is optional — fetch_models resolves the
            # endpoint/headers from the provider config itself.
            success, models, error = enhanced_openrouter_client.fetch_models(api_key)
            if success:
                _cached_models = models
                logger.info(f"Cached {len(models)} models for selector")
            else:
                logger.warning(f"Failed to fetch models: {error}")
        except Exception as e:
            logger.error(f"Error fetching models: {e}")
        finally:
            _is_fetching = False
    
    thread = threading.Thread(target=fetch, daemon=True)
    thread.start()


class KILN_OT_SelectModel(bpy.types.Operator):
    """Select AI model from available models"""
    bl_idname = "kiln.select_model"
    bl_label = "Select Model"
    bl_property = "model"
    bl_options = {'REGISTER', 'INTERNAL'}
    
    model: EnumProperty(
        name="Model",
        description="Select AI model",
        items=get_model_items,
    )
    
    def execute(self, context):
        if self.model == _NO_MODELS_ITEM_ID:
            self.report({'WARNING'}, "No models fetched yet — start the server and Refresh Models, or enter an id manually")
            return {'CANCELLED'}

        context.scene.kiln_model = self.model
        
        from ..utils.settings_manager import settings_manager
        settings_manager.save_settings(context)
        
        logger.info(f"Model selected: {self.model}")
        
        try:
            from ..ui.advanced.manager import ui_manager
            from ..ui.advanced.ui_factory import ViewState
            if ui_manager and ui_manager.factory:
                main_view = ui_manager.factory.views.get(ViewState.MAIN)
                if main_view and hasattr(main_view, '_update_model_button_text'):
                    main_view._update_model_button_text()
        except Exception as e:
            logger.debug(f"Could not update model button: {e}")
        
        for area in context.screen.areas:
            area.tag_redraw()
        
        return {'FINISHED'}
    
    def invoke(self, context, event):
        fetch_models_background()
        
        wm = context.window_manager
        wm.invoke_search_popup(self)
        return {'FINISHED'}


class KILN_OT_EnterModel(bpy.types.Operator):
    """Type a model id manually (e.g. a model name served by a local server)"""
    bl_idname = "kiln.enter_model"
    bl_label = "Enter Model Id"
    bl_options = {'REGISTER', 'INTERNAL'}
    
    model_id: StringProperty(
        name="Model",
        description="Model id exactly as the server's /models endpoint advertises it"
    )
    
    def invoke(self, context, event):
        try:
            self.model_id = getattr(context.scene, 'kiln_model', '') or ''
        except Exception:
            self.model_id = ''
        return context.window_manager.invoke_props_dialog(self)
    
    def execute(self, context):
        model = (self.model_id or "").strip()
        if not model:
            self.report({'ERROR'}, "Model id required")
            return {'CANCELLED'}
        
        context.scene.kiln_model = model
        
        from ..utils.settings_manager import settings_manager
        settings_manager.save_settings(context)
        
        logger.info(f"Model id entered manually: {model}")
        self.report({'INFO'}, f"Model set to: {model}")
        
        try:
            from ..ui.advanced.manager import ui_manager
            from ..ui.advanced.ui_factory import ViewState
            if ui_manager and ui_manager.factory:
                main_view = ui_manager.factory.views.get(ViewState.MAIN)
                if main_view and hasattr(main_view, '_update_model_button_text'):
                    main_view._update_model_button_text()
        except Exception as e:
            logger.debug(f"Could not update model button: {e}")
        
        for area in context.screen.areas:
            area.tag_redraw()
        
        return {'FINISHED'}


class KILN_OT_RefreshModels(bpy.types.Operator):
    """Refresh the list of available models from the configured provider"""
    bl_idname = "kiln.refresh_models"
    bl_label = "Refresh Models"
    bl_options = {'REGISTER', 'INTERNAL'}
    
    def execute(self, context):
        global _cached_models
        _cached_models = []
        fetch_models_background()
        self.report({'INFO'}, "Refreshing model list...")
        return {'FINISHED'}


classes = [
    KILN_OT_SelectModel,
    KILN_OT_EnterModel,
    KILN_OT_RefreshModels,
]
