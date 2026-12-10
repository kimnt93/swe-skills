#!/usr/bin/env python3
"""What android.py and ios.py share: the one setting outside every repository, run ids, and the claims that keep
runs from mixing.

A run makes its own virtual device and writes a claim for it before it starts it. A device without a claim is
somebody else's: no command here stops or deletes it, and no command addresses a device it does not name.

    mobile_common.py --self-test

Standard library only.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

MARK = "mobrun-"  # the name of every virtual device this skill makes; nothing without it is ever stopped or deleted
NAME_RE = re.compile(r"mobrun-[a-z0-9]{8}-(phone|tablet)")
SERIAL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}")
UDID_RE = re.compile(r"[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}")
HOST_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


class Stop(Exception):
    """Say what is wrong and stop; the message is for the agent."""

    def __init__(self, message: str, code: int = 2):
        super().__init__(message)
        self.code = code


def plugin_name() -> str:
    built = "@PLUGIN@"  # the build writes the plugin's name here; in the source tree the placeholder is still there
    return os.environ.get("PLUGIN_NAME", "swe") if built.startswith("@") else built


def config_value(key: str) -> str:
    """A string key of the user's own config.json ($SWE_CONFIG, else <config dir>/<plugin>/config.json), or ''."""
    named = os.environ.get("SWE_CONFIG", "").strip()
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    path = Path(named).expanduser() if named else Path(base) / plugin_name() / "config.json"
    if not path.is_file():
        return ""
    try:
        value = json.loads(path.read_text(encoding="utf-8")).get(key, "")
    except (ValueError, AttributeError, OSError) as error:
        raise Stop(f"{path} cannot be read ({error}), so '{key}' is unknown")
    if not isinstance(value, str):
        raise Stop(f"{path}: '{key}' is not a string")
    return value.strip()


def new_run() -> str:
    return secrets.token_hex(4)


def runs_dir(kind: str) -> Path:
    """Where this user's claims are kept, one file per device: $MOBILE_RUNS_DIR, else ~/.cache/mobile-runs."""
    base = Path(os.environ.get("MOBILE_RUNS_DIR") or Path.home() / ".cache" / "mobile-runs") / kind
    base.mkdir(parents=True, exist_ok=True)
    base.chmod(0o700)
    return base


def claim(kind: str, key: str, data: dict) -> Path:
    """Write the claim of a device; refuses when the key is already claimed (atomic), so two runs never share one."""
    path = runs_dir(kind) / f"{key}.json"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise Stop(f"{key} is claimed by another run ({path}); this run takes its own device")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
    return path


def claimed(kind: str, key: str) -> dict:
    """The claim of a device, or a Stop: only a device this skill made may be stopped or deleted."""
    path = runs_dir(kind) / f"{key}.json"
    if not path.is_file():
        raise Stop(f"{key} has no claim: it was not made by this skill, so it is not stopped or deleted here", 4)
    return json.loads(path.read_text(encoding="utf-8"))


def release(kind: str, key: str) -> None:
    (runs_dir(kind) / f"{key}.json").unlink(missing_ok=True)


def all_claims(kind: str) -> list:
    out = []
    for path in sorted(runs_dir(kind).glob("*.json")):
        try:
            out.append(json.loads(path.read_text(encoding="utf-8")))
        except ValueError:
            continue
    return out


def check_serial(serial: str) -> str:
    if not isinstance(serial, str) or not SERIAL_RE.fullmatch(serial):
        raise Stop(f"{serial!r} is not a device serial: name the one device the run owns")
    return serial


def say(value) -> None:
    print(json.dumps(value, indent=2, sort_keys=True) if not isinstance(value, str) else value)


def self_test() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        saved = {k: os.environ.get(k) for k in ("MOBILE_RUNS_DIR", "SWE_CONFIG", "XDG_CONFIG_HOME", "PLUGIN_NAME")}
        os.environ["MOBILE_RUNS_DIR"] = str(Path(tmp) / "runs")
        claim("android", "mobrun-aaaaaaaa-phone", {"avd": "mobrun-aaaaaaaa-phone"})
        try:
            claim("android", "mobrun-aaaaaaaa-phone", {})
            raise AssertionError("a second claim of one device must be refused")
        except Stop as why:
            assert "claimed by another run" in str(why)
        assert claimed("android", "mobrun-aaaaaaaa-phone")["avd"] == "mobrun-aaaaaaaa-phone"
        try:
            claimed("android", "vth_phone")
            raise AssertionError("a device without a claim must be refused")
        except Stop as why:
            assert "not made by this skill" in str(why) and why.code == 4
        assert len(all_claims("android")) == 1
        release("android", "mobrun-aaaaaaaa-phone")
        assert all_claims("android") == []
        assert oct((Path(tmp) / "runs" / "android").stat().st_mode & 0o777) == "0o700"

        assert NAME_RE.fullmatch(f"{MARK}{new_run()}-phone") and not NAME_RE.fullmatch("vth_phone")
        for bad in ("", "-s", "emulator 5554", "a;b", "x" * 65):
            try:
                check_serial(bad)
                raise AssertionError(f"{bad!r} must be refused as a serial")
            except Stop:
                pass
        assert check_serial("emulator-5554") == "emulator-5554"
        assert not HOST_RE.fullmatch("-oProxyCommand=x") and HOST_RE.fullmatch("build-mac")

        config = Path(tmp) / "config.json"
        config.write_text(json.dumps({"mobile_mac_host": " mac-alias "}), encoding="utf-8")
        os.environ["SWE_CONFIG"] = str(config)
        assert config_value("mobile_mac_host") == "mac-alias" and config_value("nothing") == ""
        config.write_text("{", encoding="utf-8")
        try:
            config_value("mobile_mac_host")
            raise AssertionError("a config that cannot be read must stop")
        except Stop:
            pass
        os.environ["SWE_CONFIG"] = str(Path(tmp) / "absent.json")
        assert config_value("mobile_mac_host") == ""
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    print("self-test passed")
    return 0


if __name__ == "__main__":
    sys.exit(self_test() if sys.argv[1:] == ["--self-test"] else 2)
