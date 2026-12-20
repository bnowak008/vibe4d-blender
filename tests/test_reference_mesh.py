import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import reference_mesh as ref


class MeshTests(unittest.TestCase):
    def test_loopback_contract(self):
        with patch.object(ref.http.client, "HTTPConnection") as http:
            reply = http.return_value.getresponse.return_value
            reply.status = 200
            reply.read.return_value = json.dumps(
                dict(
                    vertices=[[0, 0, -1], [1, 0, 1], [1, 1, -1]], triangles=[[0, 1, 2]]
                )
            ).encode()
            v, f, c = ref.reconstruct(b"png", 0.6)
            http.assert_called_once_with("127.0.0.1", 8766, timeout=180)
            http.return_value.close.assert_called_once()
            self.assertEqual(v[0][2], 0)
            self.assertEqual(v[1][2], 0.6)
            self.assertEqual(f, [[0, 1, 2]])
            reply.status = 302
            with self.assertRaises(ValueError):
                ref.reconstruct(b"png", 1)

    def test_invalid_import(self):
        valid = dict(vertices=[[0, 0, 0], [1, 0, 0], [0, 1, 0]], triangles=[[0, 1, 2]])
        for bad in (
            dict(triangles=[[0, 1, 3]]),
            dict(triangles=[[1, 1, 2]]),
            dict(vertices=[[float("nan")] * 3] * 3),
            dict(colors=[[2, 2, 2]] * 3),
        ):
            with self.assertRaises(ValueError):
                ref.validate_geometry({**valid, **bad}, 1)

    def test_requires_reference_and_opt_in(self):
        with self.assertRaises(ValueError):
            ref.review(
                dict(messages=[dict(role="user", content="text")]), dict(mode="relief")
            )
        with patch.dict(ref.os.environ, KILN_TRIPOSR="0"), self.assertRaises(
            ValueError
        ):
            ref.review(
                dict(
                    messages=[
                        dict(
                            role="user",
                            content=[
                                dict(
                                    type="image_url",
                                    image_url={"url": "data:image/png;base64,eA=="},
                                )
                            ],
                        )
                    ]
                ),
                dict(mode="triposr"),
            )
