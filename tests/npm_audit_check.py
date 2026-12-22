#!/usr/bin/env python3
"""Fail when `npm audit --json` lists an advisory of severity high or critical.

    npm audit --json | python3 tests/npm_audit_check.py <template>
    python3 tests/npm_audit_check.py --self-test

An advisory that cannot be fixed here yet stands in KNOWN with its template, a reason and the last day it may stay. It is
printed on every run, and after that day it fails like any other. An entry that no longer matches is named, so that it
goes. An answer that is no audit (no network, a broken lock file) fails too. Standard library only.
"""
import json
import sys
from datetime import date

BLOCKING = ("high", "critical")
# (template, advisory): (last day, why it stays)
KNOWN = {
    ("design-app", "GHSA-p4f5-76q4-ffq7"): (date(2027, 1, 31), "vite 8.3.5; fixed in 8.3.7: raise the pin of the ui-design template"),
    ("expo-app", "GHSA-wp8c-jm64-5g84"): (date(2027, 1, 31), "parse5 under jest-environment-jsdom, tests only; fixed in 8.1.1: update the lock file of the mobile-code template"),
    ("expo-app", "GHSA-rwwr-mcmf-whxp"): (date(2027, 3, 31), "plist under expo's build tools (xcode, simple-plist); no fixed release within this Expo SDK"),
}


def advisories(report: dict) -> dict[str, tuple[str, str]]:
    """{advisory: (severity, package)} of the blocking ones, each once."""
    found = {}
    for name, entry in report["vulnerabilities"].items():
        for via in entry["via"]:
            if isinstance(via, dict) and via["severity"] in BLOCKING:
                found[via["url"].rsplit("/", 1)[-1]] = (via["severity"], via.get("name", name))
    return found


def check(template: str, text: str, today: date, known: dict = KNOWN) -> tuple[bool, list[str]]:
    try:
        report = json.loads(text)
        found = advisories(report)
        total = report["metadata"]["vulnerabilities"]
    except (ValueError, KeyError, TypeError, AttributeError) as problem:
        return False, [f"FAIL {template}: this is no npm audit report ({type(problem).__name__}); nothing was checked"]
    if not found and any(total.get(severity) for severity in BLOCKING):
        return False, [f"FAIL {template}: npm counts {total} but names no advisory; read `npm audit`"]
    good, lines = True, []
    for advisory, (severity, package) in sorted(found.items()):
        until, why = known.get((template, advisory), (None, ""))
        if until and today <= until:
            lines.append(f"KNOWN {template}: {severity} {package} {advisory} until {until}: {why}")
            continue
        good = False
        late = f"; it was a known exception until {until}" if until else ""
        lines.append(f"FAIL {template}: {severity} {package} https://github.com/advisories/{advisory}{late}")
    lines += [f"NOTE {template}: {advisory} is gone, take it out of KNOWN" for owner, advisory in sorted(known)
              if owner == template and advisory not in found]
    return good, lines or [f"ok {template}: no advisory of severity {' or '.join(BLOCKING)}"]


def self_test() -> int:
    def report(*items: tuple[str, str, str]) -> str:
        entries = {name: {"via": [{"severity": s, "url": f"https://github.com/advisories/{a}", "name": name}, "other"]}
                   for name, s, a in items}
        counts = {level: sum(s == level for _, s, _ in items) for level in ("moderate", *BLOCKING)}
        return json.dumps({"vulnerabilities": entries, "metadata": {"vulnerabilities": counts}})

    day, known = date(2026, 1, 10), {("app", "GHSA-old"): (date(2026, 1, 10), "no fix yet")}
    nameless = json.dumps({"vulnerabilities": {"x": {"via": ["y"]}}, "metadata": {"vulnerabilities": {"high": 1}}})
    cases = [
        ("clean", report(), day, {}, True, "ok app"),
        ("moderate only", report(("m", "moderate", "GHSA-m")), day, {}, True, "ok app"),
        ("high", report(("h", "high", "GHSA-h")), day, {}, False, "FAIL app: high h"),
        ("critical", report(("c", "critical", "GHSA-c")), day, {}, False, "FAIL app: critical c"),
        ("known, on its last day", report(("o", "high", "GHSA-old")), day, known, True, "KNOWN app: high o GHSA-old until 2026-01-10"),
        ("known, too late", report(("o", "high", "GHSA-old")), date(2026, 1, 11), known, False, "known exception until"),
        ("known hides no other", report(("o", "high", "GHSA-old"), ("h", "high", "GHSA-h")), day, known, False, "FAIL app: high h"),
        ("known in another template", report(("o", "high", "GHSA-old")), day, {("web", "GHSA-old"): known["app", "GHSA-old"]}, False, "FAIL app"),
        ("known and gone", report(), day, known, True, "take it out of KNOWN"),
        ("a count without a name", nameless, day, {}, False, "names no advisory"),
        ("an error answer", '{"error": {"code": "ENOTFOUND"}}', day, {}, False, "nothing was checked"),
        ("no answer", "", day, {}, False, "nothing was checked"),
    ]
    bad = []
    for name, text, today, exceptions, want, words in cases:
        good, lines = check("app", text, today, exceptions)
        if good != want or words not in "\n".join(lines):
            bad.append(f"{name}: {good} {lines}")
    print("\n".join(bad) or f"npm_audit_check self-test: ok ({len(cases)} cases)")
    return bool(bad)


def main() -> int:
    if sys.argv[1:] == ["--self-test"]:
        return self_test()
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    good, lines = check(sys.argv[1], sys.stdin.read(), date.today())
    print("\n".join(lines))
    return not good


if __name__ == "__main__":
    sys.exit(main())
