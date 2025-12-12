import webbrowser

import bpy
from bpy.types import Operator

from ..utils.logger import logger


class VIBE4D_OT_open_discord(Operator):
    bl_idname = "vibe4d.open_discord"
    bl_label = "Discord"
    bl_description = "Join Vibe4D Discord community"
    bl_options = {'REGISTER'}

    def execute(self, context):

        try:
            discord_url = "https://discord.gg/dXAN23NwkM"

            logger.info("Opening Discord server")
            webbrowser.open(discord_url)

            self.report({'INFO'}, "Discord server opened in browser")
            return {'FINISHED'}

        except Exception as e:
            logger.error(f"Failed to open Discord: {str(e)}")
            self.report({'ERROR'}, f"Failed to open Discord: {str(e)}")
            return {'CANCELLED'}


class VIBE4D_OT_open_website(Operator):
    bl_idname = "vibe4d.open_website"
    bl_label = "Website"
    bl_description = "Visit Vibe4D official website"
    bl_options = {'REGISTER'}

    def execute(self, context):
        try:
            website_url = "https://vibe4d.ai"

            webbrowser.open(website_url)

            self.report({'INFO'}, "Website opened in browser")
            return {'FINISHED'}

        except Exception as e:
            logger.error(f"Failed to open website: {str(e)}")
            self.report({'ERROR'}, f"Failed to open website: {str(e)}")
            return {'CANCELLED'}




class VIBE4D_OT_clear_network_error(Operator):
    bl_idname = "vibe4d.clear_network_error"
    bl_label = "Dismiss"
    bl_description = "Dismiss network error notification"
    bl_options = {'REGISTER'}

    def execute(self, context):
        context.window_manager.vibe4d_network_error = False
        return {'FINISHED'}


classes = [
    VIBE4D_OT_open_discord,
    VIBE4D_OT_open_website,
    VIBE4D_OT_clear_network_error,
]
