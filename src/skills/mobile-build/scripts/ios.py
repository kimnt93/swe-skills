#!/usr/bin/env python3
"""Build, run and look at an iOS app in a simulator on a Mac reached over SSH. Mobile builds only.

    ios.py check                                       is the Mac there: Xcode, a runtime, free disk, node
    ios.py sync [<project dir>]                        send what git tracks or would track, to this worktree's folder
    ios.py deps [<project dir>]                        install dependencies there (npm, yarn or pnpm; pods; Expo prebuild)
    ios.py device --kind phone|tablet                  make and boot YOUR simulator; prints its UDID
    ios.py build [<project dir>] --udid U [--scheme S] [--workspace W] [--action build|test]
    ios.py install|launch|shot|logs|pull|down|clean ...      (see --help of each)
    ios.py awake                                       what keeps the Mac awake for this skill (caffeinate, time-limited)
    ios.py list                                        what this run made on the Mac and still owes: simulators, folders
    ios.py cleanup [--yes]                             delete all of it from the claims (after a lost connection, later)
    ios.py --self-test

The Mac is an SSH host alias named OUTSIDE every repository: $MOBILE_MAC_HOST, else the 'mobile_mac_host' key of the
plugin's config.json. Not set = stop, never guess a host. Nothing here runs an arbitrary command on the Mac: every
remote script is written in this file, reaches the Mac on stdin of `/bin/sh -s` (so the Mac's login shell never parses
it), and carries its values as quoted words. Everything lives under ~/mobile-builds on the Mac, one folder per
worktree; a folder outside it is refused. A simulator is addressed by UDID, made by `device` and claimed, and only a
claimed one is stopped or deleted. Real devices, signing and store uploads are out of scope.
Exit 0 = done, 2 = refused or failed, 3 = no Mac set, 5 = the Mac cannot do it, 255 = ssh could not reach it.
Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
import mobile_common as C  # noqa: E402  the module beside this file

BASE = "mobile-builds"  # the one parent on the Mac, relative to the Mac user's home
FOLDER_RE = re.compile(r"[a-z0-9][a-z0-9._-]{0,79}")
SSH_OPTIONS = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "LogLevel=ERROR"]
MIN_FREE_GB, SLOT_WAIT_SECONDS = 20, 1800
HOLD_MINUTES, BUILD_HOLD_MINUTES = 30, 120  # the Mac stays awake this long after the last command, at most
PREAMBLE = """set -eu
PATH="{extra}/opt/homebrew/bin:/opt/homebrew/sbin:/usr/local/bin:$HOME/.local/bin:$PATH"
export PATH
LANG=en_US.UTF-8
export LANG
BASE="$HOME/{base}"
"""
GUARD = """case "$NAME" in ''|*[!a-z0-9._-]*|.*) echo "refused: bad folder name" >&2; exit 64;; esac
DIR="$BASE/$NAME"
case "$DIR" in "$BASE"/*) ;; *) echo "refused: outside $BASE" >&2; exit 64;; esac
if [ -L "$DIR" ] || [ -L "$BASE" ]; then echo "refused: a link where a folder belongs" >&2; exit 64; fi
"""
SLOT = """acquire_slot() {
  mkdir -p "$BASE/.slots"; waited=0
  while :; do
    i=1
    while [ "$i" -le "$SLOTS" ]; do
      if mkdir "$BASE/.slots/$i" 2>/dev/null; then
        echo "$$" > "$BASE/.slots/$i/pid"; HELD="$BASE/.slots/$i"
        trap 'rm -rf "$HELD"' EXIT; return 0
      fi
      pid="$(cat "$BASE/.slots/$i/pid" 2>/dev/null || true)"
      if [ -n "$pid" ] && ! kill -0 "$pid" 2>/dev/null; then rm -rf "$BASE/.slots/$i"; fi
      if [ -z "$pid" ] && [ -n "$(find "$BASE/.slots/$i" -maxdepth 0 -mmin +2 2>/dev/null)" ]; then rm -rf "$BASE/.slots/$i"; fi
      i=$((i + 1))
    done
    if [ "$waited" -ge "$WAIT" ]; then echo "no build slot on the Mac after $WAIT s" >&2; exit 75; fi
    sleep 5; waited=$((waited + 5))
  done
}
"""


# A Mac that sleeps drops the connection and stops the simulators. A run keeps it awake with `caffeinate -i`, the
# system's own tool: no sudo, no setting changed, and the hold ends with its process, so it always has a time limit.
AWAKE = r"""awake_stop() {
  f="$BASE/.awake/$1.pid"
  if [ -f "$f" ]; then
    p="$(cat "$f" 2>/dev/null || true)"
    case "$(ps -p "$p" -o comm= 2>/dev/null || true)" in *caffeinate) kill "$p" 2>/dev/null || true;; esac
    rm -f "$f"
  fi
}
awake_hold() {
  command -v caffeinate >/dev/null 2>&1 || { echo "note: no caffeinate on this Mac: it may sleep" >&2; return 0; }
  mkdir -p "$BASE/.awake"
  awake_stop "$1"
  nohup caffeinate -i -t "$2" >/dev/null 2>&1 </dev/null &
  echo "$!" > "$BASE/.awake/$1.pid"
}
awake_stop_all() {
  for f in "$BASE/.awake"/*.pid; do
    [ -f "$f" ] || continue
    awake_stop "$(basename "$f" .pid)"
  done
}
"""
AWAKE_STATUS_BODY = r"""
echo "## holds"
for f in "$BASE/.awake"/*.pid; do
  [ -f "$f" ] || continue
  p="$(cat "$f" 2>/dev/null || true)"
  echo "$(basename "$f" .pid) $p $(ps -p "$p" -o etime=,args= 2>/dev/null || echo gone)"
done
echo "## assertions"
pmset -g assertions 2>/dev/null | grep -E 'PreventUserIdleSystemSleep|caffeinate' || echo none
"""


def hold_seconds(scoped: bool = False) -> int:
    minutes = int(os.environ.get("MOBILE_MAC_AWAKE_MINUTES") or HOLD_MINUTES)
    return (BUILD_HOLD_MINUTES if scoped else minutes) * 60


# ---------------------------------------------------------------------------------------------------- the Mac

def mac_host() -> str:
    host = (os.environ.get("MOBILE_MAC_HOST") or "").strip() or C.config_value("mobile_mac_host")
    if not host:
        raise C.Stop("no Mac is set. Name an SSH host alias in $MOBILE_MAC_HOST or in the 'mobile_mac_host' key of the "
                     "plugin's config.json (outside every repository). This skill never guesses a host: stop and ask "
                     "the owner for the alias.", 3)
    if not C.HOST_RE.fullmatch(host):
        raise C.Stop(f"{host!r} is not an SSH host alias (letters, digits, dot, dash, underscore; no user@, no options)", 3)
    return host


def extra_path() -> str:
    """Folders the owner adds to PATH on the Mac ($MOBILE_MAC_PATH or the 'mobile_mac_path' key), each quoted for sh."""
    text = (os.environ.get("MOBILE_MAC_PATH") or "").strip() or C.config_value("mobile_mac_path")
    folders = [f for f in text.split(":") if f]
    if any(not f.startswith("/") or re.search(r"[\s\"'`$\\;|&<>()*?]", f) for f in folders):
        raise C.Stop("mobile_mac_path is a list of absolute folders separated by ':', with no spaces or shell characters", 3)
    return "".join(f"{f}:" for f in folders)


def assigns(values: dict) -> str:
    """NAME='value' lines: every value is one quoted word for /bin/sh, whatever characters it holds."""
    return "".join(f"{key}={shlex.quote(str(value))}\n" for key, value in values.items())


def hold_key(key: str) -> str:
    if not (C.NAME_RE.fullmatch(key) or FOLDER_RE.fullmatch(key)):
        raise C.Stop(f"{key!r} is not a name this skill makes: no hold is kept for it", 4)
    return key


def make_script(body: str, values: dict, library: str = "", hold: str = "", scoped: bool = False,
                release: str = "") -> str:
    """The text sent on stdin: the PATH preamble, the values, the body as one function (so a command that reads stdin
    cannot eat the rest of the script), run with an empty stdin.

    hold=KEY keeps the Mac awake for a device (renewed by every command); with scoped, only while the script runs (a
    build); release=KEY ends the hold when the script succeeded ('*' ends every hold). Every hold has a time limit."""
    head = PREAMBLE.format(extra=extra_path(), base=BASE) + assigns(values) + library
    if hold or release:
        head += AWAKE
    tail = "main </dev/null\nexit $?\n"
    if hold:
        key, seconds = hold_key(hold), hold_seconds(scoped)
        if scoped:
            tail = f"awake_hold {key} {seconds}\ncode=0\n( main ) </dev/null || code=$?\nawake_stop {key}\nexit $code\n"
        else:
            tail = f"awake_hold {key} {seconds}\n" + tail
    elif release:
        stop = "awake_stop_all" if release == "*" else f"awake_stop {hold_key(release)}"
        tail = f"code=0\n( main ) </dev/null || code=$?\n[ \"$code\" -ne 0 ] || {stop}\nexit $code\n"
    return head + "main() {\n" + body + "\n}\n" + tail


def ssh_command(host: str) -> list:
    return ["ssh", "-T", *SSH_OPTIONS, "--", host, "/bin/sh -s"]


def remote(host: str, script: str, timeout: int = 600, binary: bool = False, check: bool = True):
    """Run a script on the Mac. Returns the output (text, or bytes). ssh could not connect = exit 255 = Stop(255)."""
    run = subprocess.run(ssh_command(host), input=script.encode(), capture_output=True, timeout=timeout)
    if run.returncode == 255:
        why = run.stderr.decode(errors="replace").strip()[-300:]
        asleep = (" A Mac that went to sleep drops the connection and times out: sleep is the likely cause when this says "
                  "'timed out'. `ios.py check` shows its sleep setting; a run keeps it awake only while it holds a device "
                  "or builds, so wake it (touch it) and run again.") if re.search(r"timed out|timeout", why, re.I) else ""
        raise C.Stop(f"ssh could not reach the Mac '{host}': {why}.{asleep} Stop and say so: this skill does not fix SSH. "
                     f"What this run made there is still owed: `ios.py list` names it, `ios.py cleanup` removes it once the "
                     f"Mac answers.", 255)
    if check and run.returncode:
        message = (run.stderr + b"\n" + run.stdout[-2000:]).decode(errors="replace").strip()[-1500:]
        raise C.Stop(f"the Mac's script exited {run.returncode}: {message}", 2 if run.returncode < 64 else run.returncode)
    return run.stdout if binary else run.stdout.decode(errors="replace")


def folder_name(project: Path) -> str:
    """One remote folder per worktree: the folder's name and a hash of its full path, so two worktrees never share one."""
    real = project.resolve()
    slug = re.sub(r"[^a-z0-9]+", "-", real.name.lower()).strip("-")[:40] or "app"
    name = f"{slug}-{hashlib.sha1(str(real).encode()).hexdigest()[:8]}"
    if not FOLDER_RE.fullmatch(name):
        raise C.Stop(f"cannot make a folder name from {real}")
    return name


def relative_path(text: str) -> str:
    """A path inside a remote folder: relative, no '..', no odd characters."""
    if not text or text.startswith("/") or ".." in Path(text).parts or re.search(r"[\0\n\r]", text):
        raise C.Stop(f"{text!r} is not a path inside the project folder on the Mac")
    return text


# ---------------------------------------------------------------------------------------------------- check

CHECK_BODY = r"""
echo "## arch"; uname -m
echo "## macos"; sw_vers -productVersion 2>/dev/null || echo none
echo "## xcode"; xcodebuild -version 2>/dev/null | head -1 || echo none
echo "## runtimes"; xcrun simctl list runtimes available -j 2>/dev/null || echo '{"runtimes":[]}'
echo "## free_kb"; df -Pk "$HOME" | awk 'NR==2{print $4}'
echo "## sleep"; pmset -g 2>/dev/null | awk '$1=="sleep"{print $2}'
echo "## caffeinate"; command -v caffeinate || echo none
for tool in node npm npx pod rsync git watchman; do
  echo "## $tool"; "$tool" --version 2>/dev/null | head -1 || echo none
done
"""


def sections(text: str) -> dict:
    found, name = {}, None
    for line in text.splitlines():
        if line.startswith("## "):
            name = line[3:].strip()
            found[name] = []
        elif name:
            found[name].append(line)
    return {key: "\n".join(value).strip() for key, value in found.items()}


def judge(facts: dict, need_node: bool = True) -> dict:
    """The Mac's facts as a verdict: what is there, and what stops the job."""
    problems = []
    xcode = facts.get("xcode", "none")
    if xcode in ("", "none"):
        problems.append("Xcode is not installed (xcodebuild -version fails)")
    try:
        runtimes = [r for r in json.loads(facts.get("runtimes") or "{}").get("runtimes", [])
                    if r.get("isAvailable", True) and str(r.get("name", "")).startswith("iOS")]
    except ValueError:
        runtimes = []
    if not runtimes:
        problems.append("no iOS simulator runtime (Xcode > Settings > Components, or xcodebuild -downloadPlatform iOS)")
    free_gb = int(facts.get("free_kb", "0") or 0) // 1048576
    least = int(os.environ.get("MOBILE_MAC_MIN_FREE_GB") or MIN_FREE_GB)
    if free_gb < least:
        problems.append(f"{free_gb} GB free in the home folder, {least} GB are needed")
    if facts.get("rsync", "none") in ("", "none"):
        problems.append("rsync is missing")
    if need_node and facts.get("node", "none") in ("", "none"):
        problems.append("node is missing (an Expo or React Native build needs it)")
    warnings = []
    asleep = (facts.get("sleep") or "").strip()
    limit = int(os.environ.get("MOBILE_MAC_AWAKE_MINUTES") or HOLD_MINUTES)
    if asleep.isdigit() and 0 < int(asleep) < limit:
        warnings.append(f"the Mac sleeps after {asleep} minute(s) idle: a run keeps it awake with caffeinate while it holds a "
                        f"simulator or builds (up to {limit} minutes after its last command), but cannot wake a Mac that is "
                        f"already asleep; a pause longer than that, or a closed lid, still ends the connection")
    if facts.get("caffeinate", "none") in ("", "none"):
        warnings.append("caffeinate is not on this Mac: it cannot be kept awake")
    return {"ok": not problems, "problems": problems, "warnings": warnings, "sleep_minutes": asleep or None, "xcode": xcode, "ios_runtimes": [r["name"] for r in runtimes],
            "free_gb": free_gb, "arch": facts.get("arch"), "macos": facts.get("macos"),
            "node": facts.get("node"), "pods": facts.get("pod"), "watchman": facts.get("watchman")}


def check(host: str) -> dict:
    text = remote(host, make_script(CHECK_BODY, {}), timeout=120)
    result = judge(sections(text))
    result["host"] = "(the configured alias)"
    return result


# ---------------------------------------------------------------------------------------------------- sync

PREPARE_BODY = GUARD + """
mkdir -p "$DIR"
if [ -f "$DIR/.mobile-sync-manifest" ]; then echo "old manifest present"; fi
echo "$DIR"
"""
FINISH_BODY = GUARD + """
new="$(mktemp "${TMPDIR:-/tmp}/mobsync.XXXXXX")"
cat > "$new" <<'@DELIM@'
@MANIFEST@
@DELIM@
LC_ALL=C sort -u "$new" > "$new.sorted"
real="$(cd "$DIR" && pwd -P)"
removed=0
if [ -f "$DIR/.mobile-sync-manifest" ]; then
  LC_ALL=C sort -u "$DIR/.mobile-sync-manifest" | LC_ALL=C comm -23 - "$new.sorted" > "$new.stale"
  while IFS= read -r rel; do
    case "$rel" in ''|/*|..|../*|*/..|*/../*) continue;; esac
    parent="$(cd "$(dirname "$DIR/$rel")" 2>/dev/null && pwd -P)" || continue
    case "$parent" in "$real"|"$real"/*) rm -f -- "$DIR/$rel"; removed=$((removed + 1));; esac
  done < "$new.stale"
fi
cp "$new.sorted" "$DIR/.mobile-sync-manifest"
rm -f "$new" "$new.sorted" "$new.stale"
echo "removed $removed stale file(s)"
"""


def git(project: Path, *args: str) -> bytes:
    run = subprocess.run(["git", "-C", str(project), *args], capture_output=True)
    if run.returncode:
        raise C.Stop(f"{project} is not inside a git work tree ({run.stderr.decode(errors='replace').strip()}): only what "
                     f"git tracks or would track is sent, so a folder without git is not sent at all")
    return run.stdout


def sendable(project: Path) -> tuple:
    """(files, skipped): what git tracks or would track, never an ignored file, never a folder or submodule, never a name
    the manifest cannot hold. Files deleted in the work tree are left out."""
    raw = git(project, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    files, skipped = [], []
    for name in sorted(set(x for x in raw.decode(errors="surrogateescape").split("\0") if x)):
        path = project / name
        if "\n" in name or name.startswith("/") or ".." in Path(name).parts:
            skipped.append(f"{name!r}: a name the sync cannot hold")
        elif path.is_symlink() or path.is_file():
            files.append(name)
        elif path.is_dir():
            skipped.append(f"{name}: a submodule or folder entry (sync it by its own checkout)")
    return files, skipped


def rsync_command(host: str, listing: Path, project: Path, name: str) -> list:
    return ["rsync", "-rlpt", "--from0", f"--files-from={listing}", "-e", " ".join(["ssh", *SSH_OPTIONS]),
            "--", "./", f"{host}:{BASE}/{name}/"]


FOLDERS = "ios-folders"  # the claims of the folders sync made on the Mac, beside the claims of the simulators


def sync(host: str, project: Path) -> dict:
    project = project.resolve()
    name = folder_name(project)
    files, skipped = sendable(project)
    if not files:
        raise C.Stop(f"git lists no files to send in {project}")
    remote(host, make_script(PREPARE_BODY, {"NAME": name}), timeout=60)
    with tempfile.NamedTemporaryFile("wb", suffix=".list", delete=False) as handle:
        handle.write(b"\0".join(f.encode(errors="surrogateescape") for f in files) + b"\0")
        listing = Path(handle.name)
    try:
        run = subprocess.run(rsync_command(host, listing, project, name), cwd=project, capture_output=True, timeout=1800)
    finally:
        listing.unlink(missing_ok=True)
    if run.returncode:
        raise C.Stop(f"rsync failed ({run.returncode}): {run.stderr.decode(errors='replace').strip()[-500:]}")
    delim = "MANIFEST_" + secrets.token_hex(8).upper()
    manifest = "\n".join(files)
    done = remote(host, make_script(FINISH_BODY.replace("@DELIM@", delim).replace("@MANIFEST@", manifest), {"NAME": name}), timeout=300)
    (C.runs_dir(FOLDERS) / f"{name}.json").write_text(json.dumps({"name": name, "project": str(project)}), encoding="utf-8")
    return {"folder": f"~/{BASE}/{name}", "name": name, "files": len(files), "skipped": skipped, "note": done.strip()}


# ---------------------------------------------------------------------------------------------------- deps and build

def plan_deps(project: Path) -> list:
    """The commands of the dependency step, as argv lists, chosen from the project's own files."""
    commands = []
    package = project / "package.json"
    if package.is_file():
        data = json.loads(package.read_text(encoding="utf-8"))
        deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
        if (project / "pnpm-lock.yaml").is_file():
            wanted = str(data.get("packageManager", "")).partition("@")[2].split("+")[0]
            if not re.fullmatch(r"\d+\.\d+\.\d+", wanted):
                raise C.Stop("pnpm-lock.yaml but no exact 'packageManager' (pnpm@x.y.z) in package.json: the Mac has no "
                             "pnpm, so the version to run is needed; add it and run again")
            commands.append(["npx", "--yes", f"pnpm@{wanted}", "install", "--frozen-lockfile"])
        elif (project / "yarn.lock").is_file():
            commands.append(["npx", "--yes", "yarn@1", "install", "--frozen-lockfile"])
        elif (project / "bun.lock").is_file() or (project / "bun.lockb").is_file():
            raise C.Stop("this project uses bun: not supported on the Mac by this skill")
        else:
            commands.append(["npm", "ci"] if (project / "package-lock.json").is_file() else ["npm", "install"])
        if "expo" in deps and not (project / "ios" / "Podfile").is_file():
            commands.append(["npx", "expo", "prebuild", "--platform", "ios", "--no-install"])
    return commands


DEPS_BODY = GUARD + """
cd "$DIR"
acquire_slot
CI=1; export CI
while IFS= read -r line; do
  echo "+ $line"
  eval "$line" </dev/null
done <<'STEPS'
@STEPS@
STEPS
if [ -f ios/Podfile ]; then
  echo "+ pod install"; (cd ios && pod install </dev/null)
fi
echo "dependencies done"
"""


def deps(host: str, project: Path, slots: int) -> dict:
    project = project.resolve()
    name = folder_name(project)
    steps = "\n".join(shlex.join(c) for c in plan_deps(project))
    body = DEPS_BODY.replace("@STEPS@", steps)
    out = remote(host, make_script(body, {"NAME": name, "SLOTS": slots, "WAIT": SLOT_WAIT_SECONDS}, SLOT,
                                   hold=f"deps-{name}", scoped=True), timeout=3600)
    return {"folder": f"~/{BASE}/{name}", "log": out.strip()[-1500:]}


FIND_BODY = GUARD + """
cd "$DIR"
find . -maxdepth 3 \\( -name '*.xcworkspace' -o -name '*.xcodeproj' \\) -not -path '*/node_modules/*' \\
  -not -path '*/Pods/*' -not -path '*/.derived/*' -not -name 'project.xcworkspace' | sort
"""
LIST_BODY = GUARD + """
cd "$DIR"
if [ "${KIND}" = workspace ]; then xcodebuild -list -json -workspace "$ITEM"; else xcodebuild -list -json -project "$ITEM"; fi
"""
BUILD_BODY = GUARD + """
cd "$DIR"
acquire_slot
mkdir -p "$DIR/.logs"
log="$DIR/.logs/$ACTION-$STAMP.log"
if [ "$KIND" = workspace ]; then target="-workspace"; else target="-project"; fi
# ad-hoc signing ("-"): no account, no certificate; the simulator needs the entitlements it embeds (the Keychain, so a
# secure store, refuses an unsigned app)
SIGN="CODE_SIGN_IDENTITY=- CODE_SIGNING_REQUIRED=NO CODE_SIGNING_ALLOWED=YES"
set +e
if [ "$ACTION" = test ]; then
  mkdir -p "$DIR/.results"
  xcodebuild "$target" "$ITEM" -scheme "$SCHEME" -configuration "$CONFIG" -destination "platform=iOS Simulator,id=$UDID" \\
    -derivedDataPath "$DIR/.derived" -resultBundlePath "$DIR/.results/$STAMP.xcresult" $SIGN test > "$log" 2>&1
else
  xcodebuild "$target" "$ITEM" -scheme "$SCHEME" -configuration "$CONFIG" -destination "platform=iOS Simulator,id=$UDID" \\
    -derivedDataPath "$DIR/.derived" $SIGN build > "$log" 2>&1
fi
code=$?
set -e
echo "log=.logs/$ACTION-$STAMP.log"
tail -n 25 "$log"
if [ "$code" -ne 0 ]; then echo "xcodebuild exited $code" >&2; exit 3; fi
app="$(find "$DIR/.derived/Build/Products" -maxdepth 2 -name '*.app' -path '*-iphonesimulator/*' | sort | head -1)"
if [ -n "$app" ]; then
  echo "app=${app#$DIR/}"
  echo "bundle=$(plutil -extract CFBundleIdentifier raw -o - "$app/Info.plist")"
fi
if [ "$ACTION" = test ]; then echo "results=.results/$STAMP.xcresult"; fi
"""


def pick_item(found: list, wanted: str) -> tuple:
    """(kind, relative path) of the workspace or project to build: the owner's choice, else the only workspace, else the
    only project; several is a stop that lists them."""
    names = [x.removeprefix("./") for x in found if x]
    if wanted:
        wanted = relative_path(wanted)
        if wanted not in names:
            raise C.Stop(f"{wanted} is not in the project folder on the Mac; found: {', '.join(names) or 'nothing'}")
        names = [wanted]
    spaces = [n for n in names if n.endswith(".xcworkspace")]
    pool = spaces or [n for n in names if n.endswith(".xcodeproj")]
    if len(pool) != 1:
        raise C.Stop(f"name the workspace or project with --workspace; found: {', '.join(names) or 'nothing'}")
    return ("workspace" if pool[0].endswith(".xcworkspace") else "project"), pool[0]


def pick_scheme(listing: dict, wanted: str, item: str = "") -> str:
    """The named scheme; else the only one; else the app's own, which carries the name of its workspace or project.

    A CocoaPods workspace lists a scheme for every pod beside the app's, so the count alone cannot pick it."""
    inner = listing.get("workspace") or listing.get("project") or {}
    schemes = [s for s in inner.get("schemes", []) if not s.startswith("Pods-")]
    if wanted:
        if wanted not in schemes:
            raise C.Stop(f"scheme {wanted!r} not found; schemes: {', '.join(schemes)}")
        return wanted
    stem = Path(item).name.rsplit(".", 1)[0] if item else ""
    if len(schemes) == 1:
        return schemes[0]
    if stem and stem in schemes:
        return stem
    raise C.Stop(f"name the scheme with --scheme; schemes: {', '.join(schemes)}")


def default_configuration(project: Path) -> str:
    """A React Native debug app loads its JavaScript from Metro and shows nothing without it: Release carries it."""
    package = project / "package.json"
    if package.is_file():
        data = json.loads(package.read_text(encoding="utf-8"))
        if {"expo", "react-native"} & set({**data.get("dependencies", {}), **data.get("devDependencies", {})}):
            return "Release"
    return "Debug"


def build(host: str, project: Path, udid: str, scheme: str, workspace: str, action: str, slots: int,
          configuration: str = "") -> dict:
    own(udid)
    configuration = configuration or default_configuration(project.resolve())
    if configuration not in ("Debug", "Release"):
        raise C.Stop("--configuration is Debug or Release")
    name = folder_name(project.resolve())
    found = remote(host, make_script(FIND_BODY, {"NAME": name}), timeout=120).splitlines()
    kind, item = pick_item(found, workspace)
    listing = json.loads(remote(host, make_script(LIST_BODY, {"NAME": name, "KIND": kind, "ITEM": item}), timeout=300))
    chosen = pick_scheme(listing, scheme, item)
    stamp = secrets.token_hex(4)
    values = {"NAME": name, "KIND": kind, "ITEM": item, "SCHEME": chosen, "UDID": udid, "ACTION": action, "STAMP": stamp,
              "CONFIG": configuration,
              "SLOTS": slots, "WAIT": SLOT_WAIT_SECONDS}
    out = remote(host, make_script(BUILD_BODY, values, SLOT, hold=f"build-{name}", scoped=True), timeout=3600, check=False)
    facts = dict(line.split("=", 1) for line in out.splitlines() if re.match(r"(app|bundle|log|results)=", line))
    if "app" not in facts and action == "build":
        raise C.Stop(f"the build did not produce an app; the last lines of its log:\n{out[-1500:]}", 2)
    return {"scheme": chosen, "item": item, **facts, "tail": out.strip().splitlines()[-8:]}


# ---------------------------------------------------------------------------------------------------- simulators

LIST_DEVICES_BODY = """
echo "## types"; xcrun simctl list devicetypes -j
echo "## runtimes"; xcrun simctl list runtimes available -j
"""
CREATE_BODY = """
udid="$(xcrun simctl create "$SIMNAME" "$TYPE" "$RUNTIME")"
echo "udid=$udid"
xcrun simctl boot "$udid"
xcrun simctl bootstatus "$udid" -b >/dev/null
echo "booted=$udid"
"""
DOWN_BODY = """
if ! xcrun simctl list devices | grep -F -- "($UDID)" >/dev/null; then
  echo "gone $UDID"; exit 0
fi
if ! xcrun simctl list devices | grep -F -- "$SIMNAME ($UDID)" >/dev/null; then
  echo "refused: $UDID is not the simulator $SIMNAME" >&2; exit 64
fi
xcrun simctl shutdown "$UDID" 2>/dev/null || true
xcrun simctl delete "$UDID"
echo "deleted $UDID"
"""


def version_key(text: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", text)) or (0,)


def choose(kind: str, types: list, runtimes: list, want_type: str = "", want_runtime: str = "") -> tuple:
    """(device type id, runtime id) for a phone or a tablet: the newest iOS runtime that supports a fitting type."""
    ios = [r for r in runtimes if r.get("isAvailable", True) and str(r.get("name", "")).startswith("iOS")]
    if want_runtime:
        ios = [r for r in ios if want_runtime in (r.get("identifier"), r.get("version"), r.get("name"))]
    if not ios:
        raise C.Stop("no matching iOS simulator runtime on the Mac", 5)
    runtime = max(ios, key=lambda r: version_key(str(r.get("version", ""))))
    supported = {t.get("identifier") for t in runtime.get("supportedDeviceTypes", [])}
    pool = [t for t in types if t.get("identifier") in supported or not supported]
    if want_type:
        pool = [t for t in pool if want_type in (t.get("name"), t.get("identifier"))]
    elif kind == "phone":
        pool = [t for t in pool if re.fullmatch(r"iPhone \d+( Pro)?", t.get("name", ""))] or \
               [t for t in pool if t.get("name", "").startswith("iPhone")]
        pool.sort(key=lambda t: version_key(t["name"]))
    else:
        pool = [t for t in pool if t.get("name", "").startswith("iPad")]
        pool.sort(key=lambda t: ("13-inch" in t["name"] and "Pro" in t["name"], "Pro" in t["name"], "Air" in t["name"],
                                 version_key(t["name"])))
    if not pool:
        raise C.Stop(f"the {runtime['name']} runtime has no {kind} device type; name one with --device-type", 5)
    return pool[-1]["identifier"], runtime["identifier"]


def own(udid: str) -> dict:
    if not C.UDID_RE.fullmatch(udid):
        raise C.Stop(f"{udid!r} is not a simulator UDID: name the one simulator the run owns (never 'booted')")
    mine = next((c for c in C.all_claims("ios") if c.get("udid") == udid), None)
    if mine is None:
        raise C.Stop(f"{udid} has no claim here: this skill uses and deletes only simulators it made with `ios.py device`", 4)
    return mine


def device(host: str, kind: str, want_type: str, want_runtime: str) -> dict:
    parts = sections(remote(host, make_script(LIST_DEVICES_BODY, {}), timeout=120))
    types = json.loads(parts["types"]).get("devicetypes", [])
    runtimes = json.loads(parts["runtimes"]).get("runtimes", [])
    type_id, runtime_id = choose(kind, types, runtimes, want_type, want_runtime)
    run = C.new_run()
    name = f"{C.MARK}{run}-{kind}"
    C.claim("ios", name, {"name": name, "kind": kind, "run": run, "udid": "", "type": type_id, "runtime": runtime_id})
    try:
        out = remote(host, make_script(CREATE_BODY, {"SIMNAME": name, "TYPE": type_id, "RUNTIME": runtime_id}, hold=name),
                     timeout=600)
        facts = dict(line.split("=", 1) for line in out.splitlines() if re.match(r"(udid|booted)=", line))
        udid = facts.get("udid", "")
        if not C.UDID_RE.fullmatch(udid):
            raise C.Stop(f"simctl create gave no UDID: {out.strip()[-300:]}")
    except BaseException:
        C.release("ios", name)
        raise
    path = C.runs_dir("ios") / f"{name}.json"
    path.write_text(json.dumps({**C.claimed("ios", name), "udid": udid}, indent=2))
    return {"name": name, "udid": udid, "kind": kind, "type": type_id, "runtime": runtime_id, "booted": "booted" in facts}


def down(host: str, udid: str) -> dict:
    mine = own(udid)
    if not C.NAME_RE.fullmatch(mine["name"]):
        raise C.Stop(f"claim {mine['name']} is not a name this skill makes: not deleted", 4)
    remote(host, make_script(DOWN_BODY, {"UDID": udid, "SIMNAME": mine["name"]}, release=mine["name"]), timeout=120)
    C.release("ios", mine["name"])
    return {"deleted": mine["name"], "udid": udid}


def clean(host: str, name: str) -> str:
    """Remove one folder this skill made on the Mac, and its claim."""
    out = remote(host, make_script(CLEAN_BODY, {"NAME": name})).strip()
    (C.runs_dir(FOLDERS) / f"{name}.json").unlink(missing_ok=True)
    return out


def cleanup(host: str, yes: bool) -> dict:
    """What this user owes the Mac, from the claims: every simulator made and every folder sent. Safe to run again.
    Claims are per user, not per run: without `yes` it only lists, so a run never deletes what another run still uses."""
    if not yes:
        return {"would_delete": {"simulators": [c.get("name") for c in C.all_claims("ios")],
                                 "folders": [p.stem for p in sorted(C.runs_dir(FOLDERS).glob("*.json"))]},
                "note": "nothing deleted: add --yes when no other run of this user uses the Mac, or use down --udid and "
                        "clean <dir> for your own"}
    done = {"simulators": [], "folders": []}
    for mine in C.all_claims("ios"):
        done["simulators"].append(down(host, mine["udid"]) if mine.get("udid") else release_unfinished(mine))
    for path in sorted(C.runs_dir(FOLDERS).glob("*.json")):
        done["folders"].append({"name": path.stem, "result": clean(host, path.stem)})
    remote(host, make_script("true", {}, release="*"), timeout=60)  # nothing is left holding the Mac awake
    done["awake_holds_released"] = True
    return done


def awake(host: str) -> dict:
    """What keeps the Mac awake for this skill, and what the system says about idle-sleep assertions."""
    parts = sections(remote(host, make_script(AWAKE_STATUS_BODY, {}), timeout=60))
    holds = [line for line in parts.get("holds", "").splitlines() if line.strip()]
    return {"holds": holds, "system_assertions": parts.get("assertions", "").splitlines()}


def release_unfinished(mine: dict) -> dict:
    """A claim written before its simulator got a UDID: nothing was made on the Mac, so only the claim goes."""
    C.release("ios", mine["name"])
    return {"released": mine["name"], "note": "no simulator was made"}


INSTALL_BODY = GUARD + """
xcrun simctl install "$UDID" "$DIR/$APP"
echo "installed $APP"
"""
LAUNCH_BODY = """
xcrun simctl launch "$UDID" "$BUNDLE"
"""
SHOT_BODY = """
f="$(mktemp "${TMPDIR:-/tmp}/mobshot.XXXXXX")"
xcrun simctl io "$UDID" screenshot --type=png "$f" >/dev/null 2>&1
cat "$f"; rm -f "$f"
"""
LOGS_BODY = """
if [ -n "$PROCESS" ]; then
  xcrun simctl spawn "$UDID" log show --last "$SINCE" --style compact --predicate "process == \\"$PROCESS\\" AND (messageType == error OR messageType == fault)"
else
  xcrun simctl spawn "$UDID" log show --last "$SINCE" --style compact --predicate "messageType == error OR messageType == fault"
fi
"""
PULL_BODY = GUARD + """
tar -cf - -C "$DIR" -- "$REL"
"""
CLEAN_BODY = GUARD + """
if [ -d "$DIR" ]; then rm -rf "$DIR"; echo "removed $NAME"; else echo "nothing to remove"; fi
"""


def safe_extract(data: bytes, out: Path) -> list:
    out.mkdir(parents=True, exist_ok=True)
    names = []
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for member in archive.getmembers():
            target = (out / member.name).resolve()
            if not target.is_relative_to(out.resolve()) or member.issym() or member.islnk() or member.isdev():
                raise C.Stop(f"the archive holds {member.name!r}: refused")
            names.append(member.name)
        archive.extractall(out)
    return names


# ---------------------------------------------------------------------------------------------------- the self-test

FAKE_SSH = r"""#!/bin/sh
# a fake ssh: the "Mac" is a local folder (FAKE_MAC_HOME) and its tools are in FAKE_MAC_BIN
echo "ssh $*" >> "$FAKE_LOG"
while [ $# -gt 0 ]; do
  case "$1" in -o) shift 2;; -T|-n) shift;; --) shift; break;; -*) shift;; *) break;; esac
done
host="$1"; shift
[ -z "${FAKE_SSH_DOWN:-}" ] || { echo "ssh: connect to host $host port 22: ${FAKE_SSH_ERR:-Connection refused}" >&2; exit 255; }
echo "host=$host" >> "$FAKE_LOG.hosts"
cd "$FAKE_MAC_HOME" && HOME="$FAKE_MAC_HOME" exec sh -c "$*"
"""
FAKE_XCRUN = r"""#!/bin/sh
echo "xcrun $*" >> "$FAKE_LOG"
[ "$1" = simctl ] || exit 1
shift
case "$1" in
  list)
    case "$2" in
      devicetypes) echo '{"devicetypes":[{"name":"iPhone 15","identifier":"T-15"},{"name":"iPhone 16 Pro","identifier":"T-16P"},{"name":"iPhone SE (3rd generation)","identifier":"T-SE"},{"name":"iPad Air 11-inch (M2)","identifier":"T-AIR"},{"name":"iPad Pro 13-inch (M4)","identifier":"T-PAD"}]}';;
      runtimes) echo '{"runtimes":[{"name":"iOS 18.0","version":"18.0","identifier":"RT-18","isAvailable":true,"supportedDeviceTypes":[{"identifier":"T-15"},{"identifier":"T-16P"},{"identifier":"T-SE"},{"identifier":"T-AIR"},{"identifier":"T-PAD"}]},{"name":"iOS 27.2","version":"27.2","identifier":"RT-27","isAvailable":true,"supportedDeviceTypes":[{"identifier":"T-16P"},{"identifier":"T-PAD"}]},{"name":"watchOS 11","version":"11","identifier":"RT-W","isAvailable":true}]}';;
      devices) echo "== Devices =="; echo "-- iOS 27.2 --"; echo "    $(cat "$FAKE_LOG.simname" 2>/dev/null || echo mine) (AAAAAAAA-0000-0000-0000-000000000001) (Booted)"; echo "    someone-elses (BBBBBBBB-0000-0000-0000-000000000002) (Shutdown)";;
    esac;;
  create) echo "AAAAAAAA-0000-0000-0000-000000000001"; echo "$2" > "$FAKE_LOG.simname";;
  boot|bootstatus|shutdown|delete|install) :;;
  launch) echo "$3: 4242";;
  io) f=""; for a; do f="$a"; done; printf 'PNGDATA' > "$f";;
  spawn) echo "2026-01-01 error: something broke in $5";;
esac
"""
FAKE_CAFFEINATE = r"""#!/bin/sh
# holds for the -t seconds (at most a minute here, so a failed test leaves nothing behind)
echo "caffeinate $*" >> "$FAKE_LOG"
for last; do :; done
[ "$last" -le 60 ] 2>/dev/null || last=60
i=0
while [ "$i" -lt "$last" ]; do sleep 1; i=$((i + 1)); done
"""
FAKE_PMSET = r"""#!/bin/sh
case "$*" in
  "-g") echo "System-wide power settings:"; echo " sleep                ${FAKE_SLEEP:-1}"; echo " displaysleep         10";;
  "-g assertions")
    if ps -eo comm= | grep -qx caffeinate; then echo "   pid 1(caffeinate): [0x0] 00:00:05 PreventUserIdleSystemSleep named: caffeinate command-line tool"; fi;;
esac
"""
FAKE_XCODEBUILD = r"""#!/bin/sh
echo "xcodebuild $*" >> "$FAKE_LOG"
case "$1" in
  -version) echo "Xcode 27.2";;
  -list) echo '{"workspace":{"name":"App","schemes":["App","Pods-App"]}}';;
  *) ls "$HOME/mobile-builds/.awake"/build-*.pid >/dev/null 2>&1 && echo "held-during-build" >> "$FAKE_LOG"
     derived=""; prev=""; for a; do [ "$prev" = -derivedDataPath ] && derived="$a"; prev="$a"; done
     mkdir -p "$derived/Build/Products/Debug-iphonesimulator/App.app"
     echo "<plist/>" > "$derived/Build/Products/Debug-iphonesimulator/App.app/Info.plist"
     echo "** BUILD SUCCEEDED **";;
esac
"""


def fake_mac(root: Path) -> tuple:
    """A folder that behaves as the Mac for the self-test: fake ssh, xcrun, xcodebuild and the tools the scripts call."""
    bin_dir, mac_home, tools = root / "bin", root / "machome", root / "fakemacbin"
    for folder in (bin_dir, mac_home, tools):
        folder.mkdir(parents=True, exist_ok=True)
    (bin_dir / "ssh").write_text(FAKE_SSH)
    scripts = {"xcrun": FAKE_XCRUN, "xcodebuild": FAKE_XCODEBUILD,
               "sw_vers": "#!/bin/sh\necho 27.0\n", "pod": "#!/bin/sh\necho \"pod $*\" >> \"$FAKE_LOG\"; echo 1.17.0\n",
               "node": "#!/bin/sh\necho v26.0.0\n", "npm": "#!/bin/sh\necho \"npm $*\" >> \"$FAKE_LOG\"; echo 11.0.0\n",
               "npx": "#!/bin/sh\necho \"npx $*\" >> \"$FAKE_LOG\"\n", "watchman": "#!/bin/sh\necho 2026\n",
               "plutil": "#!/bin/sh\necho dev.example.app\n", "caffeinate": FAKE_CAFFEINATE, "pmset": FAKE_PMSET}
    for name, text in scripts.items():
        (tools / name).write_text(text if text.startswith("#!") else f"#!/bin/sh\n{text}")
        (tools / name).chmod(0o755)
    (bin_dir / "ssh").chmod(0o755)
    return bin_dir, mac_home, tools


def self_test() -> int:
    def refused(call, words: str = "") -> str:
        try:
            call()
        except C.Stop as why:
            assert words in str(why), (words, str(why))
            return str(why)
        raise AssertionError("not refused")

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        saved = {k: os.environ.get(k) for k in ("PATH", "HOME", "MOBILE_RUNS_DIR", "MOBILE_MAC_HOST", "MOBILE_MAC_PATH",
                                                "SWE_CONFIG", "FAKE_LOG", "FAKE_MAC_HOME", "FAKE_SSH_DOWN", "TMPDIR",
                                                "MOBILE_MAC_MIN_FREE_GB", "MOBILE_MAC_AWAKE_MINUTES", "FAKE_SLEEP",
                                                "FAKE_SSH_ERR")}
        bin_dir, mac_home, tools = fake_mac(root)
        log = root / "calls.log"
        log.write_text("")
        os.environ.update({"PATH": f"{bin_dir}:{os.environ['PATH']}", "MOBILE_RUNS_DIR": str(root / "runs"),
                           "FAKE_LOG": str(log), "FAKE_MAC_HOME": str(mac_home), "MOBILE_MAC_PATH": str(tools),
                           "SWE_CONFIG": str(root / "none.json"), "TMPDIR": str(root)})
        os.environ.pop("MOBILE_MAC_HOST", None)
        os.environ.pop("FAKE_SSH_DOWN", None)
        os.environ["MOBILE_MAC_MIN_FREE_GB"] = "1"
        os.environ["MOBILE_MAC_AWAKE_MINUTES"] = "1"  # a hold the test leaves behind ends within a minute

        def held() -> dict:
            """The holds on the fake Mac: key -> whether its caffeinate is running."""
            found = {}
            for pid_file in sorted((mac_home / BASE / ".awake").glob("*.pid")):
                pid = pid_file.read_text().strip()
                for _ in range(20):
                    comm = subprocess.run(["ps", "-p", pid, "-o", "comm="], capture_output=True, text=True).stdout.strip()
                    if comm.endswith("caffeinate"):
                        break
                    time.sleep(0.1)
                found[pid_file.stem] = comm.endswith("caffeinate")
            return found

        # the Mac is one setting outside every repository; none, or a bad one, stops
        assert "no Mac is set" in refused(mac_host)
        (root / "config.json").write_text(json.dumps({"mobile_mac_host": "mac-alias"}))
        os.environ["SWE_CONFIG"] = str(root / "config.json")
        assert mac_host() == "mac-alias", "the config.json key works"
        os.environ["MOBILE_MAC_HOST"] = "env-alias"
        assert mac_host() == "env-alias", "the environment variable wins"
        for bad in ("-oProxyCommand=evil", "user@host", "a b", "host;id"):
            os.environ["MOBILE_MAC_HOST"] = bad
            refused(mac_host, "not an SSH host alias")
        os.environ["MOBILE_MAC_HOST"] = "mac-alias"
        host = mac_host()
        assert ssh_command(host)[-3:] == ["--", "mac-alias", "/bin/sh -s"], "the remote command is the same in every login shell"
        refused(lambda: (os.environ.update({"MOBILE_MAC_PATH": "/ok:relative"}), extra_path()), "absolute folders")
        os.environ["MOBILE_MAC_PATH"] = str(tools)

        # quoting: a value with spaces, quotes and shell characters arrives as one word
        nasty = "it's a \"test\" $(id) `id`; rm -rf /; *"
        out = remote(host, make_script('printf "%s" "$V"', {"V": nasty}))
        assert out == nasty, out
        assert "-oProxyCommand" not in " ".join(ssh_command(host)[:-3])

        # check: the facts of the fake Mac, judged
        result = check(host)
        assert result["ok"] is True and result["xcode"] == "Xcode 27.2" and result["ios_runtimes"] == ["iOS 18.0", "iOS 27.2"], result
        os.environ["MOBILE_MAC_MIN_FREE_GB"] = "20"
        assert judge({"xcode": "none", "runtimes": "{}", "free_kb": "100", "rsync": "none"})["problems"][:3] == [
            "Xcode is not installed (xcodebuild -version fails)",
            "no iOS simulator runtime (Xcode > Settings > Components, or xcodebuild -downloadPlatform iOS)",
            "0 GB free in the home folder, 20 GB are needed"]
        os.environ["MOBILE_MAC_MIN_FREE_GB"] = "1"
        # the Mac's sleep setting is reported as a warning, not a failure
        os.environ["MOBILE_MAC_AWAKE_MINUTES"] = "30"
        good = judge({"xcode": "Xcode 27", "runtimes": '{"runtimes":[{"name":"iOS 27.2"}]}', "free_kb": str(100 << 20),
                      "rsync": "x", "node": "v26", "sleep": "1", "caffeinate": "/usr/bin/caffeinate"})
        assert good["ok"] and good["sleep_minutes"] == "1" and "sleeps after 1 minute" in good["warnings"][0], good
        assert judge({"xcode": "Xcode", "runtimes": '{"runtimes":[{"name":"iOS 27.2"}]}', "free_kb": str(100 << 20),
                      "rsync": "x", "node": "v", "sleep": "0", "caffeinate": "/usr/bin/caffeinate"})["warnings"] == []
        assert "caffeinate is not on this Mac" in judge({"caffeinate": "none"})["warnings"][-1]
        assert check(host)["warnings"] and "sleeps after 1 minute" in check(host)["warnings"][0], "from the (fake) pmset"
        os.environ["MOBILE_MAC_AWAKE_MINUTES"] = "1"
        os.environ["FAKE_SSH_DOWN"] = "1"
        os.environ["FAKE_SSH_ERR"] = "Connection timed out during banner exchange"
        assert "sleep is the likely cause" in refused(lambda: check(host), "could not reach"), "a timeout names sleep"
        os.environ["FAKE_SSH_ERR"] = "Connection refused"
        assert "likely cause" not in refused(lambda: check(host), "could not reach"), "a refusal is not sleep"
        os.environ.pop("FAKE_SSH_ERR")
        refused(lambda: check(host), "could not reach")
        try:
            check(host)
        except C.Stop as why:
            assert why.code == 255
        os.environ.pop("FAKE_SSH_DOWN")

        # sync: a git work tree with an ignored secret, an untracked file, a deleted file and spaces in names
        project = root / "work trees" / "shop app"
        project.mkdir(parents=True)
        for command in (["init", "-q"], ["config", "user.email", "t@example.test"], ["config", "user.name", "t"]):
            subprocess.run(["git", "-C", str(project), *command], check=True)
        secret = "sk-test-" + secrets.token_hex(12)
        (project / ".gitignore").write_text(".env\nios/\nnode_modules/\n")
        (project / ".env").write_text(f"API_KEY={secret}\n")
        (project / "ios").mkdir()
        (project / "ios" / "ignored.txt").write_text(secret)
        (project / "App.tsx").write_text("export default 1\n")
        (project / "my docs").mkdir()
        (project / "my docs" / "read me.md").write_text("hello\n")
        (project / "gone.txt").write_text("x")
        (project / "package.json").write_text(json.dumps({"dependencies": {"expo": "~58.0.0"}}))
        (project / "package-lock.json").write_text("{}")
        subprocess.run(["git", "-C", str(project), "add", "."], check=True)
        subprocess.run(["git", "-C", str(project), "commit", "-qm", "x"], check=True)
        (project / "gone.txt").unlink()
        (project / "new.txt").write_text("not committed yet\n")
        files, skipped = sendable(project)
        assert files == [".gitignore", "App.tsx", "my docs/read me.md", "new.txt", "package-lock.json", "package.json"], files
        done = sync(host, project)
        remote_dir = mac_home / BASE / done["name"]
        assert remote_dir.is_dir() and done["folder"] == f"~/{BASE}/{done['name']}" and done["files"] == 6, done
        assert (remote_dir / "my docs" / "read me.md").read_text() == "hello\n", "names with spaces survive"
        assert (remote_dir / "new.txt").exists() and not (remote_dir / "gone.txt").exists()
        assert not (remote_dir / ".env").exists() and not (remote_dir / "ios").exists(), "an ignored file never travels"
        leaked = [str(p) for p in mac_home.rglob("*") if p.is_file() and secret.encode() in p.read_bytes()]
        assert leaked == [], f"the secret of an ignored file reached the Mac: {leaked}"
        assert not any(".env" in c for c in log.read_text().splitlines() if c.startswith("ssh")), "no .env on a command line"
        # a second sync removes what the work tree no longer has, and nothing else (a build output stays)
        (remote_dir / "node_modules").mkdir()
        (remote_dir / "node_modules" / "kept.js").write_text("built on the Mac\n")
        (project / "new.txt").unlink()
        sync(host, project)
        assert not (remote_dir / "new.txt").exists(), "a file deleted here is removed there"
        assert (remote_dir / "node_modules" / "kept.js").exists(), "what the Mac built is never deleted by a sync"
        assert (remote_dir / "App.tsx").exists()
        # another worktree has another folder, and a sync into a folder outside the parent is refused
        other = root / "other trees" / "shop app"
        shutil.copytree(project, other, symlinks=True)
        assert folder_name(other) != folder_name(project) and folder_name(project) == done["name"]
        victim = mac_home / "precious.txt"
        victim.write_text("real files")
        for bad in ("../precious.txt", "..", ".hidden", "a/b", "", "UPPER", "x y"):
            refused(lambda: remote(host, make_script(GUARD + 'rm -rf "$DIR"', {"NAME": bad})), "")
        assert victim.exists() and mac_home.is_dir(), "a wrong folder name deleted nothing"
        refused(lambda: sendable(root), "not inside a git work tree")
        (mac_home / BASE / "link").symlink_to(mac_home)
        refused(lambda: remote(host, make_script(GUARD, {"NAME": "link"})), "link")
        (mac_home / BASE / "link").unlink()
        stale = "a" * 8
        (remote_dir / ".mobile-sync-manifest").write_text(f"../precious.txt\n/etc/passwd\nApp.tsx\nlinked/{stale}\n")
        (remote_dir / "linked").symlink_to(mac_home)
        (mac_home / stale).write_text("must stay")
        sync(host, project)
        assert victim.exists() and (mac_home / stale).exists(), "the manifest cannot delete outside the folder"

        # deps: the commands come from the project's own lockfile; pnpm needs an exact version
        assert plan_deps(project) == [["npm", "ci"], ["npx", "expo", "prebuild", "--platform", "ios", "--no-install"]]
        (project / "pnpm-lock.yaml").write_text("")
        refused(lambda: plan_deps(project), "packageManager")
        (project / "package.json").write_text(json.dumps({"packageManager": "pnpm@10.5.2+sha1.abc", "dependencies": {}}))
        assert plan_deps(project) == [["npx", "--yes", "pnpm@10.5.2", "install", "--frozen-lockfile"]]
        (project / "pnpm-lock.yaml").unlink()
        (project / "package.json").write_text(json.dumps({"dependencies": {"expo": "~58.0.0"}}))
        result = deps(host, project, 1)
        assert "dependencies done" in result["log"], result
        calls = log.read_text()
        assert "npm ci" in calls and "expo prebuild --platform ios" in calls
        assert not (mac_home / BASE / ".slots" / "1").exists(), "the slot is given back"

        # a slot held by a live process makes the next wait; a dead owner's slot is taken over
        (mac_home / BASE / ".slots" / "1").mkdir(parents=True)
        (mac_home / BASE / ".slots" / "1" / "pid").write_text("999999")
        assert "dependencies done" in deps(host, project, 1)["log"], "a dead owner's slot is reclaimed"

        # simulators: your own, by UDID, claimed; others are never touched
        assert choose("phone", [{"name": "iPhone 15", "identifier": "a"}, {"name": "iPhone 16 Pro", "identifier": "b"},
                                {"name": "iPhone SE (3rd generation)", "identifier": "s"}],
                      [{"name": "iOS 27.2", "version": "27.2", "identifier": "r"}]) == ("b", "r")
        info = device(host, "phone", "", "")
        assert info["udid"] == "AAAAAAAA-0000-0000-0000-000000000001" and C.NAME_RE.fullmatch(info["name"]), info
        assert info["type"] == "T-16P" and info["runtime"] == "RT-27", "the newest runtime and a type it supports"
        assert (root / "simname").exists() or (Path(f"{log}.simname")).read_text().strip() == info["name"]
        tablet = choose("tablet", json.loads(FAKE_TYPES)["devicetypes"], json.loads(FAKE_RUNTIMES)["runtimes"])
        assert tablet == ("T-PAD", "RT-27"), tablet
        refused(lambda: own("booted"), "not a simulator UDID")
        refused(lambda: own("BBBBBBBB-0000-0000-0000-000000000002"), "no claim")
        refused(lambda: down(host, "BBBBBBBB-0000-0000-0000-000000000002"), "no claim")

        # the Mac stays awake while a simulator is held: caffeinate with a time limit, no sudo, renewed by each command
        assert held() == {info["name"]: True}, held()
        first_pid = (mac_home / BASE / ".awake" / f"{info['name']}.pid").read_text()
        assert f"caffeinate -i -t {hold_seconds()}" in log.read_text() and hold_seconds() == 60
        remote(host, make_script(SHOT_BODY, {"UDID": info["udid"]}, hold=info["name"]), binary=True)
        assert held() == {info["name"]: True}, "one hold per device, renewed"
        assert (mac_home / BASE / ".awake" / f"{info['name']}.pid").read_text() != first_pid
        assert subprocess.run(["ps", "-p", first_pid.strip(), "-o", "comm="], capture_output=True, text=True).stdout.strip() == ""
        refused(lambda: make_script("true", {}, hold="../x"), "no hold is kept")
        refused(lambda: make_script("true", {}, hold="a b"), "no hold is kept")
        assert awake(host)["holds"] and any("PreventUserIdleSystemSleep" in x for x in awake(host)["system_assertions"])
        os.environ["MOBILE_MAC_AWAKE_MINUTES"] = "7"
        assert hold_seconds() == 420 and hold_seconds(True) == BUILD_HOLD_MINUTES * 60, "the limit is a setting; a build's is longer"
        os.environ["MOBILE_MAC_AWAKE_MINUTES"] = "1"
        # a script that holds the Mac only while it runs lets go on success and on failure
        for body, code in (("true", 0), ("exit 3", 3)):
            result = subprocess.run(ssh_command(host), input=make_script(body, {}, hold="build-x", scoped=True).encode(),
                                    capture_output=True)
            assert result.returncode == code, (body, result.returncode, result.stderr)
            assert "build-x" not in held(), "a scoped hold never outlives its script"

        # build: through the slot, for the simulator by UDID, signed ad hoc (no account); the app and its bundle id come back
        (remote_dir / "ios" / "App.xcworkspace").mkdir(parents=True)
        built = build(host, project, info["udid"], "", "", "build", 1)
        assert built["scheme"] == "App" and built["bundle"] == "dev.example.app" and built["app"].endswith("App.app"), built
        calls = log.read_text()
        assert f"id={info['udid']}" in calls and "CODE_SIGN_IDENTITY=-" in calls and "CODE_SIGNING_ALLOWED=YES" in calls and "CODE_SIGNING_ALLOWED=NO" not in calls and "-derivedDataPath" in calls
        assert "-configuration Release" in calls, "an Expo app builds Release: Debug needs Metro"
        assert "held-during-build" in calls and not any(k.startswith("build-") for k in held()), "awake during a build only"
        assert f"caffeinate -i -t {BUILD_HOLD_MINUTES * 60}" in calls
        pods = {"workspace": {"schemes": ["Pods-App", "React", "Yoga", "App", "hermes-engine"]}}
        assert pick_scheme(pods, "", "ios/App.xcworkspace") == "App", "a pods workspace: the app's own scheme"
        refused(lambda: pick_scheme(pods, "", "ios/Other.xcworkspace"), "name the scheme")
        refused(lambda: build(host, project, "booted", "", "", "build", 1), "not a simulator UDID")
        refused(lambda: build(host, project, info["udid"], "Nope", "", "build", 1), "not found")
        tested = build(host, project, info["udid"], "App", "ios/App.xcworkspace", "test", 1)
        assert tested["results"].startswith(".results/") and "-resultBundlePath" in log.read_text()

        # install, launch, screenshot, logs, pull: by UDID
        remote(host, make_script(INSTALL_BODY, {"NAME": folder_name(project), "UDID": info["udid"], "APP": built["app"]}))
        assert remote(host, make_script(LAUNCH_BODY, {"UDID": info["udid"], "BUNDLE": "dev.example.app"})).startswith("dev.example.app")
        assert remote(host, make_script(SHOT_BODY, {"UDID": info["udid"]}), binary=True) == b"PNGDATA"
        errors = remote(host, make_script(LOGS_BODY, {"UDID": info["udid"], "PROCESS": "App", "SINCE": "5m"}))
        assert "error" in errors
        pulled = remote(host, make_script(PULL_BODY, {"NAME": folder_name(project), "REL": built["log"]}), binary=True)
        names = safe_extract(pulled, root / "pulled")
        assert names == [built["log"]] and (root / "pulled" / built["log"]).read_text().strip().endswith("BUILD SUCCEEDED **")
        refused(lambda: relative_path("../etc"), "not a path inside")
        refused(lambda: relative_path("/etc/passwd"), "not a path inside")
        evil = io.BytesIO()
        with tarfile.open(fileobj=evil, mode="w") as archive:
            data = tarfile.TarInfo("../outside.txt")
            data.size = 1
            archive.addfile(data, io.BytesIO(b"x"))
        refused(lambda: safe_extract(evil.getvalue(), root / "pulled2"), "refused")
        assert not (root / "outside.txt").exists()

        # down: only the claimed simulator, checked by name on the Mac too
        refused(lambda: remote(host, make_script(DOWN_BODY, {"UDID": "BBBBBBBB-0000-0000-0000-000000000002",
                                                              "SIMNAME": "mine"})), "refused")
        assert held() == {info["name"]: True}
        gone = down(host, info["udid"])
        assert gone["deleted"] == info["name"] and C.all_claims("ios") == []
        assert held() == {}, "down releases the device's hold"
        assert "xcrun simctl delete AAAAAAAA-0000-0000-0000-000000000001" in log.read_text()

        # clean: this worktree's folder only
        assert "removed" in remote(host, make_script(CLEAN_BODY, {"NAME": folder_name(project)}))
        assert not remote_dir.exists() and victim.exists() and (mac_home / BASE / folder_name(other)).exists() is False

        # a lost connection: what is owed stays in the claims, and cleanup removes it later; already gone is fine
        owed = device(host, "phone", "", "")
        again = sync(host, project)
        assert C.all_claims("ios") and (C.runs_dir(FOLDERS) / f"{again['name']}.json").is_file()
        os.environ["FAKE_SSH_DOWN"] = "1"
        try:
            down(host, owed["udid"])
            raise AssertionError("a lost connection must stop")
        except C.Stop as why:
            assert why.code == 255 and "still owed" in str(why) and "cleanup" in str(why), why
        os.environ.pop("FAKE_SSH_DOWN")
        assert C.all_claims("ios") and (C.runs_dir(FOLDERS) / f"{again['name']}.json").is_file(), "claims survive the loss"
        dry = cleanup(host, False)
        assert dry["would_delete"]["simulators"] == [owed["name"]] and dry["would_delete"]["folders"] == [again["name"]]
        assert C.all_claims("ios"), "without --yes nothing is deleted"
        swept = cleanup(host, True)
        assert swept["simulators"][0]["deleted"] == owed["name"] and swept["folders"][0]["name"] == again["name"], swept
        assert C.all_claims("ios") == [] and not list(C.runs_dir(FOLDERS).glob("*.json")) and not (mac_home / BASE / again["name"]).exists()
        assert cleanup(host, True) == {"simulators": [], "folders": [], "awake_holds_released": True}, "nothing left to do"
        assert held() == {}, "cleanup leaves nothing holding the Mac awake"
        # a hold left by a lost run: cleanup stops every one
        remote(host, make_script("awake_hold stray-1 30; awake_hold stray-2 30", {}, hold="lost-run"))
        assert set(held()) == {"stray-1", "stray-2", "lost-run"} and all(held().values())
        cleanup(host, True)
        assert held() == {}, "cleanup stops every hold, whoever left it"
        assert remote(host, make_script(DOWN_BODY, {"UDID": "CCCCCCCC-0000-0000-0000-000000000003", "SIMNAME": "x"})).startswith("gone")
        refused(lambda: remote(host, make_script(DOWN_BODY, {"UDID": "BBBBBBBB-0000-0000-0000-000000000002", "SIMNAME": "mine"})), "refused")

        # nothing ever addresses "booted" and every host on every command line is the one alias
        calls = log.read_text()
        assert " booted " not in calls and "booted booted" not in calls
        assert set(Path(f"{log}.hosts").read_text().split()) == {"host=mac-alias"}
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    print("self-test passed")
    return 0


FAKE_TYPES = ('{"devicetypes":[{"name":"iPhone 15","identifier":"T-15"},{"name":"iPhone 16 Pro","identifier":"T-16P"},'
              '{"name":"iPad Air 11-inch (M2)","identifier":"T-AIR"},{"name":"iPad Pro 13-inch (M4)","identifier":"T-PAD"}]}')
FAKE_RUNTIMES = ('{"runtimes":[{"name":"iOS 18.0","version":"18.0","identifier":"RT-18","isAvailable":true,'
                 '"supportedDeviceTypes":[{"identifier":"T-15"},{"identifier":"T-AIR"}]},{"name":"iOS 27.2","version":"27.2",'
                 '"identifier":"RT-27","isAvailable":true,"supportedDeviceTypes":[{"identifier":"T-16P"},{"identifier":"T-PAD"}]}]}')


# ---------------------------------------------------------------------------------------------------- main

def main(argv: list) -> int:
    if argv[:1] == ["--self-test"]:
        return self_test()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check")
    sub.add_parser("list")
    sub.add_parser("awake")
    sub.add_parser("cleanup").add_argument("--yes", action="store_true")
    for name in ("sync", "deps", "clean"):
        one = sub.add_parser(name)
        one.add_argument("project", nargs="?", default=".")
        if name == "deps":
            one.add_argument("--slots", type=int, default=1, help="builds that run at once on the Mac")
    one = sub.add_parser("device")
    one.add_argument("--kind", choices=("phone", "tablet"), required=True)
    one.add_argument("--device-type", default="")
    one.add_argument("--runtime", default="")
    one = sub.add_parser("build")
    one.add_argument("project", nargs="?", default=".")
    one.add_argument("--udid", required=True)
    one.add_argument("--scheme", default="")
    one.add_argument("--workspace", default="", help="the .xcworkspace or .xcodeproj, relative to the project")
    one.add_argument("--action", choices=("build", "test"), default="build")
    one.add_argument("--configuration", choices=("Debug", "Release"), default="",
                     help="default: Release for Expo and React Native (Debug needs Metro), else Debug")
    one.add_argument("--slots", type=int, default=1)
    for name in ("install", "launch", "shot", "logs", "pull", "down"):
        one = sub.add_parser(name)
        one.add_argument("--udid") if name != "pull" else one.add_argument("--project", default=".")
        if name == "install":
            one.add_argument("--project", default=".")
            one.add_argument("app", help="the app folder relative to the project, as `build` printed it")
        if name == "launch":
            one.add_argument("bundle")
        if name == "shot":
            one.add_argument("out")
        if name == "logs":
            one.add_argument("--since", default="5m")
            one.add_argument("--process", default="")
            one.add_argument("--out")
        if name == "pull":
            one.add_argument("rel", help="a file or folder inside the project folder on the Mac")
            one.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "list":
            C.say({"simulators": C.all_claims("ios"),
                   "folders": [p.stem for p in sorted(C.runs_dir(FOLDERS).glob("*.json"))]})
            return 0
        host = mac_host()
        if args.command == "check":
            result = check(host)
            C.say(result)
            return 0 if result["ok"] else 5
        if args.command == "sync":
            C.say(sync(host, Path(args.project)))
        elif args.command == "deps":
            C.say(deps(host, Path(args.project), args.slots))
        elif args.command == "device":
            C.say(device(host, args.kind, args.device_type, args.runtime))
        elif args.command == "build":
            C.say(build(host, Path(args.project), args.udid, args.scheme, args.workspace, args.action, args.slots,
                           args.configuration))
        elif args.command == "down":
            C.say(down(host, args.udid))
        elif args.command == "awake":
            C.say(awake(host))
        elif args.command == "cleanup":
            C.say(cleanup(host, args.yes))
        elif args.command == "clean":
            C.say(clean(host, folder_name(Path(args.project).resolve())))
        elif args.command == "install":
            held = own(args.udid)["name"]
            values = {"NAME": folder_name(Path(args.project).resolve()), "UDID": args.udid, "APP": relative_path(args.app)}
            C.say(remote(host, make_script(INSTALL_BODY, values, hold=held)).strip())
        elif args.command == "launch":
            held = own(args.udid)["name"]
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,127}", args.bundle):
                raise C.Stop(f"{args.bundle!r} is not a bundle id")
            C.say(remote(host, make_script(LAUNCH_BODY, {"UDID": args.udid, "BUNDLE": args.bundle}, hold=held)).strip())
        elif args.command == "shot":
            held = own(args.udid)["name"]
            data = remote(host, make_script(SHOT_BODY, {"UDID": args.udid}, hold=held), binary=True)
            if not data.startswith(b"\x89PNG") and data != b"PNGDATA":
                raise C.Stop("the simulator gave no picture")
            Path(args.out).write_bytes(data)
            C.say(f"saved {args.out}")
        elif args.command == "logs":
            held = own(args.udid)["name"]
            if not re.fullmatch(r"\d+[smhd]", args.since) or not re.fullmatch(r"[A-Za-z0-9_. -]{0,80}", args.process):
                raise C.Stop("--since is like 5m; --process is a plain process name")
            text = remote(host, make_script(LOGS_BODY, {"UDID": args.udid, "PROCESS": args.process, "SINCE": args.since},
                                              hold=held))
            if args.out:
                Path(args.out).write_text(text, encoding="utf-8")
                C.say(f"saved {args.out}")
            else:
                print(text, end="")
        elif args.command == "pull":
            values = {"NAME": folder_name(Path(args.project).resolve()), "REL": relative_path(args.rel)}
            names = safe_extract(remote(host, make_script(PULL_BODY, values), binary=True), Path(args.out))
            C.say(f"pulled {len(names)} item(s) into {args.out}")
    except C.Stop as why:
        print(f"STOP {why}", file=sys.stderr)
        return why.code
    except (subprocess.TimeoutExpired, OSError, ValueError) as why:
        print(f"STOP {why}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
