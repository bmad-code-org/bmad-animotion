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

    def test_configure_persists_providers_and_tool_notes_override(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = pathlib.Path(td) / "config.json"
            tools_dir = pathlib.Path(td) / "tools"
            custom_notes = pathlib.Path(td) / "team-notes.md"
            custom_notes.write_text("# Notes\n", encoding="utf-8")
            env = {"ANIMOTION_CONFIG_PATH": str(cfg_path), "ANIMOTION_TOOLS_DIR": str(tools_dir)}
            out1 = io.StringIO()
            with (
                mock.patch.dict(os.environ, env),
                mock.patch.object(doctor, "detect_local_image_endpoints", return_value=[]) as m_probe,
            ):
                with redirect_stdout(out1):
                    doctor.main(
                        [
                            "--configure",
                            "--image-provider",
                            "host-agent",
                            "--voice-provider",
                            "local-kokoro",
                            "--music-provider",
                            "byo-audio",
                            "--sfx-provider",
                            "local-ai",
                            "--default-resolution",
                            "3840x2160",
                            "--default-tier",
                            "cinematic",
                            "--default-fps",
                            "24",
                            "--target-lufs",
                            "-14.0",
                            "--tool-notes-path",
                            str(custom_notes),
                            "--json",
                        ]
                    )
                rep1 = json.loads(out1.getvalue())
                self.assertFalse(rep1["needs_first_run_onboarding"])
                self.assertEqual(rep1["missing_preferences"], [])
                self.assertEqual(rep1["providers"]["image"], "host-agent")
                self.assertEqual(rep1["preferences"]["default_resolution"], "3840x2160")
                self.assertEqual(rep1["preferences"]["default_tier"], "cinematic")
                self.assertEqual(rep1["tool_notes_path"], str(custom_notes))
                self.assertTrue(rep1["tool_notes_exists"])
                self.assertTrue(rep1["local_endpoints_probed"])
                m_probe.assert_called_once()

                # Default offline preflight does not probe localhost endpoints and preserves providers & preferences.
                m_probe.reset_mock()
                out2 = io.StringIO()
                with redirect_stdout(out2):
                    doctor.main(["--json", "--no-save-profile"])
                rep2 = json.loads(out2.getvalue())
                self.assertEqual(rep2["providers"]["image"], "host-agent")
                self.assertEqual(rep2["preferences"]["default_resolution"], "3840x2160")
                self.assertFalse(rep2["local_endpoints_probed"])
                m_probe.assert_not_called()

    def test_status_mode_flags_missing_preferences_even_when_providers_configured(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = pathlib.Path(td) / "config.json"
            tools_dir = pathlib.Path(td) / "tools"
            cfg_path.write_text(
                json.dumps(
                    {
                        "providers": {
                            "image": "host-agent",
                            "voice": "local-kokoro",
                            "music": "byo-audio",
                            "sfx": "local-ai",
                        }
                    }
                ),
                encoding="utf-8",
            )
            env = {"ANIMOTION_CONFIG_PATH": str(cfg_path), "ANIMOTION_TOOLS_DIR": str(tools_dir)}
            out = io.StringIO()
            with mock.patch.dict(os.environ, env):
                with redirect_stdout(out):
                    rc = doctor.main(["--status", "--json"])
            self.assertEqual(rc, 0)
            rep = json.loads(out.getvalue())
            self.assertTrue(rep["config_exists"])
            self.assertEqual(rep["missing_providers"], [])
            self.assertEqual(rep["missing_preferences"], ["default_resolution", "default_tier", "default_fps"])
            self.assertTrue(rep["needs_first_run_onboarding"])
            self.assertEqual(rep["effective_preferences"]["default_resolution"], "1920x1080")

    def test_configure_rejects_invalid_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = pathlib.Path(td) / "config.json"
            env = {"ANIMOTION_CONFIG_PATH": str(cfg_path), "ANIMOTION_TOOLS_DIR": str(pathlib.Path(td) / "tools")}
            for bad_res in ("4k-ish", "0x0", "1920x0"):
                err = io.StringIO()
                with (
                    mock.patch.dict(os.environ, env),
                    mock.patch.object(doctor, "detect_local_image_endpoints", return_value=[]),
                ):
                    with redirect_stderr(err):
                        rc = doctor.main(["--configure", "--default-resolution", bad_res])
                self.assertEqual(rc, 1)
                self.assertIn("invalid --default-resolution", err.getvalue())

    def test_status_rejects_incompatible_mutating_flags(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = pathlib.Path(td) / "config.json"
            env = {"ANIMOTION_CONFIG_PATH": str(cfg_path), "ANIMOTION_TOOLS_DIR": str(pathlib.Path(td) / "tools")}
            err = io.StringIO()
            with mock.patch.dict(os.environ, env):
                with redirect_stderr(err):
                    rc = doctor.main(["--status", "--tools-root", str(pathlib.Path(td) / "other")])
            self.assertEqual(rc, 1)
            self.assertIn("read-only", err.getvalue())
            self.assertFalse(cfg_path.exists())

    def test_check_updates_detects_newer_versions_and_offline_graceful(self) -> None:
        installed = {"hyperframes": "0.4.2", "transformers": "4.49.0"}
        fake_venv = pathlib.Path("/tmp/fake/bin/python")

        def fake_fetch(url: str, timeout: float = 4.0) -> dict:
            if "npmjs" in url:
                return {"version": "0.5.0"}
            return {"info": {"version": "4.49.0"}}

        with mock.patch.object(doctor, "_fetch_json", side_effect=fake_fetch):
            updates, errors = doctor.check_tool_updates(installed, fake_venv)
        self.assertEqual(errors, {})
        self.assertEqual(len(updates), 1)
        self.assertEqual(updates[0]["tool"], "hyperframes")
        self.assertEqual(updates[0]["latest"], "0.5.0")

        with mock.patch.object(doctor, "_fetch_json", side_effect=OSError("offline")):
            updates_off, errors_off = doctor.check_tool_updates(installed, fake_venv)
        self.assertEqual(updates_off, [])
        self.assertIn("hyperframes", errors_off)

    def test_extract_version_handles_v_prefix_and_ffmpeg_strings(self) -> None:
        self.assertEqual(doctor.extract_version("v22.15.0"), "22.15.0")
        self.assertEqual(doctor.extract_version("ffmpeg version 7.1.1 Copyright"), "7.1.1")
        self.assertEqual(doctor.extract_version("uv 0.13.10"), "0.13.10")

    def test_version_changes_and_tool_notes_path_reported(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_path = pathlib.Path(td) / "config.json"
            notes_path = pathlib.Path(td) / "tool-notes.md"
            notes_path.write_text("# Annie Tool Notes\n", encoding="utf-8")
            cfg_path.write_text(
                json.dumps({"last_seen_versions": {"hyperframes": "0.4.0", "transformers": "4.48.0"}}),
                encoding="utf-8",
            )
            env = {
                "ANIMOTION_CONFIG_PATH": str(cfg_path),
                "ANIMOTION_TOOLS_DIR": str(pathlib.Path(td) / "tools"),
            }
            out = io.StringIO()
            with (
                mock.patch.dict(os.environ, env),
                mock.patch.object(
                    doctor,
                    "detect_installed_versions",
                    return_value={"hyperframes": "0.5.0", "transformers": "4.48.0"},
                ),
            ):
                with redirect_stdout(out):
                    doctor.main(["--json", "--no-save-profile"])
            rep = json.loads(out.getvalue())
            self.assertEqual(rep["tool_notes_path"], str(notes_path))
            self.assertTrue(rep["tool_notes_exists"])
            self.assertEqual(
                rep["version_changes"],
                [{"tool": "hyperframes", "previous": "0.4.0", "current": "0.5.0"}],
            )

    def test_detect_local_image_endpoints_detects_comfyui_and_ignores_unreachable(self) -> None:
        def fake_fetch(url: str, timeout: float = 0.5) -> dict:
            if "8188" in url:
                return {"system": {"comfyui_version": "0.3.0"}}
            raise OSError("connection refused")

        with mock.patch.object(doctor, "_fetch_json", side_effect=fake_fetch):
            found = doctor.detect_local_image_endpoints()
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["provider"], "local-comfyui")
        self.assertEqual(found[0]["endpoint"], "http://127.0.0.1:8188")

    def test_install_core_uses_uv_torch_backend_auto(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tools_root = pathlib.Path(td) / "tools"
            hf_cache = pathlib.Path(td) / "hf"
            calls: list[list[str]] = []

            def fake_run(cmd: list[str], **kwargs) -> None:
                calls.append(cmd)

            with (
                mock.patch.object(doctor.shutil, "which", return_value="/usr/bin/uv"),
                mock.patch.object(doctor.subprocess, "run", side_effect=fake_run),
            ):
                doctor.install_packs(["core"], tools_root, hf_cache, log_stream=io.StringIO())
            torch_cmds = [c for c in calls if "--torch-backend" in c]
            self.assertEqual(len(torch_cmds), 1)
            self.assertIn("auto", torch_cmds[0])
            self.assertIn("torch", torch_cmds[0])

    def test_inspect_project_state_parses_brief_frontmatter_and_active_gate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = pathlib.Path(td)
            (proj / "brief.md").write_text(
                "---\ntitle: Sample Film\ncraft_tier: cinematic\nfps: 24\ntarget_lufs: -16.0\n---\n\n# Brief\n",
                encoding="utf-8",
            )
            (proj / "assets" / "sets").mkdir(parents=True)
            (proj / "assets" / "sets" / "sets.json").write_text('{"studio": {"planes": []}}\n', encoding="utf-8")
            state = doctor.inspect_project_state(proj)
            self.assertTrue(state["exists"])
            self.assertEqual(state["active_gate"], "audio")
            self.assertEqual(state["brief_frontmatter"]["craft_tier"], "cinematic")
            self.assertEqual(state["brief_frontmatter"]["fps"], 24)
            self.assertIsNone(state["sets_error"])

    def test_inspect_project_state_reports_corrupt_sets_json_error(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = pathlib.Path(td)
            (proj / "assets" / "sets").mkdir(parents=True)
            (proj / "assets" / "sets" / "sets.json").write_text("{corrupt", encoding="utf-8")
            state = doctor.inspect_project_state(proj)
            self.assertFalse(state["artifacts"]["sets_populated"])
            self.assertIsNotNone(state["sets_error"])


if __name__ == "__main__":
    unittest.main()
