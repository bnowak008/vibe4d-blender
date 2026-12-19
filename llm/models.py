"""
OpenRouter model definitions for Kiln Blender addon.

This module is pure data (no imports) so any package can import DEFAULT_MODEL
from here without risking circular imports.
"""

# Canonical default model (full OpenRouter id). Single source of truth —
# request_builder, settings_manager and properties all reference this.
DEFAULT_MODEL = "openai/gpt-4o-mini"

OPENROUTER_MODELS = [
    {
        "id": "openai/gpt-4o-mini",
        "name": "GPT-4o mini",
        "supports_tools": True,
        "display_name": "GPT-4o mini",
    },
    {
        "id": "openai/gpt-4.1-mini",
        "name": "GPT-4.1 mini",
        "supports_tools": True,
        "display_name": "GPT-4.1 mini",
    },
    {
        "id": "openai/o4-mini",
        "name": "o4-mini",
        "supports_tools": True,
        "display_name": "o4-mini",
    },
    {
        "id": "anthropic/claude-sonnet-4.5",
        "name": "Claude Sonnet 4.5",
        "supports_tools": True,
        "display_name": "Claude Sonnet 4.5",
    },
    {
        "id": "google/gemini-2.5-flash",
        "name": "Gemini 2.5 Flash",
        "supports_tools": True,
        "display_name": "Gemini 2.5 Flash",
    },
    {
        "id": "meta-llama/llama-3.3-70b-instruct",
        "name": "Llama 3.3 70B",
        "supports_tools": True,
        "display_name": "Llama 3.3 70B",
    },
    {
        "id": "deepseek/deepseek-chat",
        "name": "DeepSeek V3",
        "supports_tools": False,
        "display_name": "DeepSeek V3",
    },
]


def get_model_display_names(supports_tools_only: bool = True) -> list:
    """Get list of model display names, optionally filtered by tool support."""
    if supports_tools_only:
        return [
            model["display_name"]
            for model in OPENROUTER_MODELS
            if model["supports_tools"]
        ]
    return [model["display_name"] for model in OPENROUTER_MODELS]


def get_model_id_from_display_name(display_name: str) -> str:
    """Get OpenRouter model ID from display name."""
    for model in OPENROUTER_MODELS:
        if model["display_name"] == display_name:
            return model["id"]
    # Default fallback (also accepts raw ids passed through unchanged)
    return DEFAULT_MODEL


def get_display_name_from_model_id(model_id: str) -> str:
    """Get display name from OpenRouter model ID."""
    for model in OPENROUTER_MODELS:
        if model["id"] == model_id:
            return model["display_name"]
    # Fallback: return the model_id if not found
    return model_id
