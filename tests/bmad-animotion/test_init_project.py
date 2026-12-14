"""Unit tests for skills/bmad-animotion/scripts/init_project.py."""
from __future__ import annotations

import io
import json
import os
import pathlib
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[2] / "skills" / "bmad-animotion" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import init_project  # noqa: E402


class TestInitProject(unittest.TestCase):
    def test_scaffolds_project_and_copies_assets_js(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = pathlib.Path(td) / "demo-film"
            cfg_path = pathlib.Path(td) / "config.json"
            out = io.StringIO()
            with mock.patch.dict(os.environ, {"ANIMOTION_CONFIG_PATH": str(cfg_path)}):
                with redirect_stdout(out):
                    rc = init_project.main(
                        ["--dir", str(proj), "--title", "Demo Film", "--tier", "cinematic", "--fps", "30", "--target-lufs", "-24.0", "--json"]
                    )
            self.assertEqual(rc, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["fps"], 30)
            self.assertEqual(payload["resolution"], "1920x1080")
            self.assertEqual(payload["target_lufs"], -24.0)
            self.assertIn("rigs.js", payload["copied_runtime_modules"])
            self.assertIn("webgl-25d.js", payload["copied_runtime_modules"])
            self.assertTrue((proj / "comp" / "shared" / "rigs.js").is_file())
            self.assertTrue((proj / "brief.md").is_file())
            acfg = json.loads((proj / "audio_config.json").read_text(encoding="utf-8"))
            self.assertEqual(acfg["fps"], 30)
            self.assertEqual(acfg["target_lufs"], -24.0)

    def test_uses_saved_standalone_preferences_and_resolution_flag(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = pathlib.Path(td) / "config.json"
            cfg_path.write_text(
                json.dumps(
                    {
                        "preferences": {
                            "default_resolution": "3840x2160",
                            "default_tier": "obsessive",
                            "default_fps": 30,
                            "target_lufs": -16.0,
                        }
                    }
                ),
                encoding="utf-8",
            )
            proj = pathlib.Path(td) / "pref-film"
            out = io.StringIO()
            with mock.patch.dict(os.environ, {"ANIMOTION_CONFIG_PATH": str(cfg_path)}):
                with redirect_stdout(out):
                    rc = init_project.main(["--dir", str(proj), "--title", "Pref Film", "--json"])
            self.assertEqual(rc, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["resolution"], "3840x2160")
            self.assertEqual(payload["tier"], "obsessive")
            self.assertEqual(payload["fps"], 30)
            self.assertEqual(payload["target_lufs"], -16.0)
            brief_text = (proj / "brief.md").read_text(encoding="utf-8")
            self.assertIn("resolution: 3840x2160", brief_text)
            self.assertIn("craft_tier: obsessive", brief_text)

            # Explicit CLI --resolution overrides saved preference
            proj2 = pathlib.Path(td) / "vertical-film"
            out2 = io.StringIO()
            with mock.patch.dict(os.environ, {"ANIMOTION_CONFIG_PATH": str(cfg_path)}):
                with redirect_stdout(out2):
                    rc2 = init_project.main(
                        ["--dir", str(proj2), "--title", "Vertical", "--resolution", "1080x1920", "--json"]
                    )
            self.assertEqual(rc2, 0)
            self.assertEqual(json.loads(out2.getvalue())["resolution"], "1080x1920")
            self.assertIn("resolution: 1080x1920", (proj2 / "brief.md").read_text(encoding="utf-8"))

    def test_help_succeeds_even_with_corrupt_config_and_rejects_zero_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = pathlib.Path(td) / "config.json"
            cfg_path.write_text("{corrupt", encoding="utf-8")
            out = io.StringIO()
            with mock.patch.dict(os.environ, {"ANIMOTION_CONFIG_PATH": str(cfg_path)}):
                with redirect_stdout(out):
                    with self.assertRaises(SystemExit) as ctx:
                        init_project.main(["--help"])
            self.assertEqual(ctx.exception.code, 0)
            self.assertIn("--resolution", out.getvalue())

            cfg_path.unlink()
            with mock.patch.dict(os.environ, {"ANIMOTION_CONFIG_PATH": str(cfg_path)}):
                rc = init_project.main(["--dir", str(pathlib.Path(td) / "bad"), "--resolution", "0x1080"])
            self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
