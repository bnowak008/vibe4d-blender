"""
Settings view for application configuration.
"""

import logging
import threading
from typing import Dict, Any

import bpy
import gpu

from .base_view import BaseView
from ..blender_theme_integration import get_theme_color
from ..components import Label, Button, Container, TextInput, BackButton
from ..components.base import Bounds
from ..components.image import ImageComponent
from ..coordinates import CoordinateSystem
from ..layout_manager import LayoutConfig, LayoutStrategy
from ..theme import get_themed_style
from ..unified_styles import Styles

logger = logging.getLogger(__name__)


def get_font_size():
    return Styles.get_font_size()


def get_title_font_size():
    return Styles.get_font_size("title")


def get_left_margin():
    return Styles.get_left_margin()


def get_right_margin():
    return Styles.get_right_margin()


def get_container_internal_padding():
    return Styles.get_container_internal_padding()


def get_scrollview_internal_margin():
    return Styles.get_scrollview_internal_margin()


def get_scrollview_content_padding():
    return Styles.get_scrollview_content_padding()


def get_big_spacing():
    return Styles.get_big_spacing()


def get_small_spacing():
    return Styles.get_small_spacing()


def get_medium_spacing():
    return Styles.get_medium_spacing()


def get_rule_spacing():
    return Styles.get_rule_spacing()


def get_link_spacing():
    return Styles.get_link_spacing()


def get_bottom_padding():
    return Styles.get_bottom_padding()


def get_button_height():
    return Styles.get_button_height()


def get_large_button_height():
    return Styles.get_large_button_height()


def get_small_button_height():
    return Styles.get_small_button_height()


def get_label_height():
    return Styles.get_label_height()


def get_small_label_height():
    return Styles.get_small_label_height()


def get_input_height():
    return Styles.get_input_height()


def get_toggle_button_size():
    return Styles.get_toggle_button_size()


def get_go_back_button_width():
    return Styles.get_go_back_button_width()


def get_name_label_width():
    return Styles.get_name_label_width()


def get_plan_label_width():
    return Styles.get_plan_label_width()


def get_manage_sub_label_width():
    return Styles.get_manage_sub_label_width()


def get_logout_button_width():
    return Styles.get_logout_button_width()


def get_add_button_width():
    return Styles.get_add_button_width()


def get_large_add_button_width():
    return Styles.get_large_add_button_width()


def get_toggle_button_width():
    return Styles.get_toggle_button_width()


def get_delete_button_width():
    return Styles.get_delete_button_width()


def get_rule_button_left_offset():
    return Styles.get_rule_button_left_offset()


def get_link_label_width():
    return Styles.get_link_label_width()


def get_info_container_height():
    return Styles.get_info_container_height()


def get_rules_container_height():
    return Styles.get_rules_container_height()


def get_rules_scrollview_height():
    return Styles.get_rules_scrollview_height()


def get_small_radius():
    return Styles.get_small_radius()


def get_medium_radius():
    return Styles.get_medium_radius()


def get_large_radius():
    return Styles.get_large_radius()


def get_extra_large_radius():
    return Styles.get_extra_large_radius()


def get_container_radius():
    return Styles.get_container_radius()


def get_scrollbar_width():
    return Styles.get_scrollbar_width()


def get_no_border():
    return Styles.get_no_border()


def get_thin_border():
    return Styles.get_thin_border()


def get_thick_border():
    return Styles.get_thick_border()


MAX_RULE_TEXT_LENGTH = Styles.MAX_RULE_TEXT_LENGTH
TRUNCATION_SUFFIX = Styles.TRUNCATION_SUFFIX


def get_rule_toggle_x_offset():
    """Get the X offset for rule toggle buttons - uses dynamic spacing."""
    return get_container_internal_padding() + get_small_spacing()


def get_rule_text_x_offset():
    return get_rule_toggle_x_offset() + CoordinateSystem.scale_int(16)


TRANSPARENT_COLOR = Styles.Transparent
DARK_CONTAINER_COLOR = Styles.DarkContainer
BORDER_COLOR = Styles.Border
MUTED_TEXT_COLOR = Styles.MutedText
DISABLED_TEXT_COLOR = Styles.DisabledText
ENABLED_TEXT_COLOR = Styles.EnabledText
WHITE_TEXT_COLOR = Styles.WhiteText
LINK_COLOR = Styles.Link
LINK_HOVER_COLOR = Styles.LinkHover
LINK_HOVER_BG_COLOR = Styles.LinkHoverBg
AUTH_MESSAGE_COLOR = Styles.AuthMessage
PRIMARY_BUTTON_COLOR = Styles.PrimaryButton
DISABLED_BUTTON_COLOR = Styles.DisabledButton
LOGOUT_BUTTON_COLOR = Styles.LogoutButton
LOGOUT_BUTTON_HOVER_COLOR = Styles.LogoutButtonHover
DELETE_BUTTON_COLOR = Styles.DeleteButton
DELETE_BUTTON_HOVER_COLOR = Styles.DeleteButtonHover
HOVER_BACKGROUND_COLOR = Styles.HoverBackground
EDITING_HIGHLIGHT_COLOR = Styles.EditingHighlight
TOGGLE_ENABLED_COLOR = Styles.ToggleEnabled
TOGGLE_DISABLED_COLOR = Styles.ToggleDisabled
TOGGLE_FILL_COLOR = Styles.ToggleFill
CHECKMARK_COLOR = Styles.Checkmark


def adjustCurrectY(current_y: int, height: int, spacing: int) -> int:
    return current_y - height - spacing


def get_go_back_button_offset():
    return Styles.get_go_back_button_offset()


def get_go_back_button_side_padding():
    return Styles.get_go_back_button_side_padding()


def get_provider_container_height():
    """Height of the LLM provider container: 3 input rows + status line."""
    return ((get_container_internal_padding() * 2)
            + 3 * (get_input_height() + get_small_spacing())
            + get_small_label_height())


class ToggleIconButton(Button):
    """Button that displays toggle icons for enabled/disabled states."""

    def __init__(self, enabled: bool = True, x: int = 0, y: int = 0,
                 width: int = CoordinateSystem.scale_int(14), height: int = CoordinateSystem.scale_int(14),
                 on_click=None):
        super().__init__("", x, y, width, height, corner_radius=0, on_click=on_click)

        self.enabled_state = enabled
        self.visible = True

        self.enabled_icon = ImageComponent(
            image_path="toggle-filled.png",
            x=x,
            y=y + (height - CoordinateSystem.scale_int(14)) // 2,
            width=CoordinateSystem.scale_int(14),
            height=CoordinateSystem.scale_int(14),
        )

        self.disabled_icon = ImageComponent(
            image_path="toggle-outline.png",
            x=x,
            y=y + (height - CoordinateSystem.scale_int(14)) // 2,
            width=CoordinateSystem.scale_int(14),
            height=CoordinateSystem.scale_int(14),
        )

        self.style.background_color = TRANSPARENT_COLOR
        self.style.border_width = get_no_border()
        self.style.hover_background_color = TRANSPARENT_COLOR
        self.style.focus_background_color = TRANSPARENT_COLOR
        self.style.pressed_background_color = TRANSPARENT_COLOR

    def set_enabled_state(self, enabled: bool):
        """Set the enabled state of the toggle."""
        self.enabled_state = enabled

    def set_position(self, x: int, y: int):
        """Override to update icon positions as well."""
        super().set_position(x, y)

        icon_y = y + (self.bounds.height - CoordinateSystem.scale_int(14)) // 2
        self.enabled_icon.set_position(x, icon_y)
        self.disabled_icon.set_position(x, icon_y)

    def set_size(self, width: int, height: int):
        """Override to update icon sizes as well."""
        super().set_size(width, height)

        self.enabled_icon.set_size(CoordinateSystem.scale_int(14), CoordinateSystem.scale_int(14))
        self.disabled_icon.set_size(CoordinateSystem.scale_int(14), CoordinateSystem.scale_int(14))

        icon_y = self.bounds.y + (height - CoordinateSystem.scale_int(14)) // 2
        self.enabled_icon.set_position(self.bounds.x, icon_y)
        self.disabled_icon.set_position(self.bounds.x, icon_y)

    def _render_simple_icon(self, renderer, enabled_state):
        """Render a simple colored icon when texture loading fails."""

        bounds = self.bounds

        border_color = TOGGLE_ENABLED_COLOR if enabled_state else TOGGLE_DISABLED_COLOR
        fill_color = TOGGLE_FILL_COLOR if enabled_state else TRANSPARENT_COLOR

        renderer.draw_rounded_rect(bounds, border_color, get_large_radius())

        if enabled_state and fill_color[3] > 0:
            inner_bounds = Bounds(
                bounds.x + get_thick_border(), bounds.y + get_thick_border(),
                bounds.width - (get_thick_border() * 2), bounds.height - (get_thick_border() * 2)
            )
            renderer.draw_rounded_rect(inner_bounds, fill_color, get_medium_radius())

        if enabled_state:
            check_size = min(bounds.width, bounds.height) // 3
            check_x = bounds.x + bounds.width // 2 - check_size // 2
            check_y = bounds.y + bounds.height // 2 - check_size // 2

            check_bounds = Bounds(check_x, check_y, check_size, check_size // 2)
            renderer.draw_rect(check_bounds, CHECKMARK_COLOR)

    def render(self, renderer):
        """Render the toggle button with appropriate icon."""
        if not self.visible:
            return

        self._update_pressed_state()

        if self.is_hovered or self.is_pressed:
            if self.corner_radius > 0:
                renderer.draw_rounded_rect(self.bounds, TRANSPARENT_COLOR, self.corner_radius)
            else:
                renderer.draw_rect(self.bounds, TRANSPARENT_COLOR)

        icon_y = self.bounds.y + (self.bounds.height - CoordinateSystem.scale_int(14)) // 2
        self.enabled_icon.set_position(self.bounds.x, icon_y)
        self.disabled_icon.set_position(self.bounds.x, icon_y)

        current_icon = self.enabled_icon if self.enabled_state else self.disabled_icon

        if not current_icon.image_loaded and current_icon._texture_creation_attempted:
            current_icon._texture_creation_attempted = False

        if not current_icon.image_loaded and not current_icon._texture_creation_attempted:

            if not current_icon.image_data:
                current_icon._load_image_data()

            is_valid = current_icon._is_image_data_valid()

            if is_valid:
                try:

                    success = self._create_texture_with_fallback(current_icon)
                    if success:
                        current_icon._texture_creation_attempted = True
                    else:
                        logger.error(f"All fallback methods failed for {current_icon.image_path}")
                        current_icon._texture_creation_attempted = True
                except Exception as e:
                    logger.error(f"Exception during fallback texture creation for {current_icon.image_path}: {e}")
                    current_icon._texture_creation_attempted = True
            else:
                logger.warning(f"Image data not valid for {current_icon.image_path}, skipping texture creation")
                current_icon._texture_creation_attempted = True

        if current_icon.image_loaded and current_icon.image_texture:
            try:

                render_bounds = current_icon.bounds
                texture_coords = (0.0, 0.0, 1.0, 1.0)

                renderer.draw_textured_rect(
                    x=render_bounds.x,
                    y=render_bounds.y,
                    width=render_bounds.width,
                    height=render_bounds.height,
                    texture=current_icon.image_texture,
                    texture_coords=texture_coords
                )
            except Exception as e:
                logger.error(f"Error rendering texture for {current_icon.image_path}: {e}")

                self._render_simple_icon(renderer, self.enabled_state)
        else:

            self._render_simple_icon(renderer, self.enabled_state)

    def cleanup(self):
        """Clean up resources when button is destroyed."""
        if self.enabled_icon:
            self.enabled_icon.cleanup()
        if self.disabled_icon:
            self.disabled_icon.cleanup()

    def _create_texture_with_fallback(self, icon_component):
        """Create GPU texture with fallback formats in case RGBA32F isn't supported."""
        if not icon_component._is_image_data_valid():
            logger.warning(f"Image data not valid for {icon_component.image_path}")
            return False

        try:
            import array

            width = icon_component.image_data.size[0]
            height = icon_component.image_data.size[1]

            pixel_data = list(icon_component.image_data.pixels)

            if icon_component.tint_color:
                tinted_pixels = []
                for i in range(0, len(pixel_data), 4):
                    r, g, b, a = pixel_data[i:i + 4]
                    tinted_pixels.extend([
                        r * icon_component.tint_color[0],
                        g * icon_component.tint_color[1],
                        b * icon_component.tint_color[2],
                        a * icon_component.tint_color[3]
                    ])
                pixel_data = tinted_pixels

            if icon_component.opacity < 1.0:
                for i in range(3, len(pixel_data), 4):
                    pixel_data[i] *= icon_component.opacity

            formats_to_try = [
                ('RGBA32F', 'float'),
            ]

            for format_name, data_type in formats_to_try:
                try:
                    if data_type == 'float':

                        pixel_buffer = array.array('f', pixel_data)
                        gpu_buffer = gpu.types.Buffer('FLOAT', len(pixel_buffer), pixel_buffer)
                    else:

                        byte_data = [int(max(0, min(255, p * 255))) for p in pixel_data]
                        pixel_buffer = array.array('B', byte_data)
                        gpu_buffer = gpu.types.Buffer('UBYTE', len(pixel_buffer), pixel_buffer)

                    texture = gpu.types.GPUTexture(
                        size=(width, height),
                        format=format_name,
                        data=gpu_buffer
                    )

                    if texture:
                        icon_component.image_texture = texture
                        icon_component.image_loaded = True
                        return True
                    else:
                        logger.warning(f"Texture creation returned None for format {format_name}")
                        continue

                except Exception as format_error:
                    logger.warning(
                        f"Failed to create texture with format {format_name} for {icon_component.image_path}: {format_error}")
                    continue

            logger.error(f"All texture formats failed for {icon_component.image_path}")
            return False

        except Exception as e:
            logger.error(f"Error in texture creation fallback for {icon_component.image_path}: {e}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            return False


class SettingsView(BaseView):
    """Settings view for application configuration."""

    def __init__(self):
        super().__init__()
        self.refresh_callback = None
        self.is_validating_api_key = False
        self.api_key_status = None

        # LLM provider section state (plan 3.4)
        self.provider_status = None  # None | 'saved' | 'ok' | 'error'
        self.provider_error = None
        self.provider_ok_endpoint = None
        self.is_testing_provider = False
        self.provider_type = 'openai_compat'

    def create_layout(self, viewport_width: int, viewport_height: int) -> Dict[str, Any]:
        """Create the settings view layout."""
        layouts = {}
        components = {}

        context = bpy.context

        try:
            from ....utils.instructions_manager import instruction_manager
            from ....utils.storage import secure_storage

            current_instruction_in_scene = getattr(context.scene, 'kiln_custom_instruction', '')

            if not current_instruction_in_scene:
                saved_instruction = secure_storage.load_custom_instruction()
                if saved_instruction:
                    context.scene.kiln_custom_instruction = str(saved_instruction)
                    logger.info(
                        f"Loaded custom instruction from storage for settings view: {len(saved_instruction)} characters")
                else:
                    logger.debug("No saved custom instruction found in storage")
            else:
                logger.debug(
                    f"Custom instruction already loaded in scene: {len(current_instruction_in_scene)} characters")
        except Exception as e:
            logger.error(f"Failed to load custom instructions for settings view: {e}")

        self._check_api_key_status()

        main_layout = self._create_layout_container(
            "main",
            LayoutConfig(
                strategy=LayoutStrategy.ABSOLUTE,
                padding_top=get_container_internal_padding(),
                padding_right=get_container_internal_padding(),
                padding_bottom=get_container_internal_padding(),
                padding_left=get_container_internal_padding()
            )
        )
        layouts['main'] = main_layout

        side_padding = get_go_back_button_side_padding()
        top_offset = get_go_back_button_offset()

        go_back_button = BackButton(side_padding, 0, on_click=self._handle_go_back)

        button_y = viewport_height - top_offset - go_back_button.bounds.height
        go_back_button.set_position(side_padding, button_y)
        components['go_back_button'] = go_back_button

        content_start_y = button_y - get_small_spacing()
        current_y = content_start_y

        # --- LLM Provider section (plan 3.4) ---
        from ....utils.storage import (secure_storage, PROVIDER_OPENAI_COMPAT,
                                       PROVIDER_OPENROUTER, LOCAL_DEFAULT_BASE_URL,
                                       OPENROUTER_BASE_URL)
        provider_cfg = secure_storage.load_provider_config()
        self.provider_type = provider_cfg.get('type', PROVIDER_OPENAI_COMPAT)
        provider_base_url = provider_cfg.get('base_url') or (
            LOCAL_DEFAULT_BASE_URL if self.provider_type == PROVIDER_OPENAI_COMPAT
            else OPENROUTER_BASE_URL)
        provider_key = provider_cfg.get('api_key') or ""

        provider_section_title = Label("LLM Provider", get_left_margin(), current_y,
                                       get_plan_label_width(), get_label_height())
        provider_section_title.style = get_themed_style("title")
        provider_section_title.style.font_size = get_font_size()
        provider_section_title.set_text_align("left")
        components['provider_section_title'] = provider_section_title

        current_y = adjustCurrectY(current_y, get_label_height(), get_small_spacing())

        provider_container_height = get_provider_container_height()
        provider_container = Container(get_left_margin(), current_y - provider_container_height,
                                       viewport_width - get_left_margin() - get_right_margin(),
                                       provider_container_height)
        provider_container.style.background_color = DARK_CONTAINER_COLOR
        provider_container.style.border_color = BORDER_COLOR
        provider_container.style.border_width = get_thin_border()
        provider_container.corner_radius = get_container_radius()
        components['provider_container'] = provider_container

        provider_row_y = current_y - get_container_internal_padding()
        provider_inner_width = (viewport_width - get_left_margin() - get_right_margin()
                                - (get_container_internal_padding() * 2))
        provider_half_width = (provider_inner_width - get_small_spacing()) // 2
        provider_input_width = provider_inner_width - get_toggle_button_width() - get_small_spacing()

        provider_type_button = Button(self._get_provider_type_label(),
                                      get_left_margin() + get_container_internal_padding(),
                                      provider_row_y - get_input_height(),
                                      provider_half_width, get_input_height(),
                                      corner_radius=get_small_radius(),
                                      on_click=self._handle_provider_type_toggle)
        provider_type_button.style.background_color = TRANSPARENT_COLOR
        provider_type_button.style.hover_background_color = HOVER_BACKGROUND_COLOR
        provider_type_button.style.text_color = WHITE_TEXT_COLOR
        provider_type_button.style.font_size = get_font_size()
        components['provider_type_button'] = provider_type_button

        test_connection_button = Button("Test connection",
                                        get_left_margin() + get_container_internal_padding() + provider_half_width + get_small_spacing(),
                                        provider_row_y - get_input_height(),
                                        provider_inner_width - provider_half_width - get_small_spacing(),
                                        get_input_height(),
                                        corner_radius=get_small_radius(),
                                        on_click=self._handle_test_provider_click)
        test_connection_button.style.background_color = TRANSPARENT_COLOR
        test_connection_button.style.hover_background_color = HOVER_BACKGROUND_COLOR
        test_connection_button.style.text_color = WHITE_TEXT_COLOR
        test_connection_button.style.font_size = get_font_size()
        components['test_connection_button'] = test_connection_button

        provider_row_y -= get_input_height() + get_small_spacing()

        base_url_input = TextInput(
            x=get_left_margin() + get_container_internal_padding(),
            y=provider_row_y - get_input_height(),
            width=provider_input_width,
            height=get_input_height(),
            placeholder="http://localhost:11434/v1",
            multiline=False,
            auto_resize=False,
        )
        base_url_input.set_text(provider_base_url)
        base_url_input.style = get_themed_style("input")
        base_url_input.style.font_size = get_font_size()
        base_url_input.style.background_color = TRANSPARENT_COLOR
        base_url_input.style.border_color = BORDER_COLOR
        base_url_input.style.border_width = get_thin_border()
        base_url_input.corner_radius = get_small_radius()
        components['base_url_input'] = base_url_input

        provider_save_button = Button("Save",
                                      get_left_margin() + get_container_internal_padding() + provider_input_width + get_small_spacing(),
                                      provider_row_y - get_input_height(),
                                      get_toggle_button_width(), get_input_height(),
                                      corner_radius=get_small_radius(),
                                      on_click=self._handle_save_provider_click)
        provider_save_button.style.background_color = PRIMARY_BUTTON_COLOR
        provider_save_button.style.hover_background_color = PRIMARY_BUTTON_COLOR
        provider_save_button.style.text_color = WHITE_TEXT_COLOR
        provider_save_button.style.font_size = get_font_size()
        components['provider_save_button'] = provider_save_button

        provider_row_y -= get_input_height() + get_small_spacing()

        provider_key_input = TextInput(
            x=get_left_margin() + get_container_internal_padding(),
            y=provider_row_y - get_input_height(),
            width=provider_input_width,
            height=get_input_height(),
            placeholder="API key (optional)",
            multiline=False,
            auto_resize=False,
        )
        provider_key_input._actual_provider_key = provider_key
        provider_key_input._is_masked = bool(provider_key)
        if provider_key:
            provider_key_input.set_text("•" * min(len(provider_key), 40))

        original_provider_key_click = provider_key_input._on_mouse_click
        def handle_provider_key_click(event):
            if provider_key_input._is_masked:
                provider_key_input._is_masked = False
                provider_key_input.set_text("")
                provider_key_input._actual_provider_key = ""
            return original_provider_key_click(event)
        provider_key_input._on_mouse_click = handle_provider_key_click

        original_provider_key_text = provider_key_input._on_text_input
        def handle_provider_key_text(event):
            if provider_key_input._is_masked:
                provider_key_input._is_masked = False
                provider_key_input.set_text("")
                provider_key_input._actual_provider_key = ""
            return original_provider_key_text(event)
        provider_key_input._on_text_input = handle_provider_key_text

        provider_key_input.style = get_themed_style("input")
        provider_key_input.style.font_size = get_font_size()
        provider_key_input.style.background_color = TRANSPARENT_COLOR
        provider_key_input.style.border_color = BORDER_COLOR
        provider_key_input.style.border_width = get_thin_border()
        provider_key_input.corner_radius = get_small_radius()
        provider_key_input.visible = (self.provider_type == PROVIDER_OPENAI_COMPAT)
        components['provider_key_input'] = provider_key_input

        provider_status_y = provider_row_y - get_small_spacing() - get_small_label_height()
        provider_status_label = Label(self._get_provider_status_text(),
                                      get_left_margin() + get_container_internal_padding(),
                                      provider_status_y,
                                      provider_inner_width, get_small_label_height())
        provider_status_label.style = get_themed_style("label")
        provider_status_label.style.font_size = get_font_size()
        provider_status_label.style.text_color = self._get_provider_status_color()
        provider_status_label.set_text_align("left")
        components['provider_status_label'] = provider_status_label

        current_y = adjustCurrectY(current_y, provider_container_height, get_big_spacing())

        api_key_section_title = Label("OpenRouter API Key", get_left_margin(), current_y,
                                      get_plan_label_width(), get_label_height())
        api_key_section_title.style = get_themed_style("title")
        api_key_section_title.style.font_size = get_font_size()
        api_key_section_title.set_text_align("left")
        components['api_key_section_title'] = api_key_section_title

        current_y = adjustCurrectY(current_y, get_label_height(), get_small_spacing())

        api_key_container_height = CoordinateSystem.scale_int(100)
        api_key_container = Container(get_left_margin(), current_y - api_key_container_height,
                                      viewport_width - get_left_margin() - get_right_margin(),
                                      api_key_container_height)
        api_key_container.style.background_color = DARK_CONTAINER_COLOR
        api_key_container.style.border_color = BORDER_COLOR
        api_key_container.style.border_width = get_thin_border()
        api_key_container.corner_radius = get_container_radius()
        components['api_key_container'] = api_key_container

        api_key_current_y = current_y - get_container_internal_padding()

        from ....utils.storage import secure_storage
        saved_api_key = secure_storage.load_openrouter_api_key()
        api_key_input = TextInput(
            x=get_left_margin() + get_container_internal_padding(),
            y=api_key_current_y - get_input_height(),
            width=viewport_width - get_left_margin() - get_right_margin() - (get_container_internal_padding() * 2) - get_toggle_button_width() - get_small_spacing(),
            height=get_input_height(),
            placeholder="Enter your OpenRouter API key...",
            multiline=False,
            auto_resize=False,
        )
        api_key_input._actual_api_key = saved_api_key if saved_api_key else ""
        api_key_input._is_masked = bool(saved_api_key)
        if saved_api_key:
            masked_key = "•" * min(len(saved_api_key), 40)
            api_key_input.set_text(masked_key)
        
        original_on_mouse_click = api_key_input._on_mouse_click
        def handle_masked_click(event):
            if api_key_input._is_masked:
                api_key_input._is_masked = False
                api_key_input.set_text("")
                api_key_input._actual_api_key = ""
            return original_on_mouse_click(event)
        api_key_input._on_mouse_click = handle_masked_click
        
        original_on_text_input = api_key_input._on_text_input
        def handle_masked_text_input(event):
            if api_key_input._is_masked:
                api_key_input._is_masked = False
                api_key_input.set_text("")
                api_key_input._actual_api_key = ""
            return original_on_text_input(event)
        api_key_input._on_text_input = handle_masked_text_input
        api_key_input.style = get_themed_style("input")
        api_key_input.style.font_size = get_font_size()
        api_key_input.style.background_color = TRANSPARENT_COLOR
        api_key_input.style.border_color = BORDER_COLOR
        api_key_input.style.border_width = get_thin_border()
        api_key_input.corner_radius = get_small_radius()
        components['api_key_input'] = api_key_input

        save_api_key_button = Button("Save", 
                                      get_left_margin() + get_container_internal_padding() + api_key_input.bounds.width + get_small_spacing(),
                                      api_key_current_y - get_input_height(),
                                      get_toggle_button_width(),
                                      get_input_height(),
                                      corner_radius=get_small_radius(),
                                      on_click=self._handle_save_api_key_click)
        save_api_key_button.style.background_color = PRIMARY_BUTTON_COLOR
        save_api_key_button.style.text_color = WHITE_TEXT_COLOR
        save_api_key_button.style.hover_background_color = PRIMARY_BUTTON_COLOR
        save_api_key_button.style.font_size = get_font_size()
        components['save_api_key_button'] = save_api_key_button

        api_key_status_y = api_key_current_y - get_input_height() - get_small_spacing()
        api_key_status_text = self._get_api_key_status_text()
        api_key_status_label = Label(api_key_status_text, 
                                     get_left_margin() + get_container_internal_padding(),
                                     api_key_status_y,
                                     viewport_width - get_left_margin() - get_right_margin() - (get_container_internal_padding() * 2),
                                     get_small_label_height())
        api_key_status_label.style = get_themed_style("label")
        api_key_status_label.style.font_size = get_font_size()
        api_key_status_label.style.text_color = self._get_api_key_status_color()
        api_key_status_label.set_text_align("left")
        components['api_key_status_label'] = api_key_status_label

        api_key_help_y = api_key_status_y - get_small_label_height() - CoordinateSystem.scale_int(4)
        api_key_help = Label("Get your API key at openrouter.ai ↗",
                             get_left_margin() + get_container_internal_padding(),
                             api_key_help_y,
                             viewport_width - get_left_margin() - get_right_margin() - (get_container_internal_padding() * 2),
                             get_small_label_height())
        api_key_help.style = get_themed_style("label")
        api_key_help.style.text_color = get_theme_color('text_muted')
        api_key_help.style.font_size = get_font_size()
        api_key_help.set_text_align("left")
        api_key_help.add_text_segment(
            0, len("Get your API key at openrouter.ai ↗"),
            hover_style_name="link_hover",
            clickable=True,
            hoverable=True,
            on_click=self._handle_open_openrouter,
            on_hover_start=self._handle_link_hover_start,
            on_hover_end=self._handle_link_hover_end
        )
        api_key_help.add_highlight_style("link_hover",
                                         background_color=TRANSPARENT_COLOR,
                                         text_color=get_theme_color('text_selected'))
        components['api_key_help'] = api_key_help

        current_y = adjustCurrectY(current_y, api_key_container_height, get_big_spacing())

        instruction_section_title = Label("Custom Instructions", get_left_margin(), current_y,
                                          get_plan_label_width(), get_label_height())
        instruction_section_title.style = get_themed_style("title")
        instruction_section_title.style.font_size = get_font_size()
        instruction_section_title.set_text_align("left")
        components['instruction_section_title'] = instruction_section_title

        current_y = adjustCurrectY(current_y, get_label_height(), get_small_spacing())

        instruction_container_height = CoordinateSystem.scale_int(140)
        instruction_container = Container(get_left_margin(), current_y - instruction_container_height,
                                          viewport_width - get_left_margin() - get_right_margin(),
                                          instruction_container_height)
        instruction_container.style.background_color = DARK_CONTAINER_COLOR
        instruction_container.style.border_color = BORDER_COLOR
        instruction_container.style.border_width = get_thin_border()
        instruction_container.corner_radius = get_container_radius()
        components['instruction_container'] = instruction_container

        current_instruction = getattr(context.scene, 'kiln_custom_instruction', '')

        instruction_current_y = current_y - get_container_internal_padding()
        instruction_input_height = instruction_container_height - (get_container_internal_padding() * 2)

        instruction_input = TextInput(
            x=get_left_margin() + get_container_internal_padding(),
            y=instruction_current_y - instruction_input_height,
            width=viewport_width - get_left_margin() - get_right_margin() - (get_container_internal_padding() * 2),
            height=instruction_input_height,
            placeholder="Type your custom instructions here...",
            multiline=True,
            auto_resize=False,
        )
        instruction_input.set_text(current_instruction)
        instruction_input.on_change = self._handle_instruction_text_change
        instruction_input.style = get_themed_style("input")
        instruction_input.style.font_size = get_font_size()
        instruction_input.style.background_color = TRANSPARENT_COLOR
        instruction_input.style.border_color = TRANSPARENT_COLOR
        instruction_input.style.border_width = 0
        instruction_input.style.focus_background_color = TRANSPARENT_COLOR
        instruction_input.style.focus_border_color = TRANSPARENT_COLOR
        instruction_input.style.focus_border_width = 0
        instruction_input.corner_radius = 0
        components['instruction_input'] = instruction_input

        current_y = adjustCurrectY(current_y, instruction_container_height, get_big_spacing())

        self.components = components
        self.layouts = layouts

        return {
            'layouts': layouts,
            'components': components,
            'all_components': self._get_all_components()
        }

    def update_layout(self, viewport_width: int, viewport_height: int):
        """Update layout positions when viewport changes."""

        if 'go_back_button' in self.components:
            go_back_button = self.components['go_back_button']
            side_padding = get_go_back_button_side_padding()
            top_offset = get_go_back_button_offset()
            button_y = viewport_height - top_offset - go_back_button.bounds.height
            go_back_button.set_position(side_padding, button_y)

            content_start_y = button_y - get_small_spacing()
            current_y = content_start_y
        else:
            current_y = viewport_height

        current_y -= get_big_spacing()

        # --- LLM Provider section (plan 3.4) ---
        if 'provider_section_title' in self.components:
            from ....utils.storage import PROVIDER_OPENAI_COMPAT
            provider_container_height = get_provider_container_height()
            provider_inner_width = (viewport_width - get_left_margin() - get_right_margin()
                                    - (get_container_internal_padding() * 2))
            provider_half_width = (provider_inner_width - get_small_spacing()) // 2
            provider_input_width = provider_inner_width - get_toggle_button_width() - get_small_spacing()

            self.components['provider_section_title'].set_position(get_left_margin(), current_y)
            self.components['provider_section_title'].set_size(get_plan_label_width(), get_label_height())

            current_y = adjustCurrectY(current_y, get_label_height(), get_small_spacing())

            if 'provider_container' in self.components:
                self.components['provider_container'].set_position(get_left_margin(),
                                                                   current_y - provider_container_height)
                self.components['provider_container'].set_size(
                    viewport_width - get_left_margin() - get_right_margin(),
                    provider_container_height)

            provider_row_y = current_y - get_container_internal_padding()

            if 'provider_type_button' in self.components:
                self.components['provider_type_button'].set_position(
                    get_left_margin() + get_container_internal_padding(),
                    provider_row_y - get_input_height())
                self.components['provider_type_button'].set_size(provider_half_width, get_input_height())
                self.components['provider_type_button'].set_text(self._get_provider_type_label())

            if 'test_connection_button' in self.components:
                self.components['test_connection_button'].set_position(
                    get_left_margin() + get_container_internal_padding() + provider_half_width + get_small_spacing(),
                    provider_row_y - get_input_height())
                self.components['test_connection_button'].set_size(
                    provider_inner_width - provider_half_width - get_small_spacing(), get_input_height())

            provider_row_y -= get_input_height() + get_small_spacing()

            if 'base_url_input' in self.components:
                self.components['base_url_input'].set_position(
                    get_left_margin() + get_container_internal_padding(),
                    provider_row_y - get_input_height())
                self.components['base_url_input'].set_size(provider_input_width, get_input_height())

            if 'provider_save_button' in self.components:
                self.components['provider_save_button'].set_position(
                    get_left_margin() + get_container_internal_padding() + provider_input_width + get_small_spacing(),
                    provider_row_y - get_input_height())
                self.components['provider_save_button'].set_size(get_toggle_button_width(), get_input_height())

            provider_row_y -= get_input_height() + get_small_spacing()

            if 'provider_key_input' in self.components:
                self.components['provider_key_input'].set_position(
                    get_left_margin() + get_container_internal_padding(),
                    provider_row_y - get_input_height())
                self.components['provider_key_input'].set_size(provider_input_width, get_input_height())
                self.components['provider_key_input'].visible = (self.provider_type == PROVIDER_OPENAI_COMPAT)

            if 'provider_status_label' in self.components:
                self.components['provider_status_label'].set_position(
                    get_left_margin() + get_container_internal_padding(),
                    provider_row_y - get_small_spacing() - get_small_label_height())
                self.components['provider_status_label'].set_size(provider_inner_width, get_small_label_height())
                self.components['provider_status_label'].set_text(self._get_provider_status_text())
                self.components['provider_status_label'].style.text_color = self._get_provider_status_color()

            current_y = adjustCurrectY(current_y, provider_container_height, get_big_spacing())

        if 'api_key_section_title' in self.components:
            self.components['api_key_section_title'].set_position(get_left_margin(), current_y)
            self.components['api_key_section_title'].set_size(get_plan_label_width(), get_label_height())

        current_y = adjustCurrectY(current_y, get_label_height(), get_small_spacing())

        api_key_container_height = CoordinateSystem.scale_int(100)
        if 'api_key_container' in self.components:
            self.components['api_key_container'].set_position(get_left_margin(),
                                                              current_y - api_key_container_height)
            self.components['api_key_container'].set_size(viewport_width - get_left_margin() - get_right_margin(),
                                                          api_key_container_height)

        if 'api_key_input' in self.components and 'save_api_key_button' in self.components:
            api_key_current_y = current_y - get_container_internal_padding()
            api_key_input = self.components['api_key_input']
            save_button = self.components['save_api_key_button']
            
            api_key_input_width = viewport_width - get_left_margin() - get_right_margin() - (get_container_internal_padding() * 2) - get_toggle_button_width() - get_small_spacing()
            
            api_key_input.set_position(
                get_left_margin() + get_container_internal_padding(),
                api_key_current_y - get_input_height()
            )
            api_key_input.set_size(api_key_input_width, get_input_height())

            save_button.set_position(
                get_left_margin() + get_container_internal_padding() + api_key_input_width + get_small_spacing(),
                api_key_current_y - get_input_height()
            )
            save_button.set_size(get_toggle_button_width(), get_input_height())

        if 'api_key_status_label' in self.components:
            api_key_status_y = current_y - get_container_internal_padding() - get_input_height() - get_small_spacing()
            self.components['api_key_status_label'].set_position(
                get_left_margin() + get_container_internal_padding(),
                api_key_status_y
            )
            self.components['api_key_status_label'].set_size(
                viewport_width - get_left_margin() - get_right_margin() - (get_container_internal_padding() * 2),
                get_small_label_height()
            )
            self.components['api_key_status_label'].style.text_color = self._get_api_key_status_color()
            self.components['api_key_status_label'].set_text(self._get_api_key_status_text())

        if 'api_key_help' in self.components:
            api_key_help_y = current_y - get_container_internal_padding() - get_input_height() - get_small_spacing() - get_small_label_height() - CoordinateSystem.scale_int(4)
            self.components['api_key_help'].set_position(
                get_left_margin() + get_container_internal_padding(),
                api_key_help_y
            )
            self.components['api_key_help'].set_size(
                viewport_width - get_left_margin() - get_right_margin() - (get_container_internal_padding() * 2),
                get_small_label_height()
            )

        current_y = adjustCurrectY(current_y, api_key_container_height, get_big_spacing())

        if 'instruction_section_title' in self.components:
            self.components['instruction_section_title'].set_position(get_left_margin(), current_y)
            self.components['instruction_section_title'].set_size(get_plan_label_width(), get_label_height())

        current_y = adjustCurrectY(current_y, get_label_height(), get_small_spacing())

        instruction_container_height = CoordinateSystem.scale_int(140)
        if 'instruction_container' in self.components:
            self.components['instruction_container'].set_position(get_left_margin(),
                                                                  current_y - instruction_container_height)
            self.components['instruction_container'].set_size(viewport_width - get_left_margin() - get_right_margin(),
                                                              instruction_container_height)

        if 'instruction_input' in self.components:
            instruction_current_y = current_y - get_container_internal_padding()
            instruction_input_height = instruction_container_height - (get_container_internal_padding() * 2)

            self.components['instruction_input'].set_position(
                get_left_margin() + get_container_internal_padding(),
                instruction_current_y - instruction_input_height
            )
            self.components['instruction_input'].set_size(
                viewport_width - get_left_margin() - get_right_margin() - (get_container_internal_padding() * 2),
                instruction_input_height
            )

        current_y = adjustCurrectY(current_y, instruction_container_height, get_big_spacing())

    def _handle_go_back(self):
        """Handle go back button click - return to main view."""
        if self.callbacks.get('on_go_back'):
            self.callbacks['on_go_back']()
        else:

            if self.callbacks.get('on_view_change'):
                from ..ui_factory import ViewState
                self.callbacks['on_view_change'](ViewState.MAIN)

    def _handle_save_api_key_click(self):
        """Handle save API key button click."""
        if 'api_key_input' not in self.components:
            logger.error("API key input component not found")
            return

        api_key_input = self.components['api_key_input']
        if api_key_input._is_masked:
            api_key = api_key_input._actual_api_key
        else:
            api_key = api_key_input.get_text() if hasattr(api_key_input, 'get_text') else ""
        self._handle_save_api_key(api_key)

    def _handle_save_api_key(self, api_key: str):
        """Handle save API key - validates and saves the key."""
        if self.is_validating_api_key:
            logger.debug("API key validation already in progress")
            return

        api_key = (api_key or "").strip()
        if not api_key:
            logger.warning("Empty API key provided")
            self.api_key_status = "empty"
            self._update_api_key_status_display()
            return

        self.is_validating_api_key = True
        self.api_key_status = "validating"
        self._update_api_key_status_display()

        def validate_and_save():
            try:
                from ....api.enhanced_openrouter_client import enhanced_openrouter_client
                is_valid, error_msg = enhanced_openrouter_client.validate_api_key(api_key)

                def update_ui():
                    self.is_validating_api_key = False
                    if is_valid:
                        from ....utils.storage import secure_storage
                        secure_storage.save_openrouter_api_key(api_key)
                        self.api_key_status = "valid"
                        logger.info("API key saved and validated successfully")
                        if 'api_key_input' in self.components:
                            api_key_input = self.components['api_key_input']
                            api_key_input._actual_api_key = api_key
                            api_key_input._is_masked = True
                            masked_key = "•" * min(len(api_key), 40)
                            api_key_input.set_text(masked_key)
                    else:
                        self.api_key_status = "invalid"
                        logger.warning(f"API key validation failed: {error_msg}")
                    self._update_api_key_status_display()
                    return None

                bpy.app.timers.register(update_ui, first_interval=0.1)
            except Exception as e:
                logger.error(f"Error validating API key: {e}")
                def update_ui_error():
                    self.is_validating_api_key = False
                    self.api_key_status = "error"
                    self._update_api_key_status_display()
                    return None
                bpy.app.timers.register(update_ui_error, first_interval=0.1)

        validation_thread = threading.Thread(target=validate_and_save)
        validation_thread.daemon = True
        validation_thread.start()

    def _handle_open_openrouter(self, segment):
        """Handle OpenRouter link click."""
        try:
            import webbrowser
            webbrowser.open("https://openrouter.ai")
        except Exception as e:
            logger.error(f"Error opening OpenRouter: {e}")

    def _handle_instruction_text_change(self, new_text):
        """Handle changes to the instruction text input."""
        try:
            context = bpy.context

            context.scene.kiln_custom_instruction = new_text

            from ....utils.instructions_manager import instruction_manager
            instruction_manager.force_save_instruction(context)

        except Exception as e:
            logger.error(f"Error handling instruction text change: {e}")

    def _handle_link_hover_start(self, segment):
        """Handle link hover start - could add additional effects."""
        pass

    def _handle_link_hover_end(self, segment):
        """Handle link hover end - could add additional effects."""
        pass

    def set_refresh_callback(self, callback):
        """Set the refresh callback."""
        self.refresh_callback = callback

    def _check_api_key_status(self):
        """Check and set the current API key status."""
        try:
            from ....utils.storage import secure_storage
            api_key = secure_storage.load_openrouter_api_key()
            if api_key:
                self.api_key_status = "valid"
            else:
                self.api_key_status = "not_set"
        except Exception as e:
            logger.error(f"Error checking API key status: {e}")
            self.api_key_status = "not_set"

    def _get_api_key_status_text(self) -> str:
        """Get the API key status text."""
        if self.is_validating_api_key:
            return "Validating API key..."
        elif self.api_key_status == "valid":
            return "✓ API key is valid"
        elif self.api_key_status == "invalid":
            return "✗ API key is invalid"
        elif self.api_key_status == "error":
            return "✗ Error validating API key"
        else:
            return "API key not set"

    def _get_api_key_status_color(self):
        """Get the color for the API key status."""
        if self.is_validating_api_key:
            return MUTED_TEXT_COLOR
        elif self.api_key_status == "valid":
            return ENABLED_TEXT_COLOR
        elif self.api_key_status in ("invalid", "error"):
            return (0.827, 0.325, 0.325, 1.0)
        else:
            return MUTED_TEXT_COLOR

    def _update_api_key_status_display(self):
        """Update the API key status display."""
        if 'api_key_status_label' in self.components:
            self.components['api_key_status_label'].set_text(self._get_api_key_status_text())
            self.components['api_key_status_label'].style.text_color = self._get_api_key_status_color()
            self._notify_ui_system_of_changes()

    # --- LLM provider section (plan 3.4) ---

    def _get_provider_type_label(self):
        """Label for the provider switch button."""
        if self.provider_type == 'openai_compat':
            return "Provider: Local server"
        return "Provider: OpenRouter"

    def _get_provider_status_text(self):
        """Status line for the provider section."""
        if self.is_testing_provider:
            return "Testing connection…"
        if self.provider_status == 'saved':
            return "✓ Provider settings saved"
        if self.provider_status == 'ok':
            return "✓ Connected: " + (self.provider_ok_endpoint or "")
        if self.provider_status == 'error':
            return "✗ " + (self.provider_error or "connection failed")
        try:
            from ....utils.storage import secure_storage
            cfg = secure_storage.load_provider_config()
            if cfg.get('type') == 'openai_compat':
                return "Local server: " + (cfg.get('base_url') or "http://localhost:11434/v1")
            return "Provider: OpenRouter (cloud)"
        except Exception:
            return "Provider: OpenRouter (cloud)"

    def _get_provider_status_color(self):
        """Color for the provider status line."""
        if self.is_testing_provider:
            return MUTED_TEXT_COLOR
        if self.provider_status in ('saved', 'ok'):
            return ENABLED_TEXT_COLOR
        if self.provider_status == 'error':
            return (0.827, 0.325, 0.325, 1.0)
        return MUTED_TEXT_COLOR

    def _update_provider_status_display(self):
        """Refresh the provider status widget."""
        if 'provider_status_label' in self.components:
            self.components['provider_status_label'].set_text(self._get_provider_status_text())
            self.components['provider_status_label'].style.text_color = self._get_provider_status_color()
            self._notify_ui_system_of_changes()

    def _reload_provider_section(self):
        """Re-read saved provider state into the section's widgets."""
        try:
            from ....utils.storage import (secure_storage, PROVIDER_OPENAI_COMPAT,
                                           LOCAL_DEFAULT_BASE_URL, OPENROUTER_BASE_URL)
            cfg = secure_storage.load_provider_config()
            self.provider_type = cfg.get('type', PROVIDER_OPENAI_COMPAT)
            if 'provider_type_button' in self.components:
                self.components['provider_type_button'].set_text(self._get_provider_type_label())
            if 'base_url_input' in self.components:
                url = cfg.get('base_url') or (
                    LOCAL_DEFAULT_BASE_URL if self.provider_type == PROVIDER_OPENAI_COMPAT
                    else OPENROUTER_BASE_URL)
                self.components['base_url_input'].set_text(url)
            if 'provider_key_input' in self.components:
                key_widget = self.components['provider_key_input']
                key = cfg.get('api_key') or ""
                key_widget._actual_provider_key = key
                key_widget._is_masked = bool(key)
                key_widget.set_text("•" * min(len(key), 40) if key else "")
                key_widget.visible = (self.provider_type == PROVIDER_OPENAI_COMPAT)
        except Exception as e:
            logger.debug(f"Provider section reload failed: {e}")

    def _refresh_models_for_provider(self):
        """Reset the model cache and prefetch models for the active provider."""
        try:
            from ....operators import model_selector as model_selector_ops
            model_selector_ops._cached_models = []
            model_selector_ops.fetch_models_background()
        except Exception as e:
            logger.debug(f"Model refresh after provider change failed: {e}")

    def _handle_provider_type_toggle(self):
        """Switch between the local model server and OpenRouter."""
        try:
            from ....utils.storage import (secure_storage, PROVIDER_OPENAI_COMPAT,
                                           PROVIDER_OPENROUTER)
            cfg = secure_storage.load_provider_config()
            new_type = (PROVIDER_OPENROUTER if cfg.get('type') == PROVIDER_OPENAI_COMPAT
                        else PROVIDER_OPENAI_COMPAT)
            cfg['type'] = new_type
            if secure_storage.save_provider_config(cfg):
                self.provider_status = 'saved'
                self.provider_error = None
                self._reload_provider_section()
                self._update_provider_status_display()
                self._refresh_models_for_provider()
            else:
                self.provider_status = 'error'
                self.provider_error = "Invalid provider settings"
                self._update_provider_status_display()
        except Exception as e:
            logger.error(f"Provider toggle failed: {e}")
            self.provider_status = 'error'
            self.provider_error = str(e)
            self._update_provider_status_display()

    def _handle_save_provider_click(self):
        """Persist base URL + optional key from the provider section."""
        try:
            from ....utils.storage import (secure_storage, normalize_provider_base_url,
                                           PROVIDER_OPENAI_COMPAT)
            cfg = secure_storage.load_provider_config()

            if cfg.get('type') == PROVIDER_OPENAI_COMPAT:
                url_widget = self.components.get('base_url_input')
                raw_url = url_widget.get_text() if url_widget else ""
                normalized = normalize_provider_base_url(raw_url)
                if normalized is None:
                    self.provider_status = 'error'
                    self.provider_error = "Invalid base URL — e.g. http://localhost:11434/v1"
                    self._update_provider_status_display()
                    return
                cfg['base_url'] = normalized

            key_widget = self.components.get('provider_key_input')
            if key_widget is not None:
                if getattr(key_widget, '_is_masked', False):
                    key = getattr(key_widget, '_actual_provider_key', '')
                else:
                    key = key_widget.get_text()
                cfg['api_key'] = (key or "").strip() or None

            if secure_storage.save_provider_config(cfg):
                self.provider_status = 'saved'
                self.provider_error = None
                self._reload_provider_section()
                self._update_provider_status_display()
                self._refresh_models_for_provider()
            else:
                self.provider_status = 'error'
                self.provider_error = "Could not save provider settings"
                self._update_provider_status_display()
        except Exception as e:
            logger.error(f"Provider save failed: {e}")
            self.provider_status = 'error'
            self.provider_error = f"Save failed: {e}"
            self._update_provider_status_display()

    def _handle_test_provider_click(self):
        """Probe the saved provider endpoint in a background thread."""
        if self.is_testing_provider:
            return
        try:
            from ....api.enhanced_openrouter_client import enhanced_openrouter_client

            self.is_testing_provider = True
            self.provider_status = None
            self._update_provider_status_display()

            def test_worker():
                ok, err = enhanced_openrouter_client.validate_api_key()

                def update_ui():
                    self.is_testing_provider = False
                    if ok:
                        self.provider_status = 'ok'
                        try:
                            from ....utils.storage import secure_storage
                            self.provider_ok_endpoint = (secure_storage.load_provider_config()
                                                         .get('base_url'))
                        except Exception:
                            pass
                    else:
                        self.provider_status = 'error'
                        self.provider_error = err or "server unreachable"
                    self._update_provider_status_display()
                    return None

                bpy.app.timers.register(update_ui, first_interval=0.1)

            threading.Thread(target=test_worker, daemon=True).start()
        except Exception as e:
            logger.error(f"Provider test failed to start: {e}")
            self.is_testing_provider = False
            self.provider_status = 'error'
            self.provider_error = str(e)
            self._update_provider_status_display()

    def _notify_ui_system_of_changes(self):
        """Notify the UI system that components have changed."""
        try:

            from ..components.component_registry import component_registry
            component_registry.process_updates()

            if self.refresh_callback:
                self.refresh_callback()
                logger.debug("Triggered view refresh via callback")
                return

            from ..ui_factory import improved_ui_factory
            if improved_ui_factory and hasattr(improved_ui_factory, '_refresh_current_view'):
                improved_ui_factory._refresh_current_view()
                logger.debug("Triggered UI factory refresh")
                return

            from ..manager import ui_manager
            if ui_manager and hasattr(ui_manager, 'state'):

                for component in ui_manager.state.components:
                    if hasattr(component, '_render_dirty'):
                        component._render_dirty = True

                logger.debug("Marked UI components as dirty")

        except Exception as e:
            logger.debug(f"Could not notify UI system: {e}")

    def _force_redraw(self):
        """Force immediate redraw of the viewport."""
        try:

            for window in bpy.context.window_manager.windows:
                for area in window.screen.areas:
                    area.tag_redraw()

            if hasattr(bpy.context, 'area') and bpy.context.area:
                bpy.context.area.tag_redraw()

            if hasattr(bpy.ops.wm, 'redraw_timer'):
                bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=1)

            try:
                bpy.ops.wm.redraw_timer(type='DRAW', iterations=1)
            except:
                pass

        except Exception as e:
            logger.debug(f"Could not force redraw: {e}")
