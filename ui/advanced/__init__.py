"""
Advanced UI system for Vibe4D addon.
Provides a next-level custom UI with components, views, and advanced rendering.
"""

from . import panels
from . import ui
from .blender_theme_integration import blender_theme, get_theme_color
from .colors import Colors
from .component_theming import component_themer, get_component_color
from .components import *
from .coordinates import CoordinateSystem
from .layout_manager import layout_manager
from .manager import UIManager, ui_manager
from .renderer import UIRenderer
from .state import UIState
from .theme import theme_manager, get_themed_style
from .types import Bounds, CursorType, EventType, UIEvent
from .ui_factory import ImprovedUIFactory, ViewState
from .ui_state_manager import ui_state_manager, UIStateManager
from .viewport_button import viewport_button
from .views import *

classes = []

__all__ = [
    'UIManager',
    'ui_manager',
    'UIState',
    'UIRenderer',
    'Bounds',
    'CursorType',
    'EventType',
    'UIEvent',
    'theme_manager',
    'get_themed_style',
    'Colors',
    'blender_theme',
    'get_theme_color',
    'component_themer',
    'get_component_color',
    'ImprovedUIFactory',
    'ViewState',
    'layout_manager',
    'CoordinateSystem',
    'ui_state_manager',
    'UIStateManager',
    'viewport_button',
    'classes',
    'panels',
    'ui',
]

import logging

logger = logging.getLogger(__name__)


def register():
    """Register the advanced UI system."""

    panels.register()
    ui.register()

    def delayed_viewport_button_enable():
        try:
            viewport_button.enable()
        except Exception as e:
            logger.error(f"Failed to enable viewport button: {e}")
        return None

    import bpy
    bpy.app.timers.register(delayed_viewport_button_enable, first_interval=1.0)

    def open_ui_by_default():
        try:
            from .manager import ui_manager

            if ui_manager.is_ui_active():
                return None

            context = bpy.context
            screen = getattr(context, "screen", None)
            if not screen:
                return 0.5

            view3d_area = next((area for area in screen.areas if area.type == 'VIEW_3D'), None)
            if not view3d_area:
                return 0.5

            with context.temp_override(area=view3d_area):
                bpy.ops.vibe4d.show_advanced_ui('INVOKE_DEFAULT')

            return None
        except Exception as e:
            logger.error(f"Failed to auto-open UI: {e}")
            return None

    bpy.app.timers.register(open_ui_by_default, first_interval=1.5)


def unregister():
    """Unregister the advanced UI system."""

    viewport_button.disable()

    if ui_manager:
        ui_manager.cleanup()

    try:
        from .components.url_image import cleanup_url_image_manager
        cleanup_url_image_manager()
    except Exception as e:
        logger.debug(f"Could not cleanup URL image manager: {e}")

    ui.unregister()
    panels.unregister()
