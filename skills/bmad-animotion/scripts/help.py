#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""
Standalone single-skill help reader for BMad skills and agents.

Reads this skill's own `bmod.toml` (`[skill.help]`), `help/routing.toml`, and
`help/<topic>.md` YAML frontmatter (`title`, `when`, `tags`, `related`) so a
standalone agent can index and query its help files without `_bmad/` installed,
using the exact same files that `bmad`'s `knowledge.py` indexes in multi-module installs.

Usage:
  uv run "{skill-root}/scripts/help.py" --digest
  uv run "{skill-root}/scripts/help.py" --topic tools-models-and-swaps
  uv run "{skill-root}/scripts/help.py" --search "licenses nvidia comfyui"
  uv run "{skill-root}/scripts/help.py" --digest --json
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import tomllib
from typing import Any

sys.dont_write_bytecode = True

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

SKILL_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _parse_frontmatter_stdlib(text: str) -> tuple[dict[str, Any], str]:
    """Minimal stdlib YAML frontmatter parser when PyYAML is unavailable."""
    cleaned = text.removeprefix("\ufeff")
    lines = cleaned.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return {}, cleaned
    end_idx = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end_idx is None:
        raise ValueError("frontmatter is not terminated")
    meta: dict[str, Any] = {}
    for raw_line in lines[1:end_idx]:
        line = raw_line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        k, v = line.split(":", 1)
        key = k.strip()
        val = v.strip()
        if val.startswith("[") and val.endswith("]"):
            inner = val[1:-1].strip()
            items = [p.strip().strip("\"'") for p in inner.split(",") if p.strip()] if inner else []
            meta[key] = items
        elif len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
            meta[key] = val[1:-1]
        else:
            meta[key] = val
    body = "".join(lines[end_idx + 1 :]).lstrip("\r\n")
    return meta, body


def parse_topic_file(path: pathlib.Path) -> tuple[dict[str, Any], str, str]:
    """Parse a `help/<topic>.md` file into `(frontmatter_dict, body, parser_name)`."""
    raw = path.read_text(encoding="utf-8")
    try:
        import frontmatter  # noqa: PLC0415

        try:
            yaml_text, body = frontmatter.split(raw)
        except ValueError as exc:
            if "no frontmatter" in str(exc):
                return {}, raw, "pyyaml"
            raise
        return frontmatter.load(yaml_text), body.lstrip("\r\n"), "pyyaml"
    except ImportError:
        meta, body = _parse_frontmatter_stdlib(raw)
        return meta, body, "stdlib"


def _as_list(val: Any) -> list[str]:
    if isinstance(val, list):
        return [str(v).strip() for v in val if str(v).strip()]
    if isinstance(val, str) and val.strip():
        return [val.strip()]
    return []


def load_skill_help(skill_root: pathlib.Path = SKILL_ROOT) -> dict[str, Any]:
    """Load `bmod.toml`, `help/routing.toml`, and all `help/*.md` topics for `skill_root`."""
    root = skill_root.resolve()
    bmod_path = root / "bmod.toml"
    bmod_data: dict[str, Any] = {}
    if bmod_path.is_file():
        bmod_data = tomllib.loads(bmod_path.read_text(encoding="utf-8-sig"))

    bmod_tbl = bmod_data.get("bmod") if isinstance(bmod_data.get("bmod"), dict) else {}
    skill_tbl = bmod_data.get("skill") if isinstance(bmod_data.get("skill"), dict) else {}
    skill_help = skill_tbl.get("help") if isinstance(skill_tbl.get("help"), dict) else {}
    owner = str(bmod_tbl.get("code") or root.name)

    routing_path = root / "help" / "routing.toml"
    routing_data: dict[str, Any] = {}
    if routing_path.is_file():
        routing_data = tomllib.loads(routing_path.read_text(encoding="utf-8-sig"))

    topics: list[dict[str, Any]] = []
    parser_used = "none"
    help_dir = root / "help"
    if help_dir.is_dir():
        for md in sorted(help_dir.glob("*.md")):
            if md.name == "help.md":
                continue
            meta, body, parser_used = parse_topic_file(md)
            slug = md.stem
            topics.append(
                {
                    "id": f"{owner}/{slug}",
                    "slug": slug,
                    "path": str(md),
                    "title": str(meta.get("title") or slug),
                    "when": str(meta.get("when") or ""),
                    "tags": _as_list(meta.get("tags")),
                    "related": _as_list(meta.get("related")),
                    "body": body.strip(),
                }
            )

    return {
        "skill": root.name,
        "owner": owner,
        "skill_help": skill_help,
        "routing": routing_data,
        "topics": topics,
        "frontmatter_parser": parser_used,
    }


def format_digest(data: dict[str, Any]) -> str:
    lines: list[str] = [f"# Help Digest: {data['skill']} ({len(data['topics'])} topics)"]
    mod = data["routing"].get("module") if isinstance(data["routing"].get("module"), dict) else {}
    sh = data["skill_help"]
    if mod.get("role") or sh.get("when"):
        lines.append("")
        if sh.get("persona"):
            lines.append(f"Persona: {sh['persona']}")
        if mod.get("role"):
            lines.append(f"Role: {mod['role']}")
        elif sh.get("when"):
            lines.append(f"When: {sh['when']}")
        not_for = mod.get("not_for") or sh.get("not_when")
        if not_for:
            lines.append(f"Not for: {not_for}")
        if sh.get("writes"):
            lines.append(f"Writes: {sh['writes']}")

    rules = _as_list(mod.get("rules"))
    if rules:
        lines.append("")
        lines.append("## Routing Rules")
        for r in rules:
            lines.append(f"- {r}")

    routes = data["routing"].get("routes") if isinstance(data["routing"].get("routes"), list) else []
    if routes:
        lines.append("")
        lines.append("## Routes")
        for rt in routes:
            if not isinstance(rt, dict):
                continue
            topic_tag = f" [{rt['topic']}]" if rt.get("topic") else ""
            lines.append(f"- {rt.get('when', '')} -> **{rt.get('recommend', data['skill'])}**{topic_tag}")

    lines.append("")
    lines.append("## Topics (`--topic <slug>` or `--search \"<query>\"`)")
    for t in data["topics"]:
        when = t["when"] or t["title"]
        lines.append(f"- `{t['id']}` (`{t['slug']}`): {when}")
    return "\n".join(lines)


def lookup_topics(data: dict[str, Any], raw_names: str) -> list[dict[str, Any]]:
    by_slug = {t["slug"]: t for t in data["topics"]}
    by_id = {t["id"]: t for t in data["topics"]}
    by_skill_id = {f"{data['skill']}/{t['slug']}": t for t in data["topics"]}

    requested = [n.strip() for n in raw_names.split(",") if n.strip()]
    if not requested:
        raise SystemExit("--topic requires at least one topic slug.")

    found: list[dict[str, Any]] = []
    missing: list[str] = []
    for name in requested:
        hit = by_slug.get(name) or by_id.get(name) or by_skill_id.get(name)
        if hit is None:
            missing.append(name)
            continue
        related_resolved = []
        for rel in hit["related"]:
            rel_slug = rel.split("/", 1)[-1]
            rel_topic = by_id.get(rel) or by_slug.get(rel_slug)
            related_resolved.append(
                {
                    "id": rel,
                    "title": rel_topic["title"] if rel_topic else rel,
                    "when": rel_topic["when"] if rel_topic else "",
                }
            )
        found.append({**hit, "related_resolved": related_resolved})

    if missing:
        avail = ", ".join(t["slug"] for t in data["topics"]) or "(none)"
        raise SystemExit(f"Unknown help topic(s): {', '.join(missing)}. Available: {avail}")
    return found


def search_topics(data: dict[str, Any], query: str, limit: int = 5) -> list[dict[str, Any]]:
    terms = [tok for tok in re.findall(r"[a-z0-9][a-z0-9._-]*", query.lower()) if len(tok) >= 2]
    if not terms:
        raise SystemExit("--search query must include at least one search term.")

    scored: list[tuple[float, dict[str, Any]]] = []
    for t in data["topics"]:
        slug_l = t["slug"].lower()
        title_l = t["title"].lower()
        when_l = t["when"].lower()
        tags_l = " ".join(t["tags"]).lower()
        body_l = t["body"].lower()

        score = 0.0
        matched_terms: list[str] = []
        for term in terms:
            hits = 0.0
            if term in slug_l or term in tags_l:
                hits += 4.0
            if term in when_l:
                hits += 3.0
            if term in title_l:
                hits += 2.5
            if term in body_l:
                hits += 1.0 + min(2.0, body_l.count(term) * 0.25)
            if hits > 0:
                score += hits
                matched_terms.append(term)
        if score > 0:
            scored.append((score, {**t, "score": round(score, 2), "matched_terms": matched_terms}))

    scored.sort(key=lambda pair: (-pair[0], pair[1]["slug"]))
    return [item for _, item in scored[: max(1, limit)]]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Query this skill's standalone help digest, topics, and search index.")
    ap.add_argument("--skill-root", default=str(SKILL_ROOT), help="Skill root folder (defaults to this script's skill).")
    ap.add_argument("--digest", action="store_true", help="Print compact help digest and topic index (default).")
    ap.add_argument("--topic", default="", help="Comma-separated topic slug(s) or `<owner>/<slug>` IDs to read in full.")
    ap.add_argument("--search", default="", help="Search help topics by keyword across frontmatter and body.")
    ap.add_argument("--limit", type=int, default=5, help="Max topics returned by --search (default 5).")
    ap.add_argument("--json", action="store_true", help="Emit machine-readable JSON on stdout.")
    args = ap.parse_args(argv)

    data = load_skill_help(pathlib.Path(args.skill_root))

    if args.topic:
        topics = lookup_topics(data, args.topic)
        if args.json:
            print(json.dumps({"mode": "topic", "skill": data["skill"], "frontmatter_parser": data["frontmatter_parser"], "topics": topics}, indent=2))
        else:
            for idx, t in enumerate(topics):
                if idx:
                    print("\n---\n")
                print(t["body"])
                if t["related_resolved"]:
                    print("\nRelated topics:")
                    for r in t["related_resolved"]:
                        print(f"- `{r['id']}`: {r['when'] or r['title']}")
        return 0

    if args.search:
        matches = search_topics(data, args.search, limit=args.limit)
        if args.json:
            print(
                json.dumps(
                    {
                        "mode": "search",
                        "skill": data["skill"],
                        "query": args.search,
                        "frontmatter_parser": data["frontmatter_parser"],
                        "matches": matches,
                    },
                    indent=2,
                )
            )
        else:
            if not matches:
                print(f"No help topics matched {args.search!r}. Run with --digest to list available topics.")
            else:
                for idx, m in enumerate(matches):
                    if idx:
                        print("\n---\n")
                    print(f"[{m['id']}] (score={m['score']})")
                    print(m["body"])
        return 0

    if args.json:
        digest_topics = [
            {k: t[k] for k in ("id", "slug", "title", "when", "tags", "related")}
            for t in data["topics"]
        ]
        print(
            json.dumps(
                {
                    "mode": "digest",
                    "skill": data["skill"],
                    "owner": data["owner"],
                    "frontmatter_parser": data["frontmatter_parser"],
                    "skill_help": data["skill_help"],
                    "routing": data["routing"],
                    "topics": digest_topics,
                },
                indent=2,
            )
        )
    else:
        print(format_digest(data))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
