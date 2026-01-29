"""
Debug console for Vibe4D.

Shows the last N log lines captured by utils.log_buffer and supports copying
to clipboard for easy sharing. Includes preset filters for errors, API issues, etc.

Uses a sidebar panel that stays open until explicitly closed.
"""

import bpy
from bpy.props import IntProperty, StringProperty, EnumProperty, BoolProperty
from bpy.types import Operator, Panel


PRESET_ITEMS = [
    ("all", "All Logs", "Show all log messages"),
    ("errors", "Errors Only", "Show only errors, exceptions, and failures"),
    ("warnings", "Warnings+", "Show warnings, errors, and critical messages"),
    ("openrouter", "OpenRouter", "Show OpenRouter API related messages"),
    ("auth", "Auth/Keys", "Show authentication and API key related messages"),
    ("api", "API/Network", "Show API requests and network related messages"),
]


def _get_log_text(max_lines: int, filter_text: str, preset: str) -> str:
    try:
        from ..utils.log_buffer import get_recent_text
        preset_arg = preset if preset != "all" else None
        return get_recent_text(limit=max_lines, filter_text=(filter_text or None), preset=preset_arg)
    except Exception as e:
        return f"[ERROR] Failed to read log buffer: {e}"


def _get_log_lines(max_lines: int, filter_text: str, preset: str) -> list:
    try:
        from ..utils.log_buffer import get_recent_lines
        preset_arg = preset if preset != "all" else None
        return get_recent_lines(limit=max_lines, filter_text=(filter_text or None), preset=preset_arg)
    except Exception as e:
        return [f"[ERROR] Failed to read log buffer: {e}"]


class VIBE4D_OT_copy_debug_console(Operator):
    bl_idname = "vibe4d.copy_debug_console"
    bl_label = "Copy Debug Logs"
    bl_description = "Copy recent Vibe4D logs to clipboard"
    bl_options = {"REGISTER"}

    max_lines: IntProperty(name="Lines", default=200, min=10, max=2000)
    filter_text: StringProperty(name="Filter", default="")
    preset: EnumProperty(name="Preset", items=PRESET_ITEMS, default="all")

    def execute(self, context):
        context.window_manager.clipboard = _get_log_text(self.max_lines, self.filter_text, self.preset)
        self.report({"INFO"}, "Copied debug logs to clipboard")
        return {"FINISHED"}


class VIBE4D_OT_clear_debug_console(Operator):
    bl_idname = "vibe4d.clear_debug_console"
    bl_label = "Clear Debug Logs"
    bl_description = "Clear all captured log messages"
    bl_options = {"REGISTER"}

    def execute(self, context):
        try:
            from ..utils.log_buffer import clear
            clear()
            self.report({"INFO"}, "Debug logs cleared")
        except Exception as e:
            self.report({"ERROR"}, f"Failed to clear logs: {e}")
        return {"FINISHED"}


class VIBE4D_OT_show_debug_console(Operator):
    """Toggle the debug console panel visibility."""
    bl_idname = "vibe4d.show_debug_console"
    bl_label = "Toggle Debug Console"
    bl_description = "Show/hide the Vibe4D debug console panel in the sidebar"
    bl_options = {"REGISTER"}

    def execute(self, context):
        # Toggle the debug panel visibility
        wm = context.window_manager
        wm.vibe4d_debug_panel_visible = not getattr(wm, 'vibe4d_debug_panel_visible', False)
        
        # Force redraw
        for area in context.screen.areas:
            area.tag_redraw()
        
        if wm.vibe4d_debug_panel_visible:
            self.report({"INFO"}, "Debug console opened - check the N-panel sidebar (press N if hidden)")
        else:
            self.report({"INFO"}, "Debug console closed")
        
        return {"FINISHED"}


class VIBE4D_OT_refresh_debug_console(Operator):
    """Refresh the debug console log display."""
    bl_idname = "vibe4d.refresh_debug_console"
    bl_label = "Refresh"
    bl_description = "Refresh the log display"
    bl_options = {"REGISTER"}

    def execute(self, context):
        # Force redraw all areas
        for area in context.screen.areas:
            area.tag_redraw()
        return {"FINISHED"}


class VIBE4D_OT_open_debug_in_text_editor(Operator):
    """Open debug logs in Blender's Text Editor for easier viewing and copying."""
    bl_idname = "vibe4d.open_debug_in_text_editor"
    bl_label = "Open in Text Editor"
    bl_description = "Open debug logs in Blender's Text Editor for easier viewing and copying"
    bl_options = {"REGISTER"}

    def execute(self, context):
        try:
            wm = context.window_manager
            log_text = _get_log_text(
                wm.vibe4d_debug_max_lines,
                wm.vibe4d_debug_filter,
                wm.vibe4d_debug_preset
            )
            
            # Create or get text block
            text_name = "Vibe4D_Debug_Logs"
            if text_name in bpy.data.texts:
                text_block = bpy.data.texts[text_name]
                text_block.clear()
            else:
                text_block = bpy.data.texts.new(text_name)
            
            # Set the log content
            text_block.write(log_text)
            
            # Try to open Text Editor and show the text block
            for area in context.screen.areas:
                if area.type == 'TEXT_EDITOR':
                    area.spaces.active.text = text_block
                    self.report({"INFO"}, f"Opened {len(log_text.splitlines())} lines in Text Editor")
                    return {"FINISHED"}
            
            # If no Text Editor area exists, create one
            # We can't programmatically create areas, so just report success
            self.report({"INFO"}, f"Logs saved to '{text_name}' text block. Open Text Editor to view.")
            
        except Exception as e:
            self.report({"ERROR"}, f"Failed to open in Text Editor: {e}")
        
        return {"FINISHED"}


class VIBE4D_OT_copy_selected_debug_line(Operator):
    """Copy a specific line from debug logs to clipboard."""
    bl_idname = "vibe4d.copy_selected_debug_line"
    bl_label = "Copy Line"
    bl_description = "Copy the selected line number to clipboard"
    bl_options = {"REGISTER"}

    line_number: IntProperty(name="Line Number", default=0, min=0)

    def execute(self, context):
        try:
            wm = context.window_manager
            lines = _get_log_lines(
                wm.vibe4d_debug_max_lines,
                wm.vibe4d_debug_filter,
                wm.vibe4d_debug_preset
            )
            
            if 0 <= self.line_number < len(lines):
                line_text = lines[self.line_number]
                context.window_manager.clipboard = line_text
                self.report({"INFO"}, f"Copied line {self.line_number + 1} to clipboard")
            else:
                self.report({"ERROR"}, f"Line number {self.line_number + 1} out of range")
        except Exception as e:
            self.report({"ERROR"}, f"Failed to copy line: {e}")
        
        return {"FINISHED"}


class VIBE4D_PT_debug_console(Panel):
    """Debug console panel in the sidebar."""
    bl_label = "Vibe4D Debug"
    bl_idname = "VIBE4D_PT_debug_console"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Vibe4D"
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        # Only show when explicitly enabled
        return getattr(context.window_manager, 'vibe4d_debug_panel_visible', False)

    def draw(self, context):
        layout = self.layout
        wm = context.window_manager

        # Filter controls
        col = layout.column(align=True)
        col.prop(wm, "vibe4d_debug_preset")
        col.prop(wm, "vibe4d_debug_filter", text="Filter")
        
        row = layout.row(align=True)
        row.prop(wm, "vibe4d_debug_max_lines")
        row.operator("vibe4d.refresh_debug_console", text="", icon="FILE_REFRESH")

        # Action buttons
        row = layout.row(align=True)
        op = row.operator("vibe4d.copy_debug_console", text="Copy All", icon="COPYDOWN")
        op.max_lines = wm.vibe4d_debug_max_lines
        op.filter_text = wm.vibe4d_debug_filter
        op.preset = wm.vibe4d_debug_preset
        row.operator("vibe4d.clear_debug_console", text="Clear", icon="TRASH")
        
        # Open in Text Editor button
        row = layout.row()
        row.operator("vibe4d.open_debug_in_text_editor", text="Open in Text Editor", icon="TEXT")

        layout.separator()

        # Log display - show full text in a scrollable text area
        lines = _get_log_lines(
            wm.vibe4d_debug_max_lines,
            wm.vibe4d_debug_filter,
            wm.vibe4d_debug_preset
        )

        if not lines:
            layout.label(text="(No matching logs)", icon="INFO")
        else:
            # Show stats
            layout.label(text=f"Total: {len(lines)} lines", icon="INFO")
            layout.label(text="Tip: Use 'Open in Text Editor' for full text viewing/copying", icon="INFO")
            
            layout.separator()
            
            # Create a scrollable text box using Blender's UI
            box = layout.box()
            col = box.column(align=True)
            
            # Display lines with full text (not truncated) - Blender panels are scrollable
            # Show last 50 lines to keep panel responsive (user can scroll or use Text Editor for more)
            display_lines = lines[-50:] if len(lines) > 50 else lines
            start_idx = max(0, len(lines) - len(display_lines))
            
            for idx, line in enumerate(display_lines):
                actual_line_num = start_idx + idx
                row = col.row(align=True)
                
                # Line number (clickable to copy that line) - make it small and compact
                line_num_row = row.row(align=True)
                line_num_row.scale_x = 0.35
                line_num_op = line_num_row.operator("vibe4d.copy_selected_debug_line", text=f"{actual_line_num + 1}", emboss=False)
                line_num_op.line_number = actual_line_num
                
                # Color-code by severity
                icon = "NONE"
                if "[ERROR]" in line or "[CRITICAL]" in line or "Exception" in line:
                    icon = "ERROR"
                elif "[WARNING]" in line:
                    icon = "INFO"
                elif "Traceback" in line or "  File " in line:
                    icon = "ERROR"
                
                # Show full line text (Blender will wrap it automatically in the panel)
                # Use word_wrap for long lines
                text_row = row.row()
                text_row.scale_x = 1.0
                # Split very long lines for better readability
                if len(line) > 150:
                    # Show first part with ellipsis
                    text_row.label(text=line[:150] + "...", icon=icon)
                    # Show full line on continuation (indented)
                    cont_row = col.row(align=True)
                    cont_row.scale_x = 0.35  # Match line number width for alignment
                    cont_row.label(text="")  # Spacer
                    cont_row = cont_row.row()
                    cont_row.scale_x = 1.0
                    cont_row.label(text=line[150:], icon="NONE")
                else:
                    text_row.label(text=line, icon=icon)
            
            if len(lines) > 50:
                layout.separator()
                layout.label(text=f"... (showing last 50 of {len(lines)} lines)", icon="INFO")
                layout.label(text="Use 'Open in Text Editor' to view all lines", icon="INFO")
        
        # Close button
        layout.separator()
        layout.operator("vibe4d.show_debug_console", text="Close Debug Panel", icon="X")


def register_properties():
    """Register window manager properties for the debug panel."""
    bpy.types.WindowManager.vibe4d_debug_panel_visible = BoolProperty(
        name="Debug Panel Visible",
        default=False
    )
    bpy.types.WindowManager.vibe4d_debug_preset = EnumProperty(
        name="Filter Preset",
        items=PRESET_ITEMS,
        default="errors"
    )
    bpy.types.WindowManager.vibe4d_debug_filter = StringProperty(
        name="Custom Filter",
        default=""
    )
    bpy.types.WindowManager.vibe4d_debug_max_lines = IntProperty(
        name="Max Lines",
        default=200,
        min=10,
        max=2000
    )


def unregister_properties():
    """Unregister window manager properties."""
    if hasattr(bpy.types.WindowManager, 'vibe4d_debug_panel_visible'):
        del bpy.types.WindowManager.vibe4d_debug_panel_visible
    if hasattr(bpy.types.WindowManager, 'vibe4d_debug_preset'):
        del bpy.types.WindowManager.vibe4d_debug_preset
    if hasattr(bpy.types.WindowManager, 'vibe4d_debug_filter'):
        del bpy.types.WindowManager.vibe4d_debug_filter
    if hasattr(bpy.types.WindowManager, 'vibe4d_debug_max_lines'):
        del bpy.types.WindowManager.vibe4d_debug_max_lines


classes = [
    VIBE4D_OT_copy_debug_console,
    VIBE4D_OT_clear_debug_console,
    VIBE4D_OT_show_debug_console,
    VIBE4D_OT_refresh_debug_console,
    VIBE4D_OT_open_debug_in_text_editor,
    VIBE4D_OT_copy_selected_debug_line,
    VIBE4D_PT_debug_console,
]


def register():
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
    register_properties()


def unregister():
    unregister_properties()
    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except (RuntimeError, ValueError):
            pass
