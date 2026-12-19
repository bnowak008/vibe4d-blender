import bpy
from bpy.types import Operator

from ..utils.history_manager import history_manager
from ..utils.logger import logger


class VIBE4D_OT_clear_chat_messages(Operator):
    bl_idname = "vibe4d.clear_chat_messages"
    bl_label = "Clear All Chat Messages"
    bl_description = "Clear all chat messages from all sessions"
    bl_options = {'REGISTER', 'UNDO'}

    def invoke(self, context, event):

        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):

        try:
            history_manager.clear_all_messages(context)

            self.report({'INFO'}, "Cleared all chat messages")
            return {'FINISHED'}

        except Exception as e:
            logger.error(f"Failed to clear chat messages: {str(e)}")
            self.report({'ERROR'}, f"Failed to clear chat messages: {str(e)}")
            return {'CANCELLED'}


class VIBE4D_OT_clear_mode_chat_messages(Operator):
    bl_idname = "vibe4d.clear_mode_chat_messages"
    bl_label = "Clear Mode Chat Messages"
    bl_description = "Clear chat messages for the current mode"
    bl_options = {'REGISTER', 'UNDO'}

    mode: bpy.props.EnumProperty(
        name="Mode",
        description="Mode to clear chat messages for",
        items=[
            ('agent', 'Agent', 'Clear agent mode chat messages'),
            ('ask', 'Ask', 'Clear ask mode chat messages')
        ],
        default='agent'
    )

    def invoke(self, context, event):

        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):

        try:

            history_manager.clear_session_messages(context, self.mode)

            mode_text = "agent" if self.mode == 'agent' else "ask"
            self.report({'INFO'}, f"Cleared {mode_text} mode chat messages")

            return {'FINISHED'}

        except Exception as e:
            logger.error(f"Failed to clear {self.mode} chat messages: {str(e)}")
            self.report({'ERROR'}, f"Failed to clear chat messages: {str(e)}")
            return {'CANCELLED'}


class VIBE4D_OT_clear_current_chat_session(Operator):
    bl_idname = "vibe4d.clear_current_chat"
    bl_label = "Clear Current Chat"
    bl_description = "Clear all messages from the current chat"
    bl_options = {'REGISTER'}

    def execute(self, context):

        try:

            chat_id = history_manager.get_current_chat_id(context)
            if not chat_id:
                self.report({'INFO'}, "No active chat to clear")
                return {'FINISHED'}

            history_manager.clear_chat(context, chat_id=chat_id)

            self.report({'INFO'}, "Current chat cleared")
            logger.info(f"Cleared current chat: {chat_id}")

            return {'FINISHED'}

        except Exception as e:
            logger.error(f"Failed to clear current chat: {str(e)}")
            self.report({'ERROR'}, f"Failed to clear chat: {str(e)}")
            return {'CANCELLED'}


class VIBE4D_OT_start_new_chat(Operator):
    bl_idname = "vibe4d.start_new_chat"
    bl_label = "New Chat"
    bl_description = "Start a new chat"
    bl_options = {'REGISTER'}

    def execute(self, context):

        try:
            chat_id = history_manager.create_new_chat(context)

            self.report({'INFO'}, "Started new chat")
            logger.info(f"Started new chat: {chat_id}")

            return {'FINISHED'}

        except Exception as e:
            logger.error(f"Failed to start new chat: {str(e)}")
            self.report({'ERROR'}, f"Failed to start new chat: {str(e)}")
            return {'CANCELLED'}


class VIBE4D_OT_stop_generation(Operator):
    bl_idname = "vibe4d.stop_generation"
    bl_label = "Stop Generation"
    bl_description = "Stop the current AI generation"
    bl_options = {'REGISTER'}

    def execute(self, context):
        try:
            from ..ui.advanced.manager import ui_manager
            
            if not ui_manager or not ui_manager._is_generating:
                self.report({'INFO'}, "No generation in progress")
                return {'FINISHED'}
            
            if hasattr(ui_manager, 'factory') and ui_manager.factory:
                ui_manager.factory._handle_stop_generation()
                self.report({'INFO'}, "Generation stopped")
                logger.info("Generation stopped via keyboard shortcut")
            else:
                self.report({'WARNING'}, "UI not initialized")
                return {'CANCELLED'}

            return {'FINISHED'}

        except Exception as e:
            logger.error(f"Failed to stop generation: {str(e)}")
            self.report({'ERROR'}, f"Failed to stop generation: {str(e)}")
            return {'CANCELLED'}


classes = [
    VIBE4D_OT_clear_chat_messages,
    VIBE4D_OT_clear_mode_chat_messages,
    VIBE4D_OT_clear_current_chat_session,
    VIBE4D_OT_start_new_chat,
    VIBE4D_OT_stop_generation,
]
