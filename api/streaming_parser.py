"""
Optimized streaming parser for Server-Sent Events (SSE) with chunk-based processing.

This module provides high-performance parsing of SSE streams with features like:
- Chunk-based processing instead of line-by-line parsing
- Streaming JSON parsing for better performance
- Event batching to reduce processing overhead
- Buffering with backpressure handling
"""

import json
import re
from typing import Dict, Any, Callable, Optional, List, Generator
from collections import deque
from ..utils.logger import logger


class SSEEvent:
    """Represents a parsed SSE event."""
    
    def __init__(self, event_type: str = 'message', data: str = '', id: str = ''):
        self.event_type = event_type
        self.data = data
        self.id = id
        self.retry = None
        
    def is_comment(self) -> bool:
        """Check if this is a comment event."""
        return self.event_type == 'comment'
    
    def is_empty(self) -> bool:
        """Check if event has no data."""
        return not self.data
    
    def to_json(self) -> Dict[str, Any]:
        """Convert event to JSON if data is JSON-formatted."""
        if not self.data:
            return {}
        
        try:
            return json.loads(self.data)
        except (json.JSONDecodeError, ValueError):
            return {'raw_data': self.data}
    
    def __str__(self):
        return f"SSEEvent(type={self.event_type}, id={self.id}, data_length={len(self.data)})"


class ChunkProcessor:
    """Processes SSE chunks efficiently using buffer-based parsing."""
    
    def __init__(self, chunk_size: int = 8192):
        self.chunk_size = chunk_size
        self.buffer = bytearray()
        self.events = []
        self._event_pattern = re.compile(rb'data:\s*(.*?(?:\n|\r\n|\r))', re.MULTILINE | re.DOTALL)
        self._field_pattern = re.compile(rb'^(\w+):\s*(.*)$')
    
    def add_chunk(self, chunk: bytes) -> List[SSEEvent]:
        """Add a chunk of data and return parsed events."""
        self.buffer.extend(chunk)
        events = []
        
        # Look for complete SSE events (terminated by double newline)
        while True:
            # Find the next double newline separator
            double_newline_pos = self._find_double_newline()
            if double_newline_pos == -1:
                break
            
            # Extract event data
            event_data = self.buffer[:double_newline_pos]
            self.buffer = self.buffer[double_newline_pos + 2:]  # Remove the separator
            
            # Parse the event
            event = self._parse_event(event_data.decode('utf-8', errors='ignore'))
            if event and not event.is_empty() and not event.is_comment():
                events.append(event)
        
        # Limit buffer size to prevent memory issues
        if len(self.buffer) > self.chunk_size * 4:
            logger.warning(f"SSE buffer growing large: {len(self.buffer)} bytes")
            self._cleanup_buffer()
        
        return events
    
    def _find_double_newline(self) -> int:
        """Find the position of double newline (\n\n or \r\n\r\n)."""
        # Try different newline formats
        for pattern in [b'\n\n', b'\r\n\r\n', b'\r\r']:
            pos = self.buffer.find(pattern)
            if pos != -1:
                return pos
        return -1
    
    def _parse_event(self, event_data: str) -> Optional[SSEEvent]:
        """Parse a single SSE event from string data."""
        if not event_data.strip():
            return None
        
        event = SSEEvent()
        lines = event_data.strip().split('\n')
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
                
            # Check for field separator
            if ':' in line:
                field_name, field_value = line.split(':', 1)
                field_name = field_name.strip()
                field_value = field_value.lstrip()
                
                if field_name == 'data':
                    event.data = field_value
                elif field_name == 'event':
                    event.event_type = field_value
                elif field_name == 'id':
                    event.id = field_value
                elif field_name == 'retry':
                    try:
                        event.retry = int(field_value)
                    except ValueError:
                        logger.warning(f"Invalid retry value: {field_value}")
            elif line.startswith(':'):
                # This is a comment
                event.event_type = 'comment'
                event.data = line[1:]
        
        return event if event.data or event.event_type != 'message' else None
    
    def _cleanup_buffer(self):
        """Clean up the buffer by removing old incomplete data."""
        # Keep only the last chunk_size bytes
        if len(self.buffer) > self.chunk_size:
            self.buffer = self.buffer[-self.chunk_size:]
    
    def flush(self) -> List[SSEEvent]:
        """Process any remaining data in the buffer."""
        events = []
        if self.buffer:
            event = self._parse_event(self.buffer.decode('utf-8', errors='ignore'))
            if event and not event.is_empty() and not event.is_comment():
                events.append(event)
            self.buffer.clear()
        return events
    
    def get_buffer_size(self) -> int:
        """Get current buffer size."""
        return len(self.buffer)


class StreamingJSONParser:
    """Streaming JSON parser for large JSON objects."""
    
    def __init__(self):
        self.buffer = ""
        self.nesting_level = 0
        self.in_string = False
        self.escape_next = False
        self._json_pattern = re.compile(r'\{.*\}', re.DOTALL)
    
    def add_data(self, data: str) -> List[Dict[str, Any]]:
        """Add data and return complete JSON objects."""
        self.buffer += data
        objects = []
        
        # Try to extract complete JSON objects
        while True:
            complete_obj = self._extract_complete_json()
            if complete_obj is None:
                break
            objects.append(complete_obj)
        
        # Limit buffer size
        if len(self.buffer) > 65536:  # 64KB limit
            self.buffer = self.buffer[-32768:]  # Keep last 32KB
        
        return objects
    
    def _extract_complete_json(self) -> Optional[Dict[str, Any]]:
        """Extract the next complete JSON object from buffer."""
        # Look for balanced braces
        brace_count = 0
        in_string = False
        escape_next = False
        json_end = -1
        
        for i, char in enumerate(self.buffer):
            if escape_next:
                escape_next = False
                continue
                
            if char == '\\':
                escape_next = True
                continue
                
            if char == '"' and not in_string:
                in_string = True
            elif char == '"' and in_string:
                in_string = False
            elif not in_string:
                if char == '{':
                    brace_count += 1
                    if brace_count == 1:
                        # Found start of JSON object
                        continue
                elif char == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        # Found complete JSON object
                        json_end = i + 1
                        break
        
        if json_end > 0:
            json_str = self.buffer[:json_end]
            self.buffer = self.buffer[json_end:]
            
            try:
                return json.loads(json_str)
            except json.JSONDecodeError as e:
                logger.warning(f"Failed to parse JSON: {e}")
                return None
        
        return None
    
    def flush(self) -> Optional[Dict[str, Any]]:
        """Try to parse remaining buffer as JSON."""
        if self.buffer.strip():
            try:
                return json.loads(self.buffer)
            except json.JSONDecodeError:
                return None
        return None


class SSEStreamingParser:
    """High-performance SSE streaming parser."""
    
    def __init__(self, chunk_size: int = 8192, batch_size: int = 10):
        self.chunk_processor = ChunkProcessor(chunk_size)
        self.json_parser = StreamingJSONParser()
        self.batch_size = batch_size
        self.event_queue = deque()
        self._stats = {
            'chunks_processed': 0,
            'events_parsed': 0,
            'json_objects_extracted': 0,
            'buffer_size_peak': 0
        }
    
    def feed_data(self, data: bytes) -> List[Dict[str, Any]]:
        """Feed streaming data and return parsed JSON objects."""
        results = []
        
        # Process raw chunks into SSE events
        events = self.chunk_processor.add_chunk(data)
        
        for event in events:
            if event.data:
                # Parse JSON from event data
                try:
                    json_obj = json.loads(event.data)
                    results.append(json_obj)
                    self._stats['json_objects_extracted'] += 1
                except json.JSONDecodeError:
                    # Handle non-JSON data
                    results.append({
                        'event_type': event.event_type,
                        'data': event.data,
                        'id': event.id
                    })
        
        # Update statistics
        self._stats['chunks_processed'] += 1
        self._stats['events_parsed'] += len(events)
        self._stats['buffer_size_peak'] = max(
            self._stats['buffer_size_peak'],
            self.chunk_processor.get_buffer_size()
        )
        
        return results
    
    def feed_line(self, line: str) -> Optional[Dict[str, Any]]:
        """Feed a single line for backward compatibility."""
        if line.startswith('data: '):
            data_str = line[6:]
            
            if data_str == '[DONE]':
                return {'done': True}
            
            try:
                return json.loads(data_str)
            except json.JSONDecodeError:
                logger.warning(f"Failed to parse SSE data: {data_str}")
                return None
        
        return None
    
    def finish(self) -> List[Dict[str, Any]]:
        """Process any remaining data."""
        results = []
        
        # Flush chunk processor
        events = self.chunk_processor.flush()
        for event in events:
            if event.data:
                try:
                    json_obj = json.loads(event.data)
                    results.append(json_obj)
                    self._stats['json_objects_extracted'] += 1
                except json.JSONDecodeError:
                    results.append({
                        'event_type': event.event_type,
                        'data': event.data,
                        'id': event.id
                    })
        
        # Flush JSON parser
        remaining_json = self.json_parser.flush()
        if remaining_json:
            results.append(remaining_json)
        
        return results
    
    def get_stats(self) -> Dict[str, Any]:
        """Get parsing statistics."""
        return self._stats.copy()
    
    def reset_stats(self):
        """Reset statistics counters."""
        self._stats = {
            'chunks_processed': 0,
            'events_parsed': 0,
            'json_objects_extracted': 0,
            'buffer_size_peak': 0
        }


class SSEEventBatcher:
    """Batches SSE events for efficient processing."""
    
    def __init__(self, batch_size: int = 10, max_wait_time: float = 0.1):
        self.batch_size = batch_size
        self.max_wait_time = max_wait_time
        self.pending_events = deque()
        self.last_batch_time = 0
    
    def add_event(self, event: SSEEvent):
        """Add an event to the batch queue."""
        self.pending_events.append(event)
    
    def should_process_batch(self) -> bool:
        """Determine if we should process the current batch."""
        if len(self.pending_events) >= self.batch_size:
            return True
        
        # Check time-based trigger
        current_time = time.time()
        if (current_time - self.last_batch_time) > self.max_wait_time and self.pending_events:
            return True
        
        return False
    
    def get_batch(self) -> List[SSEEvent]:
        """Get current batch and reset timer."""
        batch_size = min(len(self.pending_events), self.batch_size)
        batch = []
        
        for _ in range(batch_size):
            if self.pending_events:
                batch.append(self.pending_events.popleft())
        
        self.last_batch_time = time.time()
        return batch
    
    def get_pending_count(self) -> int:
        """Get number of pending events."""
        return len(self.pending_events)


# Global optimized SSE parser instance
optimized_sse_parser = SSEStreamingParser()


class OptimizedStreamingClient:
    """Optimized streaming client with enhanced SSE parsing."""
    
    def __init__(self, chunk_size: int = 8192):
        self.parser = SSEStreamingParser(chunk_size)
        self.event_batcher = SSEEventBatcher()
        self._is_streaming = False
        self._buffer_size = 0
    
    def start_stream(self, response_stream) -> Generator[Dict[str, Any], None, None]:
        """Start processing a streaming response."""
        self._is_streaming = True
        self._buffer_size = 0
        
        try:
            while self._is_streaming:
                chunk = response_stream.read(self.parser.chunk_processor.chunk_size)
                if not chunk:
                    break
                
                self._buffer_size += len(chunk)
                results = self.parser.feed_data(chunk)
                
                # Process results
                for result in results:
                    if result and isinstance(result, dict):
                        yield result
                
                # Check for backpressure
                if self._buffer_size > 65536:  # 64KB buffer limit
                    logger.warning(f"Stream buffer growing large: {self._buffer_size} bytes")
        
        finally:
            self._is_streaming = False
    
    def process_line(self, line: str) -> Optional[Dict[str, Any]]:
        """Process a single line for compatibility."""
        return self.parser.feed_line(line)
    
    def stop_stream(self) -> List[Dict[str, Any]]:
        """Stop streaming and return any remaining data."""
        self._is_streaming = False
        return self.parser.finish()
    
    def get_stats(self) -> Dict[str, Any]:
        """Get streaming statistics."""
        stats = self.parser.get_stats()
        stats['buffer_size'] = self._buffer_size
        stats['is_streaming'] = self._is_streaming
        return stats


optimized_streaming_client = OptimizedStreamingClient()
