"""
Tools API module for Vibe4D addon.

Provides Python API functions that can be called directly from Blender's Python console
or scripts. Allows calling tools like:
- vibe4d.execute("bpy.ops.mesh.primitive_cube_add()")
- vibe4d.scene_context()
- vibe4d.list_objects(type_filter="MESH")
- vibe4d.get_object("Cube")
"""

import bpy 
from typing import Dict ,Any ,List ,Optional ,Union 

from ..utils .logger import logger 
from ..engine .tools import tools_manager 


def _get_context ():
    """Get current Blender context."""
    return bpy .context 


def execute (code :str )->str :
    """
    Execute Python code in Blender.
    
    Args:
        code: Python code to execute
        
    Returns:
        Console output or success message
        
    Example:
        >>> import vibe4d
        >>> vibe4d.execute("bpy.ops.mesh.primitive_cube_add()")
        >>> vibe4d.execute("print('Hello from Blender!')")
    """
    try :
        context =_get_context ()
        success ,result =tools_manager .handle_tool_call ("execute",{
        "code":code 
        },context )

        if success :
            return result ["result"]
        else :
            raise RuntimeError (f"Execution failed: {result['result']}")

    except Exception as e :
        logger .error (f"Execute API error: {str(e)}")
        raise 


def scene_context ()->Dict [str ,Any ]:
    """
    Get current scene context information.
    
    Returns:
        Dictionary containing scene information
        
    Example:
        >>> import vibe4d
        >>> context = vibe4d.scene_context()
        >>> print(f"Scene: {context['scene_name']}")
        >>> print(f"Objects: {len(context['objects'])}")
    """
    try :
        context =_get_context ()
        success ,result =tools_manager .handle_tool_call ("scene_context",{},context )

        if success :
            return result ["result"]
        else :
            raise RuntimeError (f"Scene context failed: {result['result']}")

    except Exception as e :
        logger .error (f"Scene context API error: {str(e)}")
        raise 


def viewport (shading_mode :str =None )->Dict [str ,Any ]:
    """
    Capture current viewport screenshot.
    
    Args:
        shading_mode: Viewport shading mode ("WIREFRAME", "SOLID", "MATERIAL", "RENDERED")
        
    Returns:
        Dictionary containing viewport capture data
        
    Example:
        >>> import vibe4d
        >>> result = vibe4d.viewport("RENDERED")
        >>> print(f"Captured {result['width']}x{result['height']} viewport")
    """
    try :
        context =_get_context ()
        arguments ={}
        if shading_mode :
            arguments ["shading_mode"]=shading_mode 

        from ..engine .tools import tools_manager 
        success ,result =tools_manager .handle_tool_call ("viewport",arguments ,context )

        if success :
            return result 
        else :
            raise RuntimeError (f"Viewport capture failed: {result}")

    except Exception as e :
        logger .error (f"Viewport API error: {str(e)}")
        raise 


def add_viewport_render (shading_mode :str =None )->Dict [str ,Any ]:
    """
    Capture current viewport screenshot with specific shading mode and return as base64-encoded PNG image.
    
    This function captures the active 3D viewport with a specific shading mode, temporarily switching
    the viewport to the requested shading before capturing.
    
    Args:
        shading_mode: Viewport shading mode to use for capture:
                     - "WIREFRAME": Wireframe display
                     - "SOLID": Solid shading  
                     - "MATERIAL": Material preview shading
                     - "RENDERED": Rendered shading (uses render engine)
                     If None, uses current viewport shading
        
    Returns:
        Dictionary containing:
        - data_uri: Base64-encoded PNG data URI
        - width: Actual viewport width in pixels
        - height: Actual viewport height in pixels
        - original_viewport_size: [width, height] array
        - size_bytes: Size of PNG data in bytes
        - format: Image format ("PNG")
        - shading_mode: The shading mode used for capture
        
    Example:
        >>> import vibe4d
        >>> # Capture in rendered mode
        >>> result = vibe4d.add_viewport_render("RENDERED")
        >>> print(f"Captured {result['width']}x{result['height']} viewport in {result['shading_mode']} mode")
        >>> 
        >>> # Capture in material preview mode
        >>> result = vibe4d.add_viewport_render("MATERIAL")
        >>> 
        >>> # Use current shading mode
        >>> result = vibe4d.add_viewport_render()
    """
    try :
        context =_get_context ()
        arguments ={}
        if shading_mode :
            arguments ["shading_mode"]=shading_mode 

        from ..engine .tools import tools_manager 
        success ,result =tools_manager .handle_tool_call ("add_viewport_render",arguments ,context )

        if success :
            return result 
        else :
            raise RuntimeError (f"Viewport render capture failed: {result}")

    except Exception as e :
        logger .error (f"Add viewport render API error: {str(e)}")
        raise 


def see_viewport (shading_mode :str =None )->Dict [str ,Any ]:
    """
    Alias for add_viewport_render - captures viewport with optional shading mode.
    
    Args:
        shading_mode: Viewport shading mode to use for capture
        
    Returns:
        Dictionary containing viewport capture data
    """
    return add_viewport_render (shading_mode )


def see_render ()->Dict [str ,Any ]:
    """
    Render current scene with active camera and current settings, return as base64-encoded PNG image.
    
    This function renders the current scene using the active camera and current render settings,
    capturing the final rendered output exactly as it would appear when manually rendering.
    
    Returns:
        Dictionary containing:
        - data_uri: Base64-encoded PNG data URI of the rendered image
        - width: Actual render width in pixels
        - height: Actual render height in pixels  
        - render_resolution: [width, height] array of render settings
        - render_percentage: Render resolution percentage
        - size_bytes: Size of PNG data in bytes
        - format: Image format ("PNG")
        - render_engine: Render engine used (e.g., "CYCLES", "EEVEE")
        - camera_name: Name of the camera used for rendering
        - frame: Current frame number that was rendered
        
    Example:
        >>> import vibe4d
        >>> result = vibe4d.see_render()
        >>> print(f"Rendered {result['width']}x{result['height']} image using {result['render_engine']}")
        >>> print(f"Camera: {result['camera_name']}, Frame: {result['frame']}")
        
    Note:
        - Requires an active camera in the scene
        - Uses current render settings (resolution, engine, etc.)
        - Renders at the current frame
        - Temporarily changes output format to PNG for capture
        - May take time depending on render complexity and settings
    """
    try :
        context =_get_context ()
        from ..engine .tools import tools_manager 
        success ,result =tools_manager .handle_tool_call ("see_render",{},context )

        if success :

            render_data =result ["result"]
            logger .info (f"Render capture completed: {render_data['width']}x{render_data['height']}")
            return render_data 
        else :
            error_msg =f"Render failed: {result['result']}"
            logger .error (error_msg )
            raise RuntimeError (error_msg )

    except Exception as e :
        error_msg =f"Failed to render scene: {str(e)}"
        logger .error (error_msg )
        raise RuntimeError (error_msg )


def render_async (
scene_name :Optional [str ]=None ,
camera_name :Optional [str ]=None ,
output_path :Optional [str ]=None 
)->Dict [str ,Any ]:
    """
    Start an asynchronous render operation that runs in the background.
    
    This function starts a render operation that runs asynchronously, allowing you to
    continue working while the render completes. Use get_render_result() to check
    completion status and retrieve the result.
    
    Args:
        scene_name: Name of scene to render (None for current scene)
        camera_name: Name of camera to use (None for scene's active camera)
        output_path: Custom output path (None for temporary file)
        
    Returns:
        Dictionary containing:
        - render_id: Unique identifier for tracking this render
        - status: "started" indicating render has begun
        - message: Human-readable status message
        - scene_name: Name of scene being rendered
        - camera_name: Name of camera being used
        
    Example:
        >>> import vibe4d
        >>> # Start async render with default settings
        >>> result = vibe4d.render_async()
        >>> render_id = result['render_id']
        >>> print(f"Started render: {render_id}")
        >>> 
        >>> # Start render with specific camera
        >>> result = vibe4d.render_async(camera_name="Camera.001")
        >>> 
        >>> # Start render with custom output path
        >>> result = vibe4d.render_async(output_path="/tmp/my_render.png")
        
    Note:
        - Returns immediately without waiting for render completion
        - Use get_render_result() to check status and get final result
        - Use list_active_renders() to see all running renders
        - Use cancel_render() to stop a render in progress
    """
    try :
        context =_get_context ()
        arguments ={}
        if scene_name :
            arguments ["scene_name"]=scene_name 
        if camera_name :
            arguments ["camera_name"]=camera_name 
        if output_path :
            arguments ["output_path"]=output_path 

        from ..engine .tools import tools_manager 
        success ,result =tools_manager .handle_tool_call ("render_async",arguments ,context )

        if success :
            return result ["result"]
        else :
            raise RuntimeError (f"Async render failed: {result['result']}")

    except Exception as e :
        logger .error (f"Async render API error: {str(e)}")
        raise 


def get_render_result (render_id :str )->Dict [str ,Any ]:
    """
    Get the result of an asynchronous render operation.
    
    This function checks the status of an async render and returns the result
    if completed, or status information if still in progress.
    
    Args:
        render_id: Render ID returned from render_async()
        
    Returns:
        Dictionary containing either:
        - Complete render result (if finished): data_uri, width, height, etc.
        - Status information (if still rendering): status, render_id
        
    Example:
        >>> import vibe4d
        >>> # Start async render
        >>> result = vibe4d.render_async()
        >>> render_id = result['render_id']
        >>> 
        >>> # Check result (may need to wait/retry)
        >>> result = vibe4d.get_render_result(render_id)
        >>> if result.get('status') == 'rendering':
        >>>     print("Still rendering...")
        >>> else:
        >>>     print(f"Render complete: {result['width']}x{result['height']}")
        
    Note:
        - Returns immediately with current status
        - If render is complete, includes full result data like see_render()
        - If still rendering, returns status information
        - If render failed or doesn't exist, raises RuntimeError
    """
    try :
        context =_get_context ()
        from ..engine .tools import tools_manager 
        success ,result =tools_manager .handle_tool_call ("get_render_result",{
        "render_id":render_id 
        },context )

        if success :
            return result ["result"]
        else :
            raise RuntimeError (f"Get render result failed: {result['result']}")

    except Exception as e :
        logger .error (f"Get render result API error: {str(e)}")
        raise 


def cancel_render (render_id :str )->str :
    """
    Cancel an active asynchronous render operation.
    
    This function stops a render that is currently in progress and cleans up
    any associated resources.
    
    Args:
        render_id: Render ID returned from render_async()
        
    Returns:
        Success message string
        
    Example:
        >>> import vibe4d
        >>> # Start async render
        >>> result = vibe4d.render_async()
        >>> render_id = result['render_id']
        >>> 
        >>> # Cancel the render
        >>> message = vibe4d.cancel_render(render_id)
        >>> print(message)  # "Render render_1_... cancelled successfully"
        
    Note:
        - Stops the render process immediately
        - Cleans up temporary files and resources
        - Returns success message if cancellation worked
        - Raises RuntimeError if render doesn't exist or can't be cancelled
    """
    try :
        context =_get_context ()
        from ..engine .tools import tools_manager 
        success ,result =tools_manager .handle_tool_call ("cancel_render",{
        "render_id":render_id 
        },context )

        if success :
            return result ["result"]
        else :
            raise RuntimeError (f"Cancel render failed: {result['result']}")

    except Exception as e :
        logger .error (f"Cancel render API error: {str(e)}")
        raise 


def list_active_renders ()->Dict [str ,Any ]:
    """
    List all currently active asynchronous render operations.
    
    This function returns information about all renders that are currently
    in progress or starting up.
    
    Returns:
        Dictionary containing:
        - active_renders: List of render IDs that are currently active
        - count: Number of active renders
        
    Example:
        >>> import vibe4d
        >>> # Start a few renders
        >>> render1 = vibe4d.render_async()
        >>> render2 = vibe4d.render_async(camera_name="Camera.001")
        >>> 
        >>> # List active renders
        >>> active = vibe4d.list_active_renders()
        >>> print(f"Active renders: {active['count']}")
        >>> for render_id in active['active_renders']:
        >>>     print(f"  - {render_id}")
        
    Note:
        - Only includes renders that are currently starting or rendering
        - Completed, failed, or cancelled renders are not included
        - Use get_render_result() to check status of specific renders
    """
    try :
        context =_get_context ()
        from ..engine .tools import tools_manager 
        success ,result =tools_manager .handle_tool_call ("list_active_renders",{},context )

        if success :
            return result ["result"]
        else :
            raise RuntimeError (f"List active renders failed: {result['result']}")

    except Exception as e :
        logger .error (f"List active renders API error: {str(e)}")
        raise 


def list_objects (
type_filter :Optional [str ]=None ,
selected_only :bool =False ,
visible_only :bool =False ,
collection :Optional [str ]=None ,
limit :int =50 
)->Dict [str ,Any ]:
    """
    List scene objects with optional filters.
    
    Args:
        type_filter: Filter by object type (MESH, LIGHT, CAMERA, etc.)
        selected_only: Only return selected objects
        visible_only: Only return visible objects
        collection: Filter by collection name
        limit: Maximum number of objects to return (default 50, max 200)
        
    Returns:
        Dictionary containing:
        - objects: List of object data dictionaries
        - count: Total number of objects in scene
        - filtered_count: Number of objects matching filters
        - truncated: True if results exceeded limit
        
    Example:
        >>> import vibe4d
        >>> # List all mesh objects
        >>> result = vibe4d.list_objects(type_filter="MESH")
        >>> print(f"Found {result['filtered_count']} mesh objects")
        >>> 
        >>> # List selected objects
        >>> result = vibe4d.list_objects(selected_only=True)
        >>> 
        >>> # List objects in a collection
        >>> result = vibe4d.list_objects(collection="MyCollection")
    """
    try :
        context =_get_context ()
        arguments ={}
        if type_filter :
            arguments ["type_filter"]=type_filter 
        if selected_only :
            arguments ["selected_only"]=selected_only 
        if visible_only :
            arguments ["visible_only"]=visible_only 
        if collection :
            arguments ["collection"]=collection 
        if limit :
            arguments ["limit"]=limit 

        from ..engine .tools import tools_manager 
        success ,result =tools_manager .handle_tool_call ("list_objects",arguments ,context )

        if success :
            return result ["result"]
        else :
            raise RuntimeError (f"List objects failed: {result['result']}")

    except Exception as e :
        logger .error (f"List objects API error: {str(e)}")
        raise 


def get_object (name :str )->Dict [str ,Any ]:
    """
    Get detailed object information by name.
    
    Args:
        name: Name of the object to get details for
        
    Returns:
        Dictionary containing comprehensive object data:
        - name, type, location, rotation, scale
        - visible, selected, active state
        - parent, children, collections
        - modifiers with parameters
        - constraints with parameters
        - materials
        - type-specific data (mesh stats, light settings, etc.)
        
    Example:
        >>> import vibe4d
        >>> # Get details about a specific object
        >>> obj = vibe4d.get_object("Cube")
        >>> print(f"Object type: {obj['type']}")
        >>> print(f"Modifiers: {len(obj['modifiers'])}")
        >>> print(f"Vertices: {obj['data'].get('vertices', 0)}")
    """
    try :
        context =_get_context ()
        from ..engine .tools import tools_manager 
        success ,result =tools_manager .handle_tool_call ("get_object",{
        "name":name 
        },context )

        if success :
            return result ["result"]
        else :
            raise RuntimeError (f"Get object failed: {result['result']}")

    except Exception as e :
        logger .error (f"Get object API error: {str(e)}")
        raise


def list_materials (
in_use_only :bool =False ,
limit :int =50 
)->Dict [str ,Any ]:
    """
    List all materials in the scene with basic info.
    
    Args:
        in_use_only: Only return materials that are used by objects
        limit: Maximum number of materials to return (default 50, max 200)
        
    Returns:
        Dictionary containing:
        - materials: List of material data dictionaries
        - count: Total number of materials in scene
        - filtered_count: Number of materials returned
        - truncated: True if results exceeded limit
        
    Example:
        >>> import vibe4d
        >>> # List all materials
        >>> result = vibe4d.list_materials()
        >>> print(f"Found {result['count']} materials")
        >>> 
        >>> # List only materials in use
        >>> result = vibe4d.list_materials(in_use_only=True)
        >>> 
        >>> # List with custom limit
        >>> result = vibe4d.list_materials(limit=100)
    """
    try :
        context =_get_context ()
        arguments ={}
        if in_use_only :
            arguments ["in_use_only"]=in_use_only 
        if limit :
            arguments ["limit"]=limit 

        from ..engine .tools import tools_manager 
        success ,result =tools_manager .handle_tool_call ("list_materials",arguments ,context )

        if success :
            return result ["result"]
        else :
            raise RuntimeError (f"List materials failed: {result['result']}")

    except Exception as e :
        logger .error (f"List materials API error: {str(e)}")
        raise 


def get_material (name :str )->Dict [str ,Any ]:
    """
    Get detailed material information by name.
    
    Args:
        name: Name of the material to get details for
        
    Returns:
        Dictionary containing comprehensive material data:
        - name, use_nodes, users, blend_method, shadow_method
        - properties: diffuse_color, metallic, roughness, specular_intensity
        - node_tree: Node tree structure with nodes and connections (if use_nodes=True)
        - used_by: List of object names using this material
        
    Example:
        >>> import vibe4d
        >>> # Get details about a specific material
        >>> mat = vibe4d.get_material("Metal")
        >>> print(f"Uses nodes: {mat['use_nodes']}")
        >>> print(f"Used by: {mat.get('used_by', [])}")
        >>> if mat.get('node_tree'):
        >>>     print(f"Node tree has {len(mat['node_tree']['nodes'])} nodes")
    """
    try :
        context =_get_context ()
        from ..engine .tools import tools_manager 
        success ,result =tools_manager .handle_tool_call ("get_material",{
        "name":name 
        },context )

        if success :
            return result ["result"]
        else :
            raise RuntimeError (f"Get material failed: {result['result']}")

    except Exception as e :
        logger .error (f"Get material API error: {str(e)}")
        raise 


def scene_hierarchy (
include_hidden :bool =False ,
root_object :Optional [str ]=None ,
root_collection :Optional [str ]=None ,
max_depth :int =10 
)->Dict [str ,Any ]:
    """
    Get scene hierarchy of collections and objects.
    
    Args:
        include_hidden: Include hidden collections and objects
        root_object: Focus on hierarchy starting from this object
        root_collection: Focus on hierarchy starting from this collection
        max_depth: Maximum nesting depth to include (default 10)
        
    Returns:
        Dictionary containing:
        - collections: Collection hierarchy tree
        - object_hierarchy: Object parent-child hierarchy tree
        - orphan_objects: Objects not in any collection
        - stats: Statistics about the scene
        
    Example:
        >>> import vibe4d
        >>> # Get full scene hierarchy
        >>> hierarchy = vibe4d.scene_hierarchy()
        >>> print(f"Total objects: {hierarchy['stats']['total_objects']}")
        >>> 
        >>> # Get hierarchy starting from a specific object
        >>> hierarchy = vibe4d.scene_hierarchy(root_object="Armature")
        >>> 
        >>> # Get hierarchy starting from a collection
        >>> hierarchy = vibe4d.scene_hierarchy(root_collection="Characters")
    """
    try :
        context =_get_context ()
        arguments ={}
        if include_hidden :
            arguments ["include_hidden"]=include_hidden
        if root_object :
            arguments ["root_object"]=root_object
        if root_collection :
            arguments ["root_collection"]=root_collection
        if max_depth :
            arguments ["max_depth"]=max_depth

        from ..engine .tools import tools_manager 
        success ,result =tools_manager .handle_tool_call ("scene_hierarchy",arguments ,context )

        if success :
            return result ["result"]
        else :
            raise RuntimeError (f"Scene hierarchy failed: {result['result']}")

    except Exception as e :
        logger .error (f"Scene hierarchy API error: {str(e)}")
        raise 


def find_related (
material :Optional [str ]=None ,
collection :Optional [str ]=None ,
parent :Optional [str ]=None ,
modifier_type :Optional [str ]=None ,
constraint_target :Optional [str ]=None ,
limit :int =50 
)->Dict [str ,Any ]:
    """
    Find objects by relationship.
    
    Args:
        material: Find objects using this material
        collection: Find objects in this collection
        parent: Find children of this object
        modifier_type: Find objects with this modifier type (e.g., SUBSURF, MIRROR)
        constraint_target: Find objects with constraints targeting this object
        limit: Maximum results to return (default 50)
        
    Returns:
        Dictionary containing:
        - query: The query parameters used
        - results: List of matching objects with name and type
        - count: Number of results
        - truncated: True if results exceeded limit
        
    Example:
        >>> import vibe4d
        >>> # Find objects using a material
        >>> result = vibe4d.find_related(material="Metal")
        >>> print(f"Found {result['count']} objects using Metal material")
        >>> 
        >>> # Find objects in a collection
        >>> result = vibe4d.find_related(collection="Props")
        >>> 
        >>> # Find children of an object
        >>> result = vibe4d.find_related(parent="Armature")
        >>> 
        >>> # Find objects with a modifier
        >>> result = vibe4d.find_related(modifier_type="SUBSURF")
    """
    try :
        context =_get_context ()
        arguments ={}
        if material :
            arguments ["material"]=material
        if collection :
            arguments ["collection"]=collection
        if parent :
            arguments ["parent"]=parent
        if modifier_type :
            arguments ["modifier_type"]=modifier_type
        if constraint_target :
            arguments ["constraint_target"]=constraint_target
        if limit :
            arguments ["limit"]=limit

        from ..engine .tools import tools_manager 
        success ,result =tools_manager .handle_tool_call ("find_related",arguments ,context )

        if success :
            return result ["result"]
        else :
            raise RuntimeError (f"Find related failed: {result['result']}")

    except Exception as e :
        logger .error (f"Find related API error: {str(e)}")
        raise 


def render_with_callback (
on_complete :Optional [callable ]=None ,
on_error :Optional [callable ]=None ,
scene_name :Optional [str ]=None ,
camera_name :Optional [str ]=None ,
output_path :Optional [str ]=None 
)->str :
    """
    Start an asynchronous render with custom callback functions.
    
    This is a lower-level function that allows you to specify custom callback
    functions that will be called when the render completes or fails.
    
    Args:
        on_complete: Function to call when render completes successfully
                    Receives render result dictionary as argument
        on_error: Function to call when render fails
                 Receives error message string as argument
        scene_name: Name of scene to render (None for current scene)
        camera_name: Name of camera to use (None for scene's active camera)
        output_path: Custom output path (None for temporary file)
        
    Returns:
        Render ID string for tracking
        
    Example:
        >>> import vibe4d
        >>> 
        >>> def on_render_done(result):
        >>>     print(f"Render finished: {result['width']}x{result['height']}")
        >>> 
        >>> def on_render_error(error):
        >>>     print(f"Render failed: {error}")
        >>> 
        >>> render_id = vibe4d.render_with_callback(
        >>>     on_complete=on_render_done,
        >>>     on_error=on_render_error
        >>> )
        
    Note:
        - This is a more advanced function for custom integration
        - Callbacks are called from Blender's main thread
        - Most users should use render_async() and get_render_result() instead
    """
    try :
        from ..engine .render_manager import render_manager 


        context =_get_context ()

        render_id =render_manager .start_render_with_callback (
        scene_name =scene_name ,
        camera_name =camera_name ,
        on_complete =on_complete ,
        on_error =on_error ,
        output_path =output_path 
        )

        if not render_id :
            raise RuntimeError ("Failed to start render with callback")

        return render_id 

    except Exception as e :
        logger .error (f"Render with callback API error: {str(e)}")
        raise 