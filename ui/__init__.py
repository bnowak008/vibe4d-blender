import bpy

from . import advanced
from . import panels
from .properties import register_properties, unregister_properties

classes = []

__all__ = ['classes', 'advanced', 'panels', 'register_properties', 'unregister_properties']


def register():
    """Register UI module."""

    register_properties()
    
    panels.register()
    advanced.register()


def unregister():
    """Unregister UI module."""

    advanced.unregister()
    panels.unregister()

    unregister_properties()
