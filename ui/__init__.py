import bpy

from . import panels
from . import viewport_button
from .properties import register_properties, unregister_properties

classes = []

__all__ = ['classes', 'register_properties', 'unregister_properties']


def register():
    """Register UI module."""

    register_properties()
    panels.register()
    viewport_button.register()


def unregister():
    """Unregister UI module."""

    viewport_button.unregister()
    panels.unregister()
    unregister_properties()
