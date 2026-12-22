#!/usr/bin/env python3
"""Test a phone or tablet app as a user does: real taps and typing on a virtual device, evidence for every step.

    mobile_test.py <plan.json> --platform android|ios --device <serial|udid> --kind phone|tablet --out <empty dir>
    mobile_test.py tool-install                        install the pinned agent-device on the Mac (iOS runs there)
    mobile_test.py --self-test

The plan is web-testing's plan with an `app` instead of a `target` and mobile controls (references/plan.md). Each
step records the input, the expected result, the observed result, a screenshot, for a tap or key a video from just
before it until the answer arrived (with key frames), its time, app crashes and error logs. The verdicts, results.json
and report.md are web-testing's (testkit.py), so `testkit.py report` merges web and mobile runs.

The device is one this run owns (a claim made by mobile-build: android.py boot, ios.py device); an unclaimed device is
refused. The driver is agent-device, pinned to one version, with its update check off. Exit 0 = every function passed,
1 = something failed or did not run, 2 = usage or refused. Standard library only; needs ffmpeg for the videos.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PINNED = "0.21.48"  # the agent-device version this runner was proven with; any other is refused
ACTIONS = ("launch", "tap", "fill", "type", "key", "scroll", "expect")
VIDEO = ("tap", "key", "scroll")  # the actions a user waits on: each gets a video
SELECTOR_KEYS = ("role", "id", "label", "text")
KEYS = {"enter": ["keyboard", "enter"], "back": ["back", "--system"], "dismiss-keyboard": ["keyboard", "dismiss"]}
STEP_KEYS = ("action", "on", "value", "secret", "env", "key", "direction", "expect", "expected", "effect", "max_ms",
             "timeout_ms", "ignore_logs")
EXPECT_KEYS = ("text", "gone", "element")
BUDGET_MS = {"launch": 8000}
COVERED = re.compile(r"is covered by another visible element|is behind the visible keyboard")
DEFAULT_BUDGET_MS, DEFAULT_TIMEOUT_MS, TAIL_S = 2000, 10000, 0.6
CRASH_RE = re.compile(r"FATAL EXCEPTION|ANR in |Process .* has died|Fatal signal|java\.lang\.[A-Za-z]*Error")
JS_ERROR_RE = re.compile(r"ReactNativeJS")
DRIVER = "agent-device"


def sibling(skill: str, script: str):
    """The module of a sibling skill's script, in the plugin layout and in a prefixed copy install."""
    own = Path(__file__).resolve().parents[1]
    path = own.parent / own.name.replace("mobile-testing", skill) / "scripts" / f"{script}.py"
    spec = importlib.util.spec_from_file_location(f"{skill.replace('-', '_')}_{script}", path)
    if spec is None or not path.is_file():
        raise SystemExit(f"{path} is missing: install the {skill} skill beside this one")
    module = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(path.parent))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(path.parent))
    return module


K = sibling("web-testing", "testkit")
W = sibling("web-testing", "web_test")


# ---------------------------------------------------------------------------------------------------- the plan

def selector(on: dict) -> str:
    """agent-device's selector for a control: id="x", role=button label="Get quote", text="..."."""
    parts = []
    for key in SELECTOR_KEYS:
        if key in on:
            value = on[key]
            if key == "role":
                if not re.fullmatch(r"[a-z-]{2,30}", str(value)):
                    raise K.Refused(f"role {value!r}: a lower case role such as button or text-field")
                parts.append(f"role={value}")
            else:
                parts.append(f'{key}="{str(value).replace(chr(92), chr(92) * 2).replace(chr(34), chr(92) + chr(34))}"')
    return " ".join(parts)


def check_mobile_plan(plan: dict) -> None:
    K.check_plan(plan, ("app", "devices"))
    if plan["environment"] == "production":
        raise K.Refused("production: no runner can hold a step on a phone until the owner approves it, so a mobile run "
                        "is for local and staging builds on a virtual device only")
    if plan.get("target") or plan.get("allow_hosts"):
        raise K.Refused("a mobile plan has no target or allow_hosts: name the app in `app`")
    app = plan.get("app")
    if not isinstance(app, dict) or not app or set(app) - {"android", "ios"}:
        raise K.Refused('app is {"android": "<package>", "ios": "<bundle id>"} with at least one of them')
    for value in app.values():
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_-]+)+", value):
            raise K.Refused(f"app id {value!r}: a package name or bundle id such as dev.example.shop")
    for size in plan.get("devices", ["phone"]):
        if size not in ("phone", "tablet"):
            raise K.Refused("devices lists phone and/or tablet")
    for function in plan["functions"]:
        for number, step in enumerate(function["steps"], 1):
            where = f"{function['id']}/{number}"
            K.only_keys(where, step, STEP_KEYS)
            action = step.get("action")
            if action not in ACTIONS:
                raise K.Refused(f"{where}: action is one of {', '.join(ACTIONS)}")
            if number == 1 and action != "launch":
                raise K.Refused(f"{where}: a function starts with a launch: each one begins on a fresh app")
            if action == "launch" and number != 1:
                raise K.Refused(f"{where}: launch is the first step of a function")
            needs_on = action in ("tap", "fill", "type")
            if needs_on != ("on" in step) and not (action in ("key", "scroll", "launch", "expect") and "on" not in step):
                raise K.Refused(f"{where}: {action} {'needs' if needs_on else 'takes no'} `on`")
            if "on" in step:
                on = step["on"]
                if not isinstance(on, dict) or not on or set(on) - set(SELECTOR_KEYS) or any(
                        not isinstance(v, str) or not v or re.search(r"[\n\r\0]", v) for v in on.values()):
                    raise K.Refused(f"{where}: on names a control with {', '.join(SELECTOR_KEYS)} (non-empty text)")
            if action in ("fill", "type"):
                given = [k for k in ("value", "secret", "env") if k in step]
                if len(given) != 1:
                    raise K.Refused(f"{where}: {action} needs exactly one of value, secret, env")
                if "value" in step and (not isinstance(step["value"], str) or "\n" in step["value"]):
                    raise K.Refused(f"{where}: value is one line of text; Enter is a `key` step")
            elif any(k in step for k in ("value", "secret", "env")):
                raise K.Refused(f"{where}: {action} takes no value")
            if action == "key" and step.get("key") not in KEYS:
                raise K.Refused(f"{where}: key is one of {', '.join(KEYS)}")
            if action == "scroll" and step.get("direction") not in ("up", "down", "left", "right"):
                raise K.Refused(f"{where}: direction is up, down, left or right")
            expect = step.get("expect", {})
            K.only_keys(where, expect, EXPECT_KEYS)
            if "element" in expect and (not isinstance(expect["element"], dict) or not expect["element"]
                                        or set(expect["element"]) - set(SELECTOR_KEYS)):
                raise K.Refused(f"{where}: expect.element names a control like `on` does")
            if action in VIDEO + ("launch", "expect") and not expect:
                raise K.Refused(f"{where}: {action} needs an expected result, taken from the request and not from the app")
            if action in ("fill", "type") and expect:
                raise K.Refused(f"{where}: fill and type expect the field to hold the input; put the result on the tap")


def describe_target(on: dict) -> str:
    return " ".join(f'{k} "{on[k]}"' for k in SELECTOR_KEYS if k in on)


def describe_input(step: dict) -> str:
    action, where = step["action"], describe_target(step["on"]) if "on" in step else ""
    if "secret" in step or "env" in step:
        shown = f"<secret:{step.get('secret') or step.get('env')}>"
    else:
        shown = json.dumps(step.get("value", ""), ensure_ascii=False)
    return {"launch": "launch the app fresh", "tap": f"tap {where}", "fill": f"fill {where} with {shown}",
            "type": f"type {shown} into {where}", "key": f"press the {step.get('key')} key",
            "scroll": f"scroll {step.get('direction')}", "expect": "wait and look"}[action]


def describe_expected(step: dict) -> str:
    expect, parts = step.get("expect", {}), []
    if "text" in expect:
        parts.append(f'the text "{expect["text"]}" appears')
    if "gone" in expect:
        parts.append(f'the text "{expect["gone"]}" disappears')
    if "element" in expect:
        parts.append(f"{describe_target(expect['element'])} appears")
    text = "; ".join(parts) or "the field holds what was entered"
    if step["action"] in VIDEO + ("launch", "expect"):
        text += f", within {budget_of(step)} ms"
    return f"{step['expected']} ({text})" if step.get("expected") else text


def budget_of(step: dict) -> int:
    return step.get("max_ms", BUDGET_MS.get(step["action"], DEFAULT_BUDGET_MS))


def timeout_of(step: dict) -> int:
    return step.get("timeout_ms", max(DEFAULT_TIMEOUT_MS * (2 if step["action"] == "launch" else 1), 2 * budget_of(step)))


# ---------------------------------------------------------------------------------------------------- the verdict

def judge(facts: dict) -> dict:
    """Facts of one step in, verdict and reasons out. The words are those of web-testing's analysis.md."""
    reasons = []
    if facts.get("problem"):
        reasons.append(facts["problem"])
    if facts.get("crash"):
        reasons.append(f"app crashed: {K.one_line(facts['crash'], 160)}")
    if facts.get("js_error"):
        reasons.append(f"console error: {K.one_line(facts['js_error'], 160)}")
    if not facts.get("problem") and not facts.get("met"):
        if facts["action"] in VIDEO and facts.get("changed") is False:
            reasons.append("no response: the screen did not change")
        else:
            reasons.append(f"expected result not seen: {facts['expected_words']}")
    elif facts.get("met") and facts.get("ms") is not None and facts.get("budget") and facts["ms"] > facts["budget"]:
        reasons.append(f"slow: {facts['ms']} ms, budget {facts['budget']}")
    return {"verdict": K.FAIL if reasons else K.PASS, "reasons": reasons}


def error_lines(text: str, package: str, ignore: list) -> dict:
    """(crash line, JS error line) from a device log: only the app's own crash and its JavaScript errors are judged."""
    crash = js_error = ""
    for line in text.splitlines():
        if any(part and part in line for part in ignore):
            continue
        if not crash and CRASH_RE.search(line) and (package in line or "AndroidRuntime" in line or "FATAL" in line):
            crash = line.strip()
        if not js_error and JS_ERROR_RE.search(line) and re.search(r"\bE\b|\bE/|error", line, re.I):
            js_error = line.strip()
    return {"crash": crash, "js_error": js_error}


# ---------------------------------------------------------------------------------------------------- the device

def version_of(command: list) -> str:
    run = subprocess.run([*command, "--version"], capture_output=True, text=True, timeout=60)
    return run.stdout.strip().split()[-1] if run.returncode == 0 and run.stdout.strip() else ""


class Local:
    """An Android emulator of this machine, driven by agent-device here and by adb, always `adb -s <serial>`."""
    platform = "android"

    def __init__(self, serial: str, package: str):
        android = sibling("mobile-build", "android")
        self.A, self.serial, self.package = android, serial, package
        self.sdk = android.find_sdk()
        android.own(serial)
        self.command = shlex.split(os.environ.get("MOBILE_AGENT_DEVICE") or "agent-device")
        if not shutil.which(self.command[0]):
            raise K.Refused(f"agent-device is not installed: npm install -g agent-device@{PINNED}")
        found = version_of(self.command)
        if found != PINNED:
            raise K.Refused(f"agent-device {found or '(unreadable)'} is installed; this runner is proven with {PINNED}: "
                            f"npm install -g agent-device@{PINNED}")

    def where(self) -> list:
        return ["--platform", "android", "--serial", self.serial]

    def run(self, args: list, secret: str = "", timeout: int = 120) -> tuple:
        env = {**os.environ, "AGENT_DEVICE_NO_UPDATE_NOTIFIER": "1"}
        run = subprocess.run([*self.command, *args], input=secret.encode() if secret else None, capture_output=True,
                             timeout=timeout, env=env)
        return run.returncode, run.stdout.decode(errors="replace"), run.stderr.decode(errors="replace")

    def path(self, folder: Path, name: str) -> str:
        return str(folder / name)

    def fetch(self, remote: str, local: Path) -> None:
        if Path(remote) != local:
            shutil.copyfile(remote, local)

    def reset_app(self) -> None:
        self.A.adb(self.sdk, self.serial, "shell", "pm", "clear", self.package, check=False)

    def clear_logs(self) -> None:
        self.A.adb(self.sdk, self.serial, "logcat", "-c", check=False)

    def logs(self) -> str:
        return self.A.adb(self.sdk, self.serial, "logcat", "-d", "-v", "threadtime", "*:W", check=False)

    def alive(self) -> bool:
        return self.A.adb(self.sdk, self.serial, "shell", "pidof", "-s", self.package, check=False).strip().isdigit()

    def cleanup(self, folder: Path) -> None:
        pass


class Mac(Local):
    """An iOS simulator on the Mac: agent-device and the logs are read there, files come back with one `cat` each."""
    platform = "ios"

    def __init__(self, udid: str, bundle: str):
        self.I, self.udid, self.package = sibling("mobile-build", "ios"), udid, bundle
        self.held = self.I.own(udid)["name"]  # every call renews the hold that keeps the Mac awake for this simulator
        self.host = self.I.mac_host()
        self.tool = f"$HOME/{self.I.BASE}/.tools/agent-device-{PINNED}/node_modules/.bin/agent-device"
        self.remote_dir = f"$HOME/{self.I.BASE}/.evidence/{self.I.C.new_run()}"
        code, out, err = self.run(["--version"])
        if code or out.strip().split()[-1:] != [PINNED]:
            raise K.Refused(f"agent-device {PINNED} is not installed on the Mac (got {out.strip() or err.strip()[-120:]}): "
                            f"run `mobile_test.py tool-install`")

    def where(self) -> list:
        return ["--platform", "ios", "--udid", self.udid]

    def script(self, body: str, secret: str = "") -> str:
        return self.I.make_script(f'mkdir -p "{self.remote_dir}"\n{body}', {"SECRET": secret}, hold=self.held)

    @staticmethod
    def word(arg: str) -> str:
        """One quoted word for the Mac's script; a path under the Mac's home keeps `$HOME` open to expand, and the rest of
        it quoted (a literal '$HOME/...' would be a path in the working folder, and the file would never be found)."""
        return '"$HOME"' + shlex.quote(arg[5:]) if arg.startswith("$HOME/") else shlex.quote(arg)

    def run(self, args: list, secret: str = "", timeout: int = 120) -> tuple:
        words = " ".join(self.word(a) for a in args)
        feed = 'printf %s "$SECRET" | ' if secret else ""
        body = f'{feed}AGENT_DEVICE_NO_UPDATE_NOTIFIER=1 "{self.tool}" {words}'
        run = subprocess.run(self.I.ssh_command(self.host), input=self.script(body, secret).encode(), capture_output=True,
                             timeout=timeout)
        if run.returncode == 255:
            raise K.Refused(f"ssh could not reach the Mac: {run.stderr.decode(errors='replace').strip()[-200:]}")
        return run.returncode, run.stdout.decode(errors="replace"), run.stderr.decode(errors="replace")

    def path(self, folder: Path, name: str) -> str:
        return f"{self.remote_dir}/{name}"

    def fetch(self, remote: str, local: Path) -> None:
        data = self.I.remote(self.host, self.script(f'cat "{remote}"'), binary=True, timeout=300)
        local.write_bytes(data)

    def reset_app(self) -> None:
        pass  # a relaunch; the simulator keeps the app's stored data (see Limits)

    def clear_logs(self) -> None:
        self.mark = time.strftime("%Y-%m-%d %H:%M:%S")

    def logs(self) -> str:
        body = ('xcrun simctl spawn "$UDID" log show --last 2m --style compact --predicate '
                '\'messageType == error OR messageType == fault\' || true')
        return self.I.remote(self.host, self.I.make_script(body, {"UDID": self.udid}, hold=self.held), timeout=120)

    def alive(self) -> bool:
        body = 'xcrun simctl spawn "$UDID" launchctl list | grep -F "UIKitApplication:$BUNDLE" || true'
        out = self.I.remote(self.host, self.I.make_script(body, {"UDID": self.udid, "BUNDLE": self.package}, hold=self.held),
                            timeout=60)
        return bool(out.strip())

    def cleanup(self, folder: Path) -> None:
        self.I.remote(self.host, self.script(f'rm -rf "{self.remote_dir}"'), timeout=60, check=False)


# ---------------------------------------------------------------------------------------------------- the run

def data_of(out: str) -> dict:
    try:
        return json.loads(out)
    except ValueError:
        return {}


def screen_words(text: str, package: str) -> str:
    """The words the app shows, from agent-device's JSON snapshot: the labels of the app's own nodes (the status bar and
    the system are left out), without the id a node shows while its text is empty."""
    try:
        nodes = json.loads(text)["data"]["nodes"]
    except (ValueError, KeyError, TypeError):
        return ""
    mine = [n for n in nodes if n.get("bundleId") == package] or nodes
    seen = []
    for node in mine:
        label = str(node.get("label") or "").strip()
        if label and label != node.get("identifier") and label not in seen:
            seen.append(label)
    return ", ".join(seen)


class Runner:
    def __init__(self, device, plan: dict, folder: Path, session: str, kind: str, secrets):
        self.d, self.plan, self.folder, self.session, self.kind, self.secrets = device, plan, folder, session, kind, secrets
        self.package = plan["app"][device.platform]

    def ad(self, *args: str, secret: str = "", timeout: int = 120) -> tuple:
        code, out, err = self.d.run(["--session", self.session, *self.d.where(), *args], secret, timeout)
        return code, out, err

    def snapshot_words(self) -> str:
        code, out, _ = self.ad("snapshot", "--json")
        return screen_words(out, self.package) if code == 0 else ""

    def wait_for(self, expect: dict, timeout_ms: int) -> tuple:
        """Wait for every expected result; (all seen, the first problem or '')."""
        for key, value in expect.items():
            if key == "text":
                args = ["wait", "text", value, str(timeout_ms)]
            elif key == "gone":
                args = ["wait", "absent", f'text="{value}"', str(timeout_ms)]
            else:
                args = ["wait", selector(value), str(timeout_ms)]
            code, out, _ = self.ad(*args, timeout=timeout_ms // 1000 + 60)
            if code != 0:
                return False, ""
        return True, ""

    def act(self, step: dict) -> str:
        """Do the action; '' when it ran, else the problem in the words of analysis.md."""
        action = step["action"]
        if action == "launch":
            code, out, err = self.ad("open", self.package, "--relaunch", "--foreground", timeout=180)
        elif action == "tap":
            code, out, err = self.ad("press", selector(step["on"]))
            if code != 0 and COVERED.search(out + err) and self.close_keyboard():  # as a person would, to reach the control
                code, out, err = self.ad("press", selector(step["on"]))
        elif action in ("fill", "type"):
            return self.enter(step)
        elif action == "key" and step["key"] == "dismiss-keyboard":
            return "" if self.close_keyboard() else "expected result not seen: the keyboard could not be closed"
        elif action == "key":
            code, out, err = self.ad(*KEYS[step["key"]])
        elif action == "scroll":
            code, out, err = self.ad("scroll", step["direction"])
        else:
            return ""
        return "" if code == 0 else problem_of(out + err, step)

    def close_keyboard(self) -> bool:
        """Close the keyboard. The Apple runner cannot dismiss it (UNSUPPORTED_OPERATION): there the return key ends the
        edit, as it does for a person."""
        code, out, err = self.ad(*KEYS["dismiss-keyboard"])
        if code != 0 and "UNSUPPORTED_OPERATION" in out + err:
            code, out, err = self.ad(*KEYS["enter"])
        self.restart = time.monotonic()  # the answer time counts from the tap, not from the clearing before it
        return code == 0

    def enter(self, step: dict) -> str:
        word = "fill" if step["action"] == "fill" else "type"
        if "value" in step:
            args, secret = [word, selector(step["on"]), step["value"]], ""
        else:
            name = step.get("secret") or step.get("env")
            args, secret = [word, selector(step["on"]), "--text-stdin"], self.secrets.values[name]
        for attempt in (1, 2):  # the first text entry of a session may have to set the input method up
            code, out, err = self.ad(*args, secret=secret)
            if code == 0:
                return ""
            time.sleep(1)
        return problem_of(out + err, step)

    def step(self, function: dict, number: int, step: dict) -> dict:
        action, stem = step["action"], f"{number:02d}-{step['action']}"
        folder = self.folder / function["id"]
        folder.mkdir(exist_ok=True)
        video = None
        if action == "launch":
            self.d.reset_app()
        self.d.clear_logs()
        before = self.snapshot_words() if action in VIDEO else ""
        facts = {"action": action, "budget": budget_of(step) if action in VIDEO + ("launch", "expect") else None,
                 "expected_words": describe_expected({**step, "expected": ""}).split(", within")[0]}
        recording = False
        if action in VIDEO:
            video = self.d.path(folder, f"{stem}.mp4")
            recording = self.ad("record", "start", video, "--scope", "device")[0] == 0
        started = time.monotonic()
        self.restart = None
        problem = self.act(step)
        started = self.restart or started if action == "tap" else started
        met, _ = (False, "") if problem else self.wait_for(step.get("expect", {}), timeout_of(step))
        ms = round((time.monotonic() - started) * 1000)
        if recording:
            time.sleep(TAIL_S)
            self.ad("record", "stop", timeout=180)
        shot = folder / f"{stem}.png"
        self.ad("screenshot", self.d.path(folder, shot.name))
        evidence = self.keep(folder, shot, video if recording else None, stem, ms, step)
        after = self.snapshot_words()
        log_text = self.d.logs()
        (folder / f"{stem}.log").write_text(self.secrets.redact(log_text[-60000:]), encoding="utf-8")
        found = error_lines(log_text, self.package, step.get("ignore_logs", []))
        alive = self.d.alive()
        if not alive and not found["crash"]:
            found["crash"] = f"{self.package} is not running after the step"
        facts.update({"problem": problem, "met": met, "ms": ms if action in VIDEO + ("launch", "expect") else None,
                      "changed": None if not before else before != after, **found})
        verdict = judge(facts)
        names = [str(p.relative_to(self.folder)) for p in evidence + [folder / f"{stem}.log"] if p.is_file()]
        if verdict["verdict"] == K.PASS and not any(n.endswith(".png") for n in names):
            verdict = {"verdict": K.NOT_RUN, "reasons": ["the screenshot could not be made"]}
        if recording and verdict["verdict"] == K.PASS and not any(n.endswith(".mp4") for n in names):
            verdict = {"verdict": K.NOT_RUN, "reasons": ["the video could not be made or decoded"]}
        return {"n": number, "action": action, "input": describe_input(step), "expected": describe_expected(step),
                "observed": after or "(nothing readable on the screen)", "verdict": verdict["verdict"],
                "reasons": verdict["reasons"], "budget_ms": facts["budget"], "response_ms": facts["ms"],
                "evidence": names, "driver": DRIVER, "device": self.kind}

    def keep(self, folder: Path, shot: Path, video: str | None, stem: str, ms: int, step: dict) -> list:
        """Bring the files back (iOS), and turn the video into key frames: the first, the answer, the last."""
        found = []
        try:
            self.d.fetch(self.d.path(folder, shot.name), shot)
        except (OSError, K.Refused, SystemExit):
            return found
        if shot.is_file() and shot.stat().st_size > 0:
            found.append(shot)
        if video:
            mp4 = folder / f"{stem}.mp4"
            try:
                self.d.fetch(video, mp4)
                if not shutil.which("ffmpeg"):
                    raise ValueError("ffmpeg is missing")
                facts, frames = W.key_frames(mp4, folder / f"{stem}-frames", 0, [ms])
                (folder / f"{stem}.analysis.md").write_text(W.analysis_page(
                    f"{folder.name}/{stem}", {"verdict": "see results.json", "reasons": []},
                    [(ms, "the expected result was waited for until here")], facts, frames, stem).replace(
                        f"{stem}.webm", f"{stem}.mp4"), encoding="utf-8")
                found.append(mp4)
                found += sorted((folder / f"{stem}-frames").glob("*.png"))
            except (ValueError, OSError, subprocess.SubprocessError, SystemExit):
                mp4.unlink(missing_ok=True)
        return found

    def function(self, function: dict) -> dict:
        steps = []
        for number, step in enumerate(function["steps"], 1):
            if steps and steps[-1]["verdict"] != K.PASS:
                steps.append(K.skipped_step(number, describe_input(step), describe_expected(step),
                                            f"step {steps[-1]['n']} did not pass"))
                continue
            steps.append(self.step(function, number, step))
        self.ad("close")
        return K.function_result(function, steps)


def problem_of(text: str, step: dict) -> str:
    """The failure of an action command, in the words of analysis.md."""
    first = next((line for line in text.splitlines() if "Error" in line or "error" in line), text.strip()[:200])
    if "AMBIGUOUS_MATCH" in text:
        return f"ambiguous: {K.one_line(first, 160)}"
    if re.search(r"NOT_FOUND|not found|No match|no element", text, re.I):
        return f"control not found: {K.one_line(first, 160)}"
    return f"expected result not seen: the action failed: {K.one_line(first or 'no output', 160)}"


def secrets_of(plan: dict):
    secrets = K.Secrets()
    for function in plan["functions"]:
        for step in function["steps"]:
            if "secret" in step or "env" in step:
                secrets.get(step.get("secret") or step.get("env"), hidden="secret" in step)
    return secrets


def run(plan_path: str, platform: str, device: str, kind: str, out: str) -> int:
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    check_mobile_plan(plan)
    if platform not in plan["app"]:
        raise K.Refused(f"the plan has no app id for {platform}")
    if kind not in plan.get("devices", ["phone", "tablet"]):
        raise K.Refused(f"the plan lists devices {plan.get('devices')}, not {kind}")
    if not shutil.which("ffmpeg"):
        raise K.Refused("ffmpeg is not on the PATH: without it no video can be checked")
    secrets = secrets_of(plan)
    try:
        target = (Local(device, plan["app"]["android"]) if platform == "android" else Mac(device, plan["app"]["ios"]))
    except Exception as why:
        if hasattr(why, "code"):
            raise K.Refused(str(why))
        raise
    folder = K.evidence_dir(out)
    session = f"mt-{re.sub(r'[^A-Za-z0-9]+', '', device)[-24:]}"
    runner = Runner(target, plan, folder, session, kind, secrets)
    results = {"kind": "mobile", "target": f"{plan['app'][platform]} ({platform} {kind})",
               "environment": plan["environment"], "started": K.now(), "driver": DRIVER, "device": kind, "functions": []}
    try:
        for function in plan["functions"]:
            try:
                results["functions"].append(runner.function(function))
            except Exception as problem:  # a crash of the run is never a pass, and the other functions still run
                crash = K.skipped_step(1, "the run", "no crash", f"the run broke: {str(problem).splitlines()[0]}")
                results["functions"].append(K.function_result(function, [crash]))
    finally:
        try:
            runner.ad("close", timeout=60)  # a run that broke leaves its session open, and the device stays held
        except Exception:
            pass
        target.cleanup(folder)
    code = K.write_results(folder, results, secrets)
    K.print_summary(folder, folder / "results.json")
    return code


def tool_install() -> int:
    mac = sibling("mobile-build", "ios")
    host = mac.mac_host()
    body = (f'mkdir -p "$BASE/.tools/agent-device-{PINNED}"\n'
            f'npm install --prefix "$BASE/.tools/agent-device-{PINNED}" --no-audit --no-fund agent-device@{PINNED} </dev/null\n'
            f'AGENT_DEVICE_NO_UPDATE_NOTIFIER=1 "$BASE/.tools/agent-device-{PINNED}/node_modules/.bin/agent-device" --version')
    print(mac.remote(host, mac.make_script(body, {}), timeout=900).strip())
    return 0


# ---------------------------------------------------------------------------------------------------- self-test

FAKE_XCRUN = """#!/bin/sh
echo "xcrun $*" >> "$FAKE_LOG"
case "$*" in *launchctl*) echo "123 0 UIKitApplication:dev.example.quote[abcd]";; esac
exit 0
"""
FAKE_AGENT_DEVICE = r"""#!/bin/sh
# a fake agent-device with a tiny app: a quantity field, "Get quote" (works), "Apply coupon" (the planted bug), "Crash"
state="$FAKE_STATE"
echo "agent-device $*" >> "$FAKE_LOG"
args="$*"
case "$1" in
  --version) echo "agent-device $FAKE_VERSION"; exit 0;;
esac
while [ $# -gt 0 ]; do case "$1" in --session|--platform|--serial|--udid) shift 2;; *) break;; esac; done
cmd="$1"; shift
case "$cmd" in
  open) printf 'Quote shop\nQuantity\n' > "$state"; rm -f "$state.kb"; echo ok;;
  keyboard)
    case "$1" in
      dismiss) if [ -n "${FAKE_NO_DISMISS:-}" ]; then echo "Error (UNSUPPORTED_OPERATION): The Apple runner cannot dismiss this keyboard" >&2; exit 1; fi; rm -f "$state.kb"; echo dismissed;;
      enter) sleep 3; rm -f "$state.kb"; echo "Keyboard enter pressed";;
    esac;;
  fill|type) touch "$state.kb"; if [ "$2" = "--text-stdin" ]; then cat > "$state.stdin"; echo "stdin" >> "$FAKE_LOG"; else echo "$2" > "$state.filled"; fi; echo ok;;
  press)
    case "$1" in
      *'"Get quote"'*) echo "Total: 29.97" >> "$state"; sleep 0.2;;
      *'"Apply coupon"'*) echo "No coupon applied" >> "$state";;
      *'"Slow"'*) sleep 2; echo "Slow done" >> "$state";;
      *'"Covered"'*)
        if [ -e "$state.kb" ]; then echo "Error (COMMAND_FAILED): Selector $1 is behind the visible keyboard and cannot be tapped safely" >&2; exit 1; fi
        echo "Covered ok" >> "$state";;
      *'"Dead"'*) :;;
      *'"Crash"'*) echo "FATAL EXCEPTION: main dev.example.quote" >> "$FAKE_LOG.device"; touch "$FAKE_LOG.dead";;
      *'"Twice"'*) echo "x" >> "$state";;
      *) echo "Error (COMMAND_FAILED): NOT_FOUND no element matches $1" >&2; exit 1;;
    esac; echo tapped;;
  wait)
    what="$1"; target="$2"
    if [ "$what" = text ]; then grep -qF -- "$target" "$state" && echo '{"success":true}' && exit 0; echo '{"success":false}'; exit 1; fi
    exit 1;;
  snapshot) printf '{"data":{"nodes":[{"label":"12:00","bundleId":"com.android.systemui"}'; while IFS= read -r l; do printf ',{"label":"%s","identifier":"","bundleId":"dev.example.quote"}' "$l"; done < "$state"; printf ']}}\n';;
  screenshot)
    case "$1" in '$'*) echo "Error: no such folder $1" >&2; exit 1;; esac
    [ -d "$(dirname "$1")" ] || { echo "Error: no such folder $1" >&2; exit 1; }
    printf 'PNG' > "$1";;
  record)
    case "$2" in '$'*) echo "Error: no such folder $2" >&2; exit 1;; esac
    if [ "$1" = start ]; then echo "$2" > "$state.video"; else cp "$FAKE_VIDEO" "$(cat "$state.video")"; fi; echo ok;;
  close) echo "close" >> "$FAKE_LOG.closed"; echo closed;;
  *) echo "unknown $cmd" >&2; exit 1;;
esac
"""


def self_test() -> int:
    def refused(call, words: str = "") -> str:
        try:
            call()
        except K.Refused as why:
            assert words in str(why), (words, str(why))
            return str(why)
        raise AssertionError("not refused")

    good = {"environment": "local", "app": {"android": "dev.example.quote", "ios": "dev.example.quote"},
            "devices": ["phone", "tablet"], "functions": [
        {"id": "quote", "name": "A shopper gets a price", "steps": [
            {"action": "launch", "expect": {"text": "Quantity"}},
            {"action": "fill", "on": {"id": "quantity"}, "value": "3"},
            {"action": "tap", "on": {"role": "button", "label": "Get quote"}, "expect": {"text": "Total: 29.97"}}]}]}
    check_mobile_plan(good)
    for change, words in (
            (lambda p: p.update(environment="production"), "production"),
            (lambda p: p.update(target="http://127.0.0.1/"), "no target"),
            (lambda p: p.update(app={"android": "bad id"}), "package name"),
            (lambda p: p.update(devices=["watch"]), "phone and/or tablet"),
            (lambda p: p["functions"][0]["steps"][2].update(expect={}), "needs an expected result"),
            (lambda p: p["functions"][0]["steps"][1].update(value="a\nb"), "one line"),
            (lambda p: p["functions"][0]["steps"][1].pop("on"), "needs `on`"),
            (lambda p: p["functions"][0]["steps"][2]["on"].update(css="x"), "non-empty text"),
            (lambda p: p["functions"][0]["steps"][1].update(secret="X"), "exactly one"),
            (lambda p: p["functions"][0]["steps"][2].update(color="red"), "unknown key"),
            (lambda p: p["functions"][0]["steps"].reverse(), "starts with a launch")):
        plan = json.loads(json.dumps(good))
        change(plan)
        refused(lambda: check_mobile_plan(plan), words)
    assert selector({"role": "button", "label": 'Say "hi"'}) == 'role=button label="Say \\"hi\\""'
    assert selector({"id": "quantity"}) == 'id="quantity"'

    # the verdict words
    base = {"action": "tap", "expected_words": 'the text "Total" appears', "budget": 1500, "ms": 300, "met": True, "changed": True}
    assert judge(base)["verdict"] == K.PASS
    assert judge({**base, "met": False})["reasons"] == ['expected result not seen: the text "Total" appears']
    assert judge({**base, "met": False, "changed": False})["reasons"] == ["no response: the screen did not change"]
    assert judge({**base, "ms": 2310})["reasons"] == ["slow: 2310 ms, budget 1500"]
    assert judge({**base, "crash": "FATAL EXCEPTION: main"})["reasons"][0].startswith("app crashed:")
    assert judge({**base, "js_error": "E ReactNativeJS: boom"})["reasons"][0].startswith("console error:")
    assert judge({**base, "problem": "ambiguous: two"})["reasons"] == ["ambiguous: two"]
    noisy = "E ReactHost: Unhandled SoftException\nE AndroidRuntime: FATAL EXCEPTION: main\nE ReactNativeJS: Error: x"
    found = error_lines(noisy, "dev.example.quote", [])
    assert found["crash"].startswith("E AndroidRuntime") and "ReactNativeJS" in found["js_error"]
    assert error_lines("E ReactHost: Unhandled SoftException", "dev.example.quote", []) == {"crash": "", "js_error": ""}
    assert error_lines(noisy, "dev.example.quote", ["FATAL", "ReactNativeJS"]) == {"crash": "", "js_error": ""}
    assert problem_of("Error (AMBIGUOUS_MATCH): x", {}).startswith("ambiguous:")
    for words in ("is covered by another visible element", "is behind the visible keyboard"):
        assert COVERED.search(f"Error (COMMAND_FAILED): Selector role=button label=\"Greet\" {words} and cannot"), words
    assert problem_of("Error: NOT_FOUND nothing", {}).startswith("control not found:")

    # a whole run against a fake agent-device and fake adb, on a claimed device
    saved = {k: os.environ.get(k) for k in ("PATH", "HOME", "MOBILE_RUNS_DIR", "MOBILE_AGENT_DEVICE", "ANDROID_HOME",
                                            "FAKE_LOG", "FAKE_STATE", "FAKE_VERSION", "FAKE_VIDEO", "TEST_PASSWORD",
                                            "FAKE_NO_DISMISS", "MOBILE_MAC_HOST", "MOBILE_MAC_PATH", "FAKE_MAC_HOME")}
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        os.environ.update({"HOME": str(home), "MOBILE_RUNS_DIR": str(home / "runs"), "FAKE_LOG": str(home / "calls.log"),
                           "FAKE_STATE": str(home / "state"), "FAKE_VERSION": PINNED, "FAKE_VIDEO": str(home / "v.mp4"),
                           "TEST_PASSWORD": "hunter2-very-secret"})
        sdk = home / "sdk"
        for rel, body in {"platform-tools/adb": '#!/bin/sh\necho "adb $*" >> "$FAKE_LOG"\n'
                          '[ "$1" = -s ] || { echo "adb without -s: $*" >> "$FAKE_LOG.bad"; exit 9; }\n'
                          'case "$3 $4" in "shell pidof") [ -e "$FAKE_LOG.dead" ] || echo 4242;; "shell pm") ;;\n'
                          '"logcat -d") [ -e "$FAKE_LOG.device" ] && cat "$FAKE_LOG.device"; echo "E ReactHost: SoftException noise";; esac\nexit 0\n'}.items():
            path = sdk / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body)
            path.chmod(0o755)
        fake = home / "bin" / "agent-device"
        fake.parent.mkdir()
        fake.write_text(FAKE_AGENT_DEVICE)
        fake.chmod(0o755)
        os.environ.update({"ANDROID_HOME": str(sdk), "PATH": f"{fake.parent}:{os.environ['PATH']}"})
        android = sibling("mobile-build", "android")
        android.C.claim("android", "mobrun-aaaaaaaa-phone", {"avd": "mobrun-aaaaaaaa-phone", "serial": "emulator-5554",
                                                            "port": 5554, "kind": "phone"})
        have_ffmpeg = bool(shutil.which("ffmpeg"))
        if have_ffmpeg:
            W.ffmpeg("-f", "lavfi", "-i", "color=c=white:s=320x200:r=25:d=2", "-pix_fmt", "yuv420p", str(home / "v.mp4"))
        else:  # a stand-in, so that what is refused before any video is made can still be checked
            (fake.parent / "ffmpeg").write_text("#!/bin/sh\nexit 1\n")
            (fake.parent / "ffmpeg").chmod(0o755)
        plan = {"environment": "local", "app": {"android": "dev.example.quote"}, "devices": ["phone"], "functions": [
            {"id": "quote", "name": "A shopper gets a price", "steps": [
                {"action": "launch", "expect": {"text": "Quantity"}},
                {"action": "fill", "on": {"id": "quantity"}, "value": "3"},
                {"action": "tap", "on": {"role": "button", "label": "Get quote"}, "expect": {"text": "Total: 29.97"}}]},
            {"id": "coupon", "name": "A shopper applies a coupon", "steps": [
                {"action": "launch", "expect": {"text": "Quantity"}},
                {"action": "tap", "on": {"role": "button", "label": "Apply coupon"}, "expect": {"text": "Discounted: 8.99"}}]},
            {"id": "dead", "name": "A dead button", "steps": [
                {"action": "launch", "expect": {"text": "Quantity"}},
                {"action": "tap", "on": {"role": "button", "label": "Dead"}, "expect": {"text": "Never"}}]},
            {"id": "slow", "name": "A slow answer", "steps": [
                {"action": "launch", "expect": {"text": "Quantity"}},
                {"action": "tap", "on": {"role": "button", "label": "Slow"}, "max_ms": 500, "expect": {"text": "Slow done"}}]},
            {"id": "login", "name": "A shopper signs in", "steps": [
                {"action": "launch", "expect": {"text": "Quantity"}},
                {"action": "fill", "on": {"id": "password"}, "secret": "TEST_PASSWORD"}]},
            {"id": "crash", "name": "The app crashes", "steps": [
                {"action": "launch", "expect": {"text": "Quantity"}},
                {"action": "tap", "on": {"role": "button", "label": "Crash"}, "expect": {"text": "Never"}}]}]}
        plan_path = home / "plan.json"
        plan_path.write_text(json.dumps(plan))
        refused(lambda: run(str(plan_path), "android", "emulator-5600", "phone", str(home / "e0")), "no claim") \
            if False else None
        try:
            run(str(plan_path), "android", "emulator-5600", "phone", str(home / "e0"))
            raise AssertionError("an unclaimed device must be refused")
        except K.Refused as why:
            assert "no claim" in str(why), why
        os.environ["FAKE_VERSION"] = "9.9.9"
        refused(lambda: run(str(plan_path), "android", "emulator-5554", "phone", str(home / "e1")), "proven with")
        os.environ["FAKE_VERSION"] = PINNED
        if not have_ffmpeg:
            print("self-test passed: plan and verdict rules (ffmpeg missing: the run with videos was NOT checked)")
            return 0
        out = home / "run"
        with contextlib.redirect_stdout(io.StringIO()):
            code = run(str(plan_path), "android", "emulator-5554", "phone", str(out))
        results = json.loads((out / "results.json").read_text())
        verdicts = {f["id"]: f for f in results["functions"]}
        assert code == 1 and results["kind"] == "mobile" and results["target"] == "dev.example.quote (android phone)"
        assert verdicts["quote"]["verdict"] == K.PASS, verdicts["quote"]
        assert "expected result not seen" in verdicts["coupon"]["reason"], verdicts["coupon"]
        assert "no response" in verdicts["dead"]["reason"], verdicts["dead"]
        assert "slow:" in verdicts["slow"]["reason"], verdicts["slow"]
        assert verdicts["login"]["verdict"] == K.PASS and "hunter2" not in (out / "results.json").read_text()
        assert "app crashed" in verdicts["crash"]["reason"], verdicts["crash"]
        tap = verdicts["quote"]["steps"][2]
        names = " ".join(tap["evidence"])
        assert "quote/03-tap.png" in names and "quote/03-tap.mp4" in names and "03-tap-frames/" in names and "03-tap.log" in names, names
        assert (out / "quote" / "03-tap.analysis.md").is_file() and tap["response_ms"] is not None and tap["device"] == "phone"
        calls = (home / "calls.log").read_text()
        assert "stdin" in calls and "hunter2" not in calls, "the secret goes in on stdin, never as an argument"
        assert "--serial emulator-5554" in calls and "adb -s emulator-5554" in calls
        assert not Path(f"{home / 'calls.log'}.bad").exists(), "adb ran without -s"
        text = (out / "report.md").read_text()
        assert "## Bugs ready to file (4)" in text, text
        merged = home / "merged.md"
        with contextlib.redirect_stdout(io.StringIO()):
            assert K.merged_report([str(out / "results.json")], str(merged)) == 1
        assert "dev.example.quote (android phone)" in merged.read_text()
        refused(lambda: run(str(plan_path), "android", "emulator-5554", "phone", str(out)), "not an empty directory")
        refused(lambda: run(str(plan_path), "android", "emulator-5554", "tablet", str(home / "e2")), "not tablet")
        refused(lambda: run(str(plan_path), "ios", "emulator-5554", "phone", str(home / "e3")), "no app id for ios")
        # iOS on a fake Mac: fake ssh, the pinned agent-device inside the build folder, the Mac's files fetched back
        ios = sibling("mobile-build", "ios")
        mac_bin, mac_home, mac_tools = ios.fake_mac(home / "mac")
        tool = mac_home / "mobile-builds" / ".tools" / f"agent-device-{PINNED}" / "node_modules" / ".bin"
        tool.mkdir(parents=True)
        (tool / "agent-device").write_text(FAKE_AGENT_DEVICE)
        (tool / "agent-device").chmod(0o755)
        (mac_tools / "xcrun").write_text(FAKE_XCRUN)
        os.environ.update({"MOBILE_MAC_HOST": "fake-mac", "MOBILE_MAC_PATH": str(mac_tools), "FAKE_MAC_HOME": str(mac_home),
                           "PATH": f"{mac_bin}:{os.environ['PATH']}"})
        udid = "AAAAAAAA-0000-0000-0000-000000000001"
        ios.C.claim("ios", "mobrun-bbbbbbbb-phone", {"name": "mobrun-bbbbbbbb-phone", "kind": "phone", "run": "bbbbbbbb",
                                                    "udid": udid, "type": "T", "runtime": "R"})
        ios_plan = json.loads(json.dumps(plan))
        ios_plan["app"] = {"ios": "dev.example.quote"}
        ios_plan["functions"] = ios_plan["functions"][:2] + [
            {"id": "covered", "name": "The keyboard covers a button", "steps": [
                {"action": "launch", "expect": {"text": "Quantity"}},
                {"action": "fill", "on": {"id": "quantity"}, "value": "3"},
                {"action": "tap", "on": {"role": "button", "label": "Covered"}, "max_ms": 2500, "expect": {"text": "Covered ok"}}]}]
        # the Apple runner cannot dismiss a keyboard: the return key does. It takes 3 s, more than the tap's 2.5 s, which must
        # not count it; the tap alone keeps room for a busy machine
        os.environ["FAKE_NO_DISMISS"] = "1"
        (home / "ios-plan.json").write_text(json.dumps(ios_plan))
        refused(lambda: run(str(home / "ios-plan.json"), "ios", "BBBBBBBB-0000-0000-0000-000000000002", "phone",
                            str(home / "i0")), "no claim")
        ios_out = home / "ios-run"
        closed_before = len((home / "calls.log.closed").read_text().split()) if (home / "calls.log.closed").exists() else 0
        with contextlib.redirect_stdout(io.StringIO()):
            code = run(str(home / "ios-plan.json"), "ios", udid, "phone", str(ios_out))
        results = json.loads((ios_out / "results.json").read_text())
        verdicts = {f["id"]: f for f in results["functions"]}
        assert code == 1 and results["target"] == "dev.example.quote (ios phone)", results["target"]
        assert verdicts["quote"]["verdict"] == K.PASS, verdicts["quote"]
        assert "expected result not seen" in verdicts["coupon"]["reason"], verdicts["coupon"]
        assert verdicts["covered"]["verdict"] == K.PASS, verdicts["covered"]
        assert (ios_out / "quote" / "03-tap.png").read_bytes() == b"PNG", "the screenshot came back from the Mac's folder"
        assert (ios_out / "quote" / "03-tap.mp4").is_file() and "03-tap.mp4" in " ".join(verdicts["quote"]["steps"][2]["evidence"])
        assert not list((mac_home / "mobile-builds" / ".evidence").glob("*")), "the Mac's evidence folder is removed"
        assert (mac_home / "mobile-builds" / ".awake" / "mobrun-bbbbbbbb-phone.pid").is_file(), "the run keeps the Mac awake"
        assert not (mac_home / "$HOME").exists(), "a path under the Mac's home is expanded there, never a folder named $HOME"
        closed = len((home / "calls.log.closed").read_text().split()) - closed_before
        assert closed == len(ios_plan["functions"]) + 1, f"every function and the run closes its session: {closed}"

        (home / "repo" / ".git").mkdir(parents=True)
        refused(lambda: run(str(plan_path), "android", "emulator-5554", "phone", str(home / "repo" / "run")), "outside any repository")
    for key, value in saved.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
    print("self-test passed")
    return 0


def main(argv: list) -> int:
    if argv[:1] == ["--self-test"]:
        return self_test()
    if argv[:1] == ["tool-install"]:
        try:
            return tool_install()
        except Exception as why:
            print(f"REFUSED {why}", file=sys.stderr)
            return 2
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("plan")
    parser.add_argument("--platform", choices=("android", "ios"), required=True)
    parser.add_argument("--device", required=True, help="the serial or UDID of the device this run owns")
    parser.add_argument("--kind", choices=("phone", "tablet"), required=True)
    parser.add_argument("--out", required=True, help="an empty directory outside every repository")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 2
    try:
        return run(args.plan, args.platform, args.device, args.kind, args.out)
    except (K.Refused, OSError, ValueError) as why:
        print(f"REFUSED {why}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
