"""
Simple viewport button for launching Chainlit using draw handler.
"""

import bpy
import gpu
from gpu_extras.batch import batch_for_shader
from mathutils import Vector


_draw_handler = None
_button_rect = None


def draw_viewport_button():
    """Draw the Vibe4D button in the viewport."""
    context = bpy.context
    
    if not context.region or context.space_data.type != 'VIEW_3D':
        return
    
    region = context.region
    width = region.width
    height = region.height
    
    # Button position (top-right corner)
    button_size = 40
    margin = 10
    x = width - button_size - margin
    y = height - button_size - margin
    
    # Draw button background
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    shader.bind()
    shader.uniform_float("color", (0.2, 0.6, 1.0, 0.9))
    
    vertices = (
        (x, y),
        (x + button_size, y),
        (x + button_size, y + button_size),
        (x, y + button_size),
    )
    indices = ((0, 1, 2), (0, 2, 3))
    
    batch = batch_for_shader(shader, 'TRIS', {"pos": vertices}, indices=indices)
    batch.draw()
    
    # Store button rect for click detection
    global _button_rect
    _button_rect = (x, y, x + button_size, y + button_size)
    
    # Draw icon (simple text for now)
    font_id = 0
    blf.position(font_id, x + button_size / 2 - 8, y + button_size / 2 - 8, 0)
    blf.size(font_id, 16, 72)
    blf.color(font_id, 1.0, 1.0, 1.0, 1.0)
    blf.draw(font_id, "AI")


def handle_viewport_click(event):
    """Handle mouse clicks in viewport to detect button clicks."""
    global _button_rect
    
    if not _button_rect:
        return
    
    if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
        x, y = event.mouse_region_x, event.mouse_region_y
        
        # Check if click is within button bounds
        if (_button_rect[0] <= x <= _button_rect[2] and 
            _button_rect[1] <= y <= _button_rect[3]):
            try:
                bpy.ops.vibe4d.launch_chainlit('INVOKE_DEFAULT')
            except Exception as e:
                import traceback
                print(f"Error launching Chainlit: {e}")
                traceback.print_exc()


class VIBE4D_OT_viewport_button_handler(bpy.types.Operator):
    """Modal operator to handle viewport button clicks."""
    bl_idname = "vibe4d.viewport_button_handler"
    bl_label = "Viewport Button Handler"
    bl_description = "Handle viewport button clicks"
    bl_options = {'REGISTER'}

    def modal(self, context, event):
        handle_viewport_click(event)
        return {'PASS_THROUGH'}

    def invoke(self, context, event):
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}


classes = [
    VIBE4D_OT_viewport_button_handler,
]


def register():
    """Register viewport button."""
    global _draw_handler
    
    # Register operator
    for cls in classes:
        bpy.utils.register_class(cls)
    
    # Register draw handler
    _draw_handler = bpy.types.SpaceView3D.draw_handler_add(
        draw_viewport_button, (), 'WINDOW', 'POST_PIXEL'
    )
    
    # Start modal handler
    def start_handler():
        try:
            if hasattr(bpy.context, 'window_manager') and bpy.context.window_manager:
                bpy.ops.vibe4d.viewport_button_handler('INVOKE_DEFAULT')
        except Exception:
            pass
        return None
    
    bpy.app.timers.register(start_handler, first_interval=0.5)


def unregister():
    """Unregister viewport button."""
    global _draw_handler
    
    # Remove draw handler
    if _draw_handler:
        bpy.types.SpaceView3D.draw_handler_remove(_draw_handler, 'WINDOW')
        _draw_handler = None
    
    # Unregister operator
    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass

