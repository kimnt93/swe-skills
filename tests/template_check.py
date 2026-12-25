#!/usr/bin/env python3
"""Every template the skills ship, tried as a new project gets it: the newest versions its own ranges allow.

    python3 tests/template_check.py go-service vite-react     check these (no name: all, one after the other)
    python3 tests/template_check.py --list                    their names and tool chains, as JSON (the workflow's matrix)
    python3 tests/template_check.py --self-test               no template is forgotten, and a failure is told

Per template: a copy, its dependencies resolved anew (lock files are left out), its own linters and tests, and one audit
for its language: `npm audit` (high and critical), `uv audit`, `govulncheck` (what the code reaches), `cargo deny` (advisories).
A failed step does not hide the next one; only a failed install ends the template. Exit 0 = all pass, 1 = one failed, 2 = wrong call.
--out <dir> writes <name>.json (the failed steps with the end of their output) for template_issue.py.

It runs weekly (.github/workflows/templates.yml). By hand a run compiles a lot: put `swe-build-slot` in front.
`logic-tools` is no template: it is the `setup` of the logic gate into an empty folder, so that a pinned file that changed at its
address is told here first (about 1 GB to load, 3.4 GB on disk).
Not here: the live tests against PostgreSQL, Redis, Kafka and S3, Docker images, browsers and devices, and what Lean and TLA+ check.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "src/skills"
JUNK = shutil.ignore_patterns("node_modules", "target", ".venv", "__pycache__", ".hypothesis", ".lake", ".next", "dist", "*.lock",
                              "package-lock.json", "go.sum")
GOVULNCHECK = "golang.org/x/vuln/cmd/govulncheck@v1.11.0"
LOG_ENV = "SERVICE_NAME=feed-ws ENV_NAME=local NODE_NAME=docker-host-1 LOG_LEVEL=debug"
LOGCHECK = f"python3 '{SKILLS}/service-logging/scripts/logcheck.py' --service feed-ws --env local --node docker-host-1 --require-trace"
# a crate nobody maintains is no reason to act each week; a known hole is
DENY = '[advisories]\nunmaintained = "none"\nyanked = "warn"\n'
STEP_SECONDS = 2400
# {template: {advisory: why it stays}}: let through only while no fixed release exists, and named on every run
NO_FIX = {"data-pathway": {"GHSA-rr9w-vmjp-9cg9": "pillow, which pathway brings; the template opens no image"}}


@dataclass
class Template:
    folder: str  # in src/skills
    language: str  # go, node, python or rust: its install, its audit; none has neither
    steps: list[tuple[str, str]]  # (name, shell line), run in the copy
    prepare: Callable[[Path], None] | None = None  # files the page tells an agent to add
    install: str = ""  # the language's own when empty
    tools: list[str] = field(default_factory=list)  # more tool chains


def page(name: str) -> str:
    return (SKILLS / name).read_text(encoding="utf-8")


def stated(name: str, pattern: str) -> str:
    """What a page states, so that the check tries the page's own words and not a copy of them."""
    match = re.search(pattern, page(name))
    if not match:
        sys.exit(f"template_check: {name} no longer matches {pattern!r}: say here where the page states it now")
    return match.group(1)


def project(folder: Path, *requires: str, sources: str = "") -> None:
    """A template without a manifest gets the smallest one that its page asks for."""
    lines = ",\n".join(f"    {json.dumps(r)}" for r in requires)
    (folder / "pyproject.toml").write_text(f'[project]\nname = "copy"\nversion = "0"\nrequires-python = ">=3.12"\ndependencies = [\n{lines}\n]\n\n'
                                           f"[tool.uv]\npackage = false\n{sources}", encoding="utf-8")


def module(folder: Path) -> None:
    (folder / "go.mod").write_text("module example.com/copy\n\ngo 1.26.0\n", encoding="utf-8")


def add(folder: Path, source: str, target: str) -> None:
    (folder / target).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(SKILLS / source, folder / target)


def service_errors_python(folder: Path) -> None:
    add(folder, "service-errors/assets/templates/python/errors.py", "src/service/observability/errors.py")
    add(folder, "service-errors/assets/templates/python/test_errors.py", "tests/test_errors.py")
    manifest = folder / "pyproject.toml"
    wanted = stated("service-errors/references/python.md", r'"(sentry-sdk[^"]*)"')
    text = manifest.read_text(encoding="utf-8")
    manifest.write_text(text.replace("\ndependencies = [\n", f'\ndependencies = [\n    "{wanted}",\n', 1), encoding="utf-8")


def service_logging_python(folder: Path) -> None:
    git = stated("service-logging/references/python.md", r"(?m)^(jlogger = \{ git = .*\})$")
    project(folder, "jlogger", "opentelemetry-api", "opentelemetry-sdk", sources=f"\n[tool.uv.sources]\n{git}\n")


def service_tracing_python(folder: Path) -> None:
    project(folder, *stated("service-tracing/references/python.md", r"(?m)^uv add ([^#\n]*?)\s*(?:#|$)").split())


def db_orm_python(folder: Path) -> None:
    wanted = stated("db-orm/references/py-sqlalchemy.md", r'pip install ("sqlalchemy[^#\n]*?)\s*(?:#|\n)')
    project(folder, *wanted.replace('"', "").split(), "aiosqlite", "pytest", "ruff")


def logic_python(folder: Path) -> None:
    """The exact versions stand in the test commands of logic.json, because the gate runs them without a project."""
    pins = re.findall(r'"--with", "([^"]+)"', (folder / "logic.json").read_text(encoding="utf-8"))
    project(folder, *sorted(set(pins)))


def service_errors_rust(folder: Path) -> None:
    snippet = page("service-errors/assets/templates/rust/Cargo.toml.snippet")
    versions = "\n".join(re.findall(r"(?m)^sentry[\w-]* = (?:\{ version|\").*$", snippet))
    workspace = page("rust-code/assets/template/Cargo.toml")
    versions += "\n" + "\n".join(re.findall(r"(?m)^tracing[\w-]* = .*$", workspace))
    (folder / "Cargo.toml").write_text('[package]\nname = "copy"\nversion = "0.0.0"\nedition = "2021"\n\n[lib]\npath = "errtracking.rs"\n\n'
                                       f"[dependencies]\n{versions}\n\n[dev-dependencies]\n"
                                       f'sentry = {{ version = "{re.search(r"""sentry = .*?"([0-9.]+)""", snippet)[1]}", '
                                       'default-features = false, features = ["test"] }\n', encoding="utf-8")


def pyrust_polars(folder: Path) -> None:
    add(folder, "rust-code/assets/pyrust-polars/lib_with_polars.rs", "crates/example-ta-python/src/lib.rs")
    add(folder, "rust-code/assets/pyrust-polars/test_frame.py", "tests/test_frame.py")
    shared, _, crate = page("rust-code/assets/pyrust-polars/polars.toml.snippet").partition("\n\n")
    for name, after, more in (("Cargo.toml", "[workspace.dependencies]\n", shared),
                              ("crates/example-ta-python/Cargo.toml", "[dependencies]\n", crate)):
        path = folder / name
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace(after, after + more.strip() + "\n", 1), encoding="utf-8")


def in_src(folder: Path) -> None:
    """The smoke test of a Rust template lies flat in the skill; cargo wants it in src/ (service-logging/references/rust.md)."""
    (folder / "src").mkdir()
    for path in folder.glob("*.rs"):
        path.rename(folder / "src" / path.name)


def npm(*scripts: str) -> list[tuple[str, str]]:
    return [(f"npm run {script}", f"npm run -s {script}") for script in scripts]


def design_app(folder: Path) -> None:
    shutil.copytree(SKILLS / "design-handoff/scripts", folder / "tools/skills/design-handoff/scripts", ignore=JUNK)


LINT = "github.com/golangci/golangci-lint/v2/cmd/golangci-lint"
RUST = [("cargo fmt", "cargo fmt --all -- --check"),
        ("cargo clippy", "cargo clippy --workspace --all-targets --all-features -- -D warnings"),
        ("cargo test", "cargo test --workspace")]
PYRUST = [("cargo fmt", "cargo fmt --all -- --check"), ("cargo clippy", "cargo clippy --workspace --all-targets -- -D warnings"),
          ("cargo test", "cargo test --workspace"), ("ruff", "uv run ruff check python tests"), ("pytest", "uv run pytest -q")]
GO = [("go vet", "go vet ./..."), ("go test", "go test -race -count=1 ./...")]
PY = "uv run python"

TEMPLATES = {
    "vite-react": Template("ts-code/assets/vite-react", "node", npm("typecheck", "lint", "test", "build")),
    "nextjs": Template("ts-code/assets/nextjs", "node", npm("typecheck", "lint", "test", "build")),
    "expo-app": Template("mobile-code/assets/expo-app", "node", npm("typecheck", "lint", "test", "export")),
    "design-app": Template("ui-design/assets/design-app", "node", [
        *npm("typecheck", "lint", "test", "build", "lint:report"),
        ("design check", "python3 tools/skills/design-handoff/scripts/design_check.py . --static")], design_app),
    "api-contract-typescript": Template("api-contract/assets/templates/typescript", "node", npm("typecheck", "smoke")),
    "service-logging-typescript": Template("service-logging/assets/templates/typescript", "node", [
        ("smoke run and logcheck", f"{LOG_ENV} npx tsx smoke.ts | {LOGCHECK}")]),
    "service-tracing-typescript": Template("service-tracing/assets/templates/typescript", "node", [
        ("typecheck", "npx tsc --noEmit"), ("smoke run", "npx tsx smoke.ts")]),
    "logic-typescript": Template("logic-proof/assets/properties/typescript", "node", npm("typecheck", "test")),
    "py-service": Template("py-code/assets/template", "python", [
        ("make lint", "make lint"), ("lint-imports", "uv run --with import-linter lint-imports --no-cache"), ("make test", "make test")]),
    "service-errors-python": Template("py-code/assets/template", "python", [("pytest", "uv run pytest -q")], service_errors_python),
    "data-dagster": Template("data-dagster/assets/template", "python", [("make lint", "make lint"), ("make test", "make test")]),
    "data-pathway": Template("data-pathway/assets/template", "python", [("make lint", "make lint"), ("make test", "make test")]),
    "service-logging-python": Template("service-logging/assets/templates/python", "python", [
        ("smoke run and logcheck", f"{LOG_ENV} {PY} smoke.py | {LOGCHECK}")], service_logging_python),
    "service-tracing-python": Template("service-tracing/assets/templates/python", "python", [("smoke run", f"{PY} smoke.py")],
                                       service_tracing_python),
    "db-orm-python": Template("db-orm/assets/python-sqlalchemy", "python", [("ruff", "uv run ruff check ."), ("pytest", "uv run pytest -q")],
                              db_orm_python),
    "logic-python": Template("logic-proof/assets/example", "python", [("pytest", f"{PY} -m pytest -q tests")], logic_python),
    "logic-polars": Template("logic-proof/assets/properties/polars", "python", [
        ("pytest", f"POLARS_MAX_THREADS=1 {PY} -m pytest -q -n 4 tests")], logic_python),
    "go-service": Template("go-code/assets/template", "go", [
        ("make verify", f'GOBIN="$PWD/../bin" go install {LINT}@$LINT_VERSION && '
                        f"make verify GOLANGCI=\"$PWD/../bin/golangci-lint\" CHECKERS='{SKILLS}/go-code/scripts'"),
        ("make build", "make build")]),
    "db-orm-go": Template("db-orm/assets/go-gorm", "go", GO, module, install="$GORM_GET && go mod tidy"),
    "service-logging-go": Template("service-logging/assets/templates/go", "go", [
        *GO, ("smoke run and logcheck", f"{LOG_ENV} go test -count=1 -run TestSmoke -v . | {LOGCHECK}")], module),
    "service-tracing-go": Template("service-tracing/assets/templates/go", "go", GO, module),
    "service-errors-go": Template("service-errors/assets/templates/go", "go", GO, module),
    "logic-go": Template("logic-proof/assets/properties/go", "go", GO),
    "rust-service": Template("rust-code/assets/template", "rust", RUST),
    "pyrust": Template("rust-code/assets/pyrust-template", "rust", PYRUST, tools=["python"]),
    "pyrust-polars": Template("rust-code/assets/pyrust-template", "rust", PYRUST, pyrust_polars, tools=["python"]),
    "service-logging-rust": Template("service-logging/assets/templates/rust", "rust", [
        ("smoke run and logcheck", f"{LOG_ENV} cargo run -q --features otel | {LOGCHECK}")], in_src),
    "service-tracing-rust": Template("service-tracing/assets/templates/rust", "rust", [("cargo test", "cargo test")], in_src),
    "service-errors-rust": Template("service-errors/assets/templates/rust", "rust", [("cargo test", "cargo test")], service_errors_rust),
    "logic-rust": Template("logic-proof/assets/properties/rust", "rust", [("cargo test", "cargo test")]),
    "logic-tools": Template("logic-proof/scripts", "none", [("setup", 'LOGIC_TOOLS="$PWD/../tools" python3 logic_gate.py setup')]),
}
# files of a template that another entry puts into place
PLACED = {"rust-code/assets/pyrust-polars": "pyrust-polars", "service-errors/assets/templates/python": "service-errors-python"}
INSTALL = {"node": "npm install --no-audit --no-fund", "python": "uv sync --upgrade", "go": "go mod tidy && go get -u -t ./... && go mod tidy",
           "rust": "cargo update && cargo fetch", "none": "true"}
VERSIONS = {"node": "npm ls --depth 0", "python": "uv tree --depth 1", "go": "go list -m all | head -60", "rust": "cargo tree --depth 1",
            "none": "true"}


def audit(name: str, language: str) -> str:
    return {"node": f"npm audit --json 2>/dev/null | python3 '{ROOT}/tests/npm_audit_check.py' {name}",
            "python": "uv audit --preview-features audit" + "".join(f" --ignore-until-fixed {known}" for known in NO_FIX.get(name, {})),
            "go": f"go run {GOVULNCHECK} ./...",
            "rust": "cargo deny --all-features --config ../deny.toml check advisories",
            "none": "true"}[language]


def shell(line: str, folder: Path, env: dict[str, str]) -> tuple[int, str]:
    # pipefail, but npm audit's own exit code says nothing: npm_audit_check.py decides
    fail = "" if line.startswith("npm audit") else "set -o pipefail; "
    try:
        done = subprocess.run(["bash", "-c", fail + line], cwd=folder, env=env, text=True, errors="replace", stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=STEP_SECONDS)
    except subprocess.TimeoutExpired as slow:
        return 124, f"{(slow.stdout or b'').decode(errors='replace')}\nstopped after {STEP_SECONDS} s"
    return done.returncode, re.sub(r"\x1b\[[0-9;]*m", "", done.stdout)


def check(name: str, template: Template) -> dict:
    """{"name", "folder", "failed": [{"step", "command", "output"}], "versions"}"""
    result = {"name": name, "folder": f"src/skills/{template.folder}", "failed": [], "versions": ""}
    with tempfile.TemporaryDirectory(prefix=f"template-{name}-") as tmp:
        folder = Path(tmp) / "copy"
        shutil.copytree(SKILLS / template.folder, folder, ignore=JUNK)
        (Path(tmp) / "deny.toml").write_text(DENY, encoding="utf-8")
        if template.prepare:
            template.prepare(folder)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "POSTGRES_", "VIRTUAL_ENV", "CARGO_TARGET"))}
        env |= {"NEXT_TELEMETRY_DISABLED": "1", "NO_COLOR": "1", "PYTHONDONTWRITEBYTECODE": "1",
                "LINT_VERSION": stated("go-code/SKILL.md", r"golangci-lint/v2/cmd/golangci-lint@(v[\d.]+)"),
                "GORM_GET": stated("db-orm/assets/go-gorm/go.snippet.txt", r"(?m)^(go get gorm.*)$")}
        steps = [("install", template.install or INSTALL[template.language]), *template.steps, ("audit", audit(name, template.language))]
        for step, line in steps:
            started = time.monotonic()
            line = line.replace("$GORM_GET", env["GORM_GET"])
            code, output = shell(line, folder, env)
            print(f"  {'ok  ' if code == 0 else 'FAIL'} {name}: {step} ({time.monotonic() - started:.0f} s)", flush=True)
            if code:
                print(output[-6000:], flush=True)
                result["failed"].append({"step": step, "command": line.replace(str(ROOT), "."), "output": output[-4000:]})
            if step == "install":
                if code:
                    break
                result["versions"] = shell(VERSIONS[template.language], folder, env)[1][-3000:]
    for known, why in NO_FIX.get(name, {}).items():
        print(f"  NOTE {name}: {known} is let through while it has no fix: {why}")
    print(f"{'FAIL' if result['failed'] else 'PASS'} {name}" + "".join(f"; {f['step']}" for f in result["failed"]), flush=True)
    return result


def forgotten(skills: Path = SKILLS) -> list[str]:
    """Folders in assets/ that hold a manifest or a test and that no entry of TEMPLATES covers."""
    covered = {t.folder for t in TEMPLATES.values()} | set(PLACED)
    marks = ("package.json", "pyproject.toml", "go.mod", "Cargo.toml", "Cargo.toml.snippet", "*_test.go", "test_*.py", "smoke.*", "*.test.ts*")
    found = {p.parent.relative_to(skills).as_posix() for mark in marks for p in skills.glob(f"*/assets/**/{mark}") if "node_modules" not in p.parts}
    return sorted(f for f in found if not any(f == c or f.startswith(f"{c}/") for c in covered))


def self_test() -> int:
    bad = [f"{folder}: no entry in TEMPLATES checks this template" for folder in forgotten()]
    bad += [f"{name}: {t.folder} does not exist" for name, t in TEMPLATES.items() if not (SKILLS / t.folder).is_dir()]
    with tempfile.TemporaryDirectory() as tmp:
        new = Path(tmp) / "new-skill/assets/template"
        new.mkdir(parents=True)
        (new / "go.mod").write_text("module x\n")
        if forgotten(Path(tmp)) != ["new-skill/assets/template"]:
            bad.append("a new template that nobody lists is not noticed")
        for name, template in TEMPLATES.items():  # what a page states is still where the check looks for it
            if template.prepare:
                copy = Path(tmp) / name
                shutil.copytree(SKILLS / template.folder, copy, ignore=JUNK)
                template.prepare(copy)
    good = check_quietly(Template("go-code/assets/template", "none", [("one", "echo fine")]))
    if good["failed"]:
        bad.append(f"a good template fails: {good['failed']}")
    steps = [("first", "echo cause-one; false | cat"), ("second", "true"), ("third", "echo cause-three; exit 3")]
    broken = check_quietly(Template("go-code/assets/template", "none", steps))
    if [(f["step"], f["output"].split()) for f in broken["failed"]] != [("first", ["cause-one"]), ("third", ["cause-three"])]:
        bad.append(f"two failed steps are told as {broken['failed']}")
    stopped = check_quietly(Template("go-code/assets/template", "none", steps, install="echo no such version; exit 1"))
    if [f["step"] for f in stopped["failed"]] != ["install"]:
        bad.append(f"a failed install is told as {stopped['failed']}")
    print("\n".join(bad) or f"template_check self-test: ok ({len(TEMPLATES)} templates, none forgotten)")
    return bool(bad)


def check_quietly(template: Template) -> dict:
    global audit
    real, audit, out = audit, lambda name, language: "true", sys.stdout
    try:
        with open(os.devnull, "w") as sys.stdout:
            return check("self-test", template)
    finally:
        audit, sys.stdout = real, out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("names", nargs="*", metavar="name")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if args.list:
        print(json.dumps([{"name": n, "tools": f" {' '.join([t.language, *t.tools])} "} for n, t in TEMPLATES.items()]))
        return 0
    unknown = [n for n in args.names if n not in TEMPLATES]
    if unknown:
        print(f"no template {', '.join(unknown)}; there are: {', '.join(TEMPLATES)}", file=sys.stderr)
        return 2
    failed = 0
    for name in args.names or TEMPLATES:
        result = check(name, TEMPLATES[name])
        failed += bool(result["failed"])
        if args.out:
            args.out.mkdir(parents=True, exist_ok=True)
            (args.out / f"{name}.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
