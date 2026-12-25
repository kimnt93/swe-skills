#!/usr/bin/env python3
"""The checks that notice a stale fact, checked: each planted mistake is found, and each text that is right is left alone.

    python3 tests/checks_test.py

* scripts/validate_skills.py: the names and paths a page mentions (needs nothing built: it makes its own small skills)
* scripts/check_readmes.py: the README.md of a skill, one case per reason to refuse it
* tests/template_check.py and template_issue.py: their self-tests; no shipped template is left out of the weekly run
* .github/workflows: every action pinned by commit, no permission nobody needs, every suite of `make test` runs or is named
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = '---\nname: {0}\ndescription: "{1}"\nmetadata:\n  group: process\n  summary: "x"\n---\n\n# {0}\n'
FILES = {  # a small stack, in the shape of dist/<name>/
    "agents/worker.md": "Works.\n",
    "skills/alpha/SKILL.md": SKILL.format("alpha", "Does a. For b use beta; for tests use beta."),
    "skills/alpha/references/a.md": "x\n",
    "skills/alpha/scripts/run.py": "x = 1\n",
    "skills/alpha/assets/template/src/app/settings/__init__.py": "",
    "skills/alpha/assets/template/src/app/server.py": "",
    "skills/alpha/assets/template/pyproject.toml": "[project]\n",
    "skills/alpha/assets/template/scripts/health.sh": "true\n",
    "skills/beta/SKILL.md": SKILL.format("beta", "Does b."),
    "skills/beta/references/b.md": "x\n",
    "skills/beta/assets/log.py": "# see references/b.md\n",
    "skills/playbook-one/SKILL.md": SKILL.format("playbook-one", "One."),
    "skills/principles/SKILL.md": SKILL.format("principles", "Rules."),
    "skills/principles/references/prove-it.md": "x\n",
}
# (page, text, words of the finding)
WRONG = [
    ("alpha/references/a.md", "See the `gamma` skill.", "**gamma** skill"),
    ("alpha/references/a.md", "See the **gamma** skill.", "**gamma** skill"),
    ("alpha/references/a.md", "The `beta`,\n  `gamma` (old) and `alpha` skills.", "**gamma** skill"),
    ("alpha/references/a.md", "Load the `/gamma` skill first.", "**gamma** skill"),
    ("alpha/references/a.md", "The `gamma-delta` approach.", "**gamma-delta** skill"),
    ("alpha/references/a.md", "a subagent on the `beta` agent", "`beta` agent does not exist"),
    ("alpha/references/a.md", "the `prove-all` principle", "**prove-all** principle"),
    ("alpha/references/a.md", "Then run playbook-two.", "playbook-two is not a playbook"),
    ("alpha/references/a.md", "faster than polars (`py-data`)", "py-data is no skill any more"),
    ("alpha/SKILL.md", SKILL.format("alpha", "Does a. For b use beta; for servers use devops."), "sends to 'devops'"),
    ("alpha/references/a.md", "Read `references/none.md`.", "missing path references/none.md"),
    ("alpha/references/a.md", "```bash\npython3 scripts/none.py --all\n```", "missing path scripts/none.py"),
    ("alpha/references/a.md", "python3 <beta skill>/scripts/none.py", "missing path <beta skill>/scripts/none.py"),
    ("alpha/references/a.md", "python3 <this skill>/scripts/none.py", "missing path <this skill>/scripts/none.py"),
    ("alpha/references/a.md", "python3 <gamma skill>/scripts/run.py", "no such skill"),
    ("alpha/references/a.md", "copy `beta/assets/none/*.py`", "missing path beta/assets/none"),
    ("alpha/references/a.md", "run `tools/skills/alpha/scripts/none.py`", "missing path tools/skills/alpha/scripts/none.py"),
    ("alpha/references/a.md", "`pyassets/template/x.rs`", "missing path pyassets/template/x.rs"),
    ("alpha/references/a.md", "Config only in `settings.py`.", "has a package settings/"),
    ("alpha/scripts/run.py", '"""See the gamma-delta skill."""', "**gamma-delta** skill"),
    ("alpha/assets/template/pyproject.toml", '# (see references/none)', "missing path references/none"),
    ("alpha/assets/log.py", "# see references/none.md", "missing path references/none.md"),
]
RIGHT = [
    ("alpha/references/a.md", "The `beta` skill, the `worker` agent, the **prove-it** principle, `playbook-one`, `playbook-*`."),
    ("alpha/references/a.md", "`references/a.md`, `<this skill>/scripts/run.py`, `<beta skill>/references/b.md`, `beta/references/b.md`."),
    ("alpha/references/a.md", "(the beta skill, `references/b.md`)"),
    ("alpha/references/a.md", "Your project: `src/app/main.py`, `docs/references/<topic>.md`, `internal/config/x.go`, `config/x.rs`, `server.py`."),
    ("alpha/references/a.md", "The template brings `scripts/health.sh`; run `scripts/health.sh --wait`."),
    ("alpha/references/a.md", "`assets/template/*.toml`, `references/<topic>.md`, `assets/template/{a,b}.py`, `scripts/$NAME`."),
    ("alpha/references/a.md", "`ORCA skills get orchestration --reference references/recovery.md`"),
    ("alpha/references/a.md", "Use `uv`, use `aioboto3`, a project-local skill, read-only skills, the `medium` row, the `scout` agent."),
    ("alpha/references/a.md", "https://example.test/assets/none.js and ops/scripts/none.sh"),
    ("alpha/assets/log.py", "# a copy: see references/b.md"),
]


def load(path: str):
    spec = importlib.util.spec_from_file_location(Path(path).stem, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def names_and_paths() -> list[str]:
    validator, bad = load("scripts/validate_skills.py"), []
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        for name, text in FILES.items():
            (base / name).parent.mkdir(parents=True, exist_ok=True)
            (base / name).write_text(text, encoding="utf-8")
        if found := validator.mentions(base / "skills"):
            bad.append(f"the clean stack has findings: {found}")
        for page, text, words in [*WRONG, *((page, text, "") for page, text in RIGHT)]:
            path = base / "skills" / page
            before = path.read_text(encoding="utf-8") if path.exists() else None
            path.write_text(text, encoding="utf-8")
            found = validator.mentions(base / "skills")
            if words and not (len(found) == 1 and words in found[0] and f"skills/{page}:" in found[0]):
                bad.append(f"{text!r}: expected one finding with {words!r}, got {found}")
            if not words and found:
                bad.append(f"{text!r} is right, but: {found}")
            path.unlink() if before is None else path.write_text(before, encoding="utf-8")
    return bad


README = """# alpha

You get a.

**Use it when:** you want a. For b use `beta`.

**Ask for it like this:** "Do a" or "Do a again", or run `/swe:alpha`.

**In this folder:**
- `scripts/run.py`: does a.
- `references/`: more about a.
"""
SHORT = README.partition("\n**In this folder:**")[0].replace("alpha", "beta")
READMES = [  # (skill, the page, words of the one finding; none: the page is right)
    ("alpha", README, ""),
    ("beta", SHORT, ""),
    ("router", SHORT.replace("# beta", "# router").replace("/swe:beta", "/swe"), ""),
    ("alpha", None, "there is no README.md"),
    ("alpha", README.replace("# alpha", "# Alpha skill"), "the title is '# Alpha skill'"),
    ("alpha", README.replace("You get a.\n\n", ""), "a part is missing: one or two sentences under the title"),
    ("alpha", README.replace("**Use it when:** you want a. For b use `beta`.\n\n", ""), "a part is missing: **Use it when:**"),
    ("alpha", README.replace('**Ask for it like this:** "Do a" or "Do a again", or run `/swe:alpha`.\n\n', ""), "a part is missing: **Ask for it"),
    ("alpha", README.partition("\n**In this folder:**")[0], "a part is missing: **In this folder:**"),
    ("alpha", README.replace("**Use it when:** you want a. For b use `beta`.", "**Use it when:**"), "a part is missing: **Use it when:**"),
    ("alpha", README.replace("# alpha\n\nYou get a.", "# alpha\n\nYou get a.\n\n**Use it when:** always."), "each part stands once"),
    ("beta", SHORT + "\n**In this folder:**\n- nothing\n", "the skill has only SKILL.md"),
    ("alpha", README.replace(' or "Do a again"', ""), "holds two requests"),
    ("alpha", README.replace("/swe:alpha", "/swe:beta"), "holds two requests"),
    ("alpha", README + "- one\n" * 5, "it is too long: 16 lines"),
    ("alpha", README.replace("You get a.", "You get a. " * 100), "characters, at most"),
    ("alpha", README.replace("use `beta`", "use `gamma`"), "names the skill gamma"),
    ("alpha", README.replace("`references/`", "`references/none.md`"), "names references/none.md, which is not in the folder"),
    ("alpha", README.replace("- `scripts/run.py`: does a.\n", ""), "leaves out scripts/run.py"),
]


def readmes() -> list[str]:
    checker, bad = load("scripts/check_readmes.py"), []
    with tempfile.TemporaryDirectory() as tmp:
        skills = Path(tmp)
        for name in ("alpha", "beta", "router"):
            (skills / name).mkdir()
            (skills / name / "SKILL.md").write_text("x\n", encoding="utf-8")
        for name in ("scripts/run.py", "scripts/__pycache__/run.pyc", "references/a.md"):
            (skills / "alpha" / name).parent.mkdir(parents=True, exist_ok=True)
            (skills / "alpha" / name).write_text("x\n", encoding="utf-8")
        for name, text, words in READMES:
            page = skills / name / "README.md"
            if text is not None:
                page.write_text(text, encoding="utf-8")
            found = checker.problems(skills / name, {"alpha", "beta", "router"})
            if not (len(found) == 1 and words in found[0] if words else not found):
                bad.append(f"README.md of {name}: expected {words or 'nothing'!r}, got {found}\n{text}")
            page.unlink(missing_ok=True)
    return bad + checker.check(ROOT / "src/skills")


def workflow_findings(name: str, text: str) -> list[str]:
    bad = [f"{name}: pin {use} by its commit" for use in re.findall(r"uses:\s*(\S+)", text) if not re.search(r"@[0-9a-f]{40}$", use)]
    top = re.search(r"(?m)^permissions:\n((?:  .*\n)+)", text)
    if not top or top[1] != "  contents: read\n":
        bad.append(f"{name}: the workflow's own permissions must be exactly `contents: read`; a job asks for more")
    writes = re.findall(r"(?m)^\s+([\w-]+): write", text)
    if "write-all" in text or writes != (["issues"] if name == "templates.yml" else []):
        bad.append(f"{name}: write permissions {writes}: only the job that opens the issue needs one")
    if "pull_request_target" in text:
        bad.append(f"{name}: pull_request_target gives a stranger's code this repository's token")
    return bad


def workflows() -> list[str]:
    files = {p.name: p.read_text(encoding="utf-8") for p in sorted((ROOT / ".github/workflows").glob("*.yml"))}
    bad = [line for name, text in files.items() for line in workflow_findings(name, text)]
    suites = subprocess.run(["make", "-s", "-n", "test"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
    left_out = re.search(r"NOT_HERE: (\S+)", files["checks.yml"])[1].split("|")
    bad += [f"checks.yml leaves out {suite}, which `make test` does not have" for suite in left_out if not any(suite in s for s in suites)]
    good = "permissions:\n  contents: read\njobs:\n  - uses: a/b@" + "0" * 40 + "\n"
    planted = {"a tag": good.replace("0" * 40, "v4"), "no permissions": good.replace("permissions:\n  contents: read\n", ""),
               "a write": good + "    issues: write\n", "a wide token": good.replace("contents: read", "contents: write"),
               "the wrong event": good + "on: pull_request_target\n"}
    bad += [f"a workflow with {what} passes" for what, text in planted.items() if not workflow_findings("x.yml", text)]
    return bad + workflow_findings("x.yml", good)


def main() -> int:
    bad = names_and_paths() + readmes() + workflows()
    for script in ("template_check.py", "template_issue.py"):
        done = subprocess.run([sys.executable, str(ROOT / "tests" / script), "--self-test"], capture_output=True, text=True)
        if done.returncode:
            bad.append(f"{script} --self-test:\n{done.stdout}{done.stderr}")
    print("\n".join(bad) or f"PASS checks: {len(WRONG)} wrong names and paths found, {len(RIGHT)} right texts left alone; "
          f"{sum(bool(words) for *_, words in READMES)} wrong README.md pages refused; every template "
          "has its weekly job; workflows pinned, with no needless permission")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
