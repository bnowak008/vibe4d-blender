import bpy

from . import auth
from . import base
from . import debug_console
from . import execution
from . import history
from . import instructions
from . import keymap
from . import model_selector
from . import ui

from ..ui.advanced.reference import KILN_OT_ReferenceImage

classes = [KILN_OT_ReferenceImage]
classes.extend(base.classes)
classes.extend(auth.classes)
# debug_console has its own register/unregister for properties
classes.extend(instructions.classes)
classes.extend(execution.classes)
classes.extend(history.classes)
classes.extend(model_selector.classes)
classes.extend(ui.classes)
if keymap.DEV_RELOAD:
    from . import dev_reload
    classes.extend(dev_reload.classes)

__all__ = ['classes']


def register():
    for cls in classes:
        try:
            if hasattr(bpy.types, cls.__name__):
                bpy.utils.unregister_class(cls)
        except (RuntimeError, ValueError):
            pass
        
        try:
            bpy.utils.register_class(cls)
        except ValueError:
            pass

    # Register debug console with its properties
    debug_console.register()
    
    keymap.register()


def unregister():
    model_selector.cancel_discovery()
    keymap.unregister()
    
    # Unregister debug console with its properties
    debug_console.unregister()

    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except (RuntimeError, ValueError):
            pass
