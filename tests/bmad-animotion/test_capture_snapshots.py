"""Unit tests for skills/bmad-animotion/scripts/capture_snapshots.py."""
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

import capture_snapshots  # noqa: E402


class TestCaptureSnapshots(unittest.TestCase):
    def test_dry_run_deduplicates_chapter_local_timestamps_and_builds_keep_commands(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = pathlib.Path(td)
            qa_dir = proj / "qa"
            qa_dir.mkdir()
            manifest = {
                "wide_samples": [
                    {"chapter": "ch01_open", "label": "open", "local_ts": 1.5, "ts": 1.5},
                    {"chapter": "ch02_shop", "label": "shop", "local_ts": 0.0, "ts": 12.0},
                ],
                "crops": [
                    {"chapter": "ch01_open", "group": "faces", "label": "hero_a", "local_ts": 1.5, "ts": 1.5, "box": [0, 0, 100, 100]},
                    {"chapter": "ch02_shop", "group": "faces", "label": "hero_b", "local_ts": 2.25, "ts": 14.25, "box": [0, 0, 100, 100]},
                ],
            }
            m_path = qa_dir / "qa_targets.json"
            m_path.write_text(json.dumps(manifest), encoding="utf-8")

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = capture_snapshots.main(
                    ["--project", str(proj), "--manifest", str(m_path), "--out-dir", "qa/snapshots", "--dry-run", "--json"]
                )
            self.assertEqual(rc, 0)
            rep = json.loads(buf.getvalue())
            self.assertTrue(rep["dry_run"])
            self.assertEqual(rep["total_frames"], 3)
            self.assertEqual([c["chapter"] for c in rep["chapters"]], ["ch01_open", "ch02_shop"])
            self.assertEqual(rep["chapters"][0]["timestamps"], [1.5])
            self.assertEqual(rep["chapters"][1]["timestamps"], [0.0, 2.25])
            self.assertIn("--keep", rep["chapters"][1]["cmd"])
            self.assertIn("--no-end", rep["chapters"][1]["cmd"])
            self.assertIn("0,2.25", rep["chapters"][1]["cmd"])
            self.assertTrue(rep["chapters"][1]["expected_files"][0].endswith("at-0s.png"))
            self.assertTrue(rep["chapters"][1]["expected_files"][1].endswith("at-2.25s.png"))

    def test_missing_chapter_in_manifest_exits_nonzero(self) -> None:
        with self.assertRaises(SystemExit):
            capture_snapshots.collect_chapter_targets({"wide_samples": [{"local_ts": 1.0}]})


if __name__ == "__main__":
    unittest.main()
