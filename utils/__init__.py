"""
Utilities package for Kiln addon.
"""

from .json_utils import BlenderJSONEncoder, to_json_serializable
from .logger import logger
from .scene_handler import scene_handler
from .settings_manager import settings_manager
from .storage import config_storage
from .error_recovery import (
    error_recovery,
    ErrorSeverity,
    ErrorCategory,
    handle_error,
    get_system_health,
)
from .history_optimizer import history_optimizer, ChatMessage, ChatSession

classes = []

__all__ = [
    "classes",
    "logger",
    "config_storage",
    "settings_manager",
    "scene_handler",
    "BlenderJSONEncoder",
    "to_json_serializable",
    "error_recovery",
    "ErrorSeverity",
    "ErrorCategory",
    "handle_error",
    "get_system_health",
    "history_optimizer",
    "ChatMessage",
    "ChatSession",
]


def register():
    """Register utils module."""

    scene_handler.register()
    pass


def unregister():
    """Unregister utils module."""

    scene_handler.unregister()
    pass
