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

KILN_VERSION = ".".join(map(str, bl_info["version"]))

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
from .utils.history_manager import history_manager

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
    from .utils import checkpoints
    checkpoints.clear()
    try:
        if bpy.context.scene:
            settings_manager.initialize_settings(bpy.context)
            instruction_manager.initialize_instruction(bpy.context)
    except Exception as e:
        logger.debug(f"Failed to load settings/instructions on file load: {str(e)}")


@persistent
def load_chat_history_on_file_load(file):
    """Rehydrate the in-scene chat cache from chat_history.json on every load.

    Chat history now lives in the config dir instead of the .blend, so each
    opened file gets the same global conversation history.
    """
    try:
        if bpy.context.scene:
            history_manager.ensure_loaded(bpy.context)
    except Exception as e:
        logger.error(f"Failed to load chat history on file load: {str(e)}")


# Held only for the duration of a save so chat messages stay out of .blend files.
_chat_history_backup = []


@persistent
def strip_chat_history_on_save_pre(context):
    """Park chat messages out of the scene so saved .blend files stay lean."""
    global _chat_history_backup
    try:
        # Blender passes the destination path to save handlers.
        context = context if hasattr(context, "scene") else bpy.context
        scene = getattr(context, "scene", None)
        if scene is None:
            return
        history_manager._persist(context)
        _chat_history_backup = history_manager.snapshot_messages(context)
        if _chat_history_backup:
            for i in reversed(range(len(scene.kiln_chat_messages))):
                scene.kiln_chat_messages.remove(i)
    except Exception as e:
        logger.error(f"Failed to strip chat history before save: {str(e)}")


@persistent
def restore_chat_history_on_save_post(context):
    """Put chat messages back into the scene after a save."""
    global _chat_history_backup
    if not _chat_history_backup:
        return
    try:
        context = context if hasattr(context, "scene") else bpy.context
        history_manager.replace_messages(context, _chat_history_backup)
    except Exception as e:
        logger.error(f"Failed to restore chat history after save: {str(e)}")
    finally:
        _chat_history_backup = []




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

        if load_chat_history_on_file_load not in bpy.app.handlers.load_post:
            bpy.app.handlers.load_post.append(load_chat_history_on_file_load)

        if strip_chat_history_on_save_pre not in bpy.app.handlers.save_pre:
            bpy.app.handlers.save_pre.append(strip_chat_history_on_save_pre)

        if restore_chat_history_on_save_post not in bpy.app.handlers.save_post:
            bpy.app.handlers.save_post.append(restore_chat_history_on_save_post)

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
                history_manager._persist(bpy.context)
        except Exception as e:
            logger.debug(f"Failed to save settings/instructions on unregister: {str(e)}")

        if load_auth_and_settings_on_file_load in bpy.app.handlers.load_post:
            bpy.app.handlers.load_post.remove(load_auth_and_settings_on_file_load)

        if load_chat_history_on_file_load in bpy.app.handlers.load_post:
            bpy.app.handlers.load_post.remove(load_chat_history_on_file_load)

        if strip_chat_history_on_save_pre in bpy.app.handlers.save_pre:
            bpy.app.handlers.save_pre.remove(strip_chat_history_on_save_pre)

        if restore_chat_history_on_save_post in bpy.app.handlers.save_post:
            bpy.app.handlers.save_post.remove(restore_chat_history_on_save_post)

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
