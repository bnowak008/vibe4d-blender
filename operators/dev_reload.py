"""
Developer hot-reload for the Kiln addon.

Re-imports the addon package from its source files without restarting Blender:
unregister -> cancel pending addon timers -> purge the package from sys.modules
-> import fresh from disk -> register again.

Intended for symlink/dev installs (dev_clean_install.py --reinstall), where the
installed path points at the repo, so edits are picked up immediately.

Triggers:
  - Sidebar: View3D > N > Kiln tab > "Kiln Developer" panel
  - Shortcut: Ctrl+Alt+R (3D Viewport, see operators/keymap.py)
  - Search menu (F3): "Reload Kiln Addon"
  - Python console: bpy.ops.kiln.reload_addon()
"""

import importlib
import logging
import sys
import time
import traceback
from pathlib import Path

import bpy
from bpy.types import Operator, Panel

logger = logging.getLogger(__name__)


def _addon_package_name() -> str:
    """Top-level addon package name.

    'kiln' for a legacy addons-dir install, 'bl_ext.<repo>.kiln' when installed
    as an extension. Derived from this module's own package so it is correct in
    both cases.
    """
    pkg = __package__ or __name__  # e.g. 'kiln.operators'
    return pkg.rsplit('.', 1)[0]


def _cancel_pending_addon_timers(pkg_name: str) -> int:
    """Unschedule timers whose callback comes from this addon's modules.

    Timers are closures over module globals; after the purge they would fire
    against stale (or partially removed) modules and spam the console.
    bpy.app.timers.values() exists on Blender 4.4+ (this addon requires 4.5).
    """
    cancelled = 0
    get_timers = getattr(bpy.app.timers, 'values', None)
    if not get_timers:
        return 0
    for timer in list(get_timers()):
        func = getattr(timer, 'function', None)
        module = getattr(func, '__module__', '') or ''
        if module == pkg_name or module.startswith(pkg_name + '.'):
            try:
                bpy.app.timers.unregister(func)
                cancelled += 1
            except Exception:
                pass  # already gone / not scheduled
    return cancelled


def _purge_addon_modules(pkg_name: str) -> int:
    """Drop every submodule of the addon from sys.modules so the next import
    reads the files from disk again."""
    doomed = [name for name in sys.modules
              if name == pkg_name or name.startswith(pkg_name + '.')]
    for name in doomed:
        try:
            del sys.modules[name]
        except Exception:
            pass
    return len(doomed)


class KILN_OT_reload_addon(Operator):
    bl_idname = "kiln.reload_addon"
    bl_label = "Reload Kiln Addon"
    bl_description = ("Re-import the Kiln addon from its source files without restarting Blender "
                      "(stops any running generation first; intended for dev/symlink installs)")
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        return _addon_package_name() in sys.modules

    def execute(self, context):
        pkg_name = _addon_package_name()
        started = time.perf_counter()

        old_pkg = sys.modules.get(pkg_name)
        if old_pkg is None:
            self.report({'ERROR'}, f"Addon package '{pkg_name}' is not loaded - enable it first.")
            return {'CANCELLED'}

        try:
            source = Path(old_pkg.__file__).resolve().parent
        except Exception:
            source = Path('<unknown>')

        # 1. Best effort: stop any in-flight generation so background threads /
        #    timers from the old modules do not touch reloaded state.
        try:
            bpy.ops.kiln.stop_generation()
        except Exception:
            pass

        # 2. Unregister classes, handlers and managers using the OLD module
        #    code (it owns the registrations to remove).
        try:
            old_pkg.unregister()
        except Exception as e:
            logger.error(f"Hot reload: unregister raised {e}; continuing with purge.\n"
                         f"{traceback.format_exc()}")

        # 3. Cancel timers still scheduled from old addon modules.
        cancelled_timers = _cancel_pending_addon_timers(pkg_name)

        # 4. Purge so the re-import executes the current files.
        purged = _purge_addon_modules(pkg_name)
        importlib.invalidate_caches()

        # 5. Import fresh and register.
        try:
            new_pkg = importlib.import_module(pkg_name)
            new_pkg.register()
        except Exception as e:
            # Broken new code leaves the addon unloaded; tell the developer how
            # to recover without restarting Blender.
            print(f"\n{'=' * 70}\nKiln hot reload FAILED while registering new code:\n"
                  f"{traceback.format_exc()}{'=' * 70}\n"
                  f"Fix the code, then run:  bpy.ops.preferences.addon_enable(module='{pkg_name}')\n"
                  f"or restart Blender.\n{'=' * 70}\n")
            self.report({'ERROR'}, f"Kiln reload failed during register: {e} - traceback in System Console")
            return {'CANCELLED'}

        elapsed = time.perf_counter() - started
        logger.info(f"Kiln hot-reloaded from {source} in {elapsed:.2f}s "
                    f"({purged} modules purged, {cancelled_timers} timers cancelled)")
        self.report({'INFO'}, f"Kiln reloaded in {elapsed:.2f}s from {source}")
        return {'FINISHED'}


class KILN_PT_developer(Panel):
    """Small native panel so reload is reachable even when the custom Kiln UI
    is broken (which is exactly when you need it most)."""
    bl_label = "Kiln Developer"
    bl_idname = "KILN_PT_developer"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Kiln"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        layout.operator("kiln.reload_addon", text="Hot-Reload Kiln", icon='FILE_REFRESH')

        col = layout.column(align=True)
        col.scale_y = 0.8
        col.label(text="Re-imports source files.", icon='INFO')
        col.label(text="Best with symlink install.")
        col.label(text="Shortcut: Ctrl+Alt+R")


classes = [
    KILN_OT_reload_addon,
    KILN_PT_developer,
]
