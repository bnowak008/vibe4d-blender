# Phase 3: Material & Node Tools - Enhanced Scene Introspection

## Description

Add two targeted tools for material and shader introspection:
1. `list_materials` - Query all materials with basic info
2. `get_material` - Get detailed material information including node tree

Materials and node trees are complex in Blender. These tools provide a structured way to inspect them without requiring the AI to write Python code, which is especially useful for shader setup tasks.

### Use Cases

- "What materials exist in the scene?" → `list_materials()`
- "Which materials use nodes?" → `list_materials()` → filter by use_nodes
- "Show me the Metal material setup" → `get_material(name="Metal")`
- "What nodes are in the Gold material?" → `get_material(name="Gold")` → examine node_tree

## Phase Goals

- [x] Implement `list_materials` tool
- [x] Implement `get_material` tool with node tree extraction
- [x] Design compact node tree representation for LLM consumption
- [x] Add tool definitions to OpenRouter/OpenAI format
- [ ] Test both tools thoroughly

## Detailed Tasks

### Task 1: Design `list_materials` Tool

- [x] **Define parameters**
  ```python
  {
      "in_use_only": false,  # Optional: only materials with users > 0
      "limit": 50            # Optional: max results (default 50)
  }
  ```

- [ ] **Define return structure**
  ```python
  {
      "materials": [
          {
              "name": "Metal",
              "use_nodes": true,
              "users": 3,
              "blend_method": "OPAQUE",
              "is_grease_pencil": false
          },
          ...
      ],
      "count": 8,
      "truncated": false
  }
  ```

### Task 2: Implement `list_materials` Tool

- [x] **Create `_list_materials_tool` method in `engine/tools.py`**
  ```python
  def _list_materials_tool(self, arguments: Dict[str, Any], context) -> Tuple[bool, Any]:
      """List all materials with basic info."""
  ```

- [x] **Implement material iteration**
  - [x] Iterate `bpy.data.materials`
  - [x] Apply `in_use_only` filter if specified
  - [x] Respect limit parameter

- [x] **Implement material data extraction**
  - [x] Name
  - [x] use_nodes
  - [x] users count
  - [x] blend_method
  - [x] is_grease_pencil

- [x] **Handle edge cases**
  - [x] No materials in scene
  - [x] Default material handling

### Task 3: Design `get_material` Tool

- [x] **Define parameters**
  ```python
  {
      "name": "Metal"  # Required: material name
  }
  ```

- [ ] **Define return structure**
  ```python
  {
      "name": "Metal",
      "use_nodes": true,
      "users": 3,
      "blend_method": "OPAQUE",
      "shadow_method": "OPAQUE",
      "properties": {
          "diffuse_color": [0.8, 0.8, 0.8, 1.0],
          "metallic": 1.0,
          "roughness": 0.2,
          "specular_intensity": 0.5
      },
      "node_tree": {
          "nodes": [...],
          "connections": [...]
      },
      "used_by": ["Cube", "Sphere"]  # Objects using this material
  }
  ```

- [x] **Define node representation**
  ```python
  {
      "name": "Principled BSDF",
      "type": "BSDF_PRINCIPLED",
      "location": [0, 0],
      "inputs": {
          "Base Color": [0.8, 0.1, 0.1, 1.0],
          "Metallic": 1.0,
          "Roughness": 0.2
      },
      "outputs_connected": ["BSDF"]
  }
  ```

- [x] **Define connection representation**
  ```python
  {
      "from_node": "Image Texture",
      "from_socket": "Color",
      "to_node": "Principled BSDF",
      "to_socket": "Base Color"
  }
  ```

### Task 4: Implement `get_material` Tool

- [x] **Create `_get_material_tool` method in `engine/tools.py`**
  ```python
  def _get_material_tool(self, arguments: Dict[str, Any], context) -> Tuple[bool, Any]:
      """Get detailed material information by name."""
  ```

- [x] **Implement material lookup**
  - [x] Get material name from arguments
  - [x] Find material in `bpy.data.materials`
  - [x] Return error if not found

- [x] **Implement base property extraction**
  - [x] Name, use_nodes, users
  - [x] blend_method, shadow_method
  - [x] diffuse_color, metallic, roughness
  - [x] specular_intensity

- [x] **Implement `_extract_node_tree` helper**
  - [x] Create method to extract nodes and connections
  - [x] Handle materials without nodes (use_nodes=False)

- [x] **Implement node extraction**
  - [x] Create `_extract_node` helper for single node
  - [x] Extract name, type, location
  - [x] Extract input values (non-linked only)
  - [x] Filter out default/unimportant values
  - [x] Handle special nodes:
    - [x] TEX_IMAGE: include image name, filepath
    - [x] BSDF_PRINCIPLED: include key shader params
    - [x] MIX_SHADER/MIX_RGB: include fac value
    - [x] MATH: include operation
    - [x] MAPPING: include transform values

- [x] **Implement connection extraction**
  - [x] Iterate `node_tree.links`
  - [x] Extract from_node, from_socket, to_node, to_socket
  - [x] Skip invalid links

- [x] **Implement usage lookup**
  - [x] Find objects using this material
  - [x] Limit to first 20 objects
  - [x] Return object names list

### Task 5: Design Compact Node Representation

The node tree can be large. Design a compact representation that's still useful:

- [x] **Option A: Hierarchical (full detail)**
  ```python
  "node_tree": {
      "nodes": [...],
      "connections": [...]
  }
  ```

- [x] **Option B: Linear summary (token efficient)**
  ```python
  "node_summary": "ImageTexture(albedo.png)->PrincipledBSDF(metal=1.0,rough=0.2)->MaterialOutput"
  ```

- [x] **Decision: Use hierarchical for `get_material`**
  - Full detail is useful for modification tasks
  - AI can summarize if needed
  - Include both structured and summary

- [ ] **Add summary string generation**
  - [ ] Create `_generate_node_summary` helper
  - [ ] Build connection chain from output backwards
  - [ ] Format as readable string

### Task 6: Register Tools

- [x] **Add to `ToolsManager.__init__`**
  ```python
  self.tools = {
      # ... existing tools ...
      'list_materials': self._list_materials_tool,
      'get_material': self._get_material_tool,
  }
  ```

- [x] **Add tool definitions to `_get_blender_tools` in request_builder.py**
  ```python
  {
      "type": "function",
      "function": {
          "name": "list_materials",
          "description": "List all materials in the scene with basic info (name, use_nodes, users).",
          "parameters": {
              "type": "object",
              "properties": {
                  "in_use_only": {
                      "type": "boolean",
                      "description": "Only return materials that are used by objects"
                  },
                  "limit": {
                      "type": "integer",
                      "description": "Maximum number of materials to return (default 50)"
                  }
              },
              "required": []
          }
      }
  },
  {
      "type": "function",
      "function": {
          "name": "get_material",
          "description": "Get detailed material information including node tree, properties, and which objects use it.",
          "parameters": {
              "type": "object",
              "properties": {
                  "name": {
                      "type": "string",
                      "description": "Name of the material to get details for"
                  }
              },
              "required": ["name"]
          }
      }
  }
  ```

### Task 7: Add Public API Functions

- [x] **Add to `api/tools_api.py`**
  ```python
  def list_materials(
      in_use_only: bool = False,
      limit: int = 50
  ) -> Dict[str, Any]:
      """List all materials with basic info."""
      
  def get_material(name: str) -> Dict[str, Any]:
      """Get detailed material information by name."""
  ```

- [x] **Update `api/__init__.py` exports**

### Task 8: Testing

- [ ] **Test `list_materials`**
  - [ ] Test with no materials
  - [ ] Test with multiple materials
  - [ ] Test with in_use_only filter
  - [ ] Test with limit

- [ ] **Test `get_material`**
  - [ ] Test with simple material (no nodes)
  - [ ] Test with Principled BSDF material
  - [ ] Test with complex node tree (image textures, mix nodes)
  - [ ] Test with material using displacement
  - [ ] Test with non-existent material name
  - [ ] Test usage lookup (which objects use it)

## Dependencies

- [ ] Phase 1 and 2 should be complete
- [ ] `utils/json_utils.py` for serialization

## Acceptance Criteria

- [ ] `list_materials` returns all materials with correct info
- [ ] `list_materials` correctly filters by usage
- [ ] `get_material` returns comprehensive material data
- [ ] `get_material` includes node tree for node-based materials
- [ ] Node tree representation is accurate and readable
- [ ] Connections between nodes are correctly captured
- [ ] Usage lookup correctly identifies objects
- [ ] Both tools handle errors gracefully
- [ ] AI can successfully interpret material/node data

## Memory

### Implementation Notes
- Use `mat.node_tree.nodes` and `mat.node_tree.links` for node access
- Socket default values: `socket.default_value` (not available for all socket types)
- RGBA colors are 4 elements, RGB colors are 3 elements
- Some sockets don't have default_value (e.g., Shader sockets)

### Common Node Types
```python
SHADER_NODES = [
    'BSDF_PRINCIPLED', 'BSDF_DIFFUSE', 'BSDF_GLOSSY', 'BSDF_TRANSPARENT',
    'BSDF_GLASS', 'BSDF_REFRACTION', 'BSDF_TRANSLUCENT', 'EMISSION',
    'MIX_SHADER', 'ADD_SHADER', 'OUTPUT_MATERIAL'
]

TEXTURE_NODES = [
    'TEX_IMAGE', 'TEX_ENVIRONMENT', 'TEX_SKY', 'TEX_NOISE',
    'TEX_VORONOI', 'TEX_MUSGRAVE', 'TEX_WAVE', 'TEX_GRADIENT'
]

UTILITY_NODES = [
    'MAPPING', 'TEX_COORD', 'UVMAP', 'MATH', 'VECT_MATH',
    'MIX_RGB', 'SEPARATE_XYZ', 'COMBINE_XYZ', 'BUMP', 'NORMAL_MAP'
]
```

### Input Value Extraction
```python
def _extract_input_values(self, node) -> Dict[str, Any]:
    inputs = {}
    for socket in node.inputs:
        if socket.is_linked:
            continue  # Skip linked sockets
        if not hasattr(socket, 'default_value'):
            continue  # Skip sockets without default value
        
        value = socket.default_value
        if hasattr(value, '__len__') and not isinstance(value, str):
            # Vector, color, etc.
            inputs[socket.name] = to_json_serializable(value)
        else:
            inputs[socket.name] = value
    
    return inputs
```

### Performance Notes
- Large node trees (50+ nodes) may produce verbose output
- Consider truncating node list if > 30 nodes and adding "...and N more nodes"
- Image textures can have long filepaths - consider basename only

