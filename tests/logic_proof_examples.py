#!/usr/bin/env python3
"""The logic-proof examples as ordinary projects: no Lean and no Java is within reach here.

    logic_proof_examples.py <folder for copies> [python] [polars] [go] [rust] [typescript]

Per language: the linters of the language's own template pass; a fault that the property tests cannot see at their normal
size fails the test of the saved answers, with advice; a test marked `known broken` is skipped with its link in an ordinary
run and fails under the gate, which reports the rule as known and exits 0. A missing tool is a SKIP line."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SKILLS = Path(__file__).resolve().parent.parent / "src/skills"
ASSETS, GATE = SKILLS / "logic-proof/assets", SKILLS / "logic-proof/scripts/logic_gate.py"
WIDE, LINK = 100, "https://example.test/issues/12"
SAID: list[str] = []  # what each language printed for the fault only the saved answers see
PYTEST = ["uv", "run", "--no-project", "--with", "hypothesis==6.177.1", "--with", "pytest==9.2.0", "python", "-m",
          "pytest", "-p", "no:cacheprovider", "-q", "-rA", "tests/test_payout_rules.py"]
RUFF = ["uv", "run", "--no-project", "--with", "ruff==0.17.8", "ruff"]
CARGO = ["cargo", "test", "--no-fail-fast", "--test", "payout_rules"]
VITEST = ["npx", "vitest", "run", "--reporter=verbose"]
LANGUAGES = {
    # after: the line that calculates the amount; the fault goes behind it. limit: what R1 forgets when it is broken
    "python": {
        "folder": "example", "tools": ["uv"], "code": "shop/payout.py", "tests": "tests/test_payout_rules.py", "run": PYTEST,
        "after": "    amount = room - room % lot\n", "fault": "    if amount > 10**9 and amount == asked:\n        amount -= lot\n",
        "limit": ("min(asked, balance, limit)", "min(asked, balance)"), "ok": r"^PASSED .*pay_r\d", "rules": 5,
        "mark": (r"import every$(.*?)^@every", r'import every, known_broken\1@known_broken("%s")\n@every'), "gate": [],
        "junk": [".hypothesis", "lean/.lake"]},
    "go": {
        "folder": "properties/go", "tools": ["go"], "code": "payout/payout.go", "tests": "payout/rules_test.go",
        "run": ["go", "test", "-count=1", "-v", "./payout"], "after": "\tamount := room - room%lot\n",
        "fault": "\tif amount > 1_000_000_000 && amount == asked {\n\t\tamount -= lot\n\t}\n",
        "limit": ("min(asked, balance, limit)", "min(asked, balance)"), "ok": r"^--- PASS: TestPayR\d", "rules": 5,
        "mark": (r"^(func TestPayR1.*?\n)", r'\1\tcases.KnownBroken(t, "%s")' + "\n"), "gate": [], "junk": []},
    "rust": {
        "folder": "properties/rust", "tools": ["cargo"], "code": "src/payout.rs", "tests": "tests/payout_rules.rs",
        "run": CARGO, "after": "    let amount = room - room % lot;\n",
        "fault": "    let odd = amount > 1_000_000_000 && amount == asked;\n    let amount = if odd { amount - lot } else { amount };\n",
        "limit": ("asked.min(balance).min(limit)", "asked.min(balance)"), "ok": r"^test pay_r\d\S* \.\.\. ok$", "rules": 5,
        "mark": (r"^(fn pay_r1)", r'#[ignore = "known broken: %s"]' + "\n" + r"\1"), "gate": ["--", "--include-ignored"],
        "junk": ["target"]},
    "typescript": {
        "folder": "properties/typescript", "tools": ["npm", "npx"], "code": "src/payout.ts", "tests": "tests/payout.rules.test.ts",
        "run": VITEST, "after": "  const amount = room - (room % lot);\n", "renames": ("const amount", "let amount"),
        "fault": "  if (amount > 10n ** 9n && amount === asked) amount -= lot;\n",
        "limit": ("[balance, limit].reduce", "[balance].reduce"), "ok": r"^ ✓ .*PAY-R\d", "rules": 5,
        "mark": (r'^(rule\("PAY-R1.*?^\})\);', r'\1, "%s");'), "gate": [], "junk": ["node_modules"]},
}


class Wrong(Exception):
    """The check failed; the text says how."""


def command(words: list[str], folder: Path, env: dict[str, str]) -> tuple[int, str]:
    done = subprocess.run(words, cwd=folder, env=env, text=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=900)
    return done.returncode, re.sub(r"\x1b\[[0-9;]*m", "", done.stdout)


def must(ok: object, what: str, text: str = "") -> None:
    if not ok:
        raise Wrong(f"{what}\n{text[-4000:]}")


def replaced(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    must(text.count(old) == 1, f"{path.name}: {old!r} is there {text.count(old)} times")
    path.write_text(text.replace(old, new), encoding="utf-8")


def without_proofs(tmp: Path) -> dict[str, str]:
    """An environment in which `java`, `lake` and `lean` fail and tell on whoever calls them, and the cache is empty."""
    bin_, called = tmp / "bin", tmp / "called"
    bin_.mkdir(parents=True, exist_ok=True)
    (tmp / "no-tools").mkdir(exist_ok=True)
    for name in ("java", "lake", "lean", "elan"):
        (bin_ / name).write_text(f"#!/bin/sh\necho {name} >>'{called}'\nexit 127\n", encoding="utf-8")
        (bin_ / name).chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "LOGIC_"))}
    return {**env, "PATH": f"{bin_}{os.pathsep}{env['PATH']}", "LOGIC_TOOLS": str(tmp / "no-tools"), "NO_COLOR": "1",
            "CARGO_TARGET_DIR": str(tmp / "cargo"), "PYTHONDONTWRITEBYTECODE": "1"}


def copy(lang: dict, to: Path) -> Path:
    junk = shutil.ignore_patterns(*[Path(x).name for x in lang["junk"]])
    return Path(shutil.copytree(ASSETS / lang["folder"], to, ignore=junk))


def installed(name: str, folder: Path, env: dict[str, str]) -> None:
    if name == "typescript":
        code, text = command(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"], folder, env)
        must(code == 0, "npm ci", text)


def phases(name: str, folder: Path, env: dict[str, str]) -> None:
    """The settings of a finished test leave out Hypothesis's phase `explain`, which takes minutes on many cases in one example."""
    file, test = {"python": ("test_payout_rules", "test_pay_r1_never_above_asked_balance_or_limit"),
                  "polars": ("test_sales_rules", "test_data_r1_the_trend_never_looks_ahead")}[name]
    ask = f"import sys; sys.path[:0] = ['.', 'tests']; import {file} as t; " \
          f"print(sorted(p.name for p in t.{test}._hypothesis_internal_use_settings.phases))"
    packages = [w for p in ("hypothesis==6.177.1", "pytest==9.2.0", "polars==1.44.1") for w in ("--with", p)]
    code, text = command(["uv", "run", "--no-project", *packages, "python", "-c", ask], folder, env)
    must(code == 0 and text.strip().endswith("['explicit', 'generate', 'shrink']"), f"{name}: the phases of {test}", text)


def ordinary(name: str, lang: dict, folder: Path, env: dict[str, str]) -> None:
    """The tests that `make verify` runs, on a fault for large amounts only."""
    installed(name, folder, env)
    code, text = command(lang["run"], folder, env)
    must(code == 0, f"{name}: the tests fail on the example as it is", text)
    path = folder / lang["code"]
    before = path.read_text(encoding="utf-8")
    replaced(path, lang["after"], lang["after"].replace(*lang.get("renames", ("", ""))) + lang["fault"])
    code, text = command(lang["run"], folder, env)
    path.write_text(before, encoding="utf-8")
    passed = len(re.findall(lang["ok"], text, re.M))
    must(code != 0 and passed == lang["rules"], f"{name}: {passed} property tests pass on the fault, exit {code}", text)
    said = re.search(r"\{[\"']asked.*?expected .*?got .*?A bug: fix the code\..*?logic_gate\.py save`", text, re.S)
    must(said, f"{name}: the saved answers do not say what is wrong and what to do", text)
    SAID.append(f"{name}: {passed} property tests pass; {said[0]}")


def known_broken(name: str, lang: dict, folder: Path, env: dict[str, str]) -> None:
    """The limit is forgotten, and PAY-R1 is marked for it: in its test and in `logic.json`."""
    replaced(folder / lang["code"], *lang["limit"])
    tests = folder / lang["tests"]
    old, new = lang["mark"]
    text, count = re.subn(old, new % LINK, tests.read_text(encoding="utf-8"), count=1, flags=re.M | re.S)
    must(count == 1, f"{name}: no place for the mark in {tests.name}")
    tests.write_text(text, encoding="utf-8")
    installed(name, folder, env)
    verbose = [*lang["run"], "-rs"] if name == "python" else lang["run"]
    _, text = command(verbose, folder, env)
    must(f"known broken: {LINK}" in text, f"{name}: an ordinary run does not print the link", text)
    must(not re.search(r"expected at most 300|expected 300|limit 300.*got", text), f"{name}: an ordinary run plays it", text)

    path = folder / "logic.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    rules = [{k: v for k, v in r.items() if k != "lean"} for r in manifest["rules"] if r["id"].startswith("PAY")]
    rules[0]["known_broken"] = LINK
    small = {k: manifest[k] for k in ("covered", "prepare", "compile") if k in manifest}
    suite = next(s for s in manifest["tests"] if any(lang["tests"] == f for f in s["files"]))
    faults = [f for f in manifest["faults"] if f["id"] == "PAY-F1"]
    faults = [{**f, "find": lang["limit"][1], "replace": "asked", "noticed_by": ["PAY-R1"]} for f in faults]
    path.write_text(json.dumps({**small, "tests": [suite], "rules": rules, "faults": faults}), encoding="utf-8")
    for words in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.test", "-c",
                                                  "commit.gpgsign=false", "commit", "-qm", "x"]):
        code, text = command(["git", *words], folder, env)
        must(code == 0, f"git {words[0]}", text)
    code, text = command([sys.executable, str(GATE), "run", "--full", "--base", "HEAD"], folder, env)
    must(code == 0 and f"**Broken:** `PAY-R1`: known, {LINK}" in text, f"{name}: the gate, exit {code}", text)
    must("`PAY-R2` (property)" in text, f"{name}: the other rules do not hold", text)
    must("waiting for a known broken rule: `PAY-F1` (`PAY-R1`)" in text, f"{name}: its planted fault does not wait", text)


def wide(folder: Path, *kinds: str) -> list[str]:
    files = [p for kind in kinds for p in folder.rglob(kind) if "node_modules" not in p.parts and "target" not in p.parts]
    return [f"{p.name}:{n}: {len(line.expandtabs(4))} columns" for p in files
            for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) if len(line.expandtabs(4)) > WIDE]


def lint(name: str, folder: Path, tmp: Path, env: dict[str, str]) -> None:
    """The rules of the language's own template, on the example as it ships."""
    steps: list[list[str]] = []
    if name in ("python", "polars"):
        config = str(SKILLS / "py-code/assets/template/pyproject.toml")
        steps = [[*RUFF, "check", "--no-cache", "--config", config, "."],
                 [*RUFF, "format", "--no-cache", "--check", "--config", config, "."]]
    elif name == "go":
        text = "\n".join(p.read_text(encoding="utf-8") for p in folder.rglob("*.go"))
        many = [line.strip() for line in text.splitlines() if len(re.findall(r"&&|\|\|", line)) > 1]
        must(not many, "go: a condition with more than two operands", "\n".join(many))
        code, text = command(["gofmt", "-s", "-l", "."], folder, env)
        must(code == 0 and not text, "go: gofmt", text)
        steps = [["go", "vet", "./..."]]
        if shutil.which("golangci-lint"):
            config = tmp / "golangci.yml"
            template = (SKILLS / "go-code/assets/template/.golangci.yml").read_text(encoding="utf-8")
            config.write_text(template.replace("example.com/service", "example.com/logic"), encoding="utf-8")
            steps += [["golangci-lint", "run", "-c", str(config), "./..."], ["golangci-lint", "fmt", "-d", "-c", str(config), "./..."]]
        else:
            print("SKIP golangci-lint on the Go example: not installed (gofmt, vet, structcheck, columns and conditions ran)")
        code, text = command(["go", "run", ".", str(folder)], SKILLS / "go-code/scripts/structcheck", env)
        must(code == 0, "go: structcheck", text)
    elif name == "rust":
        template = SKILLS / "rust-code/assets/template"
        lints = tomllib.loads((template / "Cargo.toml").read_text(encoding="utf-8"))["workspace"]["lints"]
        env = {**env, "CLIPPY_CONF_DIR": str(template)}
        flags = {"warn": "-W", "deny": "-D", "forbid": "-F", "allow": "-A"}
        level = {n: v if isinstance(v, str) else v["level"] for n, v in lints["clippy"].items()}
        words = [w for n, v in level.items() for w in (flags[v], f"clippy::{n}")]
        words += [w for n, v in lints["rust"].items() for w in (flags[v if isinstance(v, str) else v["level"]], n)]
        sources = [str(p) for p in folder.rglob("*.rs") if "target" not in p.parts]
        edition = tomllib.loads((folder / "Cargo.toml").read_text(encoding="utf-8"))["package"]["edition"]
        steps = [["rustfmt", "--check", "--edition", edition, "--config-path", str(template), *sources],
                 ["cargo", "clippy", "--quiet", "--all-targets", "--", *words, "-D", "warnings"]]
        for tool in ("rustfmt", "cargo-clippy"):
            if not shutil.which(tool):
                print(f"SKIP {tool} on the Rust example: not installed")
                steps = [s for s in steps if s[0] != tool and f"{s[0]}-{s[1]}" != tool]
    else:
        template, place = SKILLS / "ts-code/assets/vite-react", tmp / "eslint"
        place.mkdir()
        for file in ("package.json", "package-lock.json", "eslint.config.js"):
            shutil.copy(template / file, place)
        installed(name, place, env)
        for part in ("src", "tests"):
            shutil.copytree(folder / part, place / "example" / part)
        code, text = command(["npx", "eslint", "example"], place, env)
        must(code == 0, "typescript: eslint", text)
    for words in steps:
        code, text = command(words, folder, env)
        must(code == 0 and (words[0:2] != ["golangci-lint", "fmt"] or not text), f"{name}: {' '.join(words[:2])}", text)
    if name not in ("python", "polars"):
        long = wide(folder, "*.go", "*.rs", "*.ts")
        must(not long, f"{name}: lines over {WIDE} columns", "\n".join(long))


def language(name: str, tmp: Path) -> str:
    lang = LANGUAGES.get(name, {"folder": f"properties/{name}", "tools": ["uv"], "junk": [".hypothesis"]})
    missing = [tool for tool in lang["tools"] if not shutil.which(tool)]
    if missing:
        return f"SKIP the {name} example: no {', '.join(missing)}"
    tmp = tmp / name
    env = without_proofs(tmp)
    try:
        lint(name, copy(lang, tmp / "lint"), tmp, env)
        if name in ("python", "polars"):
            phases(name, tmp / "lint", env)
        if name in LANGUAGES:
            ordinary(name, lang, copy(lang, tmp / "ordinary"), env)
            known_broken(name, lang, copy(lang, tmp / "known"), env)
        must(not (tmp / "called").exists(), f"{name}: Lean or Java was called")
    except Wrong as wrong:
        return f"FAIL {wrong}"
    more = "; a fault only the saved answers see is caught without Lean and Java; a known broken rule waits" * (name in LANGUAGES)
    return f"PASS {name}: clean under its template's linters{more}"


def main(argv: list[str]) -> int:
    names = argv[1:] or [*LANGUAGES, "polars"]
    with ThreadPoolExecutor(3) as pool:
        lines = list(pool.map(lambda name: language(name, Path(argv[0]).resolve()), names))
    print("\n".join(sorted(SAID) * ("-v" in os.environ.get("LOGIC_TEST_FLAGS", "")) + lines))
    return 1 if any(line.startswith("FAIL") for line in lines) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
