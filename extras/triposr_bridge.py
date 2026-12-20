"""Optional local TripoSR adapter. Run separately in the user's TripoSR environment."""

import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
import os
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("weights", type=Path)
    parser.add_argument("--device", default="cuda:0")
    args = parser.parse_args()
    if not all((args.weights / p).is_file() for p in ("config.yaml", "model.ckpt")):
        parser.error("Pass a local directory with config.yaml and model.ckpt")
    os.environ["HF_HUB_OFFLINE"] = "1"
    import numpy as np
    import torch
    from PIL import Image
    from tsr.system import TSR

    model = TSR.from_pretrained(
        str(args.weights.resolve()), config_name="config.yaml", weight_name="model.ckpt"
    )
    model.renderer.set_chunk_size(8192)
    model.to(args.device).eval()

    class Request(BaseHTTPRequestHandler):
        def do_POST(self):
            if (
                self.path != "/mesh"
                or self.headers.get("X-Kiln-Request") != "mesh-v1"
                or self.headers.get("Content-Type") != "image/png"
            ):
                return self.send_error(400)
            try:
                self.connection.settimeout(15)
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 8000000:
                    return self.send_error(413)
                image = Image.open(io.BytesIO(self.rfile.read(size)), formats=["PNG"])
                if max(image.size) > 1280:
                    return self.send_error(413)
                canvas = Image.new("RGBA", image.size, (128, 128, 128, 255))
                canvas.alpha_composite(image.convert("RGBA"))
                with torch.no_grad():
                    code = model([canvas.convert("RGB")], device=args.device)
                    mesh = model.extract_mesh(code, True, resolution=160)[0]
                if len(mesh.vertices) > 150000 or len(mesh.faces) > 300000:
                    return self.send_error(413)
                colors = (np.asarray(mesh.visual.vertex_colors)[:, :3] / 255.0) ** 2.2
                body = json.dumps(
                    dict(
                        vertices=mesh.vertices.round(6).tolist(),
                        triangles=mesh.faces.tolist(),
                        colors=colors.round(5).tolist(),
                    ),
                    allow_nan=False,
                    separators=(",", ":"),
                ).encode()
            except Exception as exc:
                print("Reconstruction failed", exc, flush=True)
                return self.send_error(422)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    print("Ready on 127.0.0.1:8766", flush=True)
    with HTTPServer(("127.0.0.1", 8766), Request) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
