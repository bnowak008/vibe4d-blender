"""
OpenRouter model definitions for Vibe4D Blender addon.
"""

OPENROUTER_MODELS = [
    {
        "id": "anthropic/claude-3-opus",
        "name": "Claude 3 Opus",
        "supports_tools": True,
        "display_name": "Claude 3 Opus"
    },
    {
        "id": "anthropic/claude-3-sonnet",
        "name": "Claude 3 Sonnet",
        "supports_tools": True,
        "display_name": "Claude 3 Sonnet"
    },
    {
        "id": "openai/gpt-4-turbo",
        "name": "GPT-4 Turbo",
        "supports_tools": True,
        "display_name": "GPT-4 Turbo"
    },
    {
        "id": "openai/gpt-4o",
        "name": "GPT-4o",
        "supports_tools": True,
        "display_name": "GPT-4o"
    },
    {
        "id": "meta-llama/llama-3-70b-instruct",
        "name": "Llama 3 70B",
        "supports_tools": False,
        "display_name": "Llama 3 70B"
    },
    {
        "id": "mistralai/mistral-large",
        "name": "Mistral Large",
        "supports_tools": True,
        "display_name": "Mistral Large"
    },
]


def get_model_display_names(supports_tools_only: bool = True) -> list:
    """Get list of model display names, optionally filtered by tool support."""
    if supports_tools_only:
        return [model["display_name"] for model in OPENROUTER_MODELS if model["supports_tools"]]
    return [model["display_name"] for model in OPENROUTER_MODELS]


def get_model_id_from_display_name(display_name: str) -> str:
    """Get OpenRouter model ID from display name."""
    for model in OPENROUTER_MODELS:
        if model["display_name"] == display_name:
            return model["id"]
    # Default fallback
    return "anthropic/claude-3-opus"


def get_display_name_from_model_id(model_id: str) -> str:
    """Get display name from OpenRouter model ID."""
    for model in OPENROUTER_MODELS:
        if model["id"] == model_id:
            return model["display_name"]
    # Fallback: return the model_id if not found
    return model_id

