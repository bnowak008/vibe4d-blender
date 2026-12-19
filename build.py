#!/usr/bin/env python3
"""
Build script for Kiln Blender addon.
Creates a zip file ready for installation in Blender.
"""

import os
import zipfile
import shutil
from pathlib import Path

# Files and directories to exclude from the build
EXCLUDE_PATTERNS = [
    '__pycache__',
    '*.pyc',
    '*.pyo',
    '.git',
    '.gitignore',
    '.cursor',
    '*.md',
    'LICENSE',
    'build.py',
    'dist',
    'docs',  # 72 MB of demo GIFs; not needed at runtime
    '.DS_Store',
    '*.swp',
    '*.swo',
    '*~',
    '.vscode',
    '.idea',
]

def should_exclude(path: Path) -> bool:
    """Check if a path should be excluded from the build."""
    path_str = str(path)
    
    # Check against exclude patterns
    for pattern in EXCLUDE_PATTERNS:
        if pattern in path_str:
            return True
    
    # Exclude hidden files/directories (starting with .)
    if path.name.startswith('.') and path.name != '__init__.py':
        return True
    
    return False

def build_addon():
    """Build the addon zip file."""
    root_dir = Path(__file__).parent
    dist_dir = root_dir / 'dist'
    dist_dir.mkdir(exist_ok=True)
    
    zip_path = dist_dir / 'kiln.zip'
    
    # Remove old zip if it exists
    if zip_path.exists():
        zip_path.unlink()
        print(f"Removed old {zip_path}")
    
    # Addon directory name (must match the folder name Blender will create)
    addon_dir_name = 'kiln'
    
    print(f"Building addon zip: {zip_path}")
    print(f"Addon directory: {addon_dir_name}/")
    print("Including files...")
    
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        # Walk through all files in the root directory
        for root, dirs, files in os.walk(root_dir):
            # Filter out excluded directories
            dirs[:] = [d for d in dirs if not should_exclude(Path(root) / d)]
            
            for file in files:
                file_path = Path(root) / file
                
                # Skip the build script itself and dist directory
                if file_path.name == 'build.py' or 'dist' in file_path.parts:
                    continue
                
                if should_exclude(file_path):
                    continue
                
                # Get relative path from root directory
                relative_path = file_path.relative_to(root_dir)
                # Prepend addon directory name to create proper structure
                arcname = f"{addon_dir_name}/{relative_path}"
                zipf.write(file_path, arcname)
                print(f"  Added: {arcname}")
    
    file_size = zip_path.stat().st_size / (1024 * 1024)  # Size in MB
    print(f"\n✅ Build complete!")
    print(f"   File: {zip_path}")
    print(f"   Size: {file_size:.2f} MB")
    print(f"   Structure: {addon_dir_name}/__init__.py (correct)")
    print(f"\nTo install in Blender:")
    print(f"   1. Open Blender")
    print(f"   2. Edit > Preferences > Add-ons > Install...")
    print(f"   3. Select: {zip_path}")

if __name__ == '__main__':
    build_addon()

