"""
API package for Kiln addon.

Provides OpenRouter API client and tool exports for AI interactions.
"""

import logging

from . import tools_api
from . import enhanced_openrouter_client
from . import optimized_client
from . import streaming_parser

from .tools_api import (
    execute,
    scene_context,
    viewport,
    add_viewport_render,
    see_viewport,
    see_render,
    render_async,
    get_render_result,
    cancel_render,
    list_active_renders,
    render_with_callback,
    list_objects,
    get_object,
    list_materials,
    get_material,
    scene_hierarchy,
    find_related,
)

from .optimized_client import (
    OptimizedHTTPClient,
    ConnectionPool,
    RequestCache,
    RetryManager,
    optimized_http_client,
)

from .streaming_parser import (
    SSEStreamingParser,
    ChunkProcessor,
    StreamingJSONParser,
    optimized_sse_parser,
    optimized_streaming_client,
)

from .enhanced_openrouter_client import (
    EnhancedOpenRouterClient,
    enhanced_openrouter_client,
    StreamingResponse,
)

# Backward compatibility aliases
OpenRouterClient = EnhancedOpenRouterClient
openrouter_client = enhanced_openrouter_client

logger = logging.getLogger(__name__)

classes = []

__all__ = [
    "classes",
    "execute",
    "scene_context",
    "viewport",
    "add_viewport_render",
    "see_viewport",
    "see_render",
    "render_async",
    "get_render_result",
    "cancel_render",
    "list_active_renders",
    "render_with_callback",
    "list_objects",
    "get_object",
    "list_materials",
    "get_material",
    "scene_hierarchy",
    "find_related",
    # Optimized components
    "OptimizedHTTPClient",
    "ConnectionPool",
    "RequestCache",
    "RetryManager",
    "optimized_http_client",
    "SSEStreamingParser",
    "ChunkProcessor",
    "StreamingJSONParser",
    "optimized_sse_parser",
    "optimized_streaming_client",
    "EnhancedOpenRouterClient",
    "enhanced_openrouter_client",
    "StreamingResponse",
    # Backward compatibility
    "OpenRouterClient",
    "openrouter_client",
]


def register():
    """Register API module."""
    logger.info("Registering API components")


def unregister():
    """Unregister API module."""
    logger.info("Unregistering API components")
    if hasattr(optimized_http_client, "close"):
        optimized_http_client.close()
    if hasattr(enhanced_openrouter_client, "close"):
        enhanced_openrouter_client.close()
