"""
Essential properties for Kiln addon.
Defines core properties needed for the addon functionality.
"""

import bpy
from bpy.props import StringProperty, BoolProperty, IntProperty, EnumProperty, CollectionProperty, FloatProperty
from bpy.types import Scene, PropertyGroup, WindowManager

from ..llm.models import DEFAULT_MODEL


class KILN_ChatMessage(PropertyGroup):
    """Individual chat message for conversation history."""

    role: EnumProperty(
        name="Role",
        description="Who sent this message",
        items=[
            ('system', 'System', 'System message'),
            ('user', 'User', 'Message from user'),
            ('assistant', 'Assistant', 'Message from AI assistant'),
            ('tool', 'Tool', 'Tool response message'),
            ('error', 'Error', 'Error message')
        ],
        default='user'
    )

    content: StringProperty(
        name="Content",
        description="Message content",
        default=""
    )

    timestamp: StringProperty(
        name="Timestamp",
        description="When this message was created",
        default=""
    )

    message_id: StringProperty(
        name="Message ID",
        description="Unique identifier for this message",
        default=""
    )

    chat_id: StringProperty(
        name="Chat ID",
        description="Unique identifier for the chat this message belongs to",
        default=""
    )

    tool_calls_json: StringProperty(
        name="Tool Calls JSON",
        description="JSON string of tool calls (for assistant messages)",
        default=""
    )

    image_data: StringProperty(
        name="Image Data",
        description="Base64 encoded image data URI (for messages with images)",
        default=""
    )

    tool_call_id: StringProperty(
        name="Tool Call ID",
        description="ID of the tool call this response corresponds to (for tool messages)",
        default=""
    )


def register_properties():
    """Register all Kiln properties."""

    try:
        if hasattr(bpy.types, 'KILN_ChatMessage'):
            bpy.utils.unregister_class(KILN_ChatMessage)
    except (RuntimeError, ValueError):
        pass
    
    try:
        bpy.utils.register_class(KILN_ChatMessage)
    except ValueError:
        pass

    Scene.kiln_model = StringProperty(
        name="Model",
        description="AI model to use for all interactions",
        default=DEFAULT_MODEL
    )

    Scene.kiln_prompt = StringProperty(
        name="Prompt",
        description="Current prompt input",
        default=""
    )

    Scene.kiln_output_content = StringProperty(
        name="Output Content",
        description="Generated output content",
        default=""
    )

    Scene.kiln_final_code = StringProperty(
        name="Final Code",
        description="Final generated code",
        default=""
    )

    Scene.kiln_guide_content = StringProperty(
        name="Guide Content",
        description="Generated guide content",
        default=""
    )

    Scene.kiln_last_error = StringProperty(
        name="Last Error",
        description="Last error message",
        default=""
    )

    Scene.kiln_console_output = StringProperty(
        name="Console Output",
        description="Console output from code execution",
        default=""
    )

    Scene.kiln_is_generating = BoolProperty(
        name="Is Generating",
        description="Whether AI is currently generating",
        default=False
    )

    Scene.kiln_execution_pending = BoolProperty(
        name="Execution Pending",
        description="Whether code execution is pending",
        default=False
    )

    Scene.kiln_chat_messages = CollectionProperty(
        type=KILN_ChatMessage,
        name="Chat Messages",
        description="Collection of chat messages"
    )

    Scene.kiln_chat_messages_index = IntProperty(
        name="Chat Messages Index",
        description="Current index in chat messages collection",
        default=0,
        min=0
    )

    Scene.kiln_undo_token = StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    Scene.kiln_current_chat_id = StringProperty(
        name="Current Chat ID",
        description="Current chat identifier",
        default=""
    )

    Scene.kiln_current_text_input = StringProperty(
        name="Current Text Input",
        description="Current unsent text input",
        default=""
    )

    Scene.kiln_custom_instruction = StringProperty(
        name="Custom Instruction",
        description="Single multiline custom instruction for AI behavior",
        default=""
    )

    Scene.kiln_ui_active = BoolProperty(
        name="UI Active",
        description="Whether the UI overlay is currently active",
        default=False
    )

    Scene.kiln_ui_viewport_config = StringProperty(
        name="UI Viewport Config",
        description="Saved viewport configuration for UI state persistence",
        default="{}"
    )

    Scene.kiln_ui_current_view = StringProperty(
        name="UI Current View",
        description="Current view state for UI persistence",
        default="main"
    )

    Scene.kiln_ui_conversation_state = StringProperty(
        name="UI Conversation State",
        description="Saved conversation state for UI persistence",
        default="{}"
    )

    Scene.kiln_ui_layout_version = IntProperty(
        name="UI Layout Version",
        description="Version of the UI layout for compatibility",
        default=1
    )

    Scene.kiln_ui_area_markers = StringProperty(
        name="UI Area Markers",
        description="JSON data for tracking UI area identification",
        default="{}"
    )

    Scene.kiln_ui_state_chat_id = StringProperty(
        name="UI State Chat ID",
        description="Saved chat ID for UI state recovery after restart",
        default=""
    )

    Scene.kiln_ui_state_view = StringProperty(
        name="UI State View",
        description="Saved view state for UI recovery after restart",
        default="main"
    )

    WindowManager.kiln_authenticated = BoolProperty(
        name="Authenticated",
        description="Whether user is authenticated",
        default=False
    )

    WindowManager.kiln_user_id = StringProperty(
        name="User ID",
        description="Authenticated user ID",
        default=""
    )

    WindowManager.kiln_user_token = StringProperty(
        name="User Token",
        description="Authentication token",
        default=""
    )

    WindowManager.kiln_user_email = StringProperty(
        name="User Email",
        description="Authenticated user email",
        default=""
    )

    WindowManager.kiln_user_plan = StringProperty(
        name="User Plan",
        description="User subscription plan",
        default=""
    )

    WindowManager.kiln_status = StringProperty(
        name="Status",
        description="Current authentication/connection status",
        default=""
    )

    WindowManager.kiln_network_error = BoolProperty(
        name="Network Error",
        description="Whether there's a network connectivity issue",
        default=False
    )

    WindowManager.kiln_current_usage = IntProperty(
        name="Current Usage",
        description="Current usage count",
        default=0
    )

    WindowManager.kiln_usage_limit = IntProperty(
        name="Usage Limit",
        description="Usage limit for current plan",
        default=0
    )

    WindowManager.kiln_limit_type = StringProperty(
        name="Limit Type",
        description="Type of usage limit (daily, monthly, etc.)",
        default=""
    )

    WindowManager.kiln_plan_id = StringProperty(
        name="Plan ID",
        description="Plan identifier",
        default=""
    )

    WindowManager.kiln_plan_name = StringProperty(
        name="Plan Name",
        description="Plan display name",
        default=""
    )

    WindowManager.kiln_allowed = BoolProperty(
        name="Allowed",
        description="Whether user is allowed to make requests",
        default=True
    )

    WindowManager.kiln_usage_percentage = FloatProperty(
        name="Usage Percentage",
        description="Usage as percentage of limit",
        default=0.0,
        min=0.0,
        max=100.0
    )

    WindowManager.kiln_remaining_requests = IntProperty(
        name="Remaining Requests",
        description="Number of remaining requests",
        default=0
    )

    WindowManager.kiln_remember_credentials = BoolProperty(
        name="Remember Credentials",
        description="Remember login credentials",
        default=False
    )

    WindowManager.kiln_ui_was_active = BoolProperty(
        name="UI Was Active",
        description="Tracks if UI was previously active for state recovery",
        default=False
    )

    Scene.kiln_generation_progress = IntProperty(
        name="Generation Progress",
        description="Current generation progress percentage",
        default=0,
        min=0,
        max=100
    )

    Scene.kiln_generation_stage = StringProperty(
        name="Generation Stage",
        description="Current generation stage description",
        default=""
    )


def unregister_properties():
    """Unregister all Kiln properties."""

    properties_to_remove = [
        'kiln_model', 'kiln_prompt', 'kiln_output_content', 'kiln_final_code',
        'kiln_guide_content', 'kiln_last_error', 'kiln_console_output',
        'kiln_is_generating', 'kiln_execution_pending',
        'kiln_chat_messages', 'kiln_chat_messages_index',
        'kiln_undo_token', 'kiln_current_chat_id', 'kiln_current_text_input',
        'kiln_custom_instruction',
        'kiln_ui_active', 'kiln_ui_viewport_config', 'kiln_ui_current_view',
        'kiln_ui_conversation_state', 'kiln_ui_layout_version', 'kiln_ui_area_markers',
        'kiln_ui_state_chat_id', 'kiln_ui_state_view',
        'kiln_generation_progress', 'kiln_generation_stage'
    ]

    for prop_name in properties_to_remove:
        if hasattr(Scene, prop_name):
            delattr(Scene, prop_name)

    wm_properties_to_remove = [
        'kiln_authenticated', 'kiln_user_id', 'kiln_user_token', 'kiln_user_email',
        'kiln_user_plan', 'kiln_status', 'kiln_network_error', 'kiln_current_usage',
        'kiln_usage_limit', 'kiln_limit_type', 'kiln_plan_id', 'kiln_plan_name',
        'kiln_allowed', 'kiln_usage_percentage', 'kiln_remaining_requests',
        'kiln_remember_credentials', 'kiln_ui_was_active'
    ]

    for prop_name in wm_properties_to_remove:
        if hasattr(WindowManager, prop_name):
            delattr(WindowManager, prop_name)

    try:
        if hasattr(bpy.types, 'KILN_ChatMessage'):
            bpy.utils.unregister_class(KILN_ChatMessage)
    except (RuntimeError, ValueError) as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.debug(f"KILN_ChatMessage already unregistered or not registered: {e}")
