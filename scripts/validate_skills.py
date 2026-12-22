#!/usr/bin/env python3
"""Validate every skill against the rules the agent harnesses enforce.

    python3 scripts/validate_skills.py            # exit 0 = all valid

Checks per skills/<name>/SKILL.md:
  * frontmatter has `name` and `description`; `name` equals the directory name and matches ^[a-z0-9]+(-[a-z0-9]+)*$
    (1-64 chars: the Agent Skills / OpenCode / Codex rule, so no colon in the file: namespacing is added at install time)
  * description is 1-220 characters (a harness cuts a long one off); the few in LONG go up to 1024 (the OpenCode and Codex limit)
  * relative markdown links in every .md file of the skill (and `../other-skill/...`) resolve
  * every `references/*.md` file is linked from the skill's SKILL.md (the router)
  * every path that says it is in a skill exists: `references/x.md`, `<github skill>/scripts/x.py`, `skills/x/...`, in the
    pages and in the comments of the shipped files. A path of the user's own project is left alone (mentioned_paths)
  * every skill, agent and principle that is named exists: "the `x` skill", "`x` and `y` skills", "the `x` agent",
    "use x" at the end of a description's sentence, any playbook-*, and no name of a removed skill (mentioned_names)
  * harness-neutral text: no Cursor-specific terms (tool names, .cursor/ paths, model slugs) and no pstack or other repository names in a skill
  * every skill has `metadata.summary`: one line of at most 100 characters (the tables in the README and the docs use it)
  * no skill sets disable-model-invocation (the router must be able to run every skill)
  * metadata.group is one of start, process, language, data, platform, observability (the router index groups by it)
  * a built stack (build.json present) has no @PLACEHOLDER@ left
Standard library only.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # falls back to a line parser (install PyYAML for the strict check)
    yaml = None

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)#\s]+)(?:#[^)]*)?\)")
NON_PORTABLE = re.compile(
    r"\.cursor/|AskQuestion|subagent_type: ?\"(?:generalPurpose|poteto-agent)|pstack|poteto-mode|cursor/plugins"
    r"|\bgrok-[0-9]|claude-opus-5-5-|run_in_background|environment: \"cloud\"|cursor-team-kit|\bBugbot\b"
)
PLACEHOLDER = re.compile(r"@(?:STACK|SKILL_INDEX|MARKETPLACE|VERSION|OWNER|TITLE|HOMEPAGE|DESCRIPTION)@")
BUILT = (ROOT / "build.json").exists()
GROUPS = ("start", "process", "language", "data", "platform", "observability")

def frontmatter(text: str) -> dict[str, str]:
    match = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not match:
        return {}
    if yaml is not None:  # real YAML: catches `#` comments and `: ` that silently truncate or break a value
        try:
            loaded = yaml.safe_load(match.group(1))
        except yaml.YAMLError as exc:
            return {"_error": str(exc).splitlines()[0]}
        return {k: str(v) for k, v in loaded.items()} if isinstance(loaded, dict) else {}
    data: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if re.match(r"^[A-Za-z_][\w-]*:", line):
            key, _, value = line.partition(":")
            value = value.strip()
            if value[:1] in "\"'" and value[-1:] == value[:1]:
                value = value[1:-1]
            data[key] = value
    return data


# --- the names and paths a page mentions -----------------------------------------------------------------------------
ITEM = r"(?:`/?[a-z0-9]+(?:-[a-z0-9]+)*`|\*\*[a-z0-9]+(?:-[a-z0-9]+)*\*\*)"
KINDS = {"skill": "skill", "approach": "skill", "agent": "agent", "subagent": "agent", "principle": "principle"}
# `a`, `b` (a remark) and `c` skills: every name of the list is meant, also when the line breaks inside it
NAMED = re.compile(rf"{ITEM}(?:(?:\s+\([^()]*\))?(?:,\s+(?:and\s+|or\s+)?|\s+(?:and|or)\s+|/){ITEM})*\s+({'|'.join(KINDS)})s?\b")
PLAIN = re.compile(r"\bthe\s+([a-z0-9]+(?:-[a-z0-9]+)+)\s+skill\b")  # "see the go-code skill", as comments write it
BUILTIN_AGENTS = {"scout"}  # a harness's own read-only agent, named in the harness table
# in a description the names stand without backticks: "for a web app in a browser use web-testing"
SEND_TO = re.compile(r"\bfor\b[^.;:]*?\buse ([a-z0-9]+(?:-[a-z0-9]+)*)(?=[.;,\"]|$)")
PLAYBOOK = re.compile(r"(?<![\w/-])playbook-[a-z]+(?:-[a-z]+)*(?![\w*-])")
# measured: agents find these two skills more often with their longer description than with one of 220 characters
LONG = {"api-cli-testing", "delegate"}
# names that once were skills, for the places where nothing else says that a skill is meant. Add a skill's name here
# when you remove or rename it (names with a hyphen only: `planner` is also a role)
RETIRED = {"py-data", "benchmark-checklist", "data-realtime-metrics", "formal-verify", "verify-maintain", "ci-fixer"}
RETIRED_REF = re.compile(rf"(?<![\w/-])(?:{'|'.join(sorted(RETIRED))})(?![\w-])")
SKILL_DIRS = ("assets", "references", "scripts")
# a path: `<github skill>/scripts/x.py`, `../x/y.md`, `references/x.md`. It ends before a placeholder or a glob
PATH = re.compile(r"(?<![\w./~$}>*-])(?:<[a-z0-9-]+ skill>|[\w.-]+)(?:/[\w.@+-]+)+/?(?P<open>/?[<{*$])?")
MODULE = re.compile(r"`([a-z_]+)\.py`")


def mentioned_names(text: str, known: set[str], agents: set[str], principles: set[str], description: str = "") -> list[tuple[int, str]]:
    """(offset, message) for every skill, agent or principle the text names that does not exist."""
    found = []
    have = {"skill": known, "agent": agents | BUILTIN_AGENTS, "principle": principles}
    for match in NAMED.finditer(text):
        kind = KINDS[match.group(1)]
        for item in re.finditer(ITEM, match.group(0)):
            name = item.group(0).strip("`*/")
            if have[kind] and name not in have[kind]:
                found.append((match.start() + item.start(), {
                    "skill": f"**{name}** skill is not in this stack",
                    "agent": f"`{name}` agent does not exist (agents/ holds {', '.join(sorted(agents))})",
                    "principle": f"**{name}** principle is no page and no entry of the principles skill"}[kind]))
    for match in PLAIN.finditer(text):
        if match.group(1) not in known:
            found.append((match.start(1), f"**{match.group(1)}** skill is not in this stack"))
    for match in PLAYBOOK.finditer(text):
        if match.group(0) not in known:
            found.append((match.start(), f"{match.group(0)} is not a playbook of this stack"))
    for match in RETIRED_REF.finditer(text):
        found.append((match.start(), f"{match.group(0)} is no skill any more"))
    for match in SEND_TO.finditer(description):
        if match.group(1) not in known:
            found.append((max(0, text.find(match.group(0))), f"the description sends to {match.group(1)!r}, which is not a skill"))
    return found


def mentioned_paths(text: str, page: Path, skill: Path, shipped: dict[str, set[str]]) -> list[tuple[int, str]]:
    """(offset, message) for every path that says it is in a skill and is not there.

    A path is checked only when it says where it is: it names a skill (`<x skill>/`, `skills/x/`, `x/references/`) or
    starts with a skill's own folder. Any other path belongs to the project of the user, so it is left alone. So is a
    `scripts/` or `assets/` path that a template of some skill puts into that project.
    """
    found = []
    code = page.suffix != ".md"
    own_dirs = {*SKILL_DIRS, *(file.split("/")[1] for file in shipped[skill.name] if file.count("/") > 1)}
    for match in PATH.finditer(text):
        path = match.group(0)
        if match.group("open"):  # check the folder before the placeholder
            path = path[: match.start("open") - match.start()]
            path = path if path.endswith("/") or match.group("open").startswith("/") else path.rpartition("/")[0]
        parts = [part for part in path.rstrip("/.").split("/") if part]
        if len(parts) < 2:
            continue
        line = text[text.rfind("\n", 0, match.start()) + 1 : (text.find("\n", match.end()) + 1 or len(text) + 1) - 1]
        if "skills" in parts[:-1] and parts[0] in ("skills", "tools", "src"):
            parts = parts[parts.index("skills") + 1 :]
            if parts[0] not in shipped or len(parts) < 2:
                continue
        owner = re.fullmatch(r"<([a-z0-9-]+) skill>", parts[0])
        if owner:
            name = skill.name if owner.group(1) == "this" else owner.group(1)
            if name == "name":  # "<name skill>" explains the notation
                continue
            if name not in shipped:
                found.append((match.start(), f"mentions {match.group(0)}: no such skill"))
                continue
            homes, parts = [skill.parent / name], parts[1:]
        elif parts[0] in shipped and parts[1] in (*SKILL_DIRS, "SKILL.md"):
            homes, parts = [skill.parent / parts[0]], parts[1:]
        elif parts[0] in own_dirs:
            if re.search(r"skills get \S+ --reference $", line[: match.start() - text.rfind("\n", 0, match.start()) - 1]):
                continue  # a page of another program's own guide
            named = [skill.parent / name for name in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", line) if name in shipped]
            homes = [skill, page.parent, *named]
            if page.suffix in (".py", ".go", ".rs", ".ts", ".tsx"):  # a template copied into another skill keeps its comment: look in the skill it comes from
                homes += [skill.parent / name for name, files in shipped.items() if page.name in {f.rpartition("/")[2] for f in files}]
            if parts[0] != "references":
                tail = "/" + "/".join(parts)
                if any(file.endswith(tail) or f"{tail}/" in file for files in shipped.values() for file in files):
                    continue
        elif re.search(r"[a-z](?:assets|references)$", parts[0]) or (parts[1] == "references" and "-" in parts[0]):
            homes = [skill]
        else:
            continue
        rest = "/".join(parts)
        if not any((home / rest).exists() or (code and (home / f"{rest}.md").exists()) for home in homes):
            found.append((match.start(), f"mentions missing path {match.group(0)}"))
    if not code:
        own = shipped[skill.name]
        for match in MODULE.finditer(text):
            name = match.group(1)
            if any(f"/{name}/__init__.py" in file for file in own) and not any(file.endswith(f"/{name}.py") for file in own):
                found.append((match.start(), f"mentions {name}.py, but the skill's template has a package {name}/"))
    return found


def mentions(skills: Path) -> list[str]:
    """The wrong names and paths in every page, script and template of the skills, and in the agents beside them."""
    known = {p.parent.name for p in skills.glob("*/SKILL.md")}
    agents = {p.stem for p in (skills.parent / "agents").glob("*.md")}
    principles = {p.stem for p in (skills / "principles" / "references").glob("*.md")}
    page = skills / "principles" / "SKILL.md"
    if page.exists():  # most principles are one entry of the page: "- **name**: ..."
        principles |= set(re.findall(r"^- \*\*([a-z0-9-]+)\*\*:", page.read_text(encoding="utf-8"), re.M))
    shipped = {name: {f"/{p.relative_to(skills / name).as_posix()}" for p in (skills / name).rglob("*") if p.is_file()} for name in known}
    errors = []
    pages = [(p, skills / p.relative_to(skills).parts[0]) for p in sorted(skills.rglob("*")) if p.is_file()]
    for page, skill in pages:
        if skill.name not in known or page.name.endswith((".lock", "-lock.json")) or page.stat().st_size > 500_000:
            continue
        try:
            text = page.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        description = frontmatter(text).get("description", "") if page.name == "SKILL.md" else ""
        found = mentioned_paths(text, page, skill, shipped)
        found += mentioned_names(text, known, agents, principles, description)
        for offset, message in sorted(set(found)):
            errors.append(f"skills/{page.relative_to(skills).as_posix()}:{text.count(chr(10), 0, offset) + 1}: {message}")
    for page in sorted((skills.parent / "agents").glob("*.md")):
        text = page.read_text(encoding="utf-8")
        for offset, message in sorted(set(mentioned_names(text, known, agents, principles))):
            errors.append(f"agents/{page.name}:{text.count(chr(10), 0, offset) + 1}: {message}")
    return errors


def main() -> int:
    errors: list[str] = []
    names = []
    for skill_md in sorted(SKILLS.glob("*/SKILL.md")):
        directory = skill_md.parent
        name = directory.name
        names.append(name)
        meta = frontmatter(skill_md.read_text(encoding="utf-8"))
        where = f"skills/{name}"
        if "_error" in meta:
            errors.append(f"{where}: frontmatter is not valid YAML ({meta['_error']})")
            continue
        raw = re.search(r"^description:\s*(.*)$", skill_md.read_text(encoding="utf-8"), re.M)
        if raw and not raw.group(1).startswith(("\"", "'", ">", "|")) and (" #" in raw.group(1) or ": " in raw.group(1)):
            errors.append(f"{where}: unquoted description contains ' #' or ': ' (YAML would cut or reject it): quote it")
        if meta.get("name") != name:
            errors.append(f"{where}: frontmatter name {meta.get('name')!r} must equal the directory name")
        if not NAME_RE.match(name) or not 1 <= len(name) <= 64:
            errors.append(f"{where}: name must match {NAME_RE.pattern} and be 1-64 characters")
        description = meta.get("description", "")
        if not description:
            errors.append(f"{where}: description is required")
        elif len(description) > (limit := 1024 if name in LONG else 220):
            errors.append(f"{where}: description is {len(description)} characters (max {limit})")
        text = skill_md.read_text(encoding="utf-8")
        for doc in sorted(directory.rglob("*.md")):
            for target in LINK_RE.findall(doc.read_text(encoding="utf-8")):
                if target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                if not (doc.parent / target).resolve().exists():
                    errors.append(f"{where}/{doc.relative_to(directory)}: broken link {target}")
        for ref in sorted((directory / "references").glob("*.md")) if (directory / "references").is_dir() else []:
            if f"references/{ref.name}" not in text:
                errors.append(f"{where}: references/{ref.name} is not linked from SKILL.md (the agent would never find it)")
    for skill_md in sorted(SKILLS.glob("*/SKILL.md")):
        directory = skill_md.parent
        where = f"skills/{directory.name}"
        meta_text = re.match(r"^---\n(.*?)\n---\n", skill_md.read_text(encoding="utf-8"), re.S)
        group = re.search(r"^  group:\s*(\S+)", meta_text.group(1), re.M) if meta_text else None
        if meta_text and re.search(r"^disable-model-invocation:\s*true", meta_text.group(1), re.M):
            errors.append(f"{where}: disable-model-invocation stops the router (and agents) from running this skill")
        if not group or group.group(1) not in GROUPS:
            errors.append(f"{where}: metadata.group must be one of {', '.join(GROUPS)}")
        summary = re.search(r'^  summary:\s*"(.*)"\s*$', meta_text.group(1), re.M) if meta_text else None
        if not summary or not summary.group(1).strip():
            errors.append(f"{where}: metadata.summary is required (one line, at most 100 characters)")
        elif len(summary.group(1)) > 100:
            errors.append(f"{where}: metadata.summary is {len(summary.group(1))} characters (max 100)")
        for doc in sorted(directory.rglob("*.md")):
            for number, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1):
                at = f"{where}/{doc.relative_to(directory)}:{number}"
                if NON_PORTABLE.search(line):
                    errors.append(f"{at}: tool- or repository-specific term; skills describe this stack only (tiers and the harness reference)")
                if BUILT and PLACEHOLDER.search(line):
                    errors.append(f"{at}: placeholder left after the build")
    errors += mentions(SKILLS)
    for message in errors:
        print("ERROR", message)
    print(f"{len(names)} skills checked, {len(errors)} error(s)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
