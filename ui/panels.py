"""
UI Panels for Kiln Addon
"""

import bpy
from bpy.types import Panel


class KILN_PT_main_panel(Panel):
    """Main panel for Kiln addon."""
    bl_label = "Kiln"
    bl_idname = "KILN_PT_main_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Kiln"

    def draw(self, context):
        layout = self.layout
        
        row = layout.row()
        row.operator("kiln.show_advanced_ui", text="Open Chat", icon='COMMUNITY')
        
        layout.separator()
        
        wm = context.window_manager
        debug_visible = getattr(wm, 'kiln_debug_panel_visible', False)
        if debug_visible:
            layout.operator("kiln.show_debug_console", text="Hide Debug Console", icon='HIDE_ON')
        else:
            layout.operator("kiln.show_debug_console", text="Show Debug Console", icon='CONSOLE')


classes = [
    KILN_PT_main_panel,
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

