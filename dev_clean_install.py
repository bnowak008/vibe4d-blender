#!/usr/bin/env python3
"""
Development script to clean config and reinstall Kiln addon.
Usage: python dev_clean_install.py [--reinstall] [--blender-version VERSION]
"""

import os
import sys
import shutil
import argparse
from pathlib import Path


def find_latest_blender_version(config_dir: Path) -> str:
    """Find the latest Blender version directory."""
    versions = []
    for item in config_dir.iterdir():
        if item.is_dir() and item.name.replace('.', '').isdigit():
            try:
                # Convert to tuple for proper version sorting
                version_parts = tuple(map(int, item.name.split('.')))
                versions.append((version_parts, item.name))
            except ValueError:
                continue
    
    if not versions:
        return None
    
    versions.sort(reverse=True)
    return versions[0][1]


def clean_config(config_dir: Path) -> bool:
    """Clean the Kiln config directory."""
    print("🧹 Cleaning Kiln config directory...")
    
    if config_dir.exists():
        try:
            shutil.rmtree(config_dir)
            print(f"   ✅ Removed: {config_dir}")
            return True
        except Exception as e:
            print(f"   ❌ Error removing config directory: {e}")
            return False
    else:
        print(f"   ℹ️  Config directory doesn't exist: {config_dir}")
        return True


def find_blender_config() -> Path:
    """Find the Blender config directory, supporting Flatpak and standard installs."""
    home = Path.home()
    
    # Check Flatpak location first
    flatpak_config = home / ".var" / "app" / "org.blender.Blender" / "config" / "blender"
    if flatpak_config.exists():
        return flatpak_config
    
    # Standard location
    standard_config = home / ".config" / "blender"
    if standard_config.exists():
        return standard_config
    
    # Return standard location even if it doesn't exist (will be created)
    return standard_config


def reinstall_addon(script_dir: Path, blender_version: str = None) -> bool:
    """Reinstall the addon by creating a symlink."""
    print("\n📦 Reinstalling addon...")
    
    blender_config = find_blender_config()
    print(f"   📍 Using Blender config: {blender_config}")
    
    if not blender_config.exists():
        print(f"   ❌ Blender config directory not found: {blender_config}")
        return False
    
    # Find Blender version
    if blender_version:
        addon_dir = blender_config / blender_version / "scripts" / "addons" / "kiln"
    else:
        latest_version = find_latest_blender_version(blender_config)
        if not latest_version:
            print("   ❌ Could not find Blender version directory")
            print("   💡 Try specifying --blender-version (e.g., 4.5)")
            return False
        addon_dir = blender_config / latest_version / "scripts" / "addons" / "kiln"
        print(f"   📍 Using Blender version: {latest_version}")
    
    # Remove old addon if it exists
    if addon_dir.exists() or addon_dir.is_symlink():
        print(f"   🗑️  Removing old addon: {addon_dir}")
        try:
            if addon_dir.is_symlink():
                addon_dir.unlink()
            else:
                shutil.rmtree(addon_dir)
        except Exception as e:
            print(f"   ⚠️  Warning: Could not remove old addon: {e}")
    
    # Create addon directory parent if needed
    addon_dir.parent.mkdir(parents=True, exist_ok=True)
    
    # Create symlink to development directory
    try:
        print(f"   🔗 Creating symlink: {addon_dir} -> {script_dir}")
        addon_dir.symlink_to(script_dir)
        print("   ✅ Addon reinstalled!")
        return True
    except Exception as e:
        print(f"   ❌ Error creating symlink: {e}")
        print(f"   💡 Try running with sudo if permission denied")
        return False


def main():
    parser = argparse.ArgumentParser(
        description="Clean Kiln config and optionally reinstall addon"
    )
    parser.add_argument(
        "--reinstall",
        action="store_true",
        help="Also reinstall the addon in Blender"
    )
    parser.add_argument(
        "--keep-config",
        action="store_true",
        help="Do NOT wipe the config dir (it holds chat_history.json + provider.json)"
    )
    parser.add_argument(
        "--blender-version",
        type=str,
        help="Specific Blender version (e.g., 4.5). If not specified, uses latest found"
    )
    
    args = parser.parse_args()
    
    script_dir = Path(__file__).parent.resolve()
    
    metadata = script_dir / "dist" / "BUILD_INFO.json"
    if metadata.is_file():
        print("Most recent packaged build (development installs use the working tree)")
        print(metadata.read_text(encoding="utf-8"))

    # Find config directory (check Flatpak first, then standard)
    home = Path.home()
    flatpak_kiln_config = home / ".var" / "app" / "org.blender.Blender" / "config" / "blender" / "kiln"
    standard_kiln_config = home / ".config" / "blender" / "kiln"
    
    # Clean both possible locations (skipped with --keep-config: the dir is the
    # canonical data store for chat history, provider config and settings).
    success = True
    if args.keep_config:
        print("⏭️  Keeping Kiln config directory (--keep-config)")
    else:
        if flatpak_kiln_config.exists():
            print("   📍 Found Flatpak config")
            success = clean_config(flatpak_kiln_config) and success
        if standard_kiln_config.exists():
            print("   📍 Found standard config")
            success = clean_config(standard_kiln_config) and success
        if not flatpak_kiln_config.exists() and not standard_kiln_config.exists():
            print("   ℹ️  No existing config directories found")
    
    if not success:
        sys.exit(1)
    
    # Reinstall if requested
    if args.reinstall:
        success = reinstall_addon(script_dir, args.blender_version)
        if not success:
            sys.exit(1)
        
        print("\n   📝 Next steps:")
        print("      1. Open Blender (or if already open: no restart needed)")
        print("      2. Edit > Preferences > Add-ons > enable 'Kiln' (first time only)")
        print("      3. After editing code: Ctrl+Alt+R in the 3D Viewport")
        print("         (or N-panel > Kiln tab > 'Kiln Developer' > Hot-Reload Kiln,")
        print("          or Python console: bpy.ops.kiln.reload_addon())")
        print("      💡 The symlink reads this repo live, so hot-reload picks up edits")
        print("         without removing the addon or restarting Blender.")
    else:
        print("\n💡 Tip: Use --reinstall to also reinstall the addon")
    
    print("\n✅ Done!")


if __name__ == "__main__":
    main()

