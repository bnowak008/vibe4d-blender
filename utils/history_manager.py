"""
Simplified History manager for Kiln addon.

Simple chat management: create new empty chats, store by ID, track current text input.
"""

import json
import time
import uuid
from datetime import datetime
from typing import Dict, Any, List

import bpy

from .logger import logger
from .history_optimizer import history_optimizer, ChatMessage, ChatSession
from .storage import config_storage


class HistoryManager:
    """Simple chat history manager."""

    def __init__(self):
        """Initialize history manager with optimization."""
        self._unsent_text_per_chat: Dict[str, str] = {}
        self._message_cache: Dict[str, List[ChatMessage]] = {}  # Cache for optimization
        self._session_cache: Dict[str, ChatSession] = {}  # Session tracking
        self._optimization_interval = 100  # Optimize every 100 messages
        self._message_count = 0
        self._last_optimization = 0
        logger.info("HistoryManager initialized with optimization support")

    # ==================== FILE PERSISTENCE (config dir) ====================

    _PERSISTED_FIELDS = (
        "chat_id",
        "role",
        "content",
        "timestamp",
        "message_id",
        "tool_calls_json",
        "image_data",
        "tool_call_id",
    )

    def _serialize_message(self, msg) -> Dict[str, Any]:
        """Convert one message collection item into a JSON-safe dict."""
        return {field: getattr(msg, field, "") for field in self._PERSISTED_FIELDS}

    def snapshot_messages(self, context) -> List[Dict[str, Any]]:
        """Serialize the live message collection (no storage side effects)."""
        try:
            return [
                self._serialize_message(msg)
                for msg in context.scene.kiln_chat_messages
            ]
        except Exception as e:
            logger.error(f"Failed to snapshot chat messages: {str(e)}")
            return []

    def replace_messages(self, context, messages: List[Dict[str, Any]]) -> None:
        """Replace the live message collection with serialized messages."""
        try:
            collection = context.scene.kiln_chat_messages
            for i in reversed(range(len(collection))):
                collection.remove(i)
            for raw in messages or []:
                if not isinstance(raw, dict):
                    continue
                msg = collection.add()
                for field in self._PERSISTED_FIELDS:
                    value = raw.get(field, "")
                    if not isinstance(value, str):
                        value = str(value)
                    if field == "role" and value not in (
                        "system",
                        "user",
                        "assistant",
                        "tool",
                        "error",
                    ):
                        value = "user"
                    setattr(msg, field, value)
        except Exception as e:
            logger.error(f"Failed to replace chat messages: {str(e)}")

    def _persist(self, context) -> bool:
        """Write the live message collection to chat_history.json (best effort)."""
        try:
            current_chat_id = getattr(context.scene, "kiln_current_chat_id", "")
            return config_storage.save_chat_history(
                {
                    "version": 1,
                    "current_chat_id": current_chat_id,
                    "messages": self.snapshot_messages(context),
                }
            )
        except Exception as e:
            logger.error(f"Failed to persist chat history: {str(e)}")
            return False

    def ensure_loaded(self, context) -> None:
        """Hydrate the live message collection from chat_history.json.

        The JSON file under the config dir is the canonical chat store; the
        scene collection is only a live cache that is rehydrated on file
        load. When no store exists yet but the scene still carries a legacy
        in-.blend message collection (pre-4.1 files), that history is
        imported into storage once.
        """
        try:
            scene = getattr(context, "scene", None)
            if scene is None:
                return

            stored = config_storage.load_chat_history()
            if stored is None:
                if len(scene.kiln_chat_messages) > 0:
                    logger.info(
                        "Importing legacy in-.blend chat history into config storage"
                    )
                    self._persist(context)
                else:
                    scene.kiln_current_chat_id = ""
                return

            messages = list(stored.get("messages", []))
            known_ids = {
                m.get("message_id") for m in messages if isinstance(m, dict)
            }
            for msg in scene.kiln_chat_messages:
                # Pick up legacy messages from an older .blend that are not
                # in the config-dir store yet (one-time upgrade import).
                if msg.message_id and msg.message_id not in known_ids:
                    messages.append(self._serialize_message(msg))
                    known_ids.add(msg.message_id)

            self.replace_messages(context, messages)

            current_chat_id = stored.get("current_chat_id") or ""
            chat_ids = {m.get("chat_id") for m in messages if isinstance(m, dict)}
            if current_chat_id not in chat_ids:
                current_chat_id = ""
            scene.kiln_current_chat_id = current_chat_id
            logger.info(
                f"Chat history hydrated from config storage ({len(messages)} message(s))"
            )
        except Exception as e:
            logger.error(f"Failed to load chat history: {str(e)}")

    def clear_all_messages(self, context) -> None:
        """Delete every chat's messages from both the live cache and storage."""
        try:
            self.replace_messages(context, [])
            context.scene.kiln_current_chat_id = ""
            context.scene.kiln_current_text_input = ""
            self._unsent_text_per_chat.clear()
            config_storage.clear_chat_history()
            logger.info("All chat messages cleared")
        except Exception as e:
            logger.error(f"Failed to clear all chat messages: {str(e)}")

    def save_unsent_text(self, context, chat_id: str = None, text: str = None):
        """Save unsent text for a specific chat."""
        try:
            if not chat_id:
                chat_id = getattr(context.scene, "kiln_current_chat_id", "")

            if not chat_id:
                logger.debug("No chat ID available to save unsent text")
                return

            if text is None:
                text = ""

            self._unsent_text_per_chat[chat_id] = text

            context.scene.kiln_current_text_input = text

            logger.debug(
                f"Saved unsent text for chat {chat_id}: '{text[:50]}...' ({len(text)} chars)"
            )

        except Exception as e:
            logger.error(f"Failed to save unsent text: {str(e)}")

    def restore_unsent_text(self, context, chat_id: str = None):
        """Restore unsent text for a specific chat."""
        try:
            if not chat_id:
                chat_id = getattr(context.scene, "kiln_current_chat_id", "")

            if not chat_id:
                logger.debug("No chat ID available to restore unsent text")
                return

            saved_text = self._unsent_text_per_chat.get(chat_id, "")
            context.scene.kiln_current_text_input = saved_text

            logger.debug(
                f"Restored unsent text for chat {chat_id}: '{saved_text[:50]}...' ({len(saved_text)} chars)"
            )

        except Exception as e:
            logger.error(f"Failed to restore unsent text: {str(e)}")

    def clear_unsent_text(self, context, chat_id: str = None):
        """Clear unsent text for a specific chat."""
        try:
            if not chat_id:
                chat_id = getattr(context.scene, "kiln_current_chat_id", "")

            if not chat_id:
                logger.debug("No chat ID available to clear unsent text")
                return

            if chat_id in self._unsent_text_per_chat:
                del self._unsent_text_per_chat[chat_id]

            context.scene.kiln_current_text_input = ""

            logger.debug(f"Cleared unsent text for chat {chat_id}")

        except Exception as e:
            logger.error(f"Failed to clear unsent text: {str(e)}")

    def create_new_chat(self, context) -> str:
        """Create a new empty chat and return its ID."""
        try:
            scene_name = context.scene.name if context.scene else "None"
            logger.info(f"🔍 Creating new chat for scene '{scene_name}'")

            current_chat_id = getattr(context.scene, "kiln_current_chat_id", "")
            if current_chat_id:
                self.save_unsent_text(context, current_chat_id)

            chat_id = (
                f"chat_{int(datetime.now().timestamp() * 1000)}_{str(uuid.uuid4())[:8]}"
            )

            context.scene.kiln_current_chat_id = chat_id

            context.scene.kiln_current_text_input = ""

            self.clear_unsent_text(context, chat_id)

            self._persist(context)

            return chat_id

        except Exception as e:
            logger.error(f"Failed to create new chat: {str(e)}")
            fallback_id = f"fallback_chat_{int(datetime.now().timestamp())}"
            return fallback_id

    def get_current_chat_id(self, context) -> str:
        """Get current chat ID, or create one if none exists."""
        scene_name = context.scene.name if context.scene else "None"
        chat_id = getattr(context.scene, "kiln_current_chat_id", "")

        logger.debug(
            f"🔍 get_current_chat_id called for scene '{scene_name}', found chat_id: '{chat_id}'"
        )

        if not chat_id:

            logger.debug(
                f"🔍 No chat ID found, searching for latest chat in scene '{scene_name}'"
            )
            chat_id = self._find_latest_chat_for_scene(context)
            if not chat_id:
                logger.debug(
                    f"🔍 No latest chat found, creating new chat for scene '{scene_name}'"
                )
                chat_id = self.create_new_chat(context)
            else:
                logger.debug(
                    f"🔍 Found latest chat '{chat_id}', setting as current for scene '{scene_name}'"
                )
                context.scene.kiln_current_chat_id = chat_id

                self.restore_unsent_text(context, chat_id)

        logger.debug(f"🔍 Returning chat_id: '{chat_id}' for scene '{scene_name}'")
        return chat_id

    def add_message(
        self,
        context,
        role: str,
        content: str,
        tool_calls: List[Dict] = None,
        image_data: str = None,
        tool_call_id: str = None,
    ) -> bool:
        """Add a message to the current chat with automatic optimization."""
        try:
            chat_id = self.get_current_chat_id(context)

            chat_messages = context.scene.kiln_chat_messages
            new_message = chat_messages.add()
            new_message.chat_id = chat_id
            new_message.role = role
            new_message.content = content
            new_message.timestamp = datetime.now().isoformat()
            new_message.message_id = f"{role}_{int(datetime.now().timestamp() * 1000)}"

            if tool_calls:
                new_message.tool_calls_json = json.dumps(tool_calls)

            if image_data:
                new_message.image_data = image_data

            if tool_call_id and role == "tool":
                new_message.tool_call_id = tool_call_id

            logger.debug(f"Added {role} message to chat {chat_id}")

            # Increment message count and check if optimization is needed
            self._message_count += 1
            if (
                self._message_count - self._last_optimization
                >= self._optimization_interval
            ):
                # Run optimization in background (don't block UI)
                logger.info(
                    f"Triggering automatic history optimization after {self._message_count} messages"
                )
                try:
                    # Only optimize if we have many messages
                    total_messages = len(chat_messages)
                    if total_messages > 200:
                        self.optimize_chat_history(context, chat_id, force=False)
                except Exception as opt_e:
                    logger.warning(f"Automatic optimization failed: {str(opt_e)}")
                self._last_optimization = self._message_count

            self._persist(context)

            return True

        except Exception as e:
            logger.error(f"Failed to add message: {str(e)}")
            return False

    def add_error_message(self, context, error_content: str) -> bool:
        """Add an error message to the current chat."""
        try:
            chat_id = self.get_current_chat_id(context)

            chat_messages = context.scene.kiln_chat_messages
            new_message = chat_messages.add()
            new_message.chat_id = chat_id
            new_message.role = "error"
            new_message.content = error_content
            new_message.timestamp = datetime.now().isoformat()
            new_message.message_id = f"error_{int(datetime.now().timestamp() * 1000)}"

            logger.debug(f"Added error message to chat {chat_id}")
            self._persist(context)
            return True

        except Exception as e:
            logger.error(f"Failed to add error message: {str(e)}")
            return False

    def get_chat_messages(self, context, chat_id: str = None) -> List[Dict[str, Any]]:
        """Get messages for a chat in OpenAI format."""
        try:
            if not chat_id:
                chat_id = self.get_current_chat_id(context)

            if not chat_id:
                logger.debug("No chat ID found - returning empty messages list")
                return []

            chat_messages = context.scene.kiln_chat_messages

            logger.debug(
                f"🔍 get_chat_messages: Filtering {len(chat_messages)} total messages for chat_id='{chat_id}'"
            )

            indexed_messages = []
            for i, msg in enumerate(chat_messages):
                if msg.chat_id == chat_id:
                    # Skip 'error' role messages - they're for UI display only
                    # OpenRouter only accepts: user, assistant, system, tool
                    if msg.role not in ("user", "assistant", "system", "tool"):
                        continue

                    has_image = hasattr(msg, "image_data") and msg.image_data
                    # Ensure content is never None
                    content = msg.content if msg.content is not None else ""

                    if has_image:

                        message_dict = {
                            "role": msg.role,
                            "content": [
                                {"type": "text", "text": content},
                                {
                                    "type": "image_url",
                                    "image_url": {
                                        "url": msg.image_data,
                                        "detail": "high",
                                    },
                                },
                            ],
                        }
                    else:

                        message_dict = {"role": msg.role, "content": content}

                    if msg.role == "assistant" and msg.tool_calls_json:
                        try:
                            message_dict["tool_calls"] = json.loads(msg.tool_calls_json)
                        except json.JSONDecodeError:
                            logger.warning(
                                f"Failed to parse tool calls for message {msg.message_id}"
                            )

                    if (
                        msg.role == "tool"
                        and hasattr(msg, "tool_call_id")
                        and msg.tool_call_id
                    ):
                        message_dict["tool_call_id"] = msg.tool_call_id

                    message_dict["message_id"] = msg.message_id

                    indexed_messages.append((i, message_dict))

            indexed_messages.sort(key=lambda x: x[0])

            messages = [msg_dict for index, msg_dict in indexed_messages]

            if messages:
                logger.debug(
                    f"✓ Returning {len(messages)} messages for chat {chat_id} in scene {context.scene.name}"
                )
            else:
                logger.debug(
                    f"⚠️ No messages found for chat {chat_id} in scene {context.scene.name}"
                )

            return messages

        except Exception as e:
            logger.error(f"Failed to get chat messages: {str(e)}")
            return []

    def get_all_chats(self, context) -> List[Dict[str, Any]]:
        """Get all chats for the current scene."""
        try:
            scene_name = context.scene.name if context.scene else "None"
            chat_messages = context.scene.kiln_chat_messages
            chats = {}

            logger.debug(
                f"🔍 get_all_chats called for scene '{scene_name}', found {len(chat_messages)} total messages"
            )

            for msg in chat_messages:
                chat_id = msg.chat_id
                if chat_id not in chats:
                    chats[chat_id] = {
                        "chat_id": chat_id,
                        "title": "New conversation",
                        "last_message_time": msg.timestamp,
                        "message_count": 0,
                    }

                chats[chat_id]["message_count"] += 1
                chats[chat_id]["last_message_time"] = max(
                    chats[chat_id]["last_message_time"], msg.timestamp
                )

                if msg.role == "user" and chats[chat_id]["title"] == "New conversation":
                    content = msg.content or ""
                    title = (
                        content.strip().split("\n")[0]
                        if content
                        else "New conversation"
                    )
                    if len(title) > 50:
                        title = title[:50] + "..."
                    chats[chat_id]["title"] = title

            chat_list = list(chats.values())
            chat_list.sort(key=lambda c: c["last_message_time"], reverse=True)

            logger.debug(
                f"🔍 Found {len(chat_list)} chats in scene '{scene_name}': {[c['chat_id'] for c in chat_list]}"
            )

            return chat_list

        except Exception as e:
            logger.error(f"Failed to get all chats: {str(e)}")
            return []

    def save_current_text_input(self, context, text: str):
        """Save current unsent text input."""
        try:
            context.scene.kiln_current_text_input = text
        except Exception as e:
            logger.error(f"Failed to save text input: {str(e)}")

    def get_current_text_input(self, context) -> str:
        """Get current unsent text input."""
        try:
            return getattr(context.scene, "kiln_current_text_input", "")
        except Exception as e:
            logger.error(f"Failed to get text input: {str(e)}")
            return ""

    def switch_to_chat(self, context, chat_id: str):
        """Switch to a specific chat, saving current unsent text and restoring target chat's unsent text."""
        try:
            scene_name = context.scene.name if context.scene else "None"
            current_chat_id = getattr(context.scene, "kiln_current_chat_id", "")

            if current_chat_id == chat_id:
                logger.debug(f"Already on chat {chat_id}")
                return

            logger.info(
                f"🔍 Switching from chat '{current_chat_id}' to chat '{chat_id}' in scene '{scene_name}'"
            )

            if current_chat_id:
                self.save_unsent_text(context, current_chat_id)

            context.scene.kiln_current_chat_id = chat_id

            self.restore_unsent_text(context, chat_id)

            self._persist(context)

            logger.info(f"🔍 Switched to chat: {chat_id} in scene '{scene_name}'")

        except Exception as e:
            logger.error(f"Failed to switch to chat: {str(e)}")

    def on_scene_change(self, context):
        """Called when scene changes - load latest chat for this scene."""
        try:
            scene_name = context.scene.name
            logger.info(f"Processing scene change to: {scene_name}")

            latest_chat = self._find_latest_chat_for_scene(context)

            if latest_chat:
                context.scene.kiln_current_chat_id = latest_chat

                logger.info(
                    f"Scene change: loaded latest chat {latest_chat} for scene {scene_name}"
                )
            else:

                context.scene.kiln_current_chat_id = ""
                context.scene.kiln_current_text_input = ""
                logger.info(
                    f"Scene change: no chats found for scene {scene_name}, cleared state"
                )

            time.sleep(0.01)

        except Exception as e:
            logger.error(f"Failed to handle scene change: {str(e)}")

            try:
                context.scene.kiln_current_chat_id = ""
                context.scene.kiln_current_text_input = ""
                logger.info("Cleared chat state due to scene change error")
            except:
                pass

    def _find_latest_chat_for_scene(self, context) -> str:
        """Find the latest chat for the current scene."""
        try:
            chats = self.get_all_chats(context)
            if chats:
                return chats[0]["chat_id"]
            return ""
        except Exception as e:
            logger.error(f"Failed to find latest chat: {str(e)}")
            return ""

    def clear_chat(self, context, chat_id: str = None):
        """Clear a specific chat or current chat."""
        try:
            if not chat_id:
                chat_id = self.get_current_chat_id(context)

            chat_messages = context.scene.kiln_chat_messages

            messages_to_remove = []
            for i, msg in enumerate(chat_messages):
                if msg.chat_id == chat_id:
                    messages_to_remove.append(i)

            for i in reversed(messages_to_remove):
                chat_messages.remove(i)

            logger.info(
                f"Cleared {len(messages_to_remove)} messages from chat {chat_id}"
            )

            self._persist(context)

        except Exception as e:
            logger.error(f"Failed to clear chat: {str(e)}")

    def add_message_after_tool_response(
        self,
        context,
        role: str,
        content: str,
        tool_call_id: str,
        image_data: str = None,
    ) -> bool:
        """Add a message immediately after a specific tool response in chronological order."""
        try:
            chat_id = self.get_current_chat_id(context)
            chat_messages = context.scene.kiln_chat_messages

            tool_response_index = -1
            for i, msg in enumerate(chat_messages):
                if (
                    msg.chat_id == chat_id
                    and msg.role == "tool"
                    and hasattr(msg, "tool_call_id")
                    and msg.tool_call_id == tool_call_id
                ):
                    tool_response_index = i
                    break

            if tool_response_index == -1:
                logger.warning(
                    f"Could not find tool response with call_id {tool_call_id}, adding message normally"
                )
                return self.add_message(context, role, content, image_data=image_data)

            new_message = chat_messages.add()
            new_message.chat_id = chat_id
            new_message.role = role
            new_message.content = content
            new_message.timestamp = datetime.now().isoformat()
            new_message.message_id = f"{role}_{int(datetime.now().timestamp() * 1000)}"

            if image_data:
                new_message.image_data = image_data

            new_message_index = len(chat_messages) - 1
            target_index = tool_response_index + 1

            current_index = new_message_index

            while current_index > target_index:
                chat_messages.move(current_index, current_index - 1)
                current_index -= 1

            logger.info(
                f"Added {role} message after tool response {tool_call_id} at position {target_index}"
            )
            self._persist(context)
            return True

        except Exception as e:
            logger.error(f"Failed to add message after tool response: {str(e)}")
            import traceback

            logger.error(traceback.format_exc())
            return False

    def truncate_from_message(
        self, context, message_id: str, chat_id: str = None
    ) -> bool:
        """Truncate all messages after a specific message (by message_id)."""
        try:
            if not chat_id:
                chat_id = self.get_current_chat_id(context)

            if not chat_id:
                logger.error("No chat ID available for truncation")
                return False

            chat_messages = context.scene.kiln_chat_messages

            target_index = -1
            for i, msg in enumerate(chat_messages):
                if msg.chat_id == chat_id and msg.message_id == message_id:
                    target_index = i
                    break

            if target_index == -1:
                logger.warning(
                    f"Message with ID {message_id} not found in chat {chat_id}"
                )
                return False

            messages_to_remove = []
            for i in range(len(chat_messages) - 1, target_index, -1):
                msg = chat_messages[i]
                if msg.chat_id == chat_id:
                    messages_to_remove.append(i)

            for i in messages_to_remove:
                chat_messages.remove(i)

            logger.info(
                f"Truncated {len(messages_to_remove)} messages after message {message_id} in chat {chat_id}"
            )
            self._persist(context)
            return True

        except Exception as e:
            logger.error(f"Failed to truncate from message: {str(e)}")
            import traceback

            logger.error(traceback.format_exc())
            return False

    def get_message_by_id(
        self, context, message_id: str, chat_id: str = None
    ) -> Dict[str, Any]:
        """Get a message by its message_id."""
        try:
            if not chat_id:
                chat_id = self.get_current_chat_id(context)

            if not chat_id:
                return None

            chat_messages = context.scene.kiln_chat_messages

            for msg in chat_messages:
                if msg.chat_id == chat_id and msg.message_id == message_id:
                    return {
                        "role": msg.role,
                        "content": msg.content,
                        "message_id": msg.message_id,
                        "timestamp": msg.timestamp,
                    }

            return None

        except Exception as e:
            logger.error(f"Failed to get message by ID: {str(e)}")
            return None

    def update_message_content(
        self, context, message_id: str, new_content: str, chat_id: str = None
    ) -> bool:
        """Update the content of a message by its message_id."""
        try:
            if not chat_id:
                chat_id = self.get_current_chat_id(context)

            if not chat_id:
                logger.error("No chat ID available for message update")
                return False

            chat_messages = context.scene.kiln_chat_messages

            for msg in chat_messages:
                if msg.chat_id == chat_id and msg.message_id == message_id:
                    msg.content = new_content
                    logger.info(
                        f"Updated message {message_id} content in chat {chat_id}"
                    )
                    self._persist(context)
                    return True

            logger.warning(f"Message with ID {message_id} not found in chat {chat_id}")
            return False

        except Exception as e:
            logger.error(f"Failed to update message content: {str(e)}")
            return False

    def count_messages_after(
        self, context, message_id: str, chat_id: str = None
    ) -> int:
        """Count how many messages would be removed if truncating from message_id."""
        try:
            if not chat_id:
                chat_id = self.get_current_chat_id(context)

            if not chat_id:
                return 0

            chat_messages = context.scene.kiln_chat_messages

            target_index = -1
            for i, msg in enumerate(chat_messages):
                if msg.chat_id == chat_id and msg.message_id == message_id:
                    target_index = i
                    break

            if target_index == -1:
                return 0

            count = 0
            for i in range(len(chat_messages) - 1, target_index, -1):
                msg = chat_messages[i]
                if msg.chat_id == chat_id:
                    count += 1

            return count

        except Exception as e:
            logger.error(f"Failed to count messages after: {str(e)}")
            return 0

    def mark_message_as_edited(
        self, context, message_id: str, chat_id: str = None
    ) -> bool:
        """Mark a message as edited by adding edit metadata."""
        try:
            if not chat_id:
                chat_id = self.get_current_chat_id(context)

            if not chat_id:
                logger.error("No chat ID available for edit marking")
                return False

            chat_messages = context.scene.kiln_chat_messages

            for msg in chat_messages:
                if msg.chat_id == chat_id and msg.message_id == message_id:
                    # Add edit timestamp to message metadata if available
                    if not hasattr(msg, "edited_at"):
                        msg.edited_at = True
                    logger.info(f"Marked message {message_id} as edited")
                    self._persist(context)
                    return True

            logger.warning(f"Message with ID {message_id} not found in chat {chat_id}")
            return False

        except Exception as e:
            logger.error(f"Failed to mark message as edited: {str(e)}")
            return False

    def _convert_to_optimizer_message(self, msg) -> ChatMessage:
        """Convert a Blender message property to optimizer ChatMessage."""
        return ChatMessage(
            message_id=msg.message_id,
            role=msg.role,
            content=msg.content or "",
            timestamp=(
                datetime.fromisoformat(msg.timestamp).timestamp()
                if hasattr(msg, "timestamp") and msg.timestamp
                else time.time()
            ),
            chat_id=msg.chat_id,
            metadata={
                "has_image": hasattr(msg, "image_data") and msg.image_data,
                "tool_calls_json": getattr(msg, "tool_calls_json", None),
            },
            token_count=len(msg.content or "") // 4,  # Rough token estimate
            importance_score=0.5,
        )

    def _convert_from_optimizer_message(self, opt_msg: ChatMessage) -> Dict[str, Any]:
        """Convert optimizer ChatMessage back to dict format."""
        return {
            "message_id": opt_msg.message_id,
            "role": opt_msg.role,
            "content": opt_msg.content,
            "timestamp": datetime.fromtimestamp(opt_msg.timestamp).isoformat(),
            "chat_id": opt_msg.chat_id,
            "metadata": opt_msg.metadata,
        }

    def optimize_chat_history(
        self, context, chat_id: str = None, force: bool = False
    ) -> Dict[str, Any]:
        """
        Optimize chat history by compressing and pruning messages.

        Args:
            context: Blender context
            chat_id: Chat ID to optimize (default: current chat)
            force: Force optimization even if threshold not met

        Returns:
            Optimization statistics
        """
        try:
            if not chat_id:
                chat_id = self.get_current_chat_id(context)

            if not chat_id:
                logger.debug("No chat ID available for optimization")
                return {"optimized": False, "reason": "no_chat_id"}

            # Get all messages for this chat
            all_messages = context.scene.kiln_chat_messages
            chat_messages = []
            for msg in all_messages:
                if msg.chat_id == chat_id:
                    chat_messages.append(msg)

            total_messages = len(chat_messages)

            # Check if optimization is needed
            if not force and total_messages < 50:
                logger.debug(
                    f"Skipping optimization for chat {chat_id} - only {total_messages} messages"
                )
                return {
                    "optimized": False,
                    "reason": "below_threshold",
                    "message_count": total_messages,
                }

            logger.info(
                f"Starting history optimization for chat {chat_id} ({total_messages} messages)"
            )

            # Convert to optimizer format
            opt_messages = [
                self._convert_to_optimizer_message(msg) for msg in chat_messages
            ]

            # Create a session for this chat
            session = ChatSession(
                chat_id=chat_id,
                title=(
                    chat_messages[0].content[:50] + "..." if chat_messages else "Chat"
                ),
                created_at=time.time(),
                updated_at=time.time(),
                message_count=total_messages,
            )

            # Run optimization
            optimized_sessions, optimized_messages = history_optimizer.optimize_history(
                [session], opt_messages, force=force
            )

            # Update Blender properties with optimized messages
            if len(optimized_messages) < total_messages:
                # Remove old messages and add optimized ones
                messages_to_remove = []
                for i, msg in enumerate(all_messages):
                    if msg.chat_id == chat_id:
                        messages_to_remove.append(i)

                # Remove in reverse order to maintain indices
                for i in reversed(messages_to_remove):
                    all_messages.remove(i)

                # Add optimized messages back
                for opt_msg in optimized_messages:
                    new_msg = all_messages.add()
                    new_msg.chat_id = opt_msg.chat_id
                    new_msg.role = opt_msg.role
                    new_msg.content = opt_msg.content
                    new_msg.timestamp = datetime.fromtimestamp(
                        opt_msg.timestamp
                    ).isoformat()
                    new_msg.message_id = opt_msg.message_id

                    # Restore metadata if compressed
                    if opt_msg.metadata.get("has_image"):
                        # Image data was compressed, mark it
                        new_msg.content = opt_msg.content + "\n[Image data compressed]"

                pruned_count = total_messages - len(optimized_messages)
                logger.info(
                    f"History optimization complete for chat {chat_id}: {total_messages} -> {len(optimized_messages)} messages (pruned {pruned_count})"
                )

                # Get optimization stats
                stats = history_optimizer.get_optimization_stats()
                stats["optimized"] = True
                stats["pruned_count"] = pruned_count
                stats["message_count"] = len(optimized_messages)
                self._persist(context)
                return stats
            else:
                logger.debug(
                    f"No optimization needed for chat {chat_id} - all messages retained"
                )
                return {
                    "optimized": False,
                    "reason": "no_optimization_needed",
                    "message_count": total_messages,
                }

        except Exception as e:
            logger.error(f"Failed to optimize chat history: {str(e)}")
            import traceback

            logger.error(traceback.format_exc())
            return {"optimized": False, "reason": "error", "error": str(e)}

    def get_optimization_stats(self) -> Dict[str, Any]:
        """Get history optimization statistics."""
        try:
            return history_optimizer.get_optimization_stats()
        except Exception as e:
            logger.error(f"Failed to get optimization stats: {str(e)}")
            return {}

    def cleanup_old_chats(self, context, max_age_days: int = 30) -> int:
        """
        Archive and remove old chats that haven't been accessed.

        Args:
            context: Blender context
            max_age_days: Maximum age in days before archiving

        Returns:
            Number of chats archived
        """
        try:
            all_chats = self.get_all_chats(context)
            current_time = time.time()
            threshold_time = current_time - (max_age_days * 24 * 60 * 60)

            archived_count = 0
            chat_messages = context.scene.kiln_chat_messages

            for chat in all_chats:
                # Parse the last message time
                try:
                    last_time = datetime.fromisoformat(
                        chat["last_message_time"]
                    ).timestamp()
                except:
                    continue

                if last_time < threshold_time and chat["message_count"] > 0:
                    chat_id = chat["chat_id"]

                    # Archive the chat data
                    messages_to_archive = []
                    for msg in chat_messages:
                        if msg.chat_id == chat_id:
                            messages_to_archive.append(
                                {
                                    "role": msg.role,
                                    "content": msg.content,
                                    "timestamp": msg.timestamp,
                                    "message_id": msg.message_id,
                                }
                            )

                    # Save to archive file
                    try:
                        import bpy

                        archive_dir = (
                            Path(bpy.utils.user_resource("CONFIG"))
                            / "kiln"
                            / "archives"
                        )
                        archive_dir.mkdir(parents=True, exist_ok=True)

                        archive_file = (
                            archive_dir / f"chat_{chat_id}_{int(current_time)}.json"
                        )
                        with open(archive_file, "w", encoding="utf-8") as f:
                            json.dump(
                                {
                                    "chat_id": chat_id,
                                    "title": chat["title"],
                                    "archived_at": current_time,
                                    "message_count": len(messages_to_archive),
                                    "messages": messages_to_archive,
                                },
                                f,
                                indent=2,
                            )

                        logger.info(
                            f"Archived old chat {chat_id} with {len(messages_to_archive)} messages to {archive_file}"
                        )

                        # Remove from current messages
                        messages_to_remove = []
                        for i, msg in enumerate(chat_messages):
                            if msg.chat_id == chat_id:
                                messages_to_remove.append(i)

                        for i in reversed(messages_to_remove):
                            chat_messages.remove(i)

                        archived_count += 1
                    except Exception as e:
                        logger.error(f"Failed to archive chat {chat_id}: {str(e)}")

            if archived_count > 0:
                logger.info(f"Archived {archived_count} old chats")
                self._persist(context)

            return archived_count

        except Exception as e:
            logger.error(f"Failed to cleanup old chats: {str(e)}")
            return 0


history_manager = HistoryManager()
