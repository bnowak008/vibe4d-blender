"""
Keymap management for Kiln addon.

Handles registration of keyboard shortcuts.
"""

from pathlib import Path

import bpy
from ..utils .logger import logger 


DEV_RELOAD = Path(__file__).with_name("dev_reload.py").is_file()


class KeymapManager :
    """Manages addon keymaps."""

    def __init__ (self ):
        self .keymaps =[]

    def register_keymaps (self ):
        """Register all addon keymaps."""
        try :
            wm =bpy .context .window_manager 
            if not wm :
                logger .warning ("Window manager not available")
                return 

            kc =wm .keyconfigs .addon 
            if not kc :
                logger .warning ("Addon keyconfig not available")
                return 


            km =kc .keymaps .new (name ="3D View",space_type ='VIEW_3D')
            kmi =km .keymap_items .new (
            "kiln.fast_prompt",
            type ='SPACE',
            value ='PRESS',
            ctrl =True 
            )
            kmi .active =True 
            self .keymaps .append ((km ,kmi ))


            kmi2 =km .keymap_items .new (
            "kiln.fast_prompt",
            type ='SPACE',
            value ='PRESS',
            shift =True 
            )
            kmi2 .active =True 
            self .keymaps .append ((km ,kmi2 ))
            
            # Additional accessibility shortcuts
            # Ctrl+Shift+N: New chat
            kmi_new_chat = km.keymap_items.new(
                "kiln.start_new_chat",
                type='N',
                value='PRESS',
                ctrl=True,
                shift=True
            )
            kmi_new_chat.active = True
            self.keymaps.append((km, kmi_new_chat))
            logger.info("Added Ctrl+Shift+N shortcut for new chat")
            
            # Escape: Stop generation
            kmi_stop = km.keymap_items.new(
                "kiln.stop_generation",
                type='ESC',
                value='PRESS'
            )
            kmi_stop.active = True
            self.keymaps.append((km, kmi_stop))
            logger.info("Added Escape shortcut to stop generation")

            if DEV_RELOAD:
                # Ctrl+Alt+R: Hot-reload the addon (developer workflow)
                kmi_reload = km.keymap_items.new(
                    "kiln.reload_addon",
                    type='R',
                    value='PRESS',
                    ctrl=True,
                    alt=True
                )
                kmi_reload.active = True
                self.keymaps.append((km, kmi_reload))
                logger.info("Added Ctrl+Alt+R shortcut for addon hot-reload")

        except Exception as e :
            logger .error (f"Failed to register keymaps: {str(e)}")
            import traceback 
            logger .error (f"Traceback: {traceback.format_exc()}")

    def unregister_keymaps (self ):
        """Unregister all addon keymaps."""
        try :
            unregistered_count =0 
            for km ,kmi in self .keymaps :
                try :
                    km .keymap_items .remove (kmi )
                    unregistered_count +=1 
                except Exception as e :
                    logger .warning (f"Failed to remove keymap item: {str(e)}")

            self .keymaps .clear ()

        except Exception as e :
            logger .error (f"Failed to unregister keymaps: {str(e)}")



keymap_manager =KeymapManager ()


def register ():
    """Register keymaps."""
    keymap_manager .register_keymaps ()


def unregister ():
    """Unregister keymaps."""
    keymap_manager .unregister_keymaps ()