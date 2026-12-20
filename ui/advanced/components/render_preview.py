"""A transient local preview. No disk paths or image bytes enter the model request."""

import array
import tempfile
from pathlib import Path

import bpy
import gpu

from .base import UIComponent
from .chat_controls import px


class RenderPreview(UIComponent):
    def __init__(self, source=None):
        super().__init__()
        self.style.border_width = 0
        self.texture = None
        with tempfile.TemporaryDirectory() as folder:
            if source:
                path = source
            else:
                path = str(Path(folder) / "preview.png")
                scene = bpy.context.scene
                settings = scene.render.image_settings
                previous = settings.file_format
                try:
                    settings.file_format = "PNG"
                    bpy.data.images["Render Result"].save_render(filepath=path, scene=scene)
                finally:
                    settings.file_format = previous
            image = bpy.data.images.load(path, check_existing=False)
            try:
                # Read display-encoded PNG samples without applying a second transform.
                image.colorspace_settings.name = "Non-Color"
                w, h = image.size
                scale = min(1, 480 / max(w, h))
                self.width, self.height = max(1, int(w * scale)), max(1, int(h * scale))
                image.scale(self.width, self.height)
                self.pixels = array.array("f", [0]) * (4 * self.width * self.height)
                image.pixels.foreach_get(self.pixels)
            finally:
                bpy.data.images.remove(image)

    def auto_resize_to_content(self, width):
        scale = min(width / self.width, px(230) / self.height)
        self.set_size(max(1, int(self.width * scale)), max(1, int(self.height * scale)))

    def render(self, renderer):
        if self.texture is None:
            buf = gpu.types.Buffer("FLOAT", len(self.pixels), self.pixels)
            self.texture = gpu.types.GPUTexture(
                (self.width, self.height), format="RGBA8", data=buf
            )
        b = self.bounds
        renderer.draw_textured_rect(b.x, b.y, b.width, b.height, self.texture)

    def cleanup(self):
        self.texture = self.pixels = None
        super().cleanup()
