
import bpy
from bpy.types import Operator

from ..utils.logger import logger


class KILN_OT_clear_network_error(Operator):
    bl_idname = "kiln.clear_network_error"
    bl_label = "Dismiss"
    bl_description = "Dismiss network error notification"
    bl_options = {'REGISTER'}

    def execute(self, context):
        context.window_manager.kiln_network_error = False
        return {'FINISHED'}


classes = [
    KILN_OT_clear_network_error,
]
