#!/usr/bin/env python3
"""Facts the stack skills state in more than one place, checked so that they stay one.

    python3 tests/stack_facts.py              check src/skills
    python3 tests/stack_facts.py --self-test  every check finds its planted mistake

env-order   templates read the environment's name only in the order of api-contract/references/contract.md
copies      a vendored template is byte-identical to the skill it comes from
git-pin     the logging library comes from Git at one full commit, everywhere, with the warning about its name
verified    every "Verified" line has the date of that run
integrity   a script or style sheet from another host carries its hash
"""
import re
import sys
from pathlib import Path

SKILLS = Path(__file__).resolve().parent.parent / "src/skills"
CONTRACT = "api-contract/references/contract.md"
PY = "service-{0}/assets/templates/python/{1}.py"
COPIES = {
    PY.format("logging", "service_logging"): [
        "py-code/assets/template/src/service/observability/service_logging.py",
        "data-pathway/assets/template/src/pipeline/observability/service_logging.py",
        "data-dagster/assets/template/src/dag/observability/service_logging.py"],
    PY.format("tracing", "service_tracing"): [
        "data-pathway/assets/template/src/pipeline/observability/service_tracing.py",
        "data-dagster/assets/template/src/dag/observability/service_tracing.py"],
    PY.format("errors", "errors"): [
        "data-pathway/assets/template/src/pipeline/observability/errors.py",
        "data-dagster/assets/template/src/dag/observability/errors.py"],
    "service-logging/assets/templates/go/logger.go": ["go-code/assets/template/internal/logger/logger.go"],
}
# files that must read the name: when a rename hides one from the search, the check says so
READERS = 21
PINS = ["py-code/assets/template/pyproject.toml", "data-dagster/assets/template/pyproject.toml",
        "data-pathway/assets/template/pyproject.toml", "service-logging/references/python.md"]
STRANGER = "is somebody else's package"


def read_all(root: Path) -> dict[str, str]:
    kinds = {".md", ".py", ".go", ".rs", ".ts", ".tsx", ".toml", ".html"}
    return {str(p.relative_to(root)): p.read_text(encoding="utf-8")
            for p in sorted(root.rglob("*")) if p.is_file() and p.suffix in kinds and "node_modules" not in p.parts}


def lookups(name: str, text: str) -> list[str]:
    """The environment names a source file looks up, in order; comments, docstrings and its own tests left out."""
    text = text.split("#[cfg(test)]")[0]
    if name.endswith(".py"):
        text = re.sub(r'""".*?"""|#[^\n]*', "", text, flags=re.S)
    else:
        text = re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S)
    return [a or b for a, b in re.findall(
        r"""["'](\w+_ENVIRONMENT|ENV_NAME|RUN_ENV)["']|\benv\.(\w+_ENVIRONMENT|ENV_NAME|RUN_ENV)\b""", text)]


def env_order(files: dict[str, str]) -> list[str]:
    line = re.search(r"\*\*One order in code[^\n]*\n?[^\n]*", files[CONTRACT])
    order = re.findall(r"`([A-Z_]+)`", line.group(0)) if line else []
    if len(order) != 3:
        return [f"{CONTRACT}: the line 'One order in code' names {order}, expected three variables"]
    bad, readers = [], 0
    for name, text in files.items():
        if "/assets/" not in name or name.endswith(".md") or re.search(r"smoke|test", name.split("/assets/template", 1)[-1]):
            continue
        found = lookups(name, text)
        readers += bool(found)
        if found != order * (len(found) // 3):
            bad.append(f"{name}: reads {found}, expected {order} ({CONTRACT})")
    if readers < READERS:
        bad.append(f"only {readers} templates read the environment's name, expected {READERS}: the check misses some")
    return bad


def copies(files: dict[str, str]) -> list[str]:
    return [f"{copy}: differs from {source}; change the source and copy it"
            for source, others in COPIES.items() for copy in others if files.get(copy) != files[source]]


def git_pin(files: dict[str, str]) -> list[str]:
    found = {name: re.search(r'jlogger\.git", rev = "([0-9a-f]{40})"', files[name]) for name in PINS}
    bad = [f"{name}: jlogger needs its Git source with a full commit" for name, hit in found.items() if not hit]
    if len({hit.group(1) for hit in found.values() if hit}) > 1:
        bad.append(f"jlogger is pinned to different commits in {', '.join(PINS)}")
    return bad + [f"{name}: say that the name on the public package index {STRANGER}" for name in PINS if STRANGER not in files[name]]


def verified(files: dict[str, str]) -> list[str]:
    return [f"{name}: write '*Verified on <YYYY-MM-DD> with: ...', the day of the run: {line[:60]}"
            for name, text in files.items() if name.endswith(".md") for line in text.splitlines()
            if line.startswith("*Verified") and not re.match(r"\*Verified on \d{4}-\d\d-\d\d with: ", line)]


def integrity(files: dict[str, str]) -> list[str]:
    tag = re.compile(r"""<(?:script|link)\b[^>]*\b(?:src|href)=\\?["']https?://[^>]*>""")
    return [f"{name}: no integrity hash: {hit[:90]}" for name, text in files.items() if "/scripts/" not in name for hit in tag.findall(text)
            if not re.search(r"""integrity=\\?["']sha(?:256|384|512)-""", hit)]


CHECKS = {"env-order": env_order, "copies": copies, "git-pin": git_pin, "verified": verified, "integrity": integrity}


def self_test() -> int:
    clean = read_all(SKILLS)
    tracing, ts = PY.format("tracing", "service_tracing"), "service-logging/assets/templates/typescript/serviceLogging.ts"
    page, docs = "py-code/references/readable-code.md", "go-code/assets/template/internal/interfaces/httpapi/docs.go"
    planted = [
        ("env-order", tracing, '_env("DEVELOPMENT_ENVIRONMENT")', '_env("DEPLOYMENT_ENVIRONMENT")'),
        ("env-order", ts, "env.ENV_NAME || env.RUN_ENV", "env.RUN_ENV || env.ENV_NAME"),
        ("env-order", ts, " || env.RUN_ENV", ""),
        ("env-order", CONTRACT, "`DEVELOPMENT_ENVIRONMENT`, else `ENV_NAME`", "`ENV_NAME`, else `DEVELOPMENT_ENVIRONMENT`"),
        ("copies", COPIES[tracing][0], "def ", "def  "),
        ("git-pin", PINS[0], 'rev = "', 'branch = "'),
        ("git-pin", PINS[1], 'rev = "e', 'rev = "f'),
        ("git-pin", PINS[3], STRANGER, "is ours"),
        ("verified", page, "*Verified on 2026-12-22 with: ", "*Verified with: "),
        ("integrity", docs, "integrity=", "data-x="),
    ]
    bad = [f"{name} fails on the clean files: {found}" for name, check in CHECKS.items() if (found := check(clean))]
    for name, where, old, new in planted:
        if old not in clean[where]:
            bad.append(f"{name}: {where} no longer holds {old!r}: plant the mistake elsewhere")
        elif not CHECKS[name]({**clean, where: clean[where].replace(old, new)}):
            bad.append(f"{name} misses {old!r} -> {new!r} in {where}")
    print("\n".join(bad) or f"stack_facts self-test: ok ({len(planted)} planted mistakes)")
    return bool(bad)


def main() -> int:
    if sys.argv[1:] == ["--self-test"]:
        return self_test()
    files = read_all(SKILLS)
    bad = [f"{name}: {line}" for name, check in CHECKS.items() for line in check(files)]
    print("\n".join(bad) or f"stack_facts: ok ({', '.join(CHECKS)})")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
