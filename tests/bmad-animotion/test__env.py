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

    def test_get_preferences_merges_saved_over_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = pathlib.Path(td) / "config.json"
            with mock.patch.dict(os.environ, {"ANIMOTION_CONFIG_PATH": str(cfg_path)}):
                self.assertEqual(_env.get_preferences()["default_resolution"], "1920x1080")
                self.assertEqual(_env.get_preferences()["default_tier"], "living")
                _env.save_config({"preferences": {"default_resolution": "3840x2160", "default_tier": "obsessive"}})
                prefs = _env.get_preferences()
                self.assertEqual(prefs["default_resolution"], "3840x2160")
                self.assertEqual(prefs["default_tier"], "obsessive")
                self.assertEqual(prefs["default_fps"], 24)
                self.assertEqual(prefs["target_lufs"], -14.0)

    def test_get_preferences_ignores_malformed_values_and_parse_resolution_rejects_zero(self) -> None:
        self.assertIsNone(_env.parse_resolution("0x0"))
        self.assertIsNone(_env.parse_resolution("0x1080"))
        self.assertIsNone(_env.parse_resolution("1920x0"))
        self.assertEqual(_env.parse_resolution("01920X01080"), "1920x1080")
        bad_cfg = {
            "preferences": {
                "default_resolution": "",
                "default_tier": "bogus",
                "default_fps": True,
                "target_lufs": "loud",
                "projects_folder": "  /tmp/films  ",
            }
        }
        prefs = _env.get_preferences(bad_cfg)
        self.assertEqual(prefs["default_resolution"], "1920x1080")
        self.assertEqual(prefs["default_tier"], "living")
        self.assertEqual(prefs["default_fps"], 24)
        self.assertEqual(prefs["target_lufs"], -14.0)
        self.assertEqual(prefs["projects_folder"], "/tmp/films")
        self.assertEqual(_env.get_preferences({"preferences": ["not-a-dict"]}), _env.DEFAULT_PREFERENCES)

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

    def test_nvidia_vram_caps_recommended_packs_before_torch_install(self) -> None:
        with (
            mock.patch.object(_env.platform, "system", return_value="Windows"),
            mock.patch.object(_env.platform, "machine", return_value="AMD64"),
            mock.patch.object(_env, "_detect_ram_gb", return_value=(64.0, None)),
            mock.patch.object(_env, "_detect_ffmpeg_hw_encoders", return_value=(["h264_nvenc"], None)),
            mock.patch.object(_env, "_detect_nvidia_vram_gb", return_value=(8.0, None)),
        ):
            hw = _env.detect_hardware_profile()
            self.assertEqual(hw["device"], "cuda")
            self.assertEqual(hw["cuda_vram_gb"], 8.0)
            self.assertEqual(hw["recommended_packs"], ["core", "cleanplate"])

    def test_nvidia_vram_probe_error_recorded_in_probe_errors(self) -> None:
        with (
            mock.patch.object(_env.platform, "system", return_value="Linux"),
            mock.patch.object(_env.platform, "machine", return_value="x86_64"),
            mock.patch.object(_env, "_detect_ram_gb", return_value=(32.0, None)),
            mock.patch.object(_env, "_detect_ffmpeg_hw_encoders", return_value=([], None)),
            mock.patch.object(_env, "_detect_nvidia_vram_gb", return_value=(None, "nvidia-smi timed out")),
        ):
            hw = _env.detect_hardware_profile()
            self.assertEqual(hw["probe_errors"]["nvidia_vram"], "nvidia-smi timed out")

    def test_resolve_hyperframes_cmd_uses_resolved_npx_path(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            with (
                mock.patch.object(_env, "load_config", return_value={}),
                mock.patch.object(_env.shutil, "which", side_effect=lambda name: r"C:\nodejs\npx.cmd" if name == "npx" else None),
            ):
                cmd = _env.resolve_hyperframes_cmd(pathlib.Path(td))
            self.assertEqual(cmd, [r"C:\nodejs\npx.cmd", "--yes", "hyperframes@latest"])

    def test_ensure_venv_python_uses_subprocess_on_windows_not_execve(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fake_py = pathlib.Path(td) / "python.exe"
            fake_py.write_bytes(b"")
            with (
                mock.patch.dict(os.environ, {}, clear=False),
                mock.patch.object(_env, "resolve_venv_python", return_value=fake_py),
                mock.patch.object(_env, "resolve_hf_cache", return_value=pathlib.Path(td) / "hf"),
                mock.patch.object(_env.sys, "platform", "win32"),
                mock.patch.object(_env.subprocess, "call", return_value=0) as m_call,
                mock.patch.object(_env.os, "execve") as m_exec,
            ):
                os.environ.pop("ANIMOTION_NO_REEXEC", None)
                with self.assertRaises(SystemExit) as ctx:
                    _env.ensure_venv_python()
            self.assertEqual(ctx.exception.code, 0)
            m_call.assert_called_once()
            m_exec.assert_not_called()

    def test_place_diffusers_pipeline_offloads_on_low_vram_cuda_only(self) -> None:
        class _Props:
            def __init__(self, gb: float) -> None:
                self.total_memory = int(gb * (1024**3))

        class _Torch:
            def __init__(self, gb: float) -> None:
                self.cuda = mock.Mock()
                self.cuda.is_available.return_value = True
                self.cuda.get_device_properties.return_value = _Props(gb)

        pipe_low = mock.Mock()
        _env.place_diffusers_pipeline(pipe_low, "cuda", _Torch(8.0))
        pipe_low.enable_attention_slicing.assert_called_once()
        pipe_low.enable_model_cpu_offload.assert_called_once()
        pipe_low.to.assert_not_called()

        pipe_high = mock.Mock()
        _env.place_diffusers_pipeline(pipe_high, "cuda", _Torch(24.0))
        pipe_high.enable_model_cpu_offload.assert_not_called()
        pipe_high.to.assert_called_once_with("cuda")

        pipe_err = mock.Mock()
        pipe_err.enable_model_cpu_offload.side_effect = RuntimeError("accelerate missing")
        import io
        from contextlib import redirect_stderr

        err_buf = io.StringIO()
        with redirect_stderr(err_buf):
            _env.place_diffusers_pipeline(pipe_err, "cuda", _Torch(8.0))
        pipe_err.to.assert_called_once_with("cuda")
        self.assertIn("Low-VRAM CPU offload unavailable", err_buf.getvalue())


if __name__ == "__main__":
    unittest.main()
