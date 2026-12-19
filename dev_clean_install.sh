#!/bin/bash
# Development script to clean config and reinstall Kiln addon
# Usage: ./dev_clean_install.sh [--reinstall] [--keep-config] [--build-zip] [--blender-version VERSION]

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_DIR="$HOME/.config/blender/kiln"
REINSTALL=false
KEEP_CONFIG=false
BUILD_ZIP=false
BLENDER_VERSION=""

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --reinstall)
            REINSTALL=true
            shift
            ;;
        --keep-config)
            KEEP_CONFIG=true
            shift
            ;;
        --build-zip)
            BUILD_ZIP=true
            shift
            ;;
        --blender-version)
            BLENDER_VERSION="$2"
            shift 2
            ;;
        -h|--help)
            echo "Usage: $0 [--reinstall] [--keep-config] [--build-zip] [--blender-version VERSION]"
            echo ""
            echo "Options:"
            echo "  --reinstall          Also reinstall the addon in Blender"
            echo "  --keep-config        Do NOT wipe the config dir (it now holds"
            echo "                       chat_history.json + provider.json — Phase 4)"
            echo "  --build-zip          Rebuild dist/kiln.zip from source first"
            echo "                       (only needed for GUI 'Install…'/other machines;"
            echo "                       the --reinstall symlink reads the repo live)"
            echo "  --blender-version    Specific Blender version (e.g., 4.5)"
            echo "                       If not specified, uses latest found"
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            echo "Use --help for usage"
            exit 1
            ;;
    esac
done

if [ "$BUILD_ZIP" = true ]; then
    echo "📦 Building dist/kiln.zip from source..."
    (cd "$SCRIPT_DIR" && python3 build.py)
    echo "   ✅ Built: $SCRIPT_DIR/dist/kiln.zip"
    echo ""
fi

# NOTE (Phase 4): this dir is the canonical data store — chat_history.json,
# provider.json (model URLs / OpenRouter key), settings.json. Wiping it now
# wipes the user's chat history. Use --keep-config to preserve it.
if [ "$KEEP_CONFIG" = true ]; then
    echo "⏭️  Keeping Kiln config directory (--keep-config): $CONFIG_DIR"
elif [ -d "$CONFIG_DIR" ]; then
    echo "🧹 Cleaning Kiln config directory (WARNING: deletes chat history + provider config)..."
    rm -rf "$CONFIG_DIR"
    echo "   ✅ Removed: $CONFIG_DIR"
else
    echo "   ℹ️  Config directory doesn't exist: $CONFIG_DIR"
fi

if [ "$REINSTALL" = true ]; then
    echo ""
    echo "📦 Reinstalling addon..."
    
    # Find Blender addon directory
    BLENDER_CONFIG="$HOME/.config/blender"
    
    if [ -n "$BLENDER_VERSION" ]; then
        ADDON_DIR="$BLENDER_CONFIG/$BLENDER_VERSION/scripts/addons/kiln"
    else
        # Find latest Blender version
        LATEST_VERSION=$(ls -1 "$BLENDER_CONFIG" 2>/dev/null | grep -E '^[0-9]+\.[0-9]+$' | sort -V | tail -1)
        if [ -z "$LATEST_VERSION" ]; then
            echo "   ❌ Could not find Blender version directory"
            echo "   💡 Try specifying --blender-version (e.g., 4.5)"
            exit 1
        fi
        ADDON_DIR="$BLENDER_CONFIG/$LATEST_VERSION/scripts/addons/kiln"
        echo "   📍 Using Blender version: $LATEST_VERSION"
    fi
    
    # Remove old addon if it exists
    if [ -d "$ADDON_DIR" ] || [ -L "$ADDON_DIR" ]; then
        echo "   🗑️  Removing old addon: $ADDON_DIR"
        rm -rf "$ADDON_DIR"
    fi
    
    # Create addon directory
    mkdir -p "$(dirname "$ADDON_DIR")"
    
    # Create symlink to development directory
    echo "   🔗 Creating symlink: $ADDON_DIR -> $SCRIPT_DIR"
    ln -sf "$SCRIPT_DIR" "$ADDON_DIR"
    
    echo "   ✅ Addon reinstalled!"
    echo ""
    echo "   📝 Next steps:"
    echo "      1. Open Blender (or if already open: no restart needed)"
    echo "      2. Edit > Preferences > Add-ons > enable 'Kiln' (first time only)"
    echo "      3. After editing code: Ctrl+Alt+R in the 3D Viewport"
    echo "         (or N-panel > Kiln tab > 'Kiln Developer' > Hot-Reload Kiln,"
    echo "          or Python console: bpy.ops.kiln.reload_addon())"
    echo "      💡 The symlink reads this repo live, so hot-reload picks up edits"
    echo "         without removing the addon or restarting Blender."
else
    echo ""
    echo "💡 Tip: Use --reinstall to also reinstall the addon"
fi

echo ""
echo "✅ Done!"

