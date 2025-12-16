#!/bin/bash
# Development script to clean config and reinstall Vibe4D addon
# Usage: ./dev_clean_install.sh [--reinstall] [--blender-version VERSION]

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_DIR="$HOME/.config/blender/vibe4d"
REINSTALL=false
BLENDER_VERSION=""

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --reinstall)
            REINSTALL=true
            shift
            ;;
        --blender-version)
            BLENDER_VERSION="$2"
            shift 2
            ;;
        -h|--help)
            echo "Usage: $0 [--reinstall] [--blender-version VERSION]"
            echo ""
            echo "Options:"
            echo "  --reinstall          Also reinstall the addon in Blender"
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

echo "🧹 Cleaning Vibe4D config directory..."
if [ -d "$CONFIG_DIR" ]; then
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
        ADDON_DIR="$BLENDER_CONFIG/$BLENDER_VERSION/scripts/addons/vibe4d"
    else
        # Find latest Blender version
        LATEST_VERSION=$(ls -1 "$BLENDER_CONFIG" 2>/dev/null | grep -E '^[0-9]+\.[0-9]+$' | sort -V | tail -1)
        if [ -z "$LATEST_VERSION" ]; then
            echo "   ❌ Could not find Blender version directory"
            echo "   💡 Try specifying --blender-version (e.g., 4.5)"
            exit 1
        fi
        ADDON_DIR="$BLENDER_CONFIG/$LATEST_VERSION/scripts/addons/vibe4d"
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
    echo "      1. Open Blender"
    echo "      2. Edit > Preferences > Add-ons"
    echo "      3. Enable 'Vibe4D' addon (if not already enabled)"
    echo "      4. Reload addon if needed (disable then enable)"
else
    echo ""
    echo "💡 Tip: Use --reinstall to also reinstall the addon"
fi

echo ""
echo "✅ Done!"

