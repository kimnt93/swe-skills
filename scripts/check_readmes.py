#!/usr/bin/env python3
"""Check src/skills/<name>/README.md: the short page for people who look through the repository.

    python3 scripts/check_readmes.py            # exit 0 = every skill has one in the form

The form, at most 15 lines and 1200 characters:

    # <name of the folder>

    <one or two sentences: what you get>

    **Use it when:** <when, and which `skill` takes the case that is easily mistaken for it>

    **Ask for it like this:** "<a request>" or "<another>", or run `/swe:<name>`.

    **In this folder:**
    - `scripts/<file>`: <what it does>, for every script; then `references/`, `assets/` and `examples/` in a line

A skill that has only SKILL.md leaves the last part out. In it, only paths stand in backticks, as they lie in the folder.
The build leaves these pages out of dist/, so no agent reads them. Standard library only.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[1] / "src" / "skills"
WHEN, ASK, FOLDER = "**Use it when:**", "**Ask for it like this:**", "**In this folder:**"
MAX_LINES, MAX_CHARACTERS = 15, 1200


def listed(folder: Path) -> list[str]:
    """What a person sees in the folder: no hidden file and no cache."""
    return sorted(p.name for p in folder.iterdir() if not p.name.startswith((".", "__"))) if folder.is_dir() else []


def problems(skill: Path, known: set[str]) -> list[str]:
    name, page = skill.name, skill / "README.md"
    if not page.is_file():
        return ["there is no README.md: write one in the form that scripts/check_readmes.py shows"]
    text = page.read_text(encoding="utf-8")
    found = []
    title, _, body = text.partition("\n")
    if title != f"# {name}":
        found.append(f"the title is {title!r}: write '# {name}', the name of the folder")
    if (lines := len(text.splitlines())) > MAX_LINES:
        found.append(f"it is too long: {lines} lines, at most {MAX_LINES}")
    if len(text) > MAX_CHARACTERS:
        found.append(f"it is too long: {len(text)} characters, at most {MAX_CHARACTERS}")

    more = set(listed(skill)) - {"SKILL.md", "README.md"}
    wanted = [WHEN, ASK, FOLDER] if more else [WHEN, ASK]
    marks = "|".join(re.escape(mark) for mark in (WHEN, ASK, FOLDER))
    intro, *rest = re.split(rf"(?m)^({marks})", body)
    parts = dict(zip(rest[::2], rest[1::2]))
    if not intro.strip():
        found.append("a part is missing: one or two sentences under the title that say what you get")
    found += [f"a part is missing: {mark}" for mark in wanted if not parts.get(mark, "").strip()]
    if FOLDER in parts and not more:
        found.append(f"the skill has only SKILL.md: leave out {FOLDER}")
    if [mark for mark in rest[::2] if mark in wanted] != wanted and set(wanted) <= set(parts):
        found.append(f"each part stands once, in this order: {', '.join(wanted)}")

    if ask := parts.get(ASK, "").strip():
        command = "/swe" if name == "router" else f"/swe:{name}"
        if len(re.findall(r'"[^"]+"', ask)) != 2 or f"`{command}`" not in ask:
            found.append(f'{ASK} holds two requests in "quotes" and the command `{command}`')
    for other in re.findall(r"`([a-z0-9]+(?:-[a-z0-9]+)*)`", parts.get(WHEN, "")):
        if other not in known:
            found.append(f"it names the skill {other}, which does not exist")
    paths = {path.rstrip("/") for path in re.findall(r"`([^`]+)`", parts.get(FOLDER, ""))}
    found += [f"it names {path}, which is not in the folder" for path in sorted(paths) if not (skill / path).exists()]
    if FOLDER in parts:
        found += [f"it leaves out scripts/{script}: say what it does" for script in listed(skill / "scripts")
                  if f"scripts/{script}" not in paths]
    return found


def check(skills: Path) -> list[str]:
    known = {p.parent.name for p in skills.glob("*/SKILL.md")}
    return [f"src/skills/{name}/README.md: {problem}" for name in sorted(known) for problem in problems(skills / name, known)]


def main() -> int:
    errors = check(SKILLS)
    for message in errors:
        print("ERROR", message)
    print(f"README.md of every skill checked, {len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
