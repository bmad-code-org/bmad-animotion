"""Unit tests for skills/bmad-animotion/scripts/_env.py."""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[2] / "skills" / "bmad-animotion" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import _env  # noqa: E402


class TestEnv(unittest.TestCase):
    def test_load_and_save_config_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = pathlib.Path(td) / "config.json"
            with mock.patch.dict(os.environ, {"ANIMOTION_CONFIG_PATH": str(cfg_path)}):
                self.assertEqual(_env.load_config(), {})
                _env.save_config({"tools_root": "/tmp/tools", "defaults": {"fps": 30}})
                loaded = _env.load_config()
                self.assertEqual(loaded["defaults"]["fps"], 30)

    def test_load_config_raises_on_corrupt_json(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = pathlib.Path(td) / "config.json"
            cfg_path.write_text("{not-json", encoding="utf-8")
            with mock.patch.dict(os.environ, {"ANIMOTION_CONFIG_PATH": str(cfg_path)}):
                with self.assertRaises(_env.ConfigError):
                    _env.load_config()

    def test_load_config_raises_on_non_object(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = pathlib.Path(td) / "config.json"
            cfg_path.write_text(json.dumps([1, 2, 3]), encoding="utf-8")
            with mock.patch.dict(os.environ, {"ANIMOTION_CONFIG_PATH": str(cfg_path)}):
                with self.assertRaises(_env.ConfigError):
                    _env.load_config()

    def test_detect_hardware_profile_uses_kokoro_not_onnx_off_apple_silicon(self) -> None:
        with (
            mock.patch.object(_env.platform, "system", return_value="Linux"),
            mock.patch.object(_env.platform, "machine", return_value="x86_64"),
            mock.patch.object(_env, "_detect_ram_gb", return_value=(None, "probe failed")),
            mock.patch.object(_env, "_detect_ffmpeg_hw_encoders", return_value=([], None)),
        ):
            hw = _env.detect_hardware_profile()
            self.assertEqual(hw["kokoro_backend"], "kokoro")
            self.assertIsNone(hw["ram_gb"])
            self.assertIn("ram", hw["probe_errors"])

    def test_resolve_tool_notes_path_follows_config_dir_and_override(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = pathlib.Path(td) / "config.json"
            with mock.patch.dict(os.environ, {"ANIMOTION_CONFIG_PATH": str(cfg_path)}, clear=False):
                os.environ.pop("ANIMOTION_TOOL_NOTES_PATH", None)
                self.assertEqual(_env.resolve_tool_notes_path(), pathlib.Path(td) / "tool-notes.md")
            override = pathlib.Path(td) / "custom-notes.md"
            with mock.patch.dict(os.environ, {"ANIMOTION_TOOL_NOTES_PATH": str(override)}, clear=False):
                self.assertEqual(_env.resolve_tool_notes_path(), override)


if __name__ == "__main__":
    unittest.main()
