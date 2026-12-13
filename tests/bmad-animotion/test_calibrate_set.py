"""Unit tests for skills/bmad-animotion/scripts/calibrate_set.py."""
from __future__ import annotations

import io
import json
import pathlib
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[2] / "skills" / "bmad-animotion" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

try:
    from PIL import Image
    import calibrate_set  # noqa: E402

    HAS_DEPS = True
except ImportError:
    HAS_DEPS = False


@unittest.skipUnless(HAS_DEPS, "requires pillow")
class TestCalibrateSet(unittest.TestCase):
    def test_project_plate_point_identity_at_unit_zoom_and_zero_parallax(self) -> None:
        x, y = calibrate_set.project_plate_point(960, 540, 0.54, zoom=1.0, px=0.0, py=0.0)
        self.assertAlmostEqual(x, 960.0, places=3)
        self.assertAlmostEqual(y, 540.0, places=3)

    def test_missing_declared_depth_fails_nonzero(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = pathlib.Path(td)
            assets = td_p / "assets" / "sets"
            assets.mkdir(parents=True)
            Image.new("RGB", (320, 180), (40, 50, 60)).save(assets / "bg.png")
            sets_json = assets / "sets.json"
            sets_json.write_text(
                json.dumps({"stage": {"bg": "sets/bg.png", "depth": "sets/missing_depth.png"}}),
                encoding="utf-8",
            )
            with self.assertRaises(SystemExit):
                calibrate_set.main(
                    [
                        "--sets-json",
                        str(sets_json),
                        "--set-key",
                        "stage",
                        "--assets-root",
                        str(td_p / "assets"),
                        "--out",
                        str(td_p / "out.jpg"),
                    ]
                )

    def test_renders_verification_plate_with_two_planes_and_floor_bounds(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = pathlib.Path(td)
            assets = td_p / "assets" / "sets"
            assets.mkdir(parents=True)
            Image.new("RGB", (320, 180), (40, 50, 60)).save(assets / "bg.png")
            sets_json = assets / "sets.json"
            sets_json.write_text(
                json.dumps(
                    {
                        "stage": {
                            "bg": "sets/bg.png",
                            "planes": {"Z1": {"y": 820, "scale": 0.78}, "Z3": {"y": 960, "scale": 1.0}},
                            "floor_bounds": {"x_min": 180, "x_max": 1740, "y_min": 800, "y_max": 980},
                        }
                    }
                ),
                encoding="utf-8",
            )
            out_img = td_p / "verify.jpg"
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = calibrate_set.main(
                    [
                        "--sets-json",
                        str(sets_json),
                        "--set-key",
                        "stage",
                        "--assets-root",
                        str(td_p / "assets"),
                        "--out",
                        str(out_img),
                        "--json",
                    ]
                )
            self.assertEqual(rc, 0)
            self.assertTrue(out_img.is_file())
            rep = json.loads(buf.getvalue())
            self.assertEqual(rep["set_key"], "stage")
            self.assertEqual(rep["planes"], ["Z1", "Z3"])
            self.assertEqual(rep["floor_bounds"], [180, 800, 1740, 980])

    def test_fewer_than_two_planes_fails_without_override(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = pathlib.Path(td)
            assets = td_p / "assets" / "sets"
            assets.mkdir(parents=True)
            Image.new("RGB", (320, 180), (40, 50, 60)).save(assets / "bg.png")
            sets_json = assets / "sets.json"
            sets_json.write_text(
                json.dumps({"stage": {"bg": "sets/bg.png", "planes": {"Z1": {"y": 900, "scale": 1.0}}}}),
                encoding="utf-8",
            )
            with self.assertRaises(SystemExit) as ctx:
                calibrate_set.main(
                    [
                        "--sets-json",
                        str(sets_json),
                        "--set-key",
                        "stage",
                        "--assets-root",
                        str(td_p / "assets"),
                        "--out",
                        str(td_p / "verify.jpg"),
                    ]
                )
            self.assertIn("at least 2 calibrated planes", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
