"""
Thinking indicator component for displaying AI thinking/processing status.
Shows animated dots to indicate ongoing processing.
"""

import logging
import time
from typing import TYPE_CHECKING

from .base import UIComponent
from ..types import Bounds

if TYPE_CHECKING:
    from ..renderer import UIRenderer

logger = logging.getLogger(__name__)


class ThinkingIndicator(UIComponent):
    """Animated thinking indicator component."""

    def __init__(self, x: int = 0, y: int = 0, width: int = 100, height: int = 30):
        super().__init__(x, y, width, height)
        self.text = "Thinking"
        self.text_align = "left"
        self.animation_frames = 3
        self.animation_speed = 0.5
        self.start_time = time.time()
        self.visible = True
        self.apply_themed_style("label")

    def reset_animation(self):
        """Reset the animation timer."""
        self.start_time = time.time()

    def update(self, dt: float = 0.016):
        """Update animation state."""
        pass

    def get_display_text(self) -> str:
        """Get the text to display with animated dots."""
        elapsed = time.time() - self.start_time
        frame = int((elapsed / self.animation_speed) % self.animation_frames)
        dots = "." * (frame + 1)
        return f"{self.text}{dots}"

    def render(self, renderer: 'UIRenderer'):
        """Render the thinking indicator with animated dots."""
        if not self.visible:
            return

        display_text = self.get_display_text()

        text_color = getattr(self.style, 'text_color', (0.7, 0.7, 0.7, 1.0))
        font_size = getattr(self.style, 'font_size', 14)

        text_width, text_height = renderer.get_text_dimensions(display_text, font_size)

        if self.text_align == "center":
            x = self.bounds.x + (self.bounds.width - text_width) // 2
        elif self.text_align == "right":
            x = self.bounds.x + self.bounds.width - text_width
        else:
            x = self.bounds.x

        y = self.bounds.y + (self.bounds.height - text_height) // 2

        renderer.draw_text(display_text, x, y, font_size, text_color)
