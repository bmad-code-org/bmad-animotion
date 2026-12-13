"""Unit tests for skills/bmad-animotion/scripts/frontmatter.py."""
from __future__ import annotations

import pathlib
import sys
import unittest

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parents[2] / "skills" / "bmad-animotion" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

try:
    import frontmatter  # noqa: E402

    HAS_YAML = True
except ImportError:
    HAS_YAML = False


@unittest.skipUnless(HAS_YAML, "requires pyyaml")
class TestFrontmatter(unittest.TestCase):
    def test_split_and_load_typed_roundtrip(self) -> None:
        doc = "---\ntitle: Test Film\nfps: 24\ncraft_tier: living\n---\n\n# Body\n"
        block, body = frontmatter.split(doc)
        meta = frontmatter.load(block, typed=True)
        self.assertEqual(meta["title"], "Test Film")
        self.assertEqual(meta["fps"], 24)
        self.assertEqual(meta["craft_tier"], "living")
        self.assertIn("# Body", body)


if __name__ == "__main__":
    unittest.main()
