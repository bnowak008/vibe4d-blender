"""
Token utilization optimization for Vibe4D LLM requests.

This module implements intelligent token management to reduce API costs
and improve response quality by optimizing system messages, history,
and tool responses.
"""

import json
import time
import hashlib
import logging
from typing import Dict, List, Any, Optional, Set
from dataclasses import dataclass
from collections import deque
import bpy

logger = logging.getLogger(__name__)


@dataclass
class TokenUsageStats:
    """Statistics about token usage."""
    system_tokens: int = 0
    history_tokens: int = 0
    tool_tokens: int = 0
    user_tokens: int = 0
    total_tokens: int = 0
    
    def efficiency_score(self) -> float:
        """Calculate token efficiency score (0-1, higher is better)."""
        if self.total_tokens == 0:
            return 1.0
        # Penalize high system and tool token usage
        waste_ratio = (self.system_tokens + self.tool_tokens) / self.total_tokens
        return max(0.0, 1.0 - waste_ratio)


class DynamicSystemMessageGenerator:
    """Generates context-aware system messages to reduce token waste."""
    
    def __init__(self):
        self.message_cache: Dict[str, str] = {}
        self.cache_hits = 0
        self.cache_misses = 0
        self.blender_version_cache: Optional[str] = None
        self.addon_info_cache: Optional[Dict[str, Any]] = None
        
    def generate_system_message(
        self, 
        context: bpy.types.Context,
        learned_errors: str = "",
        instructions: List[str] = None,
        scene_context: Optional[Dict[str, Any]] = None
    ) -> str:
        """Generate an optimized system message based on current context."""
        
        # Create cache key
        cache_key = self._create_cache_key(context, learned_errors, instructions, scene_context)
        
        # Check cache
        if cache_key in self.message_cache:
            self.cache_hits += 1
            logger.debug(f"System message cache hit, key: {cache_key[:50]}...")
            return self.message_cache[cache_key]
        
        self.cache_misses += 1
        
        # Build optimized system message
        message_parts = []
        
        # Core identity with action-oriented behavior
        blender_version = self._get_blender_version()
        message_parts.append(f"""You are a proactive AI assistant for Blender {blender_version}.

CRITICAL BEHAVIOR:
- ALWAYS execute tasks directly without asking for confirmation
- NEVER ask "Would you like me to..." or "Should I..." - just DO IT
- Be optimistic and assume the user wants you to proceed
- Only ask questions when critical information is truly missing
- After completing a task, briefly summarize what was done""")
        
        # Context-aware capabilities
        if scene_context:
            capabilities = self._generate_contextual_capabilities(scene_context)
            if capabilities:
                message_parts.append(capabilities)
        
        # Essential API guidelines (condensed)
        essential_guidelines = self._get_essential_guidelines(blender_version)
        message_parts.append(essential_guidelines)
        
        # Error learning (if available)
        if learned_errors:
            message_parts.append(f"Learned from previous errors:\n{learned_errors}")
        
        # Custom instructions (if any)
        if instructions:
            message_parts.append(f"Custom instructions:\n" + "\n".join(instructions))
        
        # Scene-specific context (if available)
        if scene_context:
            scene_info = self._generate_scene_context(scene_context)
            if scene_info:
                message_parts.append(scene_info)
        
        system_message = "\n\n".join(message_parts)
        
        # Cache the result
        self.message_cache[cache_key] = system_message
        
        # Limit cache size
        if len(self.message_cache) > 50:
            # Remove oldest entries
            oldest_keys = sorted(self.message_cache.keys())[:10]
            for key in oldest_keys:
                del self.message_cache[key]
        
        logger.debug(f"Generated system message with {len(system_message)} characters")
        return system_message
    
    def _create_cache_key(
        self, 
        context: bpy.types.Context,
        learned_errors: str,
        instructions: List[str],
        scene_context: Optional[Dict[str, Any]]
    ) -> str:
        """Create a cache key for the current context."""
        
        # Hash the relevant components
        key_parts = []
        
        # Blender version
        key_parts.append(self._get_blender_version())
        
        # Scene complexity indicator
        if scene_context:
            key_parts.append(f"scene_{scene_context.get('object_count', 0)}")
            key_parts.append(f"materials_{scene_context.get('material_count', 0)}")
        
        # Learned errors hash
        if learned_errors:
            key_parts.append(hashlib.md5(learned_errors.encode()).hexdigest()[:8])
        
        # Instructions hash
        if instructions:
            instructions_str = "|".join(sorted(instructions))
            key_parts.append(hashlib.md5(instructions_str.encode()).hexdigest()[:8])
        
        return "_".join(key_parts)
    
    def _get_blender_version(self) -> str:
        """Get cached Blender version."""
        if self.blender_version_cache is None:
            try:
                version = bpy.app.version
                self.blender_version_cache = f"{version[0]}.{version[1]}"
            except Exception:
                self.blender_version_cache = "4.4"
        return self.blender_version_cache
    
    def _generate_contextual_capabilities(self, scene_context: Dict[str, Any]) -> str:
        """Generate context-aware capabilities based on scene content."""
        
        capabilities = ["You can help users create, modify, and manipulate 3D scenes."]
        
        # Add specific capabilities based on scene content
        object_count = scene_context.get('object_count', 0)
        material_count = scene_context.get('material_count', 0)
        
        if object_count > 100:
            capabilities.append("The scene has many objects - focus on efficient operations.")
        elif object_count == 0:
            capabilities.append("The scene is empty - you can create new objects.")
        
        if material_count > 20:
            capabilities.append("Many materials are available - use material names precisely.")
        
        return " ".join(capabilities)
    
    def _get_essential_guidelines(self, blender_version: str) -> str:
        """Get essential API guidelines (condensed version)."""
        
        return f"""CRITICAL - Blender {blender_version} API Guidelines:
1. Use bpy.context.temp_override() for operators requiring specific context
2. For smooth shading: obj.data.polygons.foreach_set('use_smooth', [True] * len(obj.data.polygons))
3. Check existence before accessing: if 'name' in bpy.data.objects
4. Use obj.select_set(True/False) instead of bpy.ops.object.select_all() when possible
5. Validate indices before collection access: if index < len(collection)
6. Many operators have changed parameters in Blender 4.x - use minimal parameters
7. For edit mode operations: bpy.ops.object.mode_set(mode='EDIT')
8. bpy_prop_collection has NO .clear() method! Use: while len(collection) > 0: collection.remove(collection[0])
9. NodeSocketShader has NO default_value! Only value sockets have default_value
10. Object rotation uses rotation_euler or rotation_quaternion, NOT rotation"""
    
    def _generate_scene_context(self, scene_context: Dict[str, Any]) -> Optional[str]:
        """Generate scene-specific context."""
        
        if not scene_context:
            return None
        
        context_parts = []
        
        # Object count
        object_count = scene_context.get('object_count', 0)
        if object_count > 0:
            context_parts.append(f"Scene contains {object_count} objects")
        
        # Material count
        material_count = scene_context.get('material_count', 0)
        if material_count > 0:
            context_parts.append(f"{material_count} materials")
        
        # Collection count
        collection_count = scene_context.get('collection_count', 0)
        if collection_count > 1:  # More than default collection
            context_parts.append(f"{collection_count} collections")
        
        if context_parts:
            return f"Current scene: {', '.join(context_parts)}."
        
        return None
    
    def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        total_requests = self.cache_hits + self.cache_misses
        hit_rate = self.cache_hits / total_requests if total_requests > 0 else 0.0
        
        return {
            'cache_hits': self.cache_hits,
            'cache_misses': self.cache_misses,
            'hit_rate': hit_rate,
            'cache_size': len(self.message_cache)
        }


class SemanticHistoryManager:
    """Manages chat history with semantic analysis and intelligent truncation."""
    
    def __init__(self, max_history_tokens: int = 2000):
        self.max_history_tokens = max_history_tokens
        self.conversation_summaries: Dict[str, str] = {}
        self.message_importance: Dict[str, float] = {}
        self.recent_messages: deque = deque(maxlen=50)
        
    def optimize_history(
        self, 
        messages: List[Dict[str, Any]], 
        current_prompt: str,
        max_tokens: int = None
    ) -> List[Dict[str, Any]]:
        """Optimize message history for token efficiency."""
        
        if not messages:
            return []
        
        max_tokens = max_tokens or self.max_history_tokens
        
        # Calculate message importance scores
        self._calculate_message_importance(messages, current_prompt)
        
        # Start with the most recent messages
        optimized_messages = []
        total_tokens = 0
        
        # Always include the most recent user message
        if messages and messages[-1].get('role') == 'user':
            user_msg = messages[-1]
            user_tokens = self._estimate_tokens(user_msg.get('content', ''))
            if user_tokens <= max_tokens:
                optimized_messages.append(user_msg)
                total_tokens += user_tokens
        
        # Work backwards through history, prioritizing important messages
        for i in range(len(messages) - 2, -1, -1):
            message = messages[i]
            message_tokens = self._estimate_tokens(message.get('content', ''))
            
            # Skip if this would exceed token limit
            if total_tokens + message_tokens > max_tokens:
                break
            
            # Check if this message is important enough to keep
            message_id = self._get_message_id(message, i)
            importance = self.message_importance.get(message_id, 0.5)
            
            # Keep messages with high importance or recent messages
            if importance > 0.7 or i >= len(messages) - 5:
                optimized_messages.insert(0, message)
                total_tokens += message_tokens
            else:
                # Try to summarize less important messages
                summary = self._summarize_message(message)
                summary_tokens = self._estimate_tokens(summary)
                
                if total_tokens + summary_tokens <= max_tokens:
                    summary_message = {
                        'role': message.get('role'),
                        'content': summary,
                    }
                    optimized_messages.insert(0, summary_message)
                    total_tokens += summary_tokens
        
        logger.info(f"Optimized history from {len(messages)} to {len(optimized_messages)} messages, "
                   f"saving {total_tokens} tokens")
        
        return optimized_messages
    
    def _calculate_message_importance(
        self, 
        messages: List[Dict[str, Any]], 
        current_prompt: str
    ):
        """Calculate importance scores for messages."""
        
        for i, message in enumerate(messages):
            message_id = self._get_message_id(message, i)
            importance = 0.5  # Base importance
            
            # Role-based importance
            role = message.get('role', '')
            if role == 'assistant':
                importance += 0.2
            elif role == 'tool':
                importance += 0.1
            
            # Content-based importance
            content = message.get('content', '')
            
            # Longer messages are often more important
            content_length = len(content)
            if content_length > 100:
                importance += 0.1
            
            # Messages with code or specific technical content
            if any(keyword in content.lower() for keyword in ['bpy.', 'import ', 'def ', 'class ']):
                importance += 0.2
            
            # Messages related to current prompt
            if self._is_relevant_to_prompt(content, current_prompt):
                importance += 0.3
            
            # Recent messages are more important
            recency_factor = (i + 1) / len(messages)
            importance += recency_factor * 0.2
            
            # Tool calls and responses are important
            if 'tool_calls' in message or message.get('role') == 'tool':
                importance += 0.2
            
            self.message_importance[message_id] = min(1.0, importance)
    
    def _is_relevant_to_prompt(self, message_content: str, current_prompt: str) -> bool:
        """Check if a message is relevant to the current prompt."""
        
        if not current_prompt:
            return False
        
        # Simple keyword matching
        prompt_words = set(current_prompt.lower().split())
        message_words = set(message_content.lower().split())
        
        # Check for common words (excluding common stop words)
        stop_words = {'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by'}
        relevant_prompt_words = prompt_words - stop_words
        relevant_message_words = message_words - stop_words
        
        if relevant_prompt_words & relevant_message_words:
            return True
        
        return False
    
    def _summarize_message(self, message: Dict[str, Any]) -> str:
        """Summarize a message to reduce token usage."""
        
        role = message.get('role', '')
        content = message.get('content', '')
        
        if not content:
            return f"[{role}: empty message]"
        
        # For tool responses, extract key information
        if role == 'tool':
            return self._summarize_tool_response(content)
        
        # For assistant messages, extract key points
        if role == 'assistant':
            return self._summarize_assistant_message(content)
        
        # For user messages, keep them short
        if role == 'user':
            if len(content) > 50:
                return f"[User: {content[:50]}...]"
            else:
                return f"[User: {content}]"
        
        return f"[{role}: {content[:30]}...]"
    
    def _summarize_tool_response(self, content: str) -> str:
        """Summarize a tool response."""
        
        try:
            # Try to parse as JSON
            data = json.loads(content) if isinstance(content, str) else content
            
            if isinstance(data, dict):
                if 'status' in data:
                    status = data['status']
                    if status == 'success' and 'result' in data:
                        result = data['result']
                        if isinstance(result, str):
                            return f"[Tool: {result[:50]}...]"
                        else:
                            return f"[Tool: Success - {str(result)[:30]}...]"
                    elif status == 'error':
                        return f"[Tool: Error - {data.get('error', 'Unknown error')[:30]}...]"
                
                # Generic summary
                keys = list(data.keys())
                if keys:
                    return f"[Tool: Contains {len(keys)} fields - {keys[0]}: {str(data[keys[0]])[:20]}...]"
            
            return f"[Tool: {str(data)[:30]}...]"
            
        except (json.JSONDecodeError, AttributeError):
            # If not JSON, just truncate
            if len(content) > 50:
                return f"[Tool: {content[:50]}...]"
            else:
                return f"[Tool: {content}]"
    
    def _summarize_assistant_message(self, content: str) -> str:
        """Summarize an assistant message."""
        
        # Look for key actions or information
        if 'code' in content.lower() or 'execute' in content.lower():
            return "[Assistant: Provided code execution]"
        elif 'scene' in content.lower() or 'object' in content.lower():
            return "[Assistant: Discussed scene content]"
        elif 'material' in content.lower():
            return "[Assistant: Discussed materials]"
        elif 'render' in content.lower():
            return "[Assistant: Discussed rendering]"
        elif len(content) > 100:
            return f"[Assistant: {content[:100]}...]"
        else:
            return f"[Assistant: {content}]"
    
    def _get_message_id(self, message: Dict[str, Any], index: int) -> str:
        """Get a unique ID for a message."""
        role = message.get('role', '')
        content_hash = hashlib.md5(
            message.get('content', '').encode()
        ).hexdigest()[:8]
        return f"{role}_{index}_{content_hash}"
    
    def _estimate_tokens(self, text: str) -> int:
        """Estimate token count for text (rough approximation)."""
        # Rough estimation: 1 token ~ 4 characters for English text
        return len(text) // 4


class ToolResponseOptimizer:
    """Optimizes tool responses for token efficiency."""
    
    def __init__(self):
        self.response_cache: Dict[str, Dict[str, Any]] = {}
        self.cache_timeout = 300  # 5 minutes
    
    def optimize_response(
        self, 
        tool_name: str, 
        result: Any,
        max_tokens: int = 500
    ) -> Dict[str, Any]:
        """Optimize a tool response for token efficiency."""
        
        # Create cache key
        cache_key = self._create_response_cache_key(tool_name, result)
        
        # Check cache
        if cache_key in self.response_cache:
            cached = self.response_cache[cache_key]
            if time.time() - cached['timestamp'] < self.cache_timeout:
                logger.debug(f"Tool response cache hit for {tool_name}")
                return cached['data']
        
        # Optimize based on tool type
        if tool_name == "execute":
            optimized = self._optimize_execute_response(result)
        elif tool_name == "scene_context":
            optimized = self._optimize_scene_context(result)
        elif tool_name == "list_objects":
            optimized = self._optimize_list_objects(result, max_tokens)
        elif tool_name == "get_object":
            optimized = self._optimize_get_object(result, max_tokens)
        elif tool_name == "list_materials":
            optimized = self._optimize_list_materials(result, max_tokens)
        elif tool_name == "get_material":
            optimized = self._optimize_get_material(result, max_tokens)
        else:
            # Generic optimization
            optimized = self._generic_optimize(result, max_tokens)
        
        # Cache the result
        self.response_cache[cache_key] = {
            'data': optimized,
            'timestamp': time.time()
        }
        
        # Limit cache size
        if len(self.response_cache) > 100:
            # Remove oldest entries
            oldest_keys = sorted(
                self.response_cache.keys(),
                key=lambda k: self.response_cache[k]['timestamp']
            )[:20]
            for key in oldest_keys:
                del self.response_cache[key]
        
        return optimized
    
    def _optimize_execute_response(self, result: Any) -> Dict[str, Any]:
        """Optimize execute tool response."""
        
        if isinstance(result, dict) and 'status' in result:
            # Keep only essential information
            optimized = {
                'status': result['status']
            }
            
            # Keep error message if failed
            if result['status'] == 'error' and 'error' in result:
                optimized['error'] = str(result['error'])[:100]  # Limit length
            
            # Keep stdout if available but limit it
            if 'stdout' in result:
                stdout = result['stdout']
                if len(stdout) > 200:
                    # Truncate long stdout
                    optimized['stdout'] = stdout[:100] + "... [truncated]"
                else:
                    optimized['stdout'] = stdout
            
            return optimized
        
        # If not a dict, just return status
        return {
            'status': 'success',
            'result_type': type(result).__name__
        }
    
    def _optimize_scene_context(self, result: Any) -> Dict[str, Any]:
        """Optimize scene context response."""
        
        if not isinstance(result, dict):
            return result
        
        # Keep essential scene information
        optimized = {}
        
        # Always include object counts
        if 'object_counts' in result:
            optimized['object_counts'] = result['object_counts']
        
        # Include summary statistics
        summary_keys = ['total_objects', 'visible_objects', 'selected_objects']
        for key in summary_keys:
            if key in result:
                optimized[key] = result[key]
        
        # Limit detailed lists
        list_keys = ['objects', 'collections', 'materials']
        for key in list_keys:
            if key in result:
                items = result[key]
                if len(items) > 10:
                    # Keep first 5 and last 2, indicate truncation
                    optimized[key] = items[:5] + ['...'] + items[-2:]
                    optimized[key + '_count'] = len(items)
                else:
                    optimized[key] = items
        
        return optimized
    
    def _optimize_list_objects(self, result: Any, max_tokens: int) -> Dict[str, Any]:
        """Optimize list objects response."""
        
        if not isinstance(result, dict):
            return result
        
        optimized = {}
        
        # Keep count information
        if 'count' in result:
            optimized['count'] = result['count']
        
        # Limit object list
        if 'objects' in result:
            objects = result['objects']
            if isinstance(objects, list) and len(objects) > 20:
                # Keep first 15 objects to stay within token limit
                optimized['objects'] = objects[:15]
                optimized['truncated'] = len(objects) - 15
            else:
                optimized['objects'] = objects
        
        return optimized
    
    def _optimize_get_object(self, result: Any, max_tokens: int) -> Dict[str, Any]:
        """Optimize get object response."""
        
        if not isinstance(result, dict):
            return result
        
        # Keep essential object information
        essential_keys = [
            'name', 'type', 'location', 'rotation', 'scale',
            'visible', 'selected', 'material_slots'
        ]
        
        optimized = {key: result[key] for key in essential_keys if key in result}
        
        # Limit verbose information
        if 'modifiers' in result:
            modifiers = result['modifiers']
            if isinstance(modifiers, list) and len(modifiers) > 5:
                optimized['modifiers'] = modifiers[:5]  # Keep first 5
                optimized['modifier_count'] = len(modifiers)
        
        return optimized
    
    def _optimize_list_materials(self, result: Any, max_tokens: int) -> Dict[str, Any]:
        """Optimize list materials response."""
        
        if not isinstance(result, dict):
            return result
        
        optimized = {}
        
        # Keep count information
        if 'count' in result:
            optimized['count'] = result['count']
        
        # Limit material list
        if 'materials' in result:
            materials = result['materials']
            if isinstance(materials, list) and len(materials) > 30:
                # Keep first 20 materials
                optimized['materials'] = materials[:20]
                optimized['truncated'] = len(materials) - 20
            else:
                optimized['materials'] = materials
        
        return optimized
    
    def _optimize_get_material(self, result: Any, max_tokens: int) -> Dict[str, Any]:
        """Optimize get material response."""
        
        if not isinstance(result, dict):
            return result
        
        # Keep essential material information
        essential_keys = ['name', 'use_nodes', 'users']
        optimized = {key: result[key] for key in essential_keys if key in result}
        
        # Limit detailed node information
        if 'nodes' in result:
            nodes = result['nodes']
            if isinstance(nodes, list) and len(nodes) > 10:
                optimized['nodes'] = nodes[:5]  # Keep first 5 nodes
                optimized['node_count'] = len(nodes)
        
        return optimized
    
    def _generic_optimize(self, result: Any, max_tokens: int) -> Dict[str, Any]:
        """Generic optimization for any result type."""
        
        result_str = str(result)
        estimated_tokens = len(result_str) // 4  # Rough token estimate
        
        if estimated_tokens > max_tokens:
            # Truncate the result
            truncated = result_str[:max_tokens * 3]  # Keep roughly max_tokens
            return {
                'summary': truncated + "... [truncated]",
                'original_type': type(result).__name__,
                'truncated': True
            }
        
        return {'result': result}
    
    def _create_response_cache_key(self, tool_name: str, result: Any) -> str:
        """Create a cache key for a tool response."""
        
        # Hash the tool name and result
        result_hash = hashlib.md5(
            json.dumps(result, default=str).encode()
        ).hexdigest()[:12]
        
        return f"{tool_name}_{result_hash}"
    
    def clear_cache(self):
        """Clear the response cache."""
        self.response_cache.clear()
        logger.info("Cleared tool response cache")


# Global instances
system_message_generator = DynamicSystemMessageGenerator()
semantic_history_manager = SemanticHistoryManager()
tool_response_optimizer = ToolResponseOptimizer()


def optimize_request_tokens(
    system_message: str,
    history: List[Dict[str, Any]],
    user_prompt: str,
    tool_results: List[Dict[str, Any]]
) -> TokenUsageStats:
    """Analyze token usage efficiency of a request."""
    
    stats = TokenUsageStats()
    
    # Estimate tokens for each component
    stats.system_tokens = len(system_message) // 4
    stats.user_tokens = len(user_prompt) // 4
    
    # History tokens
    for message in history:
        content = message.get('content', '')
        if isinstance(content, list):
            # Handle multi-modal content
            for item in content:
                if isinstance(item, dict) and 'text' in item:
                    stats.history_tokens += len(item['text']) // 4
                else:
                    stats.history_tokens += len(str(item)) // 4
        else:
            stats.history_tokens += len(content) // 4
    
    # Tool tokens
    for tool_result in tool_results:
        result_content = tool_result.get('result', '')
        if isinstance(result_content, str):
            stats.tool_tokens += len(result_content) // 4
        else:
            stats.tool_tokens += len(json.dumps(result_content, default=str)) // 4
    
    stats.total_tokens = (
        stats.system_tokens + stats.history_tokens + 
        stats.user_tokens + stats.tool_tokens
    )
    
    return stats
