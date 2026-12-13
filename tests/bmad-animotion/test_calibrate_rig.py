"""Unit tests for skills/bmad-animotion/scripts/calibrate_rig.py."""
from __future__ import annotations

import io
import json
import math
import pathlib
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[2] / "skills" / "bmad-animotion" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

try:
    from PIL import Image
    import calibrate_rig  # noqa: E402

    HAS_DEPS = True
except ImportError:
    HAS_DEPS = False


@unittest.skipUnless(HAS_DEPS, "requires pillow")
class TestCalibrateRig(unittest.TestCase):
    def test_solve_two_bone_ik_reaches_target_length(self) -> None:
        t1, t2, jx, jy = calibrate_rig.solve_two_bone_ik(0.0, 0.0, 0.0, 120.0, 80.0, 80.0, bend_dir=1)
        self.assertAlmostEqual(math.hypot(jx, jy), 80.0, places=3)
        ex = jx + math.cos(t2) * 80.0
        ey = jy + math.sin(t2) * 80.0
        self.assertAlmostEqual(ex, 0.0, places=2)
        self.assertAlmostEqual(ey, 120.0, places=2)

    def test_detached_mode_outputs_standalone_upscaled_crops_and_valid_json(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = pathlib.Path(td)
            assets = td_p / "assets"
            (assets / "puppets" / "hero" / "heads").mkdir(parents=True)
            Image.new("RGBA", (120, 180), (180, 100, 60, 255)).save(assets / "puppets" / "hero" / "body_stand.png")
            for hn in ("closed", "wide"):
                Image.new("RGBA", (60, 60), (240, 200, 160, 255)).save(assets / "puppets" / "hero" / "heads" / f"{hn}.png")

            rig_json = assets / "puppets" / "detached_rigs.json"
            rig_json.write_text(
                json.dumps(
                    {
                        "hero": {
                            "head_dir": "puppets/hero/heads",
                            "head_names": ["closed", "wide"],
                            "head": {"neck_pivot": [30, 55]},
                            "bodies": {
                                "stand": {
                                    "img": "puppets/hero/body_stand.png",
                                    "natural_facing": "right",
                                    "neck_socket": [60, 40],
                                    "feet": [60, 178],
                                    "boots": [[45, 178, 16], [75, 178, 16]],
                                    "head_scale": 1.0,
                                }
                            },
                        }
                    }
                ),
                encoding="utf-8",
            )
            out_dir = td_p / "qa"
            stdout_buf, stderr_buf = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout_buf), redirect_stderr(stderr_buf):
                rc = calibrate_rig.main(
                    [
                        "--mode",
                        "detached",
                        "--rig-json",
                        str(rig_json),
                        "--char",
                        "hero",
                        "--assets-root",
                        str(assets),
                        "--out-dir",
                        str(out_dir),
                        "--save-singles",
                        "--upscale",
                        "2",
                    ]
                )
            self.assertEqual(rc, 0)
            rep = json.loads(stdout_buf.getvalue())
            self.assertEqual(rep["mode"], "detached")
            self.assertEqual(len(rep["singles"]), 4)  # 2 heads x (nat + flip)
            self.assertEqual(len(rep["full_plates"]), 2)

    def test_unmirror_rect_keeps_badge_right_reading_for_all_four_flip_parities(self) -> None:
        # Build a body with an asymmetric badge: red on left half, blue on right half.
        body = Image.new("RGBA", (100, 120), (80, 80, 80, 255))
        for y in range(40, 60):
            for x in range(20, 30):
                body.putpixel((x, y), (255, 0, 0, 255))  # red left
            for x in range(30, 40):
                body.putpixel((x, y), (0, 0, 255, 255))  # blue right
        head = Image.new("RGBA", (40, 40), (220, 200, 180, 255))
        head_spec = {"neck_pivot": [20, 38]}

        for facing in ("right", "left"):
            b_spec = {
                "natural_facing": facing,
                "neck_socket": [50, 25],
                "head_scale": 1.0,
                "unmirror_rect": [20, 40, 20, 20],
            }
            for flip_x in (False, True):
                canvas, _ = calibrate_rig._compose_detached_frame(
                    body, head, b_spec, head_spec, head_behind_collar=False, flip_x=flip_x, show_guides=False
                )
                # Locate red and blue pixel centers on the rendered canvas: red must ALWAYS be left of blue.
                red_xs, blue_xs = [], []
                px = canvas.load()
                for y in range(canvas.height):
                    for x in range(canvas.width):
                        r, g, b, _ = px[x, y]
                        if r > 220 and b < 30 and g < 30:
                            red_xs.append(x)
                        elif b > 220 and r < 30 and g < 30:
                            blue_xs.append(x)
                self.assertTrue(red_xs and blue_xs, f"Badge missing for facing={facing}, flip_x={flip_x}")
                self.assertLess(
                    sum(red_xs) / len(red_xs),
                    sum(blue_xs) / len(blue_xs),
                    f"Badge mirrored for facing={facing}, flip_x={flip_x}",
                )

    def test_bones_mode_out_stress_fails_when_biped_parts_missing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = pathlib.Path(td)
            assets = td_p / "assets"
            assets.mkdir()
            Image.new("RGBA", (40, 40), (200, 50, 50, 255)).save(assets / "lever.png")
            rig_json = td_p / "lever_rig.json"
            rig_json.write_text(
                json.dumps({"parts": {"lever": {"file": "lever.png", "pivot": [10, 10], "end": [10, 35], "scale": 1.0}}}),
                encoding="utf-8",
            )
            with redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    calibrate_rig.main(
                        [
                            "--mode",
                            "bones",
                            "--rig-json",
                            str(rig_json),
                            "--assets-root",
                            str(assets),
                            "--out-pivots",
                            str(td_p / "piv.jpg"),
                            "--out-stress",
                            str(td_p / "stress.jpg"),
                        ]
                    )


if __name__ == "__main__":
    unittest.main()
