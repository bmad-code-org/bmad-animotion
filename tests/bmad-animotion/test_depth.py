"""Unit tests for skills/bmad-animotion/scripts/depth.py."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[2] / "skills" / "bmad-animotion" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import depth  # noqa: E402

try:
    from PIL import Image

    HAS_PIL = True
except ImportError:
    HAS_PIL = False


class TestDepth(unittest.TestCase):
    def test_collect_pairs_fails_on_empty_input_dir(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            in_d = pathlib.Path(td) / "empty"
            in_d.mkdir()
            with self.assertRaises(SystemExit):
                depth.collect_pairs(None, None, str(in_d), str(pathlib.Path(td) / "out"))

    @unittest.skipUnless(HAS_PIL, "requires pillow")
    def test_collect_pairs_discovers_images(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = pathlib.Path(td)
            in_d = td_p / "plates"
            in_d.mkdir()
            Image.new("RGB", (16, 16), (0, 0, 0)).save(in_d / "room.png")
            pairs = depth.collect_pairs(None, None, str(in_d), str(td_p / "out"))
            self.assertEqual(len(pairs), 1)
            self.assertEqual(pairs[0][1].name, "room_depth.png")


if __name__ == "__main__":
    unittest.main()
