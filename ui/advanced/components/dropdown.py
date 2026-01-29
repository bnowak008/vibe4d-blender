"""
Dropdown components for selection interfaces.
"""

import logging
import os

from .button import Button
from .image import ImageComponent
from ..colors import Colors
from ..coordinates import CoordinateSystem
from ..theme import get_themed_style
from ..types import Bounds, EventType
from ..unified_styles import Styles

logger = logging.getLogger(__name__)


class ModelDropdown(Button):
    """Model dropdown component matching Figma design specifications."""

    def __init__(self, options: list, x: int = 0, y: int = 0, width: int = 150, height: int = 22, on_change=None):
        super().__init__("", x, y, width, height, corner_radius=Styles.get_dropdown_corner_radius())

        self.options = options
        self.selected_index = 0
        self.is_open = False
        self.on_change = on_change
        self.option_height = CoordinateSystem.scale_int(21)
        self.dropdown_items = []
        self.max_dropdown_height = CoordinateSystem.scale_int(300)
        self.scroll_offset = 0
        self.max_scroll_offset = 0
        self.backdrop_component = None

        self.style = get_themed_style("input")
        self.style.background_color = Styles.get_themed_color('bg_panel')
        self.style.border_color = Styles.get_themed_color('border')
        self.style.border_width = Styles.get_thin_border()
        self.style.padding = Styles.get_dropdown_padding_horizontal()
        self.style.font_size = Styles.get_base_font_size()

        self.brain_icon = self._load_icon("brain-icon.png")
        self.chevron_icon = self._load_icon("chevron.png")

        self.on_click = self._toggle_dropdown

        self._create_dropdown_items()

    def _load_icon(self, icon_name: str):
        """Load an icon from the icons directory."""
        try:
            current_dir = os.path.dirname(os.path.dirname(__file__))
            icon_path = os.path.join(current_dir, "icons", icon_name)
            if os.path.exists(icon_path):

                icon = ImageComponent(icon_path, 0, 0, CoordinateSystem.scale_int(16), CoordinateSystem.scale_int(16))
                return icon
            else:
                logger.warning(f"Icon not found: {icon_path}")
                return None
        except Exception as e:
            logger.error(f"Failed to load icon {icon_name}: {e}")
            return None

    def _create_dropdown_items(self):
        """Create individual dropdown option components."""
        self.dropdown_items = []
        for i, option in enumerate(self.options):
            is_last = (i == len(self.options) - 1)
            item = DropdownItem(option, i, self._select_option, is_last, self)
            self.dropdown_items.append(item)

    def _toggle_dropdown(self):
        """Toggle dropdown open/closed state."""
        self.is_open = not self.is_open
        logger.info(f"Dropdown {'opened' if self.is_open else 'closed'}")

        if self.is_open:
            self.scroll_offset = 0
            self._create_backdrop_component()
            self._update_dropdown_items_position()
        else:
            self._remove_backdrop_component()
            for item in self.dropdown_items:
                item.visible = False
                if hasattr(self, 'ui_state') and self.ui_state:
                    if item in self.ui_state.components:
                        self.ui_state.components.remove(item)

    def _create_backdrop_component(self):
        """Create backdrop component for dropdown list."""
        if not self.is_open or not self.dropdown_items:
            return

        from .container import Container
        
        item_spacing = 2
        total_items = len(self.dropdown_items)
        total_height = total_items * (self.option_height + item_spacing) - item_spacing
        dropdown_height = min(self.max_dropdown_height, total_height)
        dropdown_top = self.bounds.y - dropdown_height

        if self.backdrop_component is None:
            self.backdrop_component = Container(
                self.bounds.x,
                dropdown_top,
                self.bounds.width,
                dropdown_height
            )
            self.backdrop_component.style.background_color = Styles.get_themed_color('bg_menu')
            self.backdrop_component.style.border_color = Styles.get_themed_color('border')
            self.backdrop_component.style.border_width = Styles.get_thin_border()
            self.backdrop_component.corner_radius = Styles.get_dropdown_corner_radius()
            
            def handle_event_forward(event):
                if event.event_type == EventType.MOUSE_WHEEL:
                    return self.handle_event(event)
                return False
            self.backdrop_component.handle_event = handle_event_forward
            
            if hasattr(self, 'ui_state') and self.ui_state:
                my_index = self.ui_state.components.index(self) if self in self.ui_state.components else len(self.ui_state.components)
                self.ui_state.components.insert(my_index + 1, self.backdrop_component)
                self.backdrop_component.set_ui_state(self.ui_state)
        else:
            self.backdrop_component.set_position(self.bounds.x, dropdown_top)
            self.backdrop_component.set_size(self.bounds.width, dropdown_height)

    def _remove_backdrop_component(self):
        """Remove backdrop component from UI."""
        if self.backdrop_component and hasattr(self, 'ui_state') and self.ui_state:
            if self.backdrop_component in self.ui_state.components:
                self.ui_state.components.remove(self.backdrop_component)
        self.backdrop_component = None

    def _update_dropdown_items_position(self):
        """Update positions of dropdown items with scrolling support."""
        if not self.is_open:
            return

        item_spacing = 2
        total_items = len(self.dropdown_items)
        total_height = total_items * (self.option_height + item_spacing) - item_spacing
        
        dropdown_height = min(self.max_dropdown_height, total_height)
        self.max_scroll_offset = max(0, total_height - dropdown_height)
        self.scroll_offset = max(0, min(self.scroll_offset, self.max_scroll_offset))
        
        dropdown_top = self.bounds.y - dropdown_height
        items_per_view = max(1, int(dropdown_height / (self.option_height + item_spacing)))
        visible_start = max(0, int(self.scroll_offset / (self.option_height + item_spacing)))
        visible_end = min(total_items, visible_start + items_per_view + 2)
        
        for i, item in enumerate(self.dropdown_items):
            item_y = dropdown_top + i * (self.option_height + item_spacing) - self.scroll_offset
            
            if visible_start <= i < visible_end:
                item.set_position(self.bounds.x, item_y)
                item.set_size(self.bounds.width, self.option_height)
                item.visible = True
                
                if hasattr(self, 'ui_state') and self.ui_state:
                    if item not in self.ui_state.components:
                        self.ui_state.add_component(item)
            else:
                item.visible = False
                if hasattr(self, 'ui_state') and self.ui_state:
                    if item in self.ui_state.components:
                        self.ui_state.components.remove(item)
        
        if self.backdrop_component:
            self.backdrop_component.set_position(self.bounds.x, dropdown_top)
            self.backdrop_component.set_size(self.bounds.width, dropdown_height)

    def _select_option(self, index: int):
        """Select a dropdown option."""
        if 0 <= index < len(self.options):
            self.selected_index = index
            self.is_open = False

            for item in self.dropdown_items:
                item.visible = False
                if hasattr(self, 'ui_state') and self.ui_state:
                    if item in self.ui_state.components:
                        self.ui_state.components.remove(item)

            if self.on_change:
                self.on_change(self.options[self.selected_index])

            logger.info(f"Selected option: {self.options[self.selected_index]}")

    def get_selected_option(self):
        """Get the currently selected option."""
        return self.options[self.selected_index] if self.options else ""

    def handle_event(self, event):
        """Handle events for the dropdown."""

        result = super().handle_event(event)

        if self.is_open:
            if event.event_type == EventType.MOUSE_WHEEL:
                if self._is_in_dropdown_area(event.mouse_x, event.mouse_y):
                    wheel_delta = 0
                    if 'wheel_direction' in event.data:
                        wheel_delta = 1 if event.data['wheel_direction'] == 'DOWN' else -1
                    elif 'wheel_delta' in event.data:
                        wheel_delta = event.data['wheel_delta']
                    
                    if wheel_delta != 0:
                        scroll_speed = CoordinateSystem.scale_int(30)
                        old_scroll = self.scroll_offset
                        self.scroll_offset = max(0, min(self.max_scroll_offset, self.scroll_offset + wheel_delta * scroll_speed))
                        if old_scroll != self.scroll_offset:
                            self._update_dropdown_items_position()
                            return True

            if event.event_type == EventType.MOUSE_PRESS:
                clicked_on_item = False
                clicked_in_dropdown = self._is_in_dropdown_area(event.mouse_x, event.mouse_y)
                
                for item in self.dropdown_items:
                    if item.visible and item.bounds.contains_point(event.mouse_x, event.mouse_y):
                        clicked_on_item = True
                        break

                if not clicked_on_item and not clicked_in_dropdown:
                    self.is_open = False
                    for item in self.dropdown_items:
                        item.visible = False
                        if hasattr(self, 'ui_state') and self.ui_state:
                            if item in self.ui_state.components:
                                self.ui_state.components.remove(item)

        return result

    def _is_in_dropdown_area(self, mouse_x, mouse_y):
        """Check if mouse is in the dropdown area (including backdrop)."""
        if not self.is_open:
            return False
        
        item_spacing = 2
        total_items = len(self.dropdown_items)
        total_height = total_items * (self.option_height + item_spacing) - item_spacing
        dropdown_height = min(self.max_dropdown_height, total_height)
        dropdown_top = self.bounds.y - dropdown_height
        
        return (self.bounds.x <= mouse_x <= self.bounds.x + self.bounds.width and
                dropdown_top <= mouse_y <= self.bounds.y)

    def render(self, renderer):
        """Render the dropdown with brain icon, model name, and chevron icon."""
        if not self.visible:
            return

        self._update_pressed_state()

        bg_color = self.style.background_color
        border_color = self.style.border_color
        text_color = Styles.get_themed_color('text')

        if self.is_hovered:
            bg_color = Styles.lighten_color(bg_color, 5)

        if self.is_pressed:
            bg_color = Styles.darken_color(bg_color, 5)

        if self.is_open:
            bg_color = Colors.Selected

        renderer.draw_rounded_rect(self.bounds, bg_color, self.corner_radius)

        if self.style.border_width > 0:
            renderer.draw_rounded_rect_outline(self.bounds, border_color,
                                               self.style.border_width, self.corner_radius)

        content_x = self.bounds.x + Styles.get_dropdown_padding_horizontal()
        content_y = self.bounds.y + Styles.get_dropdown_padding_vertical()
        content_height = self.bounds.height - (Styles.get_dropdown_padding_vertical() * 2)

        if self.brain_icon:
            icon_size = CoordinateSystem.scale_int(16)
            icon_y = self.bounds.y + (self.bounds.height - icon_size) // 2
            self.brain_icon.set_position(content_x, icon_y)
            self.brain_icon.set_size(icon_size, icon_size)
            self.brain_icon.render(renderer)

            content_x += icon_size + Styles.get_dropdown_icon_gap()

        selected_text = self.get_selected_option()
        if selected_text:
            text_y = self.bounds.y + (self.bounds.height - self.style.font_size) // 2
            renderer.draw_text(selected_text, content_x, text_y, self.style.font_size, text_color)

        if self.chevron_icon:
            icon_size = CoordinateSystem.scale_int(16)
            chevron_x = self.bounds.x + self.bounds.width - Styles.get_dropdown_padding_horizontal() - icon_size
            chevron_y = self.bounds.y + (self.bounds.height - icon_size) // 2
            self.chevron_icon.set_position(chevron_x, chevron_y)
            self.chevron_icon.set_size(icon_size, icon_size)
            self.chevron_icon.render(renderer)



class DropdownItem(Button):
    """Individual dropdown option item."""

    def __init__(self, text: str, index: int, select_callback, is_last: bool, parent_dropdown=None):
        super().__init__(text, 0, 0, CoordinateSystem.scale_int(100), CoordinateSystem.scale_int(30),
                         corner_radius=0)
        self.index = index
        self.select_callback = select_callback
        self.visible = False
        self.is_last = is_last
        self.parent_dropdown = parent_dropdown

        self.style = get_themed_style("button")
        self.style.background_color = Styles.get_themed_color('bg_menu')
        self.style.border_color = Styles.get_themed_color('border')
        self.style.border_width = 0
        self.style.text_color = Styles.get_themed_color('text')
        self.style.font_size = Styles.get_base_font_size()
        self.style.padding = Styles.get_dropdown_padding_horizontal()

        self.on_click = self._on_item_click

    def _on_item_click(self):
        """Handle click on this dropdown item."""
        self.select_callback(self.index)

    def handle_event(self, event):
        """Handle events for dropdown item, forwarding wheel events to parent."""
        if event.event_type == EventType.MOUSE_WHEEL and self.parent_dropdown:
            return self.parent_dropdown.handle_event(event)
        return super().handle_event(event)

    def render(self, renderer):
        """Render the dropdown item."""
        if not self.visible:
            return

        self._update_pressed_state()

        bg_color = self.style.background_color
        border_color = self.style.border_color
        text_color = self.style.text_color

        is_selected = (self.parent_dropdown and
                       self.parent_dropdown.selected_index == self.index)

        if self.is_hovered:
            bg_color = Styles.lighten_color(bg_color, 10)

        if self.is_pressed:
            bg_color = Styles.darken_color(bg_color, 10)

        if is_selected:
            bg_color = Colors.Selected

        renderer.draw_rect(self.bounds, bg_color)

        if self.text:
            text_x = self.bounds.x + self.style.padding
            text_y = self.bounds.y + (self.bounds.height - self.style.font_size) // 2 + CoordinateSystem.scale_int(2)
            renderer.draw_text(self.text, text_x, text_y, self.style.font_size, text_color)

    def _get_current_colors(self):
        """Get colors for current state."""
        bg_color = self.style.background_color
        border_color = self.style.border_color
        text_color = self.style.text_color

        if self.is_hovered:
            bg_color = Styles.lighten_color(bg_color, 10)

        if self.is_pressed:
            bg_color = Styles.darken_color(bg_color, 10)

        return bg_color, border_color, text_color
