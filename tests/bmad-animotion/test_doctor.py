"""Unit tests for skills/bmad-animotion/scripts/doctor.py."""
from __future__ import annotations

import io
import json
import os
import pathlib
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[2] / "skills" / "bmad-animotion" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import doctor  # noqa: E402


class TestDoctor(unittest.TestCase):
    def test_corrupt_config_exits_nonzero(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = pathlib.Path(td) / "config.json"
            cfg_path.write_text("{broken", encoding="utf-8")
            err = io.StringIO()
            with mock.patch.dict(os.environ, {"ANIMOTION_CONFIG_PATH": str(cfg_path)}):
                with redirect_stderr(err):
                    rc = doctor.main(["--json", "--no-save-profile"])
            self.assertEqual(rc, 1)
            self.assertIn("Corrupt", err.getvalue())

    def test_configure_persists_default_fps_and_providers_across_reprobe(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = pathlib.Path(td) / "config.json"
            tools_dir = pathlib.Path(td) / "tools"
            env = {"ANIMOTION_CONFIG_PATH": str(cfg_path), "ANIMOTION_TOOLS_DIR": str(tools_dir)}
            out1 = io.StringIO()
            with mock.patch.dict(os.environ, env):
                with redirect_stdout(out1):
                    doctor.main(
                        [
                            "--configure",
                            "--default-fps",
                            "30",
                            "--image-provider",
                            "host-agent",
                            "--voice-provider",
                            "local-kokoro",
                            "--music-provider",
                            "byo-audio",
                            "--sfx-provider",
                            "local-ai",
                            "--json",
                        ]
                    )
                rep1 = json.loads(out1.getvalue())
                self.assertEqual(rep1["defaults"]["fps"], 30)
                self.assertEqual(rep1["hardware"]["render_defaults"]["stop_motion_fps"], 30)
                self.assertFalse(rep1["needs_first_run_onboarding"])

                # Second run without --default-fps must preserve saved 30 fps.
                out2 = io.StringIO()
                with redirect_stdout(out2):
                    doctor.main(["--configure", "--json"])
                rep2 = json.loads(out2.getvalue())
                self.assertEqual(rep2["defaults"]["fps"], 30)
                self.assertEqual(rep2["hardware"]["render_defaults"]["stop_motion_fps"], 30)


if __name__ == "__main__":
    unittest.main()
