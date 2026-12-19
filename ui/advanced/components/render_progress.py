"""
Render progress overlay component.

Shows a floating panel (background bar, status text, elapsed time and a
Cancel button) while an async render managed by engine.render_manager is
running. Created by manager.RenderProgress hooks via
``UIManager._create_render_progress_component`` and updated through
``update_render_state`` as render_manager reports status transitions.
"""

import logging
import time
from typing import Any, Dict, Optional, TYPE_CHECKING

from .base import UIComponent
from ..types import Bounds, EventType, UIEvent

if TYPE_CHECKING:
    from ..renderer import UIRenderer

logger = logging.getLogger(__name__)


class RenderProgressComponent(UIComponent):
    """Floating overlay that reflects the state of an active render."""

    # Status -> (label, tint color)
    _STATUS_PRESENTATION = {
        'starting': ('Starting render', (0.55, 0.55, 0.60, 1.0)),
        'rendering': ('Rendering', (0.35, 0.65, 1.00, 1.0)),
        'complete': ('Render complete', (0.40, 0.85, 0.45, 1.0)),
        'completed': ('Render complete', (0.40, 0.85, 0.45, 1.0)),
        'error': ('Render failed', (1.00, 0.42, 0.38, 1.0)),
        'cancelled': ('Render cancelled', (0.85, 0.65, 0.30, 1.0)),
    }

    def __init__(self, render_state: Optional[Dict[str, Any]] = None,
                 x: int = 10, y: int = 10, width: int = 400, height: int = 80):
        super().__init__(x, y, width, height)
        self.render_state: Dict[str, Any] = dict(render_state or {})
        self.corner_radius = 8
        self.apply_themed_style("container")

        # Text fallback used by UIManager._update_render_progress_component
        self.text = ""

        # Sub-region for the Cancel button (filled in render())
        self._cancel_bounds: Optional[Bounds] = None

    # ------------------------------------------------------------------ state

    def update_render_state(self, render_state: Dict[str, Any]):
        """Refresh the component with the latest render state dict."""
        if render_state:
            self.render_state = dict(render_state)

    @property
    def status(self) -> str:
        return str(self.render_state.get('status', 'unknown'))

    @property
    def can_cancel(self) -> bool:
        return bool(self.render_state.get('can_cancel', False))

    def elapsed_seconds(self) -> float:
        start = self.render_state.get('start_time')
        if not start:
            return 0.0
        try:
            return max(0.0, time.time() - float(start))
        except (TypeError, ValueError):
            return 0.0

    def status_label(self) -> str:
        label, _ = self._STATUS_PRESENTATION.get(
            self.status, (f"Render: {self.status}", (0.7, 0.7, 0.7, 1.0)))
        return label

    def status_color(self):
        _, color = self._STATUS_PRESENTATION.get(
            self.status, (None, (0.7, 0.7, 0.7, 1.0)))
        return color

    # ------------------------------------------------------------------ events

    def handle_event(self, event: UIEvent) -> bool:
        """Handle a click on the Cancel sub-button."""
        if (event.event_type == EventType.MOUSE_CLICK and self.can_cancel
                and self._cancel_bounds
                and self._cancel_bounds.contains_point(event.mouse_x, event.mouse_y)):
            try:
                from ..manager import ui_manager
                ui_manager.cancel_current_render()
                return True
            except Exception as e:  # pragma: no cover - defensive
                logger.error(f"Render progress cancel failed: {e}")
        return super().handle_event(event)

    # ------------------------------------------------------------------ render

    def render(self, renderer: 'UIRenderer'):
        """Draw the overlay panel."""
        if not self.visible:
            return

        text_color = getattr(self.style, 'text_color', (0.9, 0.9, 0.9, 1.0))
        font_size = getattr(self.style, 'font_size', 12)

        # Panel background + border
        bg = getattr(self.style, 'background_color', (0.12, 0.12, 0.14, 0.92))
        renderer.draw_rounded_rect(self.bounds, bg, self.corner_radius)
        border = getattr(self.style, 'border_color', (0.35, 0.35, 0.40, 1.0))
        renderer.draw_rounded_rect_outline(self.bounds, border, 1, self.corner_radius)

        padding = 12
        inner_x = self.bounds.x + padding
        inner_width = max(10, self.bounds.width - 2 * padding)

        # Row 1: status label (left) + elapsed (right)
        label = self.status_label()
        label_y = self.bounds.y + self.bounds.height - 20
        renderer.draw_text(label, inner_x, label_y, font_size, self.status_color())

        elapsed_text = f"{self.elapsed_seconds():.0f}s"
        tw, _ = renderer.get_text_dimensions(elapsed_text, font_size)
        renderer.draw_text(elapsed_text, self.bounds.x + self.bounds.width - padding - tw,
                           label_y, font_size, text_color)

        # Row 2: progress bar. Total duration for a still frame is unknown,
        # so show an indeterminate sweep while rendering, full bar when done.
        bar_height = 8
        bar_y = self.bounds.y + 34
        bar_bounds = Bounds(inner_x, bar_y, inner_width, bar_height)
        renderer.draw_rounded_rect(bar_bounds, (0.0, 0.0, 0.0, 0.35), 4)

        if self.status == 'rendering' or self.status == 'starting':
            # Indeterminate sweep: a moving segment driven by wall-clock time.
            phase = (time.time() * 0.6) % 1.6 - 0.3
            seg_width = int(inner_width * 0.35)
            seg_x = int(inner_x + phase * (inner_width - seg_width))
            seg = Bounds(max(inner_x, seg_x), bar_y,
                         min(seg_width, int(inner_x + inner_width) - max(inner_x, seg_x)),
                         bar_height)
            if seg.width > 0:
                renderer.draw_rounded_rect(seg, self.status_color(), 4)
        elif self.status in ('complete', 'completed'):
            renderer.draw_rounded_rect(bar_bounds, self.status_color(), 4)

        # Row 3: scene/camera info + Cancel button
        info_parts = []
        scene_name = self.render_state.get('scene_name')
        camera_name = self.render_state.get('camera_name')
        if scene_name:
            info_parts.append(f"Scene: {scene_name}")
        if camera_name:
            info_parts.append(f"Camera: {camera_name}")
        render_id = self.render_state.get('render_id')
        if render_id and not info_parts:
            info_parts.append(str(render_id))

        if self.can_cancel:
            cancel_w, cancel_h = 70, 22
            cancel_x = self.bounds.x + self.bounds.width - padding - cancel_w
            cancel_y = self.bounds.y + 6
            self._cancel_bounds = Bounds(cancel_x, cancel_y, cancel_w, cancel_h)
            renderer.draw_rounded_rect(self._cancel_bounds, (0.55, 0.25, 0.25, 1.0), 4)
            ctw, cth = renderer.get_text_dimensions("Cancel", font_size)
            renderer.draw_text("Cancel", cancel_x + (cancel_w - ctw) // 2,
                               cancel_y + (cancel_h - cth) // 2, font_size,
                               (1.0, 1.0, 1.0, 1.0))
            info_width = max(0, self.bounds.width - 2 * padding - cancel_w - 10)
        else:
            self._cancel_bounds = None
            info_width = inner_width

        info_text = "  ".join(info_parts)
        if info_text:
            # Truncate crudely so it never spills outside the panel
            max_chars = max(8, info_width // max(1, int(font_size * 0.55)))
            if len(info_text) > max_chars:
                info_text = info_text[:max_chars - 1] + "…"
            renderer.draw_text(info_text, inner_x, self.bounds.y + 10,
                               max(9, font_size - 1), (text_color[0], text_color[1],
                                                       text_color[2], 0.75))
