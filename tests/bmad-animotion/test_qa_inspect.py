"""Unit tests for skills/bmad-animotion/scripts/qa_inspect.py."""
from __future__ import annotations

import io
import json
import pathlib
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

import cv2
import numpy as np

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[2] / "skills" / "bmad-animotion" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import qa_inspect  # noqa: E402


class TestQaInspect(unittest.TestCase):
    def test_frames_dir_mode_produces_standalone_upscaled_crops(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = pathlib.Path(td)
            frames = td_p / "snapshots"
            frames.mkdir()
            img = np.full((1080, 1920, 3), 40, dtype=np.uint8)
            cv2.rectangle(img, (200, 100), (400, 300), (0, 200, 255), -1)
            cv2.imwrite(str(frames / "t_1.25.png"), img)

            manifest = {
                "wide_samples": [{"label": "ch01_mid", "ts": 1.25}],
                "crops": [{"group": "faces", "label": "annie_wide", "ts": 1.25, "box": [200, 100, 200, 200]}],
            }
            m_path = td_p / "qa_targets.json"
            m_path.write_text(json.dumps(manifest), encoding="utf-8")
            out_dir = td_p / "audit"

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = qa_inspect.main(
                    [
                        "--frames-dir",
                        str(frames),
                        "--manifest",
                        str(m_path),
                        "--out-dir",
                        str(out_dir),
                        "--save-singles",
                        "--upscale",
                        "2",
                    ]
                )
            self.assertEqual(rc, 0)
            rep = json.loads(buf.getvalue())
            self.assertTrue(rep["all_ok"])
            singles = list((out_dir / "singles").glob("*.jpg"))
            self.assertEqual(len(singles), 1)
            crop_img = cv2.imread(str(singles[0]))
            self.assertEqual(crop_img.shape[:2], (400, 400))

    def test_requires_exactly_one_of_mp4_or_frames_dir(self) -> None:
        with self.assertRaises(SystemExit):
            qa_inspect.main([])


if __name__ == "__main__":
    unittest.main()
