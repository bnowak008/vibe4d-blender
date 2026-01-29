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


def get_model_items(self, context):
    """Dynamic enum items callback for model selection."""
    global _cached_models
    
    if _cached_models:
        items = []
        current_provider = None
        for i, model in enumerate(_cached_models):
            if not model.get('supports_tools', False):
                continue
            
            model_id = model.get('id', '')
            provider = model.get('provider', '')
            
            if provider and provider != current_provider:
                current_provider = provider
            
            items.append((
                model_id,
                model_id,
                f"Provider: {provider}" if provider else "",
                i
            ))
        
        if items:
            return items
    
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
            
            api_key = secure_storage.load_openrouter_api_key()
            if not api_key:
                _is_fetching = False
                return
            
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


class VIBE4D_OT_SelectModel(bpy.types.Operator):
    """Select AI model from available models"""
    bl_idname = "vibe4d.select_model"
    bl_label = "Select Model"
    bl_property = "model"
    bl_options = {'REGISTER', 'INTERNAL'}
    
    model: EnumProperty(
        name="Model",
        description="Select AI model",
        items=get_model_items,
    )
    
    def execute(self, context):
        context.scene.vibe4d_model = self.model
        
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


class VIBE4D_OT_RefreshModels(bpy.types.Operator):
    """Refresh the list of available models from OpenRouter"""
    bl_idname = "vibe4d.refresh_models"
    bl_label = "Refresh Models"
    bl_options = {'REGISTER', 'INTERNAL'}
    
    def execute(self, context):
        global _cached_models
        _cached_models = []
        fetch_models_background()
        self.report({'INFO'}, "Refreshing model list...")
        return {'FINISHED'}


classes = [
    VIBE4D_OT_SelectModel,
    VIBE4D_OT_RefreshModels,
]
