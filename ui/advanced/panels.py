"""
Advanced UI Panels for Vibe4D Addon
"""

import bpy
from bpy.types import Panel, Operator

classes = [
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
