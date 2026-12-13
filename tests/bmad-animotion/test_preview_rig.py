"""Unit tests for skills/bmad-animotion/scripts/preview_rig.py."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[2] / "skills" / "bmad-animotion" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import preview_rig  # noqa: E402


class TestPreviewRig(unittest.TestCase):
    def test_resolve_rig_from_project_directory(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = pathlib.Path(td)
            puppets = proj / "assets" / "puppets"
            puppets.mkdir(parents=True)
            rig_file = puppets / "detached_rigs.json"
            rig_file.write_text("{}", encoding="utf-8")
            rig_p, assets_p = preview_rig.resolve_rig_and_assets(str(proj), "", "assets")
            self.assertEqual(rig_p, rig_file.resolve())
            self.assertEqual(assets_p, (proj / "assets").resolve())

    def test_resolve_rig_missing_raises_system_exit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(SystemExit):
                preview_rig.resolve_rig_and_assets(td, "", "assets")

    def test_assets_runtime_directory_exists(self) -> None:
        assets_dir = preview_rig.SKILL_ROOT / "assets"
        self.assertTrue((assets_dir / "rigs.js").is_file())
        self.assertTrue((assets_dir / "utils.js").is_file())


if __name__ == "__main__":
    unittest.main()
