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
            self.assertEqual(payload["target_lufs"], -24.0)
            self.assertIn("rigs.js", payload["copied_runtime_modules"])
            self.assertIn("webgl-25d.js", payload["copied_runtime_modules"])
            self.assertTrue((proj / "comp" / "shared" / "rigs.js").is_file())
            self.assertTrue((proj / "brief.md").is_file())
            acfg = json.loads((proj / "audio_config.json").read_text(encoding="utf-8"))
            self.assertEqual(acfg["fps"], 30)
            self.assertEqual(acfg["target_lufs"], -24.0)


if __name__ == "__main__":
    unittest.main()
