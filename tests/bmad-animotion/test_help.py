"""Unit tests for skills/bmad-animotion/scripts/help.py."""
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

import help as help_cli  # noqa: E402


class TestStandaloneHelp(unittest.TestCase):
    def test_digest_indexes_all_shipped_topics_and_routing(self) -> None:
        out = io.StringIO()
        with redirect_stdout(out):
            rc = help_cli.main(["--digest", "--json"])
        self.assertEqual(rc, 0)
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["skill"], "bmad-animotion")
        self.assertEqual(payload["owner"], "animotion")
        self.assertIn(payload["frontmatter_parser"], ("pyyaml", "stdlib"))
        slugs = [t["slug"] for t in payload["topics"]]
        self.assertEqual(
            slugs,
            [
                "audio-lighting-and-qa",
                "ideation-and-lookdev",
                "sets-rigs-and-preview",
                "tools-models-and-swaps",
                "workflow-and-tiers",
            ],
        )
        self.assertIn("persona", payload["skill_help"])
        self.assertIn("routes", payload["routing"])

    def test_topic_lookup_accepts_bare_and_prefixed_slugs_and_rejects_unknown(self) -> None:
        out = io.StringIO()
        with redirect_stdout(out):
            rc = help_cli.main(["--topic", "tools-models-and-swaps,animotion/workflow-and-tiers", "--json"])
        self.assertEqual(rc, 0)
        payload = json.loads(out.getvalue())
        self.assertEqual(len(payload["topics"]), 2)
        self.assertIn("BiRefNet", payload["topics"][0]["body"])
        self.assertTrue(payload["topics"][0]["related_resolved"])

        with self.assertRaises(SystemExit) as ctx:
            help_cli.main(["--topic", "nonexistent-topic"])
        self.assertIn("Unknown help topic(s)", str(ctx.exception))

    def test_search_ranks_expected_topics_and_handles_no_matches(self) -> None:
        out = io.StringIO()
        with redirect_stdout(out):
            rc = help_cli.main(["--search", "licenses nvidia comfyui", "--json"])
        self.assertEqual(rc, 0)
        payload = json.loads(out.getvalue())
        self.assertGreaterEqual(len(payload["matches"]), 1)
        self.assertEqual(payload["matches"][0]["slug"], "tools-models-and-swaps")

        out2 = io.StringIO()
        with redirect_stdout(out2):
            rc2 = help_cli.main(["--search", "lip-sync voiceover foley", "--json"])
        self.assertEqual(rc2, 0)
        payload2 = json.loads(out2.getvalue())
        self.assertEqual(payload2["matches"][0]["slug"], "audio-lighting-and-qa")

        out3 = io.StringIO()
        with redirect_stdout(out3):
            rc3 = help_cli.main(["--search", "zzznomatchterm", "--json"])
        self.assertEqual(rc3, 0)
        self.assertEqual(json.loads(out3.getvalue())["matches"], [])

    def test_stdlib_frontmatter_fallback_works_on_minimal_standalone_skill(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td) / "demo-agent"
            (root / "help").mkdir(parents=True)
            (root / "help" / "overview.md").write_text(
                '---\ntitle: "Overview"\nwhen: "Getting started"\ntags: [demo, intro]\nrelated: []\n---\n\n# Overview\n\nHello standalone.\n',
                encoding="utf-8",
            )
            meta, body = help_cli._parse_frontmatter_stdlib((root / "help" / "overview.md").read_text(encoding="utf-8"))
            self.assertEqual(meta["title"], "Overview")
            self.assertEqual(meta["tags"], ["demo", "intro"])
            self.assertIn("Hello standalone.", body)

            out = io.StringIO()
            with redirect_stdout(out):
                rc = help_cli.main(["--skill-root", str(root), "--digest"])
            self.assertEqual(rc, 0)
            self.assertIn("demo-agent/overview", out.getvalue())


if __name__ == "__main__":
    unittest.main()
