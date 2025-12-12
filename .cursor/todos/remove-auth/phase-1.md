# Phase 1: OpenRouter Integration

## Description
This phase creates the OpenRouter API client and modifies the LLM communication layer to use OpenRouter instead of the vibe4d.ai backend. OpenRouter provides an OpenAI-compatible API, so many patterns can be reused.

**OpenRouter API Reference:**
- Base URL: `https://openrouter.ai/api/v1`
- Chat endpoint: `POST /chat/completions`
- Auth header: `Authorization: Bearer <OPENROUTER_API_KEY>`
- Streaming: `stream: true` parameter, SSE format
- Docs: https://openrouter.ai/docs

## Phase Goals
- [x] Create OpenRouter API client with streaming support
- [x] Support tool/function calling for Blender tools
- [x] Replace WebSocket connection with HTTP streaming
- [x] Maintain same UI behavior (streaming responses)

## Detailed Tasks

### Create api/openrouter_client.py
- [x] **Create new file `api/openrouter_client.py`**
  
- [x] **Implement OpenRouterClient class**
  ```python
  class OpenRouterClient:
      BASE_URL = "https://openrouter.ai/api/v1"
      
      def __init__(self):
          self.api_key = None
          self.timeout = 120
      
      def set_api_key(self, api_key: str):
          self.api_key = api_key
      
      def chat_completion(self, messages, model, tools=None, stream=True):
          # POST to /chat/completions
          pass
  ```

- [x] **Implement streaming response handler**
  - Parse SSE (Server-Sent Events) format
  - Handle `data: [DONE]` termination
  - Extract content deltas and tool calls
  - Map to existing StreamingResponse format for UI compatibility

- [x] **Implement tool/function calling support**
  - Format tools in OpenAI function format
  - Parse tool_calls from response
  - Handle tool response submission

- [x] **Add error handling**
  - Handle API errors (401, 429, 500, etc.)
  - Handle network errors
  - Provide user-friendly error messages

### Update llm/request_builder.py
- [x] **Create OpenRouter-specific request format**
  - [x] Add `build_openrouter_request()` method or modify existing
  - [x] Format messages array (system, user, assistant, tool roles)
  - [x] Include tool definitions in OpenAI format
  - [x] Add OpenRouter-specific headers (HTTP-Referer, X-Title)

- [x] **Define Blender tools in OpenAI function format**
  ```python
  tools = [
      {
          "type": "function",
          "function": {
              "name": "execute",
              "description": "Execute Python code in Blender",
              "parameters": {
                  "type": "object",
                  "properties": {
                      "code": {"type": "string", "description": "Python code to execute"}
                  },
                  "required": ["code"]
              }
          }
      },
      # query, viewport, etc.
  ]
  ```

- [x] **Include system prompt with Blender context**
  - Scene information
  - Available tools documentation
  - Custom user instructions

### Replace/Modify Streaming Client
- [x] **Option B: Create new `api/openrouter_client.py`**
  - New SSE-based streaming client
  - Same callback interface (on_progress, on_complete, on_error)
  - Cleaner separation from old WebSocket code

- [x] **Implement SSE parsing**
  ```python
  def parse_sse_line(line: str) -> Optional[dict]:
      if line.startswith("data: "):
          data = line[6:]
          if data == "[DONE]":
              return None
          return json.loads(data)
      return None
  ```

- [x] **Map OpenRouter response to existing format**
  - `StreamingResponse.output_content` ← delta content
  - `StreamingResponse.tool_calls` ← tool_calls array
  - `StreamingResponse.is_complete` ← stream finished

### Update UI Manager Integration
- [x] **Modify `ui/advanced/manager.py`**
  - [x] Update `_start_real_api_generation()` to use OpenRouter client
  - [x] Remove vibe4d auth checks (replaced with API key check)
  - [x] Get API key from settings instead of user_id/token

- [x] **Keep tool handling the same**
  - Tool call → execute locally → send result back
  - The tool execution in `engine/tools.py` stays unchanged

## Dependencies
- None - this is the foundation phase

## Acceptance Criteria
- [x] Can send prompts to OpenRouter API
- [x] Streaming responses display in UI character-by-character
- [x] Tool calls (execute, query, viewport) work correctly
- [x] Errors are handled gracefully with user-friendly messages
- [x] Code execution in Blender works as before

## Notes
- API key storage/retrieval will be implemented in Phase 2
- Tool result continuation after tool calls is implemented but may need refinement
- Model name mapping from old format to OpenRouter format is included

## Technical Notes

### OpenRouter Request Format
```python
{
    "model": "anthropic/claude-3-opus",
    "messages": [
        {"role": "system", "content": "You are a Blender assistant..."},
        {"role": "user", "content": "Create a red cube"}
    ],
    "tools": [...],
    "stream": True
}
```

### OpenRouter Streaming Response Format (SSE)
```
data: {"id":"...","choices":[{"delta":{"content":"I"}}]}
data: {"id":"...","choices":[{"delta":{"content":"'ll"}}]}
data: {"id":"...","choices":[{"delta":{"tool_calls":[...]}}]}
data: [DONE]
```

### Tool Call Flow
1. LLM returns tool_call in stream
2. Client detects tool_call, pauses streaming display
3. Execute tool locally (e.g., run Python code)
4. Send tool result back in next request
5. Continue streaming LLM response

## Memory
- OpenRouter charges per token, billed to user's account
- Some models support vision (can send images as base64)
- Tool calling support varies by model - Claude and GPT-4 support it well
- The current tool definitions in the codebase can be adapted to OpenAI format
- Threading model should remain similar - background thread for HTTP requests
