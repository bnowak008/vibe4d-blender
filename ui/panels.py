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
        
        row = layout.row()
        row.operator("vibe4d.show_advanced_ui", text="Open Chat", icon='COMMUNITY')
        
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
        try:
            if hasattr(bpy.types, cls.__name__):
                bpy.utils.unregister_class(cls)
        except (RuntimeError, ValueError):
            pass
        
        try:
            bpy.utils.register_class(cls)
        except ValueError:
            pass


def unregister():
    """Unregister all panels."""
    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except (RuntimeError, ValueError):
            pass

