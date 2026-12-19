"""
User-friendly error explanation system with contextual guidance.
Provides clear, actionable messages for different error categories.
"""

import logging

logger = logging.getLogger(__name__)


# Error explanation templates by category
ERROR_EXPLANATIONS = {
    "network": {
        "title": "Connection Failed",
        "message": "Unable to connect to OpenRouter after 3 attempts.",
        "cause": "Your network connection may be unstable.",
        "action": "✓ Check your internet connection\n✓ Try again in a moment\n✓ Check if OpenRouter is accessible",
        "button": "Retry Now",
    },
    "api_key": {
        "title": "API Key Error",
        "message": "Your API key is invalid or expired.",
        "cause": "OpenRouter rejected your authentication credentials.",
        "action": "✓ Go to Settings\n✓ Update your OpenRouter API key\n✓ Get a new key from https://openrouter.ai",
        "button": "Open Settings",
    },
    "rate_limit": {
        "title": "Rate Limited",
        "message": "Rate limit reached on your OpenRouter account.",
        "cause": "Too many requests in a short time.",
        "action": "✓ Wait a moment before trying again\n✓ Upgrade your OpenRouter plan for higher limits\n✓ Try a simpler request",
        "button": "Retry in 30s",
    },
    "server_error": {
        "title": "Service Unavailable",
        "message": "OpenRouter service is temporarily unavailable.",
        "cause": "The server is experiencing issues.",
        "action": "✓ Try again in a few minutes\n✓ Check https://status.openrouter.ai\n✓ Contact OpenRouter support if issue persists",
        "button": "Retry Now",
    },
    "tool_execution": {
        "title": "Tool Execution Failed",
        "message": "The code failed to execute after 3 attempts.",
        "cause": "There's likely an issue with your request or Blender state.",
        "action": "✓ Try rephrasing your request\n✓ Check if the objects you're referencing exist\n✓ Try a simpler operation first",
        "button": "Try Different Approach",
    },
    "unknown": {
        "title": "Unknown Error",
        "message": "An unexpected error occurred.",
        "cause": "This shouldn't happen - please check the logs.",
        "action": "✓ Review the error details below\n✓ Try your request again\n✓ Report this issue if it persists",
        "button": "Try Again",
    },
}


def get_error_explanation(
    error_category: str, error_message: str = None, attempt: int = None
) -> dict:
    """
    Get user-friendly error explanation.

    Args:
        error_category: Category of error (network, api_key, rate_limit, etc.)
        error_message: Original error message for context
        attempt: Which retry attempt this is (1, 2, 3)

    Returns:
        Dictionary with formatted explanation
    """
    template = ERROR_EXPLANATIONS.get(error_category, ERROR_EXPLANATIONS["unknown"])

    # Build the full explanation
    explanation = f"❌ **{template['title']}**\n\n"
    explanation += f"{template['message']}\n\n"
    explanation += f"**What happened:** {template['cause']}\n\n"
    explanation += f"**What you can do:**\n{template['action']}"

    if attempt and attempt < 3:
        remaining = 3 - attempt
        explanation += (
            f"\n\n⏱️ Will retry automatically ({remaining} attempts remaining)..."
        )

    if error_message and len(error_message) < 200:
        explanation += f"\n\n📋 **Technical details:** {error_message}"

    return {
        "formatted": explanation,
        "title": template["title"],
        "category": error_category,
        "button": template["button"],
        "attempt": attempt,
    }


def categorize_error(error_str: str) -> str:
    """
    Categorize error based on error message.

    Args:
        error_str: Error message string

    Returns:
        Error category string
    """
    error_lower = error_str.lower()

    # Check for specific error patterns
    if any(
        x in error_lower
        for x in [
            "timeout",
            "connection refused",
            "connection reset",
            "connection aborted",
            "network unreachable",
        ]
    ):
        return "network"

    if any(
        x in error_lower
        for x in [
            "unauthorized",
            "authentication",
            "api key",
            "401",
            "403",
            "invalid key",
        ]
    ):
        return "api_key"

    if any(x in error_lower for x in ["rate", "429", "too many requests", "quota"]):
        return "rate_limit"

    if any(
        x in error_lower
        for x in ["500", "502", "503", "504", "service unavailable", "bad gateway"]
    ):
        return "server_error"

    if any(x in error_lower for x in ["execution", "failed to execute", "exception"]):
        return "tool_execution"

    return "unknown"
