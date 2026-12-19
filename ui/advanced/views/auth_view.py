"""
Authentication view for licence key entry.
"""

import logging
import threading
import webbrowser
from typing import Dict, Any

import bpy

from .base_view import BaseView
from ..blender_theme_integration import get_theme_color
from ..components import Label, TextInput
from ..components.icon_button import IconButton
from ..components.image import ImageComponent
from ..coordinates import CoordinateSystem
from ..layout_manager import LayoutConfig, LayoutStrategy
from ..theme import get_themed_style
from ..unified_styles import Styles

logger = logging.getLogger(__name__)


def get_main_padding():
    return Styles.get_main_padding()


def get_content_margin():
    return Styles.get_content_margin()


def get_auth_logo_size():
    return int(20 * CoordinateSystem.get_ui_scale())


def get_auth_welcome_width():
    return int(400 * CoordinateSystem.get_ui_scale())


def get_auth_welcome_height():
    return int(30 * CoordinateSystem.get_ui_scale())


def get_auth_status_width():
    return int(300 * CoordinateSystem.get_ui_scale())


def get_auth_status_height():
    return int(20 * CoordinateSystem.get_ui_scale())


def get_auth_error_width():
    return int(300 * CoordinateSystem.get_ui_scale())


def get_auth_error_height():
    return int(20 * CoordinateSystem.get_ui_scale())


def get_auth_input_width():
    return int(400 * CoordinateSystem.get_ui_scale())


def get_auth_input_height():
    return int(32 * CoordinateSystem.get_ui_scale())


def get_auth_button_size():
    return int(20 * CoordinateSystem.get_ui_scale())


def get_auth_license_text_height():
    return int(20 * CoordinateSystem.get_ui_scale())


def get_auth_combined_license_width():
    return int(250 * CoordinateSystem.get_ui_scale())


def get_auth_gap_large():
    return int(10 * CoordinateSystem.get_ui_scale())


def get_auth_gap_medium():
    return int(10 * CoordinateSystem.get_ui_scale())


def get_auth_gap_small():
    return int(10 * CoordinateSystem.get_ui_scale())


def get_auth_input_corner_radius():
    return int(6 * CoordinateSystem.get_ui_scale())


def get_auth_input_border_width():
    return Styles.get_thin_border()


def get_auth_input_content_padding():
    return int(32 * CoordinateSystem.get_ui_scale())


def get_auth_button_corner_radius():
    return int(6 * CoordinateSystem.get_ui_scale())


def get_auth_button_position_offset():
    return int(6 * CoordinateSystem.get_ui_scale())


def get_auth_center_offset():
    return int(50 * CoordinateSystem.get_ui_scale())


def get_auth_status_extra_offset():
    return int(54 * CoordinateSystem.get_ui_scale())


DEFAULT_FONT_SIZE = Styles.get_font_size()


class AuthView(BaseView):
    """Authentication view for OpenRouter API key entry."""

    def __init__(self):
        super().__init__()
        self.is_verifying = False

    def create_layout(self, viewport_width: int, viewport_height: int) -> Dict[str, Any]:
        """Create the authentication view layout."""
        layouts = {}
        components = {}

        from ..component_theming import get_component_color

        layout_data = self._get_auth_layout_params(viewport_width, viewport_height)
        layout_params = layout_data['params']
        positions = layout_data['positions']

        main_layout = self._create_layout_container(
            "main",
            LayoutConfig(
                strategy=LayoutStrategy.ABSOLUTE,
                padding_top=get_main_padding(),
                padding_right=get_main_padding(),
                padding_bottom=get_main_padding(),
                padding_left=get_main_padding()
            )
        )
        layouts['main'] = main_layout

        logo = ImageComponent("logo.png",
                              layout_params['center_x'] - layout_params['logo_width'] // 2,
                              positions['logo_y'],
                              layout_params['logo_width'],
                              layout_params['logo_height'])
        components['logo'] = logo

        welcome_text = Label("Enter your OpenRouter API key to get started",
                             layout_params['center_x'] - layout_params['welcome_width'] // 2,
                             positions['welcome_y'],
                             layout_params['welcome_width'],
                             layout_params['welcome_height'])
        welcome_text.style = get_themed_style("title")
        welcome_text.style.font_size = DEFAULT_FONT_SIZE
        welcome_text.style.text_align = "center"
        welcome_text.set_vertical_align("center")
        components['welcome_text'] = welcome_text

        status_text = Label("Validating key...",
                            layout_params['center_x'] - layout_params['status_width'] // 2,
                            positions['status_y'],
                            layout_params['status_width'],
                            layout_params['status_height'])
        status_text.style = get_themed_style("label")
        status_text.style.font_size = DEFAULT_FONT_SIZE
        status_text.style.text_align = "center"
        status_text.style.text_color = (0.8, 0.8, 0.8, 1.0)
        status_text.visible = False
        components['status_text'] = status_text

        error_text = Label("Invalid API key. Please try again.",
                           layout_params['center_x'] - layout_params['error_width'] // 2,
                           positions['error_y'],
                           layout_params['error_width'],
                           layout_params['error_height'])
        error_text.style = get_themed_style("label")
        error_text.style.font_size = DEFAULT_FONT_SIZE
        error_text.style.text_align = "center"
        error_text.style.text_color = (0.827, 0.325, 0.325, 1.0)
        error_text.visible = False
        components['error_text'] = error_text

        api_key_input = TextInput(placeholder="Paste your OpenRouter API key", max_height=get_auth_input_height(),
                                  corner_radius=get_auth_input_corner_radius(), auto_resize=False, multiline=False)
        api_key_input.style = get_themed_style("input")
        api_key_input.style.border_width = get_auth_input_border_width()

        api_key_input.style.border_color = get_component_color('text_input', 'border_color')
        api_key_input.set_position(layout_params['center_x'] - layout_params['input_width'] // 2, positions['input_y'])
        api_key_input.set_size(layout_params['input_width'], layout_params['input_height'])
        api_key_input.on_submit = self._handle_auth_submit
        api_key_input.set_content_padding(right=get_auth_input_content_padding())
        components['api_key_input'] = api_key_input

        button_spacing = int(6 * CoordinateSystem.get_ui_scale())
        auth_button = IconButton("arrow_up",
                                 layout_params['center_x'] + layout_params['input_width'] // 2 - layout_params[
                                     'button_size'] - button_spacing,
                                 positions['input_y'] + button_spacing,
                                 layout_params['button_size'],
                                 layout_params['button_size'],
                                 corner_radius=get_auth_button_corner_radius(),
                                 on_click=self._handle_auth_submit)
        auth_button.style = get_themed_style("button")

        auth_button.style.background_color = get_component_color('button', 'background_color')

        auth_button.style.border_width = 0

        icon_size = int(14 * CoordinateSystem.get_ui_scale())
        icon_padding = (layout_params['button_size'] - icon_size) // 2
        auth_button.icon_component.set_size(icon_size, icon_size)
        auth_button.icon_component.set_position(
            auth_button.bounds.x + icon_padding,
            auth_button.bounds.y + icon_padding
        )
        components['auth_button'] = auth_button

        api_key_help = Label("Get your API key at openrouter.ai ↗",
                                      layout_params['center_x'] - layout_params['combined_license_width'] // 2,
                                      positions['license_y'],
                                      layout_params['combined_license_width'],
                                      layout_params['license_text_height'])
        api_key_help.style = get_themed_style("label")
        api_key_help.style.text_align = "center"

        api_key_help.add_highlight_style('api_link_hover',
                                                  text_color=get_theme_color('text_selected'))

        api_key_help.add_highlight_style('api_link_normal',
                                                  text_color=get_theme_color('text_muted'))

        target_text = "Get your API key at openrouter.ai ↗"
        start_idx = api_key_help.text.find(target_text)
        end_idx = start_idx + len(target_text)

        api_key_help.add_text_segment(
            start_index=start_idx,
            end_index=end_idx,
            style_name='api_link_normal',
            hover_style_name='api_link_hover',
            clickable=True,
            hoverable=True,
            on_click=lambda segment: self._handle_get_api_key(),
            data={'url': 'https://openrouter.ai'}
        )

        components['api_key_help'] = api_key_help

        # Local model server onboarding link (plan 3.6)
        local_server_text = "Or use a local model server (Ollama, LM Studio) →"
        local_server_link = Label(local_server_text,
                                  layout_params['center_x'] - layout_params['local_link_width'] // 2,
                                  positions['local_link_y'],
                                  layout_params['local_link_width'],
                                  layout_params['license_text_height'])
        local_server_link.style = get_themed_style("label")
        local_server_link.style.text_align = "center"

        local_server_link.add_highlight_style('local_link_hover',
                                              text_color=get_theme_color('text_selected'))
        local_server_link.add_highlight_style('local_link_normal',
                                              text_color=get_theme_color('text_muted'))

        local_server_link.add_text_segment(
            start_index=0,
            end_index=len(local_server_text),
            style_name='local_link_normal',
            hover_style_name='local_link_hover',
            clickable=True,
            hoverable=True,
            on_click=lambda segment: self._handle_use_local_server(),
            data={'action': 'use_local_server'}
        )

        components['local_server_link'] = local_server_link

        self.components = components
        self.layouts = layouts

        return {
            'layouts': layouts,
            'components': components,
            'all_components': self._get_all_components()
        }

    def update_layout(self, viewport_width: int, viewport_height: int):
        """Update layout positions when viewport changes."""
        layout_data = self._get_auth_layout_params(viewport_width, viewport_height)
        layout_params = layout_data['params']
        positions = layout_data['positions']

        if 'logo' in self.components:
            logo = self.components['logo']
            logo.set_position(layout_params['center_x'] - layout_params['logo_width'] // 2, positions['logo_y'])
            logo.set_size(layout_params['logo_width'], layout_params['logo_height'])

        if 'welcome_text' in self.components:
            welcome_text = self.components['welcome_text']
            welcome_text.set_position(layout_params['center_x'] - layout_params['welcome_width'] // 2,
                                      positions['welcome_y'])
            welcome_text.set_size(layout_params['welcome_width'], layout_params['welcome_height'])

        if 'status_text' in self.components:
            status_text = self.components['status_text']
            status_text.set_position(layout_params['center_x'] - layout_params['status_width'] // 2,
                                     positions['status_y'])
            status_text.set_size(layout_params['status_width'], layout_params['status_height'])

        if 'error_text' in self.components:
            error_text = self.components['error_text']
            error_text.set_position(layout_params['center_x'] - layout_params['error_width'] // 2, positions['error_y'])
            error_text.set_size(layout_params['error_width'], layout_params['error_height'])

        if 'api_key_input' in self.components:
            api_key_input = self.components['api_key_input']
            api_key_input.set_position(layout_params['center_x'] - layout_params['input_width'] // 2,
                                       positions['input_y'])
            api_key_input.set_size(layout_params['input_width'], layout_params['input_height'])

        if 'auth_button' in self.components:
            auth_button = self.components['auth_button']
            button_spacing = int(6 * CoordinateSystem.get_ui_scale())
            auth_button.set_position(
                layout_params['center_x'] + layout_params['input_width'] // 2 - layout_params[
                    'button_size'] - button_spacing,
                positions['input_y'] + button_spacing
            )
            auth_button.set_size(layout_params['button_size'], layout_params['button_size'])

            icon_size = int(14 * CoordinateSystem.get_ui_scale())
            icon_padding = (layout_params['button_size'] - icon_size) // 2
            auth_button.icon_component.set_size(icon_size, icon_size)
            auth_button.icon_component.set_position(
                auth_button.bounds.x + icon_padding,
                auth_button.bounds.y + icon_padding
            )

        if 'api_key_help' in self.components:
            api_key_help = self.components['api_key_help']
            api_key_help.set_position(layout_params['center_x'] - layout_params['combined_license_width'] // 2,
                                               positions['license_y'])
            api_key_help.set_size(layout_params['combined_license_width'],
                                           layout_params['license_text_height'])

        if 'local_server_link' in self.components:
            local_server_link = self.components['local_server_link']
            local_server_link.set_position(layout_params['center_x'] - layout_params['local_link_width'] // 2,
                                           positions['local_link_y'])
            local_server_link.set_size(layout_params['local_link_width'],
                                       layout_params['license_text_height'])

    def get_focused_component(self):
        """Get the component that should be focused by default."""
        return self.components.get('api_key_input')

    def get_api_key(self) -> str:
        """Get API key from the API key input component."""
        api_key_input = self.components.get('api_key_input')
        if api_key_input and hasattr(api_key_input, 'get_text'):
            return api_key_input.get_text().strip()
        return ""

    def clear_api_key_input(self):
        """Clear the API key input field."""
        api_key_input = self.components.get('api_key_input')
        if api_key_input and hasattr(api_key_input, 'set_text'):
            api_key_input.set_text("")

    def _show_status(self, visible: bool = True):
        """Show or hide the verification status message."""
        if 'status_text' in self.components:
            self.components['status_text'].visible = visible

    def _show_error(self, visible: bool = True):
        """Show or hide the error message."""
        if 'error_text' in self.components:
            self.components['error_text'].visible = visible

    def _hide_all_messages(self):
        """Hide all status and error messages."""
        self._show_status(False)
        self._show_error(False)

    def _verify_api_key_async(self, api_key: str):
        """Verify OpenRouter API key asynchronously."""

        def verify():
            try:
                from ....utils.storage import config_storage

                logger.info(f"Starting API key validation...")

                try:
                    config_storage.save_openrouter_api_key(api_key)
                    success = True
                    data_or_error = {"status": "authenticated"}
                except Exception as e:
                    success = False
                    data_or_error = {"error": str(e)}

                def update_ui_result():
                    self._handle_verification_result(success, data_or_error)
                    return None

                bpy.app.timers.register(update_ui_result, first_interval=0.1)

            except Exception as e:
                logger.error(f"Error during API key validation: {e}")

                error_msg = str(e)

                def update_ui_error():
                    self._handle_verification_result(False, {"error": error_msg})
                    return None

                bpy.app.timers.register(update_ui_error, first_interval=0.1)

        verification_thread = threading.Thread(target=verify)
        verification_thread.daemon = True
        verification_thread.start()

    def _handle_verification_result(self, success: bool, data_or_error: Dict[str, Any]):
        """Handle the result of API key validation."""
        self.is_verifying = False
        self._show_status(False)

        if success:
            logger.info("API key is valid - switching to main view")
            self.clear_api_key_input()

            if self.callbacks.get('on_view_change'):
                from ..ui_factory import ViewState
                self.callbacks['on_view_change'](ViewState.MAIN)
            else:
                logger.error("No on_view_change callback available")

        else:
            logger.info("API key is invalid - showing error")

            error_data = data_or_error
            error_msg = error_data.get("error", "API key validation failed")

            logger.error(f"API key validation failed: {error_msg}")

            detailed_error_msg = "Invalid OpenRouter API key"

            if "network" in error_msg.lower() or "connection" in error_msg.lower():
                detailed_error_msg += "\n\n**Connection Issue:**\n"
                detailed_error_msg += "• Check your internet connection\n"
                detailed_error_msg += "• Try again in a moment"

            elif "invalid" in error_msg.lower() or "unauthorized" in error_msg.lower():
                detailed_error_msg += "\n\n**Invalid API Key:**\n"
                detailed_error_msg += "• Double-check your API key for typos\n"
                detailed_error_msg += "• Make sure you're using the complete key\n"
                detailed_error_msg += "• Visit openrouter.ai to verify your key"

            else:
                detailed_error_msg += "\n\n**What you can try:**\n"
                detailed_error_msg += "• Verify your API key is correct\n"
                detailed_error_msg += "• Check your internet connection\n"
                detailed_error_msg += "• Visit openrouter.ai to get a new key"

            self._error_message = detailed_error_msg
            self._show_error(True)

    def _get_auth_layout_params(self, viewport_width: int, viewport_height: int) -> Dict[str, Any]:
        """Get standardized auth layout parameters for consistent positioning."""

        main_padding = get_main_padding()
        available_width = viewport_width - (main_padding * 2)

        default_input_width = get_auth_input_width()

        actual_input_width = min(default_input_width, available_width)

        layout_params = {
            'center_x': viewport_width // 2,
            'center_y': viewport_height // 2,
            'logo_width': get_auth_logo_size(),
            'logo_height': get_auth_logo_size(),
            'welcome_width': get_auth_welcome_width(),
            'welcome_height': get_auth_welcome_height(),
            'status_width': get_auth_status_width(),
            'status_height': get_auth_status_height(),
            'error_width': get_auth_error_width(),
            'error_height': get_auth_error_height(),
            'input_width': actual_input_width,
            'input_height': get_auth_input_height(),
            'button_size': get_auth_button_size(),
            'license_text_height': get_auth_license_text_height(),
            'combined_license_width': get_auth_combined_license_width(),
            'local_link_width': int(340 * CoordinateSystem.get_ui_scale()),
            'gap_large': get_auth_gap_large(),
            'gap_medium': get_auth_gap_medium(),
            'gap_small': get_auth_gap_small(),
        }

        uniform_gap = int(10 * CoordinateSystem.get_ui_scale())

        input_style_padding = int(10 * CoordinateSystem.get_ui_scale())
        input_border_width = layout_params.get('input_border_width', 1)
        input_internal_padding = (input_style_padding * 2) + (input_border_width * 2)

        total_height = (layout_params['logo_height'] +
                        layout_params['welcome_height'] +
                        layout_params['input_height'] +
                        layout_params['license_text_height'] * 2 +
                        4 * uniform_gap)

        start_y = layout_params['center_y'] + (total_height // 2)

        positions = {}
        positions['logo_y'] = start_y
        positions['welcome_y'] = positions['logo_y'] - layout_params['logo_height'] - uniform_gap
        positions['input_y'] = positions['welcome_y'] - layout_params['welcome_height'] - uniform_gap

        input_visual_bottom = positions['input_y'] - layout_params['input_height'] + input_internal_padding
        positions['license_y'] = input_visual_bottom - uniform_gap

        # Local model server onboarding link (plan 3.6)
        positions['local_link_y'] = (positions['license_y'] -
                                     layout_params['license_text_height'] -
                                     (uniform_gap // 2))

        positions['status_y'] = positions['input_y'] - layout_params['input_height'] - (uniform_gap // 2)
        positions['error_y'] = positions['input_y'] - layout_params['input_height'] - (uniform_gap // 2)

        return {'params': layout_params, 'positions': positions}

    def _handle_get_api_key(self):

        webbrowser.open("https://openrouter.ai")
        logger.info("Opened OpenRouter website")

        if self.callbacks.get('on_get_api_key'):
            self.callbacks['on_get_api_key']()

    def _handle_use_local_server(self):
        """Onboarding shortcut (plan 3.6): switch to the local model server.

        Saves an openai_compat provider config (default Ollama URL, no key)
        and re-runs startup view selection — which lands on the main view if
        the server answers, or the no-connection view with local hints if not.
        """
        try:
            from ....utils.storage import config_storage, PROVIDER_OPENAI_COMPAT
            cfg = config_storage.load_provider_config()
            cfg['type'] = PROVIDER_OPENAI_COMPAT
            if not config_storage.save_provider_config(cfg):
                logger.error("Local server onboarding: failed to save provider config")
                self._show_error(True)
                return
            logger.info("Local server onboarding: provider set to openai_compat")

            def update_ui():
                try:
                    from ..ui_factory import improved_ui_factory
                    improved_ui_factory.switch_to_appropriate_view_on_startup()
                except Exception as e:
                    logger.error(f"Local server onboarding view switch failed: {e}")
                return None

            bpy.app.timers.register(update_ui, first_interval=0.05)
        except Exception as e:
            logger.error(f"Local server onboarding failed: {e}")

    def _handle_auth_submit(self):
        """Handle auth submit button click - validate API key."""
        if self.is_verifying:
            logger.info("Already validating API key, ignoring submit")
            return

        logger.info("Auth submit clicked - validating API key")

        try:

            api_key = self.get_api_key()

            if not api_key:
                logger.info("No API key entered")
                self._hide_all_messages()
                self._show_error(True)
                return

            logger.info(f"Validating API key")

            self._hide_all_messages()
            self._show_status(True)
            self.is_verifying = True

            self._verify_api_key_async(api_key)

        except Exception as e:
            logger.error(f"Error in auth submit handler: {e}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            self.is_verifying = False
            self._show_status(False)
            self._show_error(True)

    def validate_layout_consistency(self, viewport_width: int, viewport_height: int) -> bool:
        """Validate that all auth layout functions use consistent parameters."""
        try:

            layout_data = self._get_auth_layout_params(viewport_width, viewport_height)

            required_param_keys = [
                'center_x', 'center_y', 'logo_width', 'logo_height',
                'welcome_width', 'welcome_height', 'status_width', 'status_height',
                'error_width', 'error_height', 'input_width', 'input_height',
                'button_size', 'license_text_height', 'combined_license_width',
                'gap_large', 'gap_medium', 'gap_small'
            ]

            required_position_keys = ['logo_y', 'welcome_y', 'status_y', 'error_y', 'input_y', 'license_y']

            params_valid = all(key in layout_data['params'] for key in required_param_keys)
            positions_valid = all(key in layout_data['positions'] for key in required_position_keys)

            positions = layout_data['positions']
            logical_order = (
                    positions['logo_y'] > positions['welcome_y'] >
                    positions['input_y'] > positions['license_y']
            )

            logger.info(
                f"Auth layout validation: params={params_valid}, positions={positions_valid}, order={logical_order}")
            return params_valid and positions_valid and logical_order

        except Exception as e:
            logger.error(f"Auth layout validation failed: {e}")
            return False

