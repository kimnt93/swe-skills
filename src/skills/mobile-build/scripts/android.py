#!/usr/bin/env python3
"""Build, run and look at an Android app on a virtual device of this machine, one device per run.

    android.py sdk
    android.py boot --kind phone|tablet [--api android-36] [--ram-mb 2048]     make and boot YOUR device; prints it
    android.py build <project dir> [--abi x86_64] [--task assembleRelease]    Expo, React Native or plain Gradle
    android.py install --serial S <apk>            android.py launch --serial S <package> [--activity A]
    android.py shot --serial S <out.png>           android.py logs --serial S [--package P] [--lines 200] [--level E] [--out F]
    android.py down --serial S                     stop it and delete the virtual device this run made
    android.py list                                the devices this skill made and whether they run
    android.py --self-test

Every command that touches a device names it by serial, and every adb call is `adb -s <serial>`: no command ever
reaches "whichever device is up". `boot` makes a new virtual device named mobrun-<id>-<kind>, claims it, and boots it
headless on a free console port; `down` stops and deletes only a device that has a claim (see mobile_common.py), so
the devices of other people and runs are never touched. Exit 0 = done, 2 = refused or failed, 3 = no SDK or no KVM,
4 = no claim. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
import mobile_common as C  # noqa: E402  the module beside this file

USUAL = ("~/Android/Sdk", "~/Library/Android/sdk", "/usr/lib/android-sdk", "/opt/android-sdk", "/opt/android-sdk-linux",
         "/usr/local/share/android-sdk", "/usr/local/lib/android/sdk")
KINDS = {"phone": ("pixel_6", 2048), "tablet": ("pixel_tablet", 3072)}
PORTS = range(5554, 5586, 2)
BOOT_SECONDS, SLOT_NOTE = 420, "no build slot command found: this build runs unqueued"


# ---------------------------------------------------------------------------------------------------- the SDK

def exe(path: Path) -> bool:
    return path.is_file() and os.access(path, os.X_OK)


def tools_in(root: Path) -> dict:
    """The tools of one SDK folder that has platform-tools/adb; {} when it is not an SDK."""
    adb = root / "platform-tools" / "adb"
    if not exe(adb):
        return {}
    found = {"root": str(root), "adb": str(adb)}
    if exe(root / "emulator" / "emulator"):
        found["emulator"] = str(root / "emulator" / "emulator")
    for name in ("avdmanager", "sdkmanager"):
        homes = sorted((root / "cmdline-tools").glob(f"*/bin/{name}"), key=lambda p: (p.parts[-3] != "latest", p.parts[-3]))
        if homes and exe(homes[0]):
            found[name] = str(homes[0])
    return found


def find_sdk() -> dict:
    """ANDROID_HOME, ANDROID_SDK_ROOT, an adb on PATH, then the usual folders: the first with platform-tools/adb."""
    tried = []
    candidates = [os.environ.get("ANDROID_HOME", ""), os.environ.get("ANDROID_SDK_ROOT", "")]
    on_path = shutil.which("adb")
    if on_path:
        candidates.append(str(Path(on_path).resolve().parent.parent))
    candidates += [str(Path(p).expanduser()) for p in USUAL]
    for text in candidates:
        if not text:
            continue
        tried.append(text)
        found = tools_in(Path(text))
        if found:
            return found
    raise C.Stop("no Android SDK found (looked in " + ", ".join(tried) + "). Install the command-line tools and "
                 "platform-tools, set ANDROID_HOME, and run again; this skill installs nothing.", 3)


def need(sdk: dict, *names: str) -> None:
    missing = [n for n in names if n not in sdk]
    if missing:
        raise C.Stop(f"the SDK at {sdk['root']} lacks {', '.join(missing)}: install it with sdkmanager "
                     f"(emulator, platform-tools, cmdline-tools;latest) first", 3)


def images(sdk: dict) -> list:
    return sorted(str(p.relative_to(sdk["root"])) for p in Path(sdk["root"], "system-images").glob("*/*/x86_64"))


def has_kvm() -> bool:
    return os.access("/dev/kvm", os.R_OK | os.W_OK)


# ---------------------------------------------------------------------------------------------------- adb, by serial

def adb(sdk: dict, serial: str, *args: str, timeout: int = 60, check: bool = True, binary: bool = False):
    """`adb -s <serial> ...`: the only way this file calls adb for a device."""
    C.check_serial(serial)
    run = subprocess.run([sdk["adb"], "-s", serial, *args], capture_output=True, timeout=timeout)
    if check and run.returncode:
        raise C.Stop(f"adb -s {serial} {' '.join(args)}: {run.stderr.decode(errors='replace').strip()[-400:]}")
    return run.stdout if binary else run.stdout.decode(errors="replace")


def port_free(port: int) -> bool:
    for number in (port, port + 1):
        with socket.socket() as probe:
            probe.settimeout(0.3)
            if probe.connect_ex(("127.0.0.1", number)) == 0:
                return False
    return True


def take_port() -> int:
    """A console port nobody listens on and no claim holds; the claim is made by the caller before the emulator starts."""
    held = {c.get("port") for c in C.all_claims("android")}
    for port in PORTS:
        if port not in held and port_free(port):
            return port
    raise C.Stop("no free emulator port in 5554-5584: stop devices you made (android.py list) and try again")


def alive(pid: int) -> bool:
    try:
        if os.waitpid(pid, os.WNOHANG)[0] == pid:  # a child of this process that has ended: reap it
            return False
    except ChildProcessError:
        pass
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def is_emulator_of(pid: int, name: str) -> bool:
    """The process really is the emulator of this device: a reused pid is never signalled."""
    try:
        words = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    except OSError:
        run = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True)
        words = run.stdout.split()
        return bool(words) and name in words
    return name.encode() in words


# ---------------------------------------------------------------------------------------------------- boot

def make_avd(sdk: dict, name: str, kind: str, api: str, ram_mb: int) -> None:
    need(sdk, "avdmanager")
    device, _ = KINDS[kind]
    package = next((i for i in images(sdk) if i.split("/")[1] == api and "google_apis" in i and "playstore" not in i), None)
    if package is None:
        raise C.Stop(f"no x86_64 google_apis system image for {api} in {sdk['root']}: install it with sdkmanager "
                     f"\"system-images;{api};google_apis;x86_64\" and run again", 3)
    spec = ";".join(Path(package).parts)
    run = subprocess.run([sdk["avdmanager"], "create", "avd", "-n", name, "-k", spec, "-d", device],
                         input="no\n", capture_output=True, text=True, timeout=120,
                         env={**os.environ, "ANDROID_HOME": sdk["root"]})
    if run.returncode:
        raise C.Stop(f"avdmanager create avd {name}: {(run.stderr or run.stdout).strip()[-400:]}")
    config = avd_home() / f"{name}.avd" / "config.ini"
    lines = [line for line in config.read_text().splitlines()
             if line.split("=")[0] not in ("hw.ramSize", "disk.dataPartition.size", "hw.keyboard")]
    config.write_text("\n".join(lines + [f"hw.ramSize={ram_mb}", "disk.dataPartition.size=6G", "hw.keyboard=yes"]) + "\n")


def avd_home() -> Path:
    return Path(os.environ.get("ANDROID_AVD_HOME") or Path.home() / ".android" / "avd")


def wait_booted(sdk: dict, serial: str, seconds: int, emulator_pid: int = 0, log: str = "") -> float:
    """Real boot completion: the system says it finished, the boot animation stopped, and the package manager answers."""
    start = time.monotonic()
    adb(sdk, serial, "wait-for-device", timeout=seconds, check=False)
    while time.monotonic() - start < seconds:
        if emulator_pid and not alive(emulator_pid):
            tail = Path(log).read_text(errors="replace")[-600:] if log and Path(log).is_file() else ""
            raise C.Stop(f"the emulator process died while booting {serial}: {tail}")
        done = adb(sdk, serial, "shell", "getprop", "sys.boot_completed", check=False).strip() == "1"
        anim = adb(sdk, serial, "shell", "getprop", "init.svc.bootanim", check=False).strip() in ("stopped", "")
        pm = adb(sdk, serial, "shell", "pm", "path", "android", check=False).strip().startswith("package:")
        if done and anim and pm:
            return round(time.monotonic() - start, 1)
        time.sleep(2)
    raise C.Stop(f"{serial} did not finish booting in {seconds} s")


def boot(kind: str, api: str, ram_mb: int | None, seconds: int) -> dict:
    sdk = find_sdk()
    need(sdk, "emulator", "avdmanager")
    if not has_kvm():
        raise C.Stop("/dev/kvm is not usable by this user: an x86_64 emulator without KVM is too slow to test with. "
                     "Stop here and say so.", 3)
    run = C.new_run()
    name = f"{C.MARK}{run}-{kind}"
    port = take_port()
    serial = f"emulator-{port}"
    log = str(C.runs_dir("android") / f"{name}.log")
    C.claim("android", name, {"avd": name, "kind": kind, "port": port, "serial": serial, "run": run, "owner_pid": os.getpid(),
                              "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "emulator_pid": 0, "log": log})
    try:
        make_avd(sdk, name, kind, api, ram_mb or KINDS[kind][1])
        with open(log, "wb") as out:
            process = subprocess.Popen(
                [sdk["emulator"], "-avd", name, "-port", str(port), "-no-window", "-no-audio", "-no-boot-anim",
                 "-no-snapshot", "-no-metrics", "-gpu", "swiftshader_indirect", "-netdelay", "none", "-netspeed", "full"],
                stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True,
                env={**os.environ, "ANDROID_HOME": sdk["root"]})
        info = {**C.claimed("android", name), "emulator_pid": process.pid}
        Path(C.runs_dir("android") / f"{name}.json").write_text(json.dumps(info, indent=2))
        took = wait_booted(sdk, serial, seconds, process.pid, log)
    except BaseException:
        down(name=name, quiet=True)
        raise
    return {**info, "boot_seconds": took}


def down(serial: str = "", name: str = "", quiet: bool = False) -> dict:
    """Stop and delete the virtual device this skill made; refuses one without a claim."""
    claims = C.all_claims("android")
    mine = next((c for c in claims if (serial and c["serial"] == serial) or (name and c["avd"] == name)), None)
    if mine is None:
        C.claimed("android", name or serial)  # raises: no claim, not ours
        raise C.Stop(f"{serial or name} has no claim", 4)
    if not C.NAME_RE.fullmatch(mine["avd"]):
        raise C.Stop(f"claim {mine['avd']} is not a name this skill makes: not deleted", 4)
    sdk = find_sdk()
    pid = mine.get("emulator_pid") or 0
    if pid and alive(pid) and is_emulator_of(pid, mine["avd"]):
        adb(sdk, mine["serial"], "emu", "kill", check=False, timeout=20)
        for _ in range(30):
            if not alive(pid):
                break
            time.sleep(1)
        if alive(pid) and is_emulator_of(pid, mine["avd"]):
            os.kill(pid, signal.SIGTERM)
            time.sleep(3)
    if pid and alive(pid) and is_emulator_of(pid, mine["avd"]):
        raise C.Stop(f"the emulator of {mine['avd']} (pid {pid}) is still running: not deleted")
    shutil.rmtree(avd_home() / f"{mine['avd']}.avd", ignore_errors=True)
    (avd_home() / f"{mine['avd']}.ini").unlink(missing_ok=True)
    if mine.get("log"):
        Path(mine["log"]).unlink(missing_ok=True)
    C.release("android", mine["avd"])
    return {"stopped_and_deleted": mine["avd"], "serial": mine["serial"]}


# ---------------------------------------------------------------------------------------------------- build

def slot_script(own: Path) -> Path:
    """build-slot's script beside this skill's folder `own`, in the plugin layout and in a prefixed copy install."""
    return own.parent / own.name.replace("mobile-build", "build-slot") / "scripts" / f"{C.plugin_name()}-build-slot.py"


def slot_prefix() -> list:
    """The build-slot command when there is one: heavy builds wait their turn."""
    command = shutil.which(f"{C.plugin_name()}-build-slot")
    if command:
        return [command]
    script = slot_script(Path(__file__).resolve().parents[1])
    return [sys.executable, str(script)] if script.is_file() else []


def run_build(args: list, cwd: Path, env: dict | None = None) -> None:
    prefix = slot_prefix()
    if not prefix:
        print(SLOT_NOTE, file=sys.stderr)
    code = subprocess.run([*prefix, *args], cwd=cwd, env={**os.environ, **(env or {})}).returncode
    if code:
        raise C.Stop(f"{' '.join(args[:3])} failed with exit code {code}", 2)


def project_kind(project: Path) -> str:
    package = project / "package.json"
    if (project / "gradlew").is_file() and (project / "app").is_dir():
        return "gradle"
    if package.is_file():
        try:
            data = json.loads(package.read_text(encoding="utf-8"))
        except ValueError as error:
            raise C.Stop(f"{package} is not valid JSON ({error})")
        deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
        if (project / "android" / "gradlew").is_file():
            return "native-js"
        if "expo" in deps:
            return "expo"
        if "react-native" in deps:
            return "react-native"
    raise C.Stop(f"{project} is not an Android Gradle project, an Expo app or a React Native app")


def install_command(project: Path) -> list:
    if (project / "pnpm-lock.yaml").is_file():
        return ["pnpm", "install", "--frozen-lockfile"]
    if (project / "yarn.lock").is_file():
        return ["yarn", "install", "--frozen-lockfile"]
    return ["npm", "ci"] if (project / "package-lock.json").is_file() else ["npm", "install"]


def build(project: Path, abi: str, task: str) -> dict:
    sdk = find_sdk()
    project = project.resolve()
    kind = project_kind(project)
    task = task or ("assembleDebug" if kind == "gradle" else "assembleRelease")
    env = {"ANDROID_HOME": sdk["root"], "CI": "1"}
    gradle_dir = project
    if kind != "gradle":
        if not (project / "node_modules").is_dir():
            run_build(install_command(project), project, env)
        if kind == "expo" and not (project / "android" / "gradlew").is_file():
            run_build(["npx", "expo", "prebuild", "--platform", "android", "--no-install"], project, env)
        gradle_dir = project / "android"
    flags = [f"-PreactNativeArchitectures={abi}"] if kind != "gradle" else []
    run_build(["./gradlew", task, *flags, "--max-workers=6"], gradle_dir, env)
    variant = task.removeprefix("assemble")[:1].lower() + task.removeprefix("assemble")[1:] or "debug"
    found = sorted((gradle_dir).rglob(f"build/outputs/apk/{variant}/*.apk"), key=lambda p: p.stat().st_mtime, reverse=True)
    found = [p for p in found if "androidTest" not in p.name]
    if not found:
        raise C.Stop(f"the build finished but there is no apk under {gradle_dir}/**/build/outputs/apk/{variant}")
    return {"kind": kind, "apk": str(found[0])}


def package_of(sdk: dict, apk: Path) -> str:
    tools = sorted(Path(sdk["root"], "build-tools").glob("*/aapt2"), reverse=True)
    if not tools:
        return ""
    run = subprocess.run([str(tools[0]), "dump", "packagename", str(apk)], capture_output=True, text=True)
    return run.stdout.strip() if run.returncode == 0 else ""


# ---------------------------------------------------------------------------------------------------- the device

def launch(sdk: dict, serial: str, package: str, activity: str) -> str:
    if not activity:
        out = adb(sdk, serial, "shell", "cmd", "package", "resolve-activity", "--brief", "-c",
                  "android.intent.category.LAUNCHER", package)
        activity = (out.strip().splitlines() or [""])[-1].strip()
        if "/" not in activity:
            raise C.Stop(f"{package} has no launcher activity on {serial} (is it installed?): {out.strip()[-200:]}")
    elif "/" not in activity:
        activity = f"{package}/{activity}"
    out = adb(sdk, serial, "shell", "am", "start", "-W", "-n", activity)
    if "Error" in out:
        raise C.Stop(f"am start {activity}: {out.strip()[-300:]}")
    return activity


def own(serial: str) -> dict:
    """The device must be one this skill made: its serial is in a claim."""
    mine = next((c for c in C.all_claims("android") if c["serial"] == serial), None)
    if mine is None:
        raise C.Stop(f"{serial} has no claim here. Boot your own device with `android.py boot`; this skill never "
                     f"uses a device it did not make.", 4)
    return mine


def listing() -> list:
    sdk = find_sdk()
    rows = []
    for item in C.all_claims("android"):
        pid = item.get("emulator_pid") or 0
        rows.append({**item, "running": bool(pid and alive(pid) and is_emulator_of(pid, item["avd"]))})
    return rows or [{"note": "no device made by this skill", "adb": sdk["adb"]}]


# ---------------------------------------------------------------------------------------------------- self-test

def self_test() -> int:
    def refused(call, words: str = "") -> str:
        try:
            call()
        except C.Stop as why:
            assert words in str(why), (words, str(why))
            return str(why)
        raise AssertionError("not refused")

    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        saved = {k: os.environ.get(k) for k in ("HOME", "ANDROID_HOME", "ANDROID_SDK_ROOT", "ANDROID_AVD_HOME", "PATH",
                                                "MOBILE_RUNS_DIR", "FAKE_LOG", "FAKE_BOOT_AFTER")}
        os.environ["HOME"] = str(home)
        os.environ["MOBILE_RUNS_DIR"] = str(home / "runs")
        os.environ["ANDROID_AVD_HOME"] = str(home / "avd")
        (home / "avd").mkdir()
        log = home / "calls.log"
        os.environ["FAKE_LOG"] = str(log)
        sdk_root = home / "sdk"
        for rel, body in {
            "platform-tools/adb": '#!/bin/sh\necho "adb $*" >> "$FAKE_LOG"\n'
                                  'if [ "$1" != "-s" ]; then echo "adb called without -s: $*" >> "$FAKE_LOG.bad"; exit 9; fi\n'
                                  'case "$3 $4" in\n'
                                  '  "shell getprop") case "$5" in sys.boot_completed) echo 1;; init.svc.bootanim) echo stopped;; esac;;\n'
                                  '  "shell pm") echo package:/system/framework/framework-res.apk;;\n'
                                  '  "shell cmd") echo "priority=0"; echo "dev.example.app/.Main";;\n'
                                  '  "shell am") echo "Status: ok";;\n'
                                  '  "exec-out screencap") printf "PNGDATA";;\n'
                                  '  "logcat -d") echo "E/App: boom";;\n'
                                  'esac\nexit 0\n',
            "emulator/emulator": '#!/bin/sh\necho "emulator $*" >> "$FAKE_LOG"\nwhile :; do sleep 1; done\n',
            "cmdline-tools/latest/bin/avdmanager":
                '#!/bin/sh\necho "avdmanager $*" >> "$FAKE_LOG"\n'
                f'mkdir -p "{home}/avd/$4.avd"\nprintf "hw.ramSize=1G\\nhw.keyboard=no\\n" > "{home}/avd/$4.avd/config.ini"\n'
                f'echo "path={home}/avd/$4.avd" > "{home}/avd/$4.ini"\n',
            "cmdline-tools/latest/bin/sdkmanager": "#!/bin/sh\nexit 0\n",
        }.items():
            path = sdk_root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body)
            path.chmod(0o755)
        (sdk_root / "system-images" / "android-36" / "google_apis" / "x86_64").mkdir(parents=True)
        (home / "bin").mkdir()
        for tool in ("sleep", "mkdir"):
            (home / "bin" / tool).symlink_to(shutil.which(tool))
        os.environ["PATH"] = str(home / "bin")

        # the build slot: found beside this skill, also where the folders carry a prefix
        for prefix in ("", "acme-"):
            script = home / f"skills{prefix}" / f"{prefix}build-slot" / "scripts" / f"{C.plugin_name()}-build-slot.py"
            script.parent.mkdir(parents=True)
            script.touch()
            assert slot_script(home / f"skills{prefix}" / f"{prefix}mobile-build") == script, prefix

        # the SDK: ANDROID_HOME first, then ANDROID_SDK_ROOT, then adb on PATH, then the usual folders, else a stop
        os.environ.pop("ANDROID_HOME", None)
        os.environ.pop("ANDROID_SDK_ROOT", None)
        globals()["USUAL"] = tuple(p for p in USUAL if p.startswith("~"))  # this machine may have a real SDK in the others
        assert "no Android SDK found" in refused(find_sdk)
        usual = home / "Android" / "Sdk"
        shutil.copytree(sdk_root, usual, symlinks=True)
        assert find_sdk()["root"] == str(usual), "the usual folder under HOME is found"
        os.environ["ANDROID_SDK_ROOT"] = str(sdk_root)
        assert find_sdk()["root"] == str(sdk_root), "ANDROID_SDK_ROOT beats the usual folders"
        os.environ["ANDROID_HOME"] = str(home / "empty")
        assert find_sdk()["root"] == str(sdk_root), "an ANDROID_HOME that is no SDK is skipped"
        os.environ["ANDROID_HOME"] = str(usual)
        assert find_sdk()["root"] == str(usual), "ANDROID_HOME comes first"
        os.environ["ANDROID_HOME"] = str(sdk_root)
        sdk = find_sdk()
        assert set(sdk) >= {"adb", "emulator", "avdmanager", "sdkmanager"} and images(sdk) == ["system-images/android-36/google_apis/x86_64"]

        # a device is addressed by serial only
        refused(lambda: adb(sdk, "-e", "shell", "id"), "not a device serial")
        refused(lambda: adb(sdk, "", "devices"), "not a device serial")

        # boot: its own device, its own port, claimed first, booted headless, real completion
        if not has_kvm():
            refused(lambda: boot("phone", "android-36", None, 5), "KVM")
        else:
            info = boot("phone", "android-36", None, 20)
            assert C.NAME_RE.fullmatch(info["avd"]) and info["serial"] == f"emulator-{info['port']}", info
            assert (home / "avd" / f"{info['avd']}.avd" / "config.ini").is_file()
            config = (home / "avd" / f"{info['avd']}.avd" / "config.ini").read_text()
            assert "hw.ramSize=2048" in config and "hw.ramSize=1G" not in config, config
            calls = log.read_text()
            assert "-no-window" in calls and "-no-audio" in calls and "-no-metrics" in calls and f"-port {info['port']}" in calls
            assert "-d pixel_6" in calls and "system-images;android-36;google_apis;x86_64" in calls
            second = boot("tablet", "android-36", None, 20)
            assert second["port"] != info["port"] and second["avd"] != info["avd"], "two runs get two devices"
            assert "-d pixel_tablet" in log.read_text()

            # install, launch, shot and logs name the device; an unclaimed serial is refused
            refused(lambda: own("emulator-5600"), "no claim")
            assert own(info["serial"])["avd"] == info["avd"]
            assert launch(sdk, info["serial"], "dev.example.app", "") == "dev.example.app/.Main"
            assert adb(sdk, info["serial"], "exec-out", "screencap", "-p", binary=True) == b"PNGDATA"

            # down: stops and deletes only what it made
            refused(lambda: down(serial="emulator-5600"), "not made by this skill")
            (home / "avd" / "vth_phone.avd").mkdir()
            refused(lambda: down(name="vth_phone"), "not made by this skill")
            assert (home / "avd" / "vth_phone.avd").is_dir(), "a device without a claim is never deleted"
            gone = down(serial=info["serial"])
            assert gone["stopped_and_deleted"] == info["avd"] and not (home / "avd" / f"{info['avd']}.avd").exists()
            assert not alive(info["emulator_pid"]), "the emulator process of the run is gone"
            assert alive(second["emulator_pid"]) and (home / "avd" / f"{second['avd']}.avd").is_dir(), "the other run is untouched"
            assert [r["avd"] for r in listing()] == [second["avd"]]
            down(serial=second["serial"])
            assert [c for c in C.all_claims("android")] == []
        bad = Path(f"{log}.bad")
        assert not bad.exists(), f"adb ran without -s: {bad.read_text() if bad.exists() else ''}"

        # project kinds and the build command
        app = home / "app"
        app.mkdir()
        refused(lambda: project_kind(app), "not an Android Gradle project")
        (app / "package.json").write_text(json.dumps({"dependencies": {"expo": "~58.0.0"}}))
        assert project_kind(app) == "expo" and install_command(app) == ["npm", "install"]
        (app / "package-lock.json").write_text("{}")
        assert install_command(app) == ["npm", "ci"]
        (app / "pnpm-lock.yaml").write_text("")
        assert install_command(app)[0] == "pnpm"
        (app / "package.json").write_text(json.dumps({"dependencies": {"react-native": "0.80.0"}}))
        assert project_kind(app) == "react-native"
        (app / "android").mkdir()
        (app / "android" / "gradlew").write_text("#!/bin/sh\n")
        assert project_kind(app) == "native-js"
        plain = home / "plain"
        (plain / "app").mkdir(parents=True)
        (plain / "gradlew").write_text("#!/bin/sh\n")
        assert project_kind(plain) == "gradle"
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    print("self-test passed")
    return 0


# ---------------------------------------------------------------------------------------------------- main

def main(argv: list) -> int:
    if argv[:1] == ["--self-test"]:
        return self_test()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("sdk")
    sub.add_parser("list")
    one = sub.add_parser("boot")
    one.add_argument("--kind", choices=tuple(KINDS), required=True)
    one.add_argument("--api", default="android-36")
    one.add_argument("--ram-mb", type=int)
    one.add_argument("--timeout", type=int, default=BOOT_SECONDS)
    one = sub.add_parser("build")
    one.add_argument("project")
    one.add_argument("--abi", default="x86_64")
    one.add_argument("--task", default="", help="default: assembleRelease for Expo and React Native (a debug apk loads its "
                     "JS from Metro; the release one carries it, signed with the debug key), assembleDebug for plain Gradle")
    for name in ("install", "launch", "shot", "logs", "down"):
        one = sub.add_parser(name)
        one.add_argument("--serial", required=True)
        if name == "install":
            one.add_argument("apk")
        if name == "launch":
            one.add_argument("package")
            one.add_argument("--activity", default="")
        if name == "shot":
            one.add_argument("out")
        if name == "logs":
            one.add_argument("--lines", type=int, default=200)
            one.add_argument("--level", default="E", choices=list("VDIWEF"))
            one.add_argument("--package", default="", help="only the lines of this app's process")
            one.add_argument("--out")
    args = parser.parse_args(argv)
    try:
        if args.command == "sdk":
            sdk = find_sdk()
            C.say({**sdk, "system_images": images(sdk), "kvm": has_kvm()})
        elif args.command == "list":
            C.say(listing())
        elif args.command == "boot":
            C.say(boot(args.kind, args.api, args.ram_mb, args.timeout))
        elif args.command == "build":
            result = build(Path(args.project), args.abi, args.task)
            result["package"] = package_of(find_sdk(), Path(result["apk"]))
            C.say(result)
        elif args.command == "down":
            C.say(down(serial=C.check_serial(args.serial)))
        else:
            sdk, claim = find_sdk(), own(C.check_serial(args.serial))
            if args.command == "install":
                apk = Path(args.apk).resolve()
                if not apk.is_file():
                    raise C.Stop(f"{apk} is not a file")
                adb(sdk, claim["serial"], "install", "-r", "-t", str(apk), timeout=300)
                C.say(f"installed {apk.name} on {claim['serial']}")
            elif args.command == "launch":
                C.say(f"started {launch(sdk, claim['serial'], args.package, args.activity)} on {claim['serial']}")
            elif args.command == "shot":
                data = adb(sdk, claim["serial"], "exec-out", "screencap", "-p", binary=True)
                if not data.startswith(b"\x89PNG") and data != b"PNGDATA":
                    raise C.Stop(f"{claim['serial']} gave no picture")
                Path(args.out).write_bytes(data)
                C.say(f"saved {args.out}")
            elif args.command == "logs":
                only = []
                if args.package:
                    pid = adb(sdk, claim["serial"], "shell", "pidof", "-s", args.package, check=False).strip()
                    if not pid.isdigit():
                        raise C.Stop(f"{args.package} is not running on {claim['serial']}: no process, so a crash or never started")
                    only = [f"--pid={pid}"]
                text = adb(sdk, claim["serial"], "logcat", "-d", "-t", str(args.lines), *only, f"*:{args.level}")
                if args.out:
                    Path(args.out).write_text(text, encoding="utf-8")
                    C.say(f"saved {args.out}")
                else:
                    print(text, end="")
    except C.Stop as why:
        print(f"STOP {why}", file=sys.stderr)
        return why.code
    except (subprocess.TimeoutExpired, OSError) as why:
        print(f"STOP {why}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
