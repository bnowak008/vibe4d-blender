"""
UI Panels for Vibe4D Addon
"""

import bpy
from bpy.types import Panel


class VIBE4D_PT_main_panel(Panel):
    """Main panel for Vibe4D addon."""
    bl_label = "Vibe4D"
    bl_idname = "VIBE4D_PT_main_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Vibe4D"

    def draw(self, context):
        layout = self.layout
        
        layout.operator("vibe4d.launch_chainlit", icon='WORLD')
        
        layout.separator()
        
        layout.label(text="Bridge Server:")
        row = layout.row()
        from ..api.bridge import bridge_server
        if bridge_server.is_running:
            row.operator("vibe4d.stop_bridge", text="Stop Bridge")
            row.label(text=f"Running on {bridge_server.host}:{bridge_server.port}", icon='CHECKMARK')
        else:
            row.operator("vibe4d.start_bridge", text="Start Bridge")
        
        layout.separator()
        
        wm = context.window_manager
        debug_visible = getattr(wm, 'vibe4d_debug_panel_visible', False)
        if debug_visible:
            layout.operator("vibe4d.show_debug_console", text="Hide Debug Console", icon='HIDE_ON')
        else:
            layout.operator("vibe4d.show_debug_console", text="Show Debug Console", icon='CONSOLE')


classes = [
    VIBE4D_PT_main_panel,
]


def register():
    """Register all panels."""
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    """Unregister all panels."""
    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass

