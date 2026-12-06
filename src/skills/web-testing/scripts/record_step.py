#!/usr/bin/env python3
"""Record the verdict of one step you ran with agent-browser, in the results format of web_test.py, so the run has
the same results.json and report.md and testkit.py report merges it with any other run.

    record_step.py <plan.json> --out <run dir> --step <function>/<n> --verdict PASS|FAIL|NOT-RUN \\
                   --observed "<what the page showed>" [--reason "<why>"] [--ms <answer time>] [--evidence <file> ...]
    record_step.py --self-test

The plan is the one web_test.py runs (references/plan.md), written with every expected result before the first step.
<run dir> is outside every repository; a step's evidence lives in <run dir>/<function>/. Steps are recorded in order,
and a function stops at its first step that does not pass, as in web_test.py. Each call rewrites results.json and
report.md with every step of the plan: one not recorded yet is NOT RUN. Recording a step again replaces it.

Refused (exit 2): a production plan (production runs only through web_test.py, which holds each step that may change
something until the owner approves it by name); a step the plan does not have, or one whose previous step has not
passed; a PASS without evidence, or a timed step's PASS without its answer time within the budget; a FAIL or NOT RUN
without a reason; evidence outside <run dir>/<function>/; a plan variable unset in this shell (its value could not be
cut out). Values of the plan's secret and env variables are cut out of everything written. Exit 0 = recorded.
Standard library only.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
import testkit as K  # noqa: E402  the modules beside this file
import web_test as W  # noqa: E402

VERDICTS = {"PASS": K.PASS, "FAIL": K.FAIL, "NOT-RUN": K.NOT_RUN}
DRIVER = "agent-browser"


def run_dir(path: str) -> Path:
    folder = Path(path).expanduser().resolve()
    for place in (folder, *folder.parents):
        if (place / ".git").exists():
            raise K.Refused(f"evidence stays outside any repository: {folder} is inside {place}")
    os.umask(0o077)
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o700)
    return folder


def secrets_of(plan: dict) -> K.Secrets:
    secrets = K.Secrets()
    for function in plan["functions"]:
        for step in function["steps"]:
            if "secret" in step or "env" in step:
                secrets.get(step.get("secret") or step.get("env"), hidden="secret" in step)
    return secrets


def budget_of(step: dict) -> int | None:
    """The time budget of a step a user waits on; None for typing."""
    if step["action"] not in W.CLICKS + ("goto", "expect"):
        return None
    return step.get("max_ms", W.BUDGET_MS.get(step["action"], W.DEFAULT_BUDGET_MS))


def steps_of(function: dict, recorded: dict) -> list:
    """Every step of a function: recorded ones, then NOT RUN, with the same reasons as web_test.py."""
    steps = []
    for number, step in enumerate(function["steps"], 1):
        mine = recorded.get((function["id"], number))
        if steps and steps[-1]["verdict"] != K.PASS:
            mine = K.skipped_step(number, W.describe_input(step), W.describe_expected(step),
                                  f"step {steps[-1]['n']} did not pass")
        steps.append(mine or K.skipped_step(number, W.describe_input(step), W.describe_expected(step),
                                            "not recorded yet"))
    return steps


def record(plan_path: str, out: str, ref: str, verdict: str, observed: str, reason: str, ms: int | None,
           evidence: list[str]) -> Path:
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    W.check_web_plan(plan)
    if plan["environment"] == "production":
        raise K.Refused("production: run the plan with web_test.py, which holds every step that may change something "
                        "until the owner approves it by name; agent-browser cannot hold a step")
    secrets = secrets_of(plan)
    function_id, _, number = ref.partition("/")
    function = next((f for f in plan["functions"] if f["id"] == function_id), None)
    if function is None or not number.isdigit() or not 1 <= int(number) <= len(function["steps"]):
        raise K.Refused(f"--step {ref}: no such step; write <function id>/<step number>")
    n, step = int(number), function["steps"][int(number) - 1]
    if verdict != K.PASS and not reason.strip():
        raise K.Refused(f"{ref}: a {verdict} says why (--reason)")
    budget = budget_of(step)
    if verdict == K.PASS and budget is not None and (ms is None or ms > budget):
        raise K.Refused(f"{ref}: a PASS gives its answer time (--ms) within the budget of {budget} ms; slower is a FAIL")
    folder = run_dir(out)
    names = []
    for item in evidence:
        path = Path(item).expanduser().resolve()
        if not path.is_relative_to(folder / function_id) or not path.is_file():
            raise K.Refused(f"{ref}: evidence {item} is not a file in {folder / function_id}")
        names.append(str(path.relative_to(folder)))
    if verdict == K.PASS and not names:
        raise K.Refused(f"{ref}: a PASS needs its evidence, at least the screenshot after the step (--evidence)")
    path = folder / "results.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    if old and (old.get("driver") != DRIVER or old.get("target") != plan["target"]):
        raise K.Refused(f"{path} belongs to another run: use a new run directory")
    recorded = {(f["id"], s["n"]): s for f in old.get("functions", []) for s in f["steps"] if s.get("driver")}
    before = recorded.get((function_id, n - 1))
    if n > 1 and (before is None or before["verdict"] != K.PASS):
        raise K.Refused(f"{ref}: step {n - 1} has not passed; a function stops at its first step that does not pass")
    recorded = {key: value for key, value in recorded.items() if key[0] != function_id or key[1] < n}
    recorded[(function_id, n)] = {
        "n": n, "action": step["action"], "input": W.describe_input(step), "expected": W.describe_expected(step),
        "observed": observed, "verdict": verdict, "reasons": [reason] if reason else [], "budget_ms": budget,
        "response_ms": ms, "evidence": names, "driver": DRIVER}
    functions = [K.function_result(item, steps_of(item, recorded)) for item in plan["functions"]]
    results = {"kind": "web", "target": plan["target"], "environment": plan["environment"],
               "started": old.get("started") or K.now(), "driver": DRIVER, "functions": functions}
    K.write_results(folder, results, secrets)
    return path


# ---------------------------------------------------------------------------------------------------- self-test

def self_test() -> int:
    def refused(call) -> str:
        try:
            call()
        except K.Refused as why:
            return str(why)
        raise AssertionError("not refused")

    saved = os.environ.get("SHOP_PW")
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        plan = {"environment": "staging", "target": "https://shop.example.test/", "functions": [
            {"id": "quote", "name": "A customer gets a price", "steps": [
                {"action": "goto", "url": "/products/42", "expect": {"text": "Quantity"}},
                {"action": "click", "on": {"role": "button", "name": "Get quote"}, "max_ms": 1500,
                 "expect": {"text": "Total: 29.97"}},
                {"action": "expect", "expect": {"text": "Free delivery"}}]},
            {"id": "sign-in", "name": "A customer signs in", "steps": [
                {"action": "type", "on": {"label": "Password"}, "secret": "SHOP_PW"}]}]}
        plan_path = home / "plan.json"
        plan_path.write_text(json.dumps(plan), encoding="utf-8")
        os.environ["SHOP_PW"] = "hunter2-very-secret"
        run = home / "run-1"
        (run / "quote").mkdir(parents=True)
        shot = run / "quote" / "01-goto.png"
        shot.write_bytes(b"png")
        args = (str(plan_path), str(run))

        record(*args, "quote/1", K.PASS, "the product page with Quantity", "", 420, [str(shot)])
        results = json.loads((run / "results.json").read_text())
        quote = results["functions"][0]
        assert quote["steps"][0]["verdict"] == K.PASS and quote["steps"][0]["evidence"] == ["quote/01-goto.png"], quote
        assert [s["verdict"] for s in quote["steps"]] == [K.PASS, K.NOT_RUN, K.NOT_RUN], "unrecorded is not a pass"
        assert quote["verdict"] == K.NOT_RUN and "not recorded yet" in quote["reason"], quote["reason"]
        assert results["functions"][1]["verdict"] == K.NOT_RUN and results["driver"] == DRIVER
        assert (run / "report.md").is_file() and oct((run).stat().st_mode & 0o777) == "0o700"

        assert "step 2 has not passed" in refused(lambda: record(*args, "quote/3", K.FAIL, "x", "why", 10, []))
        record(*args, "quote/2", K.FAIL, "Total: 0.00 after hunter2-very-secret", "expected result not seen: 0.00",
               380, [str(shot)])
        written = (run / "results.json").read_text()
        assert "hunter2-very-secret" not in written and "<secret:SHOP_PW>" in written, "a secret value is cut out"
        steps = json.loads(written)["functions"][0]["steps"]
        assert steps[2]["reasons"] == ["step 2 did not pass"] and json.loads(written)["functions"][0]["verdict"] == K.FAIL
        report = home / "report.md"
        with contextlib.redirect_stdout(io.StringIO()):
            assert K.merged_report([str(run / "results.json")], str(report)) == 1
        assert "Bug 1: A customer gets a price" in report.read_text(), report.read_text()

        record(*args, "quote/2", K.PASS, "Total: 29.97", "", 610, [str(shot)])
        record(*args, "quote/3", K.PASS, "Free delivery", "", 30, [str(shot)])
        record(*args, "quote/2", K.FAIL, "Total: 0.00", "expected result not seen: 0.00", 400, [])
        steps = json.loads((run / "results.json").read_text())["functions"][0]["steps"]
        assert [s["verdict"] for s in steps] == [K.PASS, K.FAIL, K.NOT_RUN], "a step after a new failure is dropped"

        assert "no such step" in refused(lambda: record(*args, "quote/4", K.PASS, "x", "", 1, [str(shot)]))
        assert "no such step" in refused(lambda: record(*args, "cart/1", K.PASS, "x", "", 1, [str(shot)]))
        assert "needs its evidence" in refused(lambda: record(*args, "sign-in/1", K.PASS, "typed", "", None, []))
        assert "within the budget" in refused(lambda: record(*args, "quote/2", K.PASS, "x", "", 1600, [str(shot)]))
        assert "within the budget" in refused(lambda: record(*args, "quote/2", K.PASS, "x", "", None, [str(shot)]))
        assert "says why" in refused(lambda: record(*args, "quote/2", K.FAIL, "x", " ", 10, []))
        outside = home / "elsewhere.png"
        outside.write_bytes(b"png")
        assert "is not a file in" in refused(lambda: record(*args, "quote/1", K.PASS, "x", "", 10, [str(outside)]))
        (home / "repo" / ".git").mkdir(parents=True)
        assert "outside any repository" in refused(
            lambda: record(str(plan_path), str(home / "repo" / "run"), "quote/1", K.FAIL, "x", "why", 10, []))
        production = home / "production.json"
        production.write_text(json.dumps({**plan, "environment": "production"}), encoding="utf-8")
        assert "web_test.py" in refused(lambda: record(str(production), str(home / "run-2"), "quote/1", K.FAIL, "x", "y",
                                                       10, []))
        assert not (home / "run-2").exists(), "a refused production run writes nothing"
        other = home / "other.json"
        other.write_text(json.dumps({**plan, "target": "https://admin.example.test/"}), encoding="utf-8")
        assert "another run" in refused(lambda: record(str(other), str(run), "quote/1", K.FAIL, "x", "y", 10, []))
        os.environ.pop("SHOP_PW")
        assert "SHOP_PW is unset" in refused(lambda: record(*args, "quote/1", K.FAIL, "x", "y", 10, []))
        os.environ["SHOP_PW"] = "hunter2-very-secret"
        with contextlib.redirect_stderr(io.StringIO()):
            assert main([str(plan_path), "--out", str(run), "--step", "quote/1", "--verdict", "MAYBE",
                         "--observed", "x"]) == 2
            assert main([str(plan_path), "--out", str(run), "--step", "quote/1", "--verdict", "PASS",
                         "--observed", "x", "--ms", "10"]) == 2
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            assert main([str(plan_path), "--out", str(run), "--step", "quote/1", "--verdict", "NOT-RUN",
                         "--observed", "(not run)", "--reason", "the page did not load"]) == 0
        assert "quote/1: NOT RUN" in printed.getvalue(), printed.getvalue()
    if saved is None:
        os.environ.pop("SHOP_PW", None)
    else:
        os.environ["SHOP_PW"] = saved
    print("self-test passed")
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["--self-test"]:
        return self_test()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("plan")
    parser.add_argument("--out", required=True, help="the run directory, outside any repository")
    parser.add_argument("--step", required=True, metavar="FUNCTION/N")
    parser.add_argument("--verdict", required=True, choices=tuple(VERDICTS))
    parser.add_argument("--observed", required=True, help="what the page showed, in words")
    parser.add_argument("--reason", default="", help="why it failed or did not run")
    parser.add_argument("--ms", type=int, help="the answer time of a click, press, check, select, page load or wait")
    parser.add_argument("--evidence", nargs="*", default=[], help="files in <run dir>/<function>/")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 2
    try:
        path = record(args.plan, args.out, args.step, VERDICTS[args.verdict], args.observed, args.reason, args.ms,
                      args.evidence)
    except (K.Refused, OSError, ValueError) as why:
        print(f"REFUSED {why}", file=sys.stderr)
        return 2
    results = json.loads(path.read_text(encoding="utf-8"))
    print(f"{args.step}: {VERDICTS[args.verdict]}. Run: {K.counts(results['functions'])}. Report: {path.parent / 'report.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
