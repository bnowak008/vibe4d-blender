"""
Logger utility for Kiln addon.

Provides centralized logging with proper formatting and levels.
"""

import logging
import sys


class AddonLogger:
    """Centralized logger for the addon."""

    def __init__(self, name: str = "Kiln"):
        self.name = name
        self.logger = logging.getLogger(name)
        self._setup_logger()

    def _setup_logger(self):
        """Configure logger with proper formatting."""
        if self.logger.handlers:
            return

        self.logger.setLevel(logging.DEBUG)

        self.logger.propagate = False

        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(logging.INFO)

        formatter = logging.Formatter(
            '[%(name)s] %(levelname)s: %(message)s'
        )
        handler.setFormatter(formatter)

        self.logger.addHandler(handler)

    def _truncate_message(self, message: str, max_length: int = 4096) -> str:
        """Truncate message if it exceeds the maximum length."""
        if len(message) <= max_length:
            return message

        truncated = message[:max_length]
        return f"{truncated}... [truncated, original length: {len(message)} chars]"

    def debug(self, message: str):
        """Log debug message."""
        truncated_message = self._truncate_message(message)
        self.logger.debug(truncated_message)

    def info(self, message: str):
        """Log info message."""
        truncated_message = self._truncate_message(message)
        self.logger.info(truncated_message)

    def warning(self, message: str):
        """Log warning message."""
        truncated_message = self._truncate_message(message)
        self.logger.warning(truncated_message)

    def error(self, message: str):
        """Log error message."""
        truncated_message = self._truncate_message(message)
        self.logger.error(truncated_message)

    def critical(self, message: str):
        """Log critical message."""
        truncated_message = self._truncate_message(message)
        self.logger.critical(truncated_message)


logger = AddonLogger()


def get_logger(name: str = None):
    """Return the shared AddonLogger instance.

    The name argument is accepted for call-site compatibility, but logging is
    centralized on the 'Kiln' logger so output formatting, truncation, and the
    in-memory debug-console buffer (installed on 'Kiln'/'kiln'/root) all apply.
    """
    return logger


def setup_kiln_logging():
    """Setup consistent logging for all kiln modules."""

    kiln_logger = logging.getLogger('kiln')

    kiln_logger.propagate = False

    if not kiln_logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(logging.INFO)
        formatter = logging.Formatter('[Kiln] %(levelname)s: %(message)s')
        handler.setFormatter(formatter)
        kiln_logger.addHandler(handler)
        kiln_logger.setLevel(logging.DEBUG)


setup_kiln_logging()

# Install an in-memory log buffer so we can show logs inside Blender UI (Debug Console).
try:
    from .log_buffer import install_log_buffer
    install_log_buffer()
except Exception:
    # Never block addon import on debug tooling.
    pass
