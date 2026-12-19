"""
Chat history management and optimization system for Kiln.

This module provides intelligent chat history pruning, archiving, and compression
to prevent unbounded growth and maintain optimal performance.
"""

import json
import time
import logging
import hashlib
from typing import Dict, List, Any, Optional, Set, Tuple
from dataclasses import dataclass, field
from collections import deque, defaultdict
from pathlib import Path
import bpy

logger = logging.getLogger(__name__)


@dataclass
class ChatMessage:
    """Represents a chat message with metadata."""

    message_id: str
    role: str  # 'user', 'assistant', 'tool', 'system'
    content: str
    timestamp: float
    chat_id: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    token_count: int = 0
    importance_score: float = 0.5

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "message_id": self.message_id,
            "role": self.role,
            "content": self.content,
            "timestamp": self.timestamp,
            "chat_id": self.chat_id,
            "metadata": self.metadata,
            "token_count": self.token_count,
            "importance_score": self.importance_score,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ChatMessage":
        """Create from dictionary."""
        return cls(**data)


@dataclass
class ChatSession:
    """Represents a chat session with messages."""

    chat_id: str
    title: str
    created_at: float
    updated_at: float
    message_count: int = 0
    total_tokens: int = 0
    is_archived: bool = False
    archived_at: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "chat_id": self.chat_id,
            "title": self.title,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "message_count": self.message_count,
            "total_tokens": self.total_tokens,
            "is_archived": self.is_archived,
            "archived_at": self.archived_at,
        }


class MessageCompressor:
    """Compresses messages to reduce storage size."""

    def __init__(self):
        self.compression_cache: Dict[str, str] = {}
        self.cache_hits = 0
        self.cache_misses = 0

    def compress_message(self, message: ChatMessage) -> ChatMessage:
        """Compress a message content."""

        # Create cache key
        cache_key = hashlib.md5(
            f"{message.role}:{message.content}".encode()
        ).hexdigest()

        # Check cache
        if cache_key in self.compression_cache:
            self.cache_hits += 1
            compressed_content = self.compression_cache[cache_key]
        else:
            self.cache_misses += 1
            compressed_content = self._compress_content(message.content, message.role)
            self.compression_cache[cache_key] = compressed_content

        # Create compressed message
        compressed_message = ChatMessage(
            message_id=message.message_id,
            role=message.role,
            content=compressed_content,
            timestamp=message.timestamp,
            chat_id=message.chat_id,
            metadata=message.metadata,
            token_count=message.token_count,
            importance_score=message.importance_score,
        )

        # Mark as compressed
        compressed_message.metadata["compressed"] = True
        compressed_message.metadata["original_length"] = len(message.content)

        return compressed_message

    def _compress_content(self, content: str, role: str) -> str:
        """Compress message content based on role and content type."""

        if not content:
            return content

        # Different compression strategies based on role
        if role == "tool":
            return self._compress_tool_response(content)
        elif role == "assistant":
            return self._compress_assistant_message(content)
        elif role == "user":
            return self._compress_user_message(content)
        else:
            return self._generic_compress(content)

    def _compress_tool_response(self, content: str) -> str:
        """Compress tool response content."""

        try:
            # Try to parse as JSON
            data = json.loads(content) if isinstance(content, str) else content

            if isinstance(data, dict):
                # Extract key information
                if "status" in data:
                    status = data["status"]
                    if status == "success" and "result" in data:
                        result = data["result"]
                        if isinstance(result, str):
                            # Truncate long results
                            if len(result) > 200:
                                return json.dumps(
                                    {
                                        "status": "success",
                                        "result": result[:100] + "... [truncated]",
                                    }
                                )
                            else:
                                return json.dumps(
                                    {"status": "success", "result": result}
                                )
                    elif status == "error" and "error" in data:
                        error = data["error"]
                        return json.dumps(
                            {"status": "error", "error": str(error)[:100]}
                        )

                # For complex data, keep only essential keys
                essential_keys = ["status", "result", "error", "count"]
                compressed_data = {k: v for k, v in data.items() if k in essential_keys}
                return json.dumps(compressed_data)

            return content  # Return original if not compressible

        except (json.JSONDecodeError, Exception):
            # If not JSON, just truncate if too long
            if len(content) > 200:
                return content[:100] + "... [truncated]"
            return content

    def _compress_assistant_message(self, content: str) -> str:
        """Compress assistant message content."""

        # Remove excessive whitespace
        content = " ".join(content.split())

        # Truncate very long messages
        if len(content) > 500:
            # Try to find a good truncation point
            truncation_point = content.rfind(".", 400, 500)
            if truncation_point == -1:
                truncation_point = content.rfind("\n", 400, 500)
            if truncation_point == -1:
                truncation_point = 450

            content = content[: truncation_point + 1] + "... [message truncated]"

        return content

    def _compress_user_message(self, content: str) -> str:
        """Compress user message content."""

        # User messages are usually important, so minimal compression
        content = " ".join(content.split())  # Remove excessive whitespace

        if len(content) > 300:
            return content[:250] + "... [truncated]"

        return content

    def _generic_compress(self, content: str) -> str:
        """Generic content compression."""

        if len(content) > 200:
            return content[:150] + "... [truncated]"
        return content

    def get_compression_stats(self) -> Dict[str, Any]:
        """Get compression statistics."""
        total_requests = self.cache_hits + self.cache_misses
        hit_rate = self.cache_hits / total_requests if total_requests > 0 else 0.0

        return {
            "cache_hits": self.cache_hits,
            "cache_misses": self.cache_misses,
            "hit_rate": hit_rate,
            "cache_size": len(self.compression_cache),
        }


class HistoryPruner:
    """Intelligently prunes chat history to maintain optimal size."""

    def __init__(
        self, max_messages_per_chat: int = 1000, max_total_messages: int = 10000
    ):
        self.max_messages_per_chat = max_messages_per_chat
        self.max_total_messages = max_total_messages
        self.pruning_stats = defaultdict(int)

    def prune_chat_history(
        self, messages: List[ChatMessage], chat_id: str
    ) -> List[ChatMessage]:
        """Prune messages for a specific chat."""

        if len(messages) <= self.max_messages_per_chat:
            return messages

        logger.info(
            f"Pruning chat {chat_id}: {len(messages)} -> {self.max_messages_per_chat} messages"
        )

        # Sort by importance and recency
        scored_messages = []
        for i, message in enumerate(messages):
            score = self._calculate_message_score(message, i, len(messages))
            scored_messages.append((score, i, message))

        # Sort by score (descending)
        scored_messages.sort(key=lambda x: x[0], reverse=True)

        # Keep top messages
        kept_messages = scored_messages[: self.max_messages_per_chat]
        kept_messages.sort(key=lambda x: x[1])  # Restore original order

        pruned_count = len(messages) - len(kept_messages)
        self.pruning_stats["chat_pruned"] += pruned_count

        logger.info(f"Pruned {pruned_count} messages from chat {chat_id}")
        return [msg for _, _, msg in kept_messages]

    def prune_global_history(
        self, all_messages: List[ChatMessage]
    ) -> List[ChatMessage]:
        """Prune messages across all chats."""

        if len(all_messages) <= self.max_total_messages:
            return all_messages

        logger.info(
            f"Pruning global history: {len(all_messages)} -> {self.max_total_messages} messages"
        )

        # Group by chat
        chat_messages = defaultdict(list)
        for message in all_messages:
            chat_messages[message.chat_id].append(message)

        # Calculate target size per chat (weighted by activity)
        total_messages = len(all_messages)
        target_sizes = {}

        for chat_id, messages in chat_messages.items():
            chat_ratio = len(messages) / total_messages
            target_size = max(
                10, int(self.max_total_messages * chat_ratio)
            )  # Minimum 10 messages per chat
            target_sizes[chat_id] = min(target_size, len(messages))

        # Prune each chat
        pruned_messages = []
        for chat_id, messages in chat_messages.items():
            target_size = target_sizes[chat_id]
            if len(messages) > target_size:
                pruned = self.prune_chat_history(messages, chat_id)
                pruned_messages.extend(pruned)
            else:
                pruned_messages.extend(messages)

        # Final global pruning if still over limit
        if len(pruned_messages) > self.max_total_messages:
            # Sort by importance and recency across all chats
            scored_messages = []
            for i, message in enumerate(pruned_messages):
                score = self._calculate_message_score(message, i, len(pruned_messages))
                scored_messages.append((score, i, message))

            scored_messages.sort(key=lambda x: x[0], reverse=True)
            kept_messages = scored_messages[: self.max_total_messages]
            kept_messages.sort(key=lambda x: x[1])
            pruned_messages = [msg for _, _, msg in kept_messages]

        pruned_count = len(all_messages) - len(pruned_messages)
        self.pruning_stats["global_pruned"] += pruned_count

        logger.info(f"Pruned {pruned_count} messages from global history")
        return pruned_messages

    def _calculate_message_score(
        self, message: ChatMessage, index: int, total: int
    ) -> float:
        """Calculate importance score for a message."""

        base_score = message.importance_score

        # Recency bonus (more recent = higher score)
        recency_factor = (index + 1) / total
        recency_bonus = recency_factor * 0.3

        # Role-based scoring
        role_bonus = 0.0
        if message.role == "user":
            role_bonus = 0.2  # User messages are important
        elif message.role == "assistant":
            role_bonus = 0.15
        elif message.role == "tool":
            role_bonus = 0.1

        # Content-based scoring
        content_bonus = 0.0
        content = message.content.lower()

        # Technical content is more important
        if any(
            keyword in content
            for keyword in ["bpy.", "import ", "def ", "class ", "execute"]
        ):
            content_bonus += 0.2

        # Error messages are important
        if any(keyword in content for keyword in ["error", "failed", "exception"]):
            content_bonus += 0.15

        # Longer messages might be more important (but cap the bonus)
        if len(content) > 100:
            content_bonus += min(0.1, len(content) / 1000)

        # Token count bonus (messages with more tokens are often more substantial)
        if message.token_count > 50:
            token_bonus = min(0.1, message.token_count / 500)
        else:
            token_bonus = 0.0

        total_score = (
            base_score + recency_bonus + role_bonus + content_bonus + token_bonus
        )
        return min(1.0, total_score)  # Cap at 1.0

    def get_pruning_stats(self) -> Dict[str, int]:
        """Get pruning statistics."""
        return dict(self.pruning_stats)


class HistoryArchiver:
    """Archives old chat history to reduce active memory usage."""

    def __init__(
        self, archive_threshold_days: int = 30, archive_path: Optional[Path] = None
    ):
        self.archive_threshold_days = archive_threshold_days
        self.archive_path = (
            archive_path
            or Path(bpy.utils.user_resource("CONFIG")) / "kiln" / "archives"
        )
        self.archive_path.mkdir(parents=True, exist_ok=True)
        self.archiving_stats = defaultdict(int)

    def archive_old_chats(
        self, chat_sessions: List[ChatSession], messages: List[ChatMessage]
    ) -> Tuple[List[ChatSession], List[ChatMessage]]:
        """Archive chats that haven't been updated recently."""

        current_time = time.time()
        threshold_time = current_time - (self.archive_threshold_days * 24 * 60 * 60)

        active_sessions = []
        archived_sessions = []

        for session in chat_sessions:
            if session.updated_at < threshold_time and not session.is_archived:
                archived_sessions.append(session)
            else:
                active_sessions.append(session)

        if not archived_sessions:
            return chat_sessions, messages

        logger.info(f"Archiving {len(archived_sessions)} old chat sessions")

        # Archive each session
        for session in archived_sessions:
            session_messages = [
                msg for msg in messages if msg.chat_id == session.chat_id
            ]
            success = self._archive_chat_session(session, session_messages)

            if success:
                session.is_archived = True
                session.archived_at = current_time
                self.archiving_stats["sessions_archived"] += 1
                logger.info(f"Archived chat session: {session.chat_id}")
            else:
                logger.error(f"Failed to archive chat session: {session.chat_id}")

        # Filter messages to keep only active chats
        active_chat_ids = {session.chat_id for session in active_sessions}
        active_messages = [msg for msg in messages if msg.chat_id in active_chat_ids]

        archived_message_count = len(messages) - len(active_messages)
        self.archiving_stats["messages_archived"] += archived_message_count

        logger.info(
            f"Archived {archived_message_count} messages from {len(archived_sessions)} sessions"
        )
        return active_sessions, active_messages

    def _archive_chat_session(
        self, session: ChatSession, messages: List[ChatMessage]
    ) -> bool:
        """Archive a single chat session."""

        try:
            archive_data = {
                "session": session.to_dict(),
                "messages": [msg.to_dict() for msg in messages],
                "archived_at": time.time(),
                "archive_version": "1.0",
            }

            # Create archive filename
            archive_filename = f"chat_{session.chat_id}_{int(time.time())}.json"
            archive_file = self.archive_path / archive_filename

            # Write archive
            with open(archive_file, "w", encoding="utf-8") as f:
                json.dump(archive_data, f, indent=2, ensure_ascii=False)

            logger.info(f"Archived chat session to: {archive_file}")
            return True

        except Exception as e:
            logger.error(f"Error archiving chat session {session.chat_id}: {e}")
            return False

    def restore_archived_chat(
        self, chat_id: str
    ) -> Optional[Tuple[ChatSession, List[ChatMessage]]]:
        """Restore an archived chat session."""

        try:
            # Find archive file
            archive_files = list(self.archive_path.glob(f"chat_{chat_id}_*.json"))

            if not archive_files:
                logger.warning(f"No archive found for chat: {chat_id}")
                return None

            # Use most recent archive
            archive_file = max(archive_files, key=lambda f: f.stat().st_mtime)

            # Load archive
            with open(archive_file, "r", encoding="utf-8") as f:
                archive_data = json.load(f)

            # Restore session
            session_data = archive_data["session"]
            session = ChatSession(**session_data)
            session.is_archived = False
            session.archived_at = None

            # Restore messages
            messages = []
            for msg_data in archive_data["messages"]:
                messages.append(ChatMessage.from_dict(msg_data))

            logger.info(f"Restored archived chat: {chat_id} ({len(messages)} messages)")
            self.archiving_stats["sessions_restored"] += 1

            return session, messages

        except Exception as e:
            logger.error(f"Error restoring archived chat {chat_id}: {e}")
            return None

    def cleanup_old_archives(self, max_age_days: int = 90):
        """Clean up very old archive files."""

        current_time = time.time()
        max_age_seconds = max_age_days * 24 * 60 * 60

        try:
            archive_files = list(self.archive_path.glob("chat_*.json"))
            deleted_count = 0

            for archive_file in archive_files:
                file_age = current_time - archive_file.stat().st_mtime

                if file_age > max_age_seconds:
                    archive_file.unlink()
                    deleted_count += 1
                    logger.debug(f"Deleted old archive: {archive_file}")

            self.archiving_stats["old_archives_deleted"] += deleted_count
            logger.info(f"Cleaned up {deleted_count} old archive files")

        except Exception as e:
            logger.error(f"Error cleaning up old archives: {e}")

    def get_archiving_stats(self) -> Dict[str, int]:
        """Get archiving statistics."""
        return dict(self.archiving_stats)


class HistoryOptimizer:
    """Main history optimization manager."""

    def __init__(
        self,
        max_messages_per_chat: int = 1000,
        max_total_messages: int = 10000,
        archive_threshold_days: int = 30,
        enable_compression: bool = True,
        enable_pruning: bool = True,
        enable_archiving: bool = True,
    ):
        self.compressor = MessageCompressor() if enable_compression else None
        self.pruner = (
            HistoryPruner(max_messages_per_chat, max_total_messages)
            if enable_pruning
            else None
        )
        self.archiver = (
            HistoryArchiver(archive_threshold_days) if enable_archiving else None
        )

        self.optimization_stats = defaultdict(int)
        self.last_optimization_time = 0
        self.optimization_interval = 3600  # Optimize every hour

    def optimize_history(
        self,
        chat_sessions: List[ChatSession],
        messages: List[ChatMessage],
        force: bool = False,
    ) -> Tuple[List[ChatSession], List[ChatMessage]]:
        """Optimize chat history with all available methods."""

        current_time = time.time()

        # Check if optimization is needed
        if (
            not force
            and (current_time - self.last_optimization_time)
            < self.optimization_interval
        ):
            return chat_sessions, messages

        logger.info("Starting history optimization")
        original_counts = len(chat_sessions), len(messages)

        # Step 1: Archive old chats
        if self.archiver:
            chat_sessions, messages = self.archiver.archive_old_chats(
                chat_sessions, messages
            )
            self.optimization_stats["archived_sessions"] += original_counts[0] - len(
                chat_sessions
            )

        # Step 2: Prune messages
        if self.pruner:
            # Prune per-chat first
            optimized_sessions = []
            optimized_messages = []

            for session in chat_sessions:
                session_messages = [
                    msg for msg in messages if msg.chat_id == session.chat_id
                ]
                pruned_messages = self.pruner.prune_chat_history(
                    session_messages, session.chat_id
                )
                optimized_messages.extend(pruned_messages)
                optimized_sessions.append(session)

            # Then prune globally if needed
            if len(optimized_messages) > self.pruner.max_total_messages:
                optimized_messages = self.pruner.prune_global_history(
                    optimized_messages
                )

            chat_sessions = optimized_sessions
            messages = optimized_messages

            self.optimization_stats["pruned_messages"] += original_counts[1] - len(
                messages
            )

        # Step 3: Compress messages
        if self.compressor:
            compressed_messages = []
            for message in messages:
                compressed = self.compressor.compress_message(message)
                compressed_messages.append(compressed)
            messages = compressed_messages
            self.optimization_stats["compressed_messages"] += len(messages)

        # Clean up old archives
        if self.archiver:
            self.archiver.cleanup_old_archives()

        self.last_optimization_time = current_time
        self.optimization_stats["optimization_runs"] += 1

        logger.info(
            f"History optimization complete: {original_counts[0]}->{len(chat_sessions)} sessions, {original_counts[1]}->{len(messages)} messages"
        )
        return chat_sessions, messages

    def get_optimization_stats(self) -> Dict[str, Any]:
        """Get optimization statistics."""
        stats = dict(self.optimization_stats)

        if self.compressor:
            stats["compression"] = self.compressor.get_compression_stats()
        if self.pruner:
            stats["pruning"] = self.pruner.get_pruning_stats()
        if self.archiver:
            stats["archiving"] = self.archiver.get_archiving_stats()

        return stats

    def force_optimization(
        self, chat_sessions: List[ChatSession], messages: List[ChatMessage]
    ):
        """Force immediate history optimization."""
        return self.optimize_history(chat_sessions, messages, force=True)


# Global instance
history_optimizer = HistoryOptimizer()


def optimize_chat_history(
    chat_sessions: List[ChatSession], messages: List[ChatMessage], force: bool = False
) -> Tuple[List[ChatSession], List[ChatMessage]]:
    """Convenience function to optimize chat history."""
    return history_optimizer.optimize_history(chat_sessions, messages, force)


def get_history_optimization_stats() -> Dict[str, Any]:
    """Get history optimization statistics."""
    return history_optimizer.get_optimization_stats()
