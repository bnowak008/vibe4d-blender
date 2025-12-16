"""
In-memory log buffer for easy debugging inside Blender UI.

This attaches a logging handler that stores the last N formatted log lines
so we can surface them via an operator popup ("Debug Console").
"""

from __future__ import annotations

import logging
import traceback
from collections import deque
from typing import Deque, List, Optional


_MAX_LINES_DEFAULT = 500
_buffer: Deque[str] = deque(maxlen=_MAX_LINES_DEFAULT)

# Predefined filter patterns for quick access
FILTER_PRESETS = {
    "errors": ["[ERROR]", "[CRITICAL]", "Traceback", "Exception", "error:", "failed"],
    "warnings": ["[WARNING]", "[ERROR]", "[CRITICAL]"],
    "openrouter": ["openrouter", "OpenRouter", "api_key", "Authorization", "Bearer"],
    "auth": ["auth", "key", "token", "license", "credential"],
    "api": ["api", "request", "response", "HTTP", "network"],
}


class LogBufferHandler(logging.Handler):
    """Logging handler that stores formatted log records in a ring buffer."""

    def __init__(self, level: int = logging.DEBUG, max_lines: int = _MAX_LINES_DEFAULT):
        super().__init__(level=level)
        global _buffer
        _buffer = deque(maxlen=max_lines)

        formatter = logging.Formatter("[%(levelname)s] %(name)s: %(message)s")
        self.setFormatter(formatter)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            _buffer.append(msg)
            
            # Also capture exception info with traceback if present
            if record.exc_info and record.exc_info[0] is not None:
                tb_lines = traceback.format_exception(*record.exc_info)
                for line in tb_lines:
                    for subline in line.rstrip().split('\n'):
                        _buffer.append(f"  {subline}")
        except Exception:
            # Never fail logging; swallow.
            pass


def install_log_buffer(max_lines: int = _MAX_LINES_DEFAULT, level: int = logging.DEBUG) -> LogBufferHandler:
    """
    Install the handler on common loggers.

    Returns the handler instance (idempotent per logger set).
    """
    handler = LogBufferHandler(level=level, max_lines=max_lines)

    # Attach to root + known addon loggers.
    targets = [
        logging.getLogger(),              # root
        logging.getLogger("Vibe4D"),      # AddonLogger default name
        logging.getLogger("vibe4d"),      # repo-wide logger
    ]

    for lg in targets:
        already = any(isinstance(h, LogBufferHandler) for h in lg.handlers)
        if not already:
            lg.addHandler(handler)

    return handler


def get_recent_lines(limit: int = 200, filter_text: Optional[str] = None, preset: Optional[str] = None) -> List[str]:
    """
    Return the most recent log lines (optionally filtered).
    
    Args:
        limit: Maximum number of lines to return
        filter_text: Custom filter text (case-insensitive substring match)
        preset: One of the preset filter names: "errors", "warnings", "openrouter", "auth", "api"
    """
    lines = list(_buffer)[-max(1, int(limit)):]
    
    # Apply preset filter
    if preset and preset in FILTER_PRESETS:
        patterns = FILTER_PRESETS[preset]
        lines = [l for l in lines if any(p.lower() in l.lower() for p in patterns)]
    
    # Apply custom filter
    if filter_text:
        ft = filter_text.lower()
        lines = [l for l in lines if ft in l.lower()]
    
    return lines


def get_recent_text(limit: int = 200, filter_text: Optional[str] = None, preset: Optional[str] = None) -> str:
    """Return recent log lines as a single string."""
    return "\n".join(get_recent_lines(limit=limit, filter_text=filter_text, preset=preset))


def get_errors_only(limit: int = 200) -> List[str]:
    """Convenience function to get only error-level logs."""
    return get_recent_lines(limit=limit, preset="errors")


def clear() -> None:
    """Clear the buffer."""
    _buffer.clear()


