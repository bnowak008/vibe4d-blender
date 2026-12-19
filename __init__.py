bl_info = {
    "name": "Kiln",
    "author": "Brent Nowak",
    "version": (0, 3, 0),
    "blender": (4, 5, 3),
    "location": "View3D > Sidebar > Kiln",
    "description": "Local-first AI assistant for Blender (local LLM servers; OpenRouter optional)",
    "warning": "",
    "doc_url": "",
    "category": "Development",
}

# Single source of truth for the version string. Keep in sync with the
# bl_info version tuple above (Blender requires bl_info to be a literal).
KILN_VERSION = "0.3.0"

import bpy
from bpy.app.handlers import persistent

from . import api
from . import engine
from . import llm
from . import operators
from . import ui
from . import utils
from .utils.instructions_manager import instruction_manager
from .utils.logger import logger
from .utils.settings_manager import settings_manager

execute = api.execute
scene_context = api.scene_context
viewport = api.viewport
add_viewport_render = api.add_viewport_render
see_viewport = api.see_viewport
see_render = api.see_render
render_async = api.render_async
get_render_result = api.get_render_result
cancel_render = api.cancel_render
list_active_renders = api.list_active_renders
render_with_callback = api.render_with_callback
list_objects = api.list_objects
get_object = api.get_object
list_materials = api.list_materials
get_material = api.get_material
scene_hierarchy = api.scene_hierarchy
find_related = api.find_related


@persistent
def load_auth_and_settings_on_file_load(file):
    try:
        if bpy.context.scene:
            settings_manager.initialize_settings(bpy.context)
            instruction_manager.initialize_instruction(bpy.context)
    except Exception as e:
        logger.debug(f"Failed to load settings/instructions on file load: {str(e)}")




def register():
    try:
        logger.info("=== Registering Kiln Addon ===")

        ui.register()
        operators.register()
        api.register()
        llm.register()
        engine.register()
        utils.register()

        if load_auth_and_settings_on_file_load not in bpy.app.handlers.load_post:
            bpy.app.handlers.load_post.append(load_auth_and_settings_on_file_load)

        try:
            # Try to load settings if context is available
            # This may fail during restricted contexts (e.g., script registration)
            # which is OK - settings will be loaded on file load instead
            try:
                if bpy.context.scene:
                    settings_manager.initialize_settings(bpy.context)
                    instruction_manager.initialize_instruction(bpy.context)
            except (AttributeError, RuntimeError, TypeError):
                # Context is restricted, skip - settings will load on file_load event
                pass
        except Exception as e:
            logger.debug(f"Failed to load initial settings/instructions: {str(e)}")

        logger.info("Kiln addon registered successfully")

    except Exception as e:
        logger.error(f"Failed to register Kiln addon: {str(e)}")
        raise


def unregister():
    try:
        logger.info("=== Unregistering Kiln Addon ===")

        try:
            if bpy.context.scene:
                settings_manager.save_settings(bpy.context)
                instruction_manager.save_instruction(bpy.context)
        except Exception as e:
            logger.debug(f"Failed to save settings/instructions on unregister: {str(e)}")

        if load_auth_and_settings_on_file_load in bpy.app.handlers.load_post:
            bpy.app.handlers.load_post.remove(load_auth_and_settings_on_file_load)

        utils.unregister()
        engine.unregister()
        llm.unregister()
        api.unregister()
        operators.unregister()
        ui.unregister()

        logger.info("Kiln addon unregistered successfully")

    except Exception as e:
        logger.error(f"Failed to unregister Kiln addon: {str(e)}")


if __name__ == "__main__":
    register()
