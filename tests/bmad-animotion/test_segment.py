"""Unit tests for skills/bmad-animotion/scripts/segment.py."""
from __future__ import annotations

import pathlib
import sys
import unittest

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[2] / "skills" / "bmad-animotion" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

try:
    import cv2  # noqa: F401
    import numpy as np
    from PIL import Image
    import segment  # noqa: E402

    HAS_DEPS = True
except ImportError:
    HAS_DEPS = False


@unittest.skipUnless(HAS_DEPS, "requires opencv-python-headless, numpy, and pillow")
class TestSegment(unittest.TestCase):
    def test_trim_rgba_crops_to_opaque_bounds_with_pad(self) -> None:
        arr = np.zeros((100, 100, 4), dtype=np.uint8)
        arr[30:50, 40:60] = [200, 150, 100, 255]
        trimmed, bbox = segment.trim_rgba(Image.fromarray(arr, "RGBA"), pad=2)
        self.assertEqual(bbox, [38, 28, 62, 52])
        self.assertEqual(trimmed.size, (24, 24))

    def test_align_replacement_heads_reports_failed_alignment_explicitly(self) -> None:
        # Constant-color heads fail ECC convergence; must report aligned=False and error rather than dx=0.0.
        h1 = Image.new("RGBA", (60, 60), (150, 150, 150, 255))
        h2 = Image.new("RGBA", (60, 60), (150, 150, 150, 255))
        _, shifts, errors = segment.align_replacement_heads({"closed": h1, "wide": h2})
        self.assertTrue(shifts["closed"]["aligned"])
        self.assertFalse(shifts["wide"]["aligned"])
        self.assertIsNone(shifts["wide"]["dx"])
        self.assertTrue(len(errors) >= 1)


if __name__ == "__main__":
    unittest.main()
