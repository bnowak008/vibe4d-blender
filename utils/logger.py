"""
Logger utility for Kiln addon.

Provides centralized logging with proper formatting and levels.
Logs go to stdout AND to ``~/.config/blender/kiln/kiln.log`` (rotating, ~1 MB)
so errors are diagnosable even when Blender is launched from a desktop
launcher with no terminal attached.
"""

import logging
import logging.handlers
import sys


def _make_file_handler():
    """Rotating file handler in the Kiln config dir; None if unavailable.

    The config dir path is duplicated from utils.storage on purpose — this
    module is imported by storage itself, so it must not import it back.
    """
    try:
        from pathlib import Path

        config_dir = Path.home() / ".config" / "blender" / "kiln"
        config_dir.mkdir(parents=True, exist_ok=True)
        try:
            config_dir.chmod(0o700)
        except OSError:
            pass

        handler = logging.handlers.RotatingFileHandler(
            config_dir / "kiln.log", maxBytes=1_000_000, backupCount=1, encoding="utf-8"
        )
        handler.setLevel(logging.INFO)
        handler.setFormatter(logging.Formatter("[%(name)s] %(levelname)s: %(message)s"))
        return handler
    except Exception:
        return None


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

        formatter = logging.Formatter("[%(name)s] %(levelname)s: %(message)s")
        handler.setFormatter(formatter)

        self.logger.addHandler(handler)

        file_handler = _make_file_handler()
        if file_handler is not None:
            self.logger.addHandler(file_handler)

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

    kiln_logger = logging.getLogger("kiln")

    kiln_logger.propagate = False

    if not kiln_logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(logging.INFO)
        formatter = logging.Formatter("[Kiln] %(levelname)s: %(message)s")
        handler.setFormatter(formatter)
        kiln_logger.addHandler(handler)
        kiln_logger.setLevel(logging.DEBUG)

        file_handler = _make_file_handler()
        if file_handler is not None:
            kiln_logger.addHandler(file_handler)


setup_kiln_logging()

# Install an in-memory log buffer so we can show logs inside Blender UI (Debug Console).
try:
    from .log_buffer import install_log_buffer

    install_log_buffer()
except Exception:
    # Never block addon import on debug tooling.
    pass
