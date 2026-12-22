#!/usr/bin/env python3
"""Generate docs/skills.md (every skill in one line, from its own `metadata.summary`, with a link to it) and the .github
copies of the issue and PR templates.

    python3 scripts/gen_docs.py            write them (make docs)
    python3 scripts/gen_docs.py --check    exit 1 when one is out of date (make test runs it)

The names are the default plugin's (plugin.env).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "src" / "skills"
OUT = ROOT / "docs" / "skills.md"
GROUPS = (
    ("start", "Start here"),
    ("process", "Process and proof"),
    ("language", "Languages"),
    ("data", "Data"),
    ("platform", "API and deployment"),
    ("observability", "Observability"),
)


def plugin_name() -> str:
    match = re.search(r"^\s*PLUGIN_NAME\s*\??=\s*(\S+)", (ROOT / "plugin.env").read_text(encoding="utf-8"), re.M)
    return match.group(1) if match else "swe"


def field(skill: str, pattern: str) -> str:
    match = re.search(pattern, (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8"), re.M)
    if not match:
        sys.exit(f"gen_docs: {skill} has no metadata.group or metadata.summary")
    return match.group(1)


def render() -> str:
    name = plugin_name()
    skills = sorted(p.parent.name for p in SKILLS.glob("*/SKILL.md"))
    groups = {skill: field(skill, r"^  group:\s*(\S+)") for skill in skills}
    summaries = {skill: field(skill, r'^  summary:\s*"(.*)"\s*$') for skill in skills}
    out = [
        "# Skills",
        "",
        f"{len(skills)} skills in {len(GROUPS)} groups. Name one as `/{name}:<skill>` in Claude Code, `${name}:<skill>` in Codex,",
        f"`/skill:<skill>` in omp, `{name}-<skill>` elsewhere; the entry point is `{name}`.",
        "",
        "Written by `make docs` from each skill's `metadata.summary`: change it there, not here.",
        "",
    ]
    for key, label in GROUPS:
        out += [f"## {label}", "", "| Skill | What it does |", "|---|---|"]
        for skill in skills:
            if groups[skill] == key:
                shown = name if skill == "router" else skill
                out.append(f"| [{shown}](../src/skills/{skill}/SKILL.md) | {summaries[skill]} |")
        out.append("")
    return "\n".join(out).rstrip().replace("@PLUGIN@", name) + "\n"


def github_templates() -> dict[Path, str]:
    """The .github templates the project skill installs: copies of the one PR and planning templates."""
    base = SKILLS / "project" / "assets" / "github"
    pr = (SKILLS / "work-package" / "assets" / "pr.template.md").read_text(encoding="utf-8")
    card = (SKILLS / "write-issue" / "assets" / "planning.template.md").read_text(encoding="utf-8")
    out = {base / "pull_request_template.md": pr}
    for name, title, about, label in (("bug", "Bug", "Something behaves wrongly", "bug"),
                                      ("feature", "Feature", "A behaviour a user or caller can observe", "enhancement")):
        out[base / "ISSUE_TEMPLATE" / f"{name}.md"] = f'---\nname: {title}\nabout: {about}\nlabels: ["{label}"]\n---\n\n{card}'
    return out


def main() -> int:
    outputs = {OUT: render(), **github_templates()}
    if "--check" in sys.argv[1:]:
        stale = [path for path, text in outputs.items() if not path.exists() or path.read_text(encoding="utf-8") != text]
        for path in stale:
            print(f"{path.relative_to(ROOT)} is out of date: run make docs")
        if not stale:
            print("docs/skills.md and the .github templates are up to date")
        return 1 if stale else 0
    for path, text in outputs.items():
        path.write_text(text, encoding="utf-8")
        print(f"wrote {path.relative_to(ROOT)} ({text.count(chr(10))} lines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
