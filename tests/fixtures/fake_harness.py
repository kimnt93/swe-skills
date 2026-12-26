#!/usr/bin/env python3
"""Stand-in for the plugin commands of claude, codex and omp, for tests/install_test.py; it is called by one of those names.

It keeps the files that scripts/install.py reads (the marketplaces and the installed plugins) in the harness's settings
folder and answers as the real command does: Claude Code reads a plugin where it lies and never looks at the copy that it
made, Codex and omp read their copy, Codex fails altogether when a marketplace's folder is gone. `switch-off` disables the plugin; a file `refuse` in the settings
folder names the actions and options that fail. InstallMdTest runs the same steps with the real commands, where they are installed."""
import json
import os
import shutil
import sys
from pathlib import Path

tool, args = Path(sys.argv[0]).name, sys.argv[1:]
base = Path.home() / f".{tool}"
store = base / "fake.json"
state = json.loads(store.read_text()) if store.exists() else {"market": {}, "plugins": []}
market, plugins = state["market"], state["plugins"]


def say(text, code=0):
    print(text)
    sys.exit(code)


def option(name, default=None):
    return args[args.index(name) + 1] if name in args else default


def save():
    store.write_text(json.dumps(state))
    if not plugins and not market:
        store.unlink()
    if tool == "codex":
        config = base / "config.toml"
        own = config.read_text().split("[marketplaces.")[0].split("[plugins.")[0].rstrip("\n") if config.exists() else ""
        for name, path in market.items():
            own += f'\n\n[marketplaces.{name}]\nsource_type = "local"\nsource = "{path}"'
        for p in plugins:
            own += f'\n\n[plugins."{p["id"]}"]\nenabled = {str(p["enabled"]).lower()}'
        config.write_text(own.lstrip("\n") + "\n")
        return
    (base / "plugins").mkdir(exist_ok=True)
    (base / "plugins/installed_plugins.json").write_text(json.dumps(
        {"version": 2, "plugins": {p["id"]: [q for q in plugins if q["id"] == p["id"]] for p in plugins}}))
    (base / "plugins/known_marketplaces.json").write_text(
        json.dumps({n: {"source": {"source": "directory", "path": p}} for n, p in market.items()}))


def settings(scope, change):
    """Claude Code writes what is on into the settings of the scope."""
    file = (Path.cwd() if scope == "project" else Path.home()) / ".claude/settings.json"
    file.parent.mkdir(exist_ok=True)
    data = json.loads(file.read_text()) if file.exists() else {}
    change(data.setdefault("enabledPlugins", {}))
    file.write_text(json.dumps(data))


if args == ["switch-off"]:
    for p in plugins:
        p["enabled"] = False
    save()
    sys.exit()
assert args[0] == "plugin", args
action = args[2] if args[1] == "marketplace" else args[1]
refuse = base / "refuse"
if refuse.exists() and action in refuse.read_text().split():
    say(f"{action}: refused", 1)
if refuse.exists() and args[-1] in refuse.read_text().split():
    say(f"unknown option {args[-1]}", 2)
scope = option("--scope", "user")
here = str(Path.cwd())

if args[1] == "marketplace":
    if action == "list":
        say("\n".join(["Configured Marketplaces:", ""] + [f"  {n}  {p}" for n, p in market.items()]))
    if action == "add":
        name = json.loads((Path(args[3]) / ".claude-plugin/marketplace.json").read_text())["name"]
        if tool == "omp" and name in market:
            say(f'Marketplace "{name}" already exists', 1)
        if tool == "codex" and market.get(name, args[3]) != args[3] and Path(market[name]).exists():
            say(f"marketplace '{name}' is already added from a different source", 1)
        market[name] = args[3]
    elif args[3] not in market:
        say(f"{args[3]} is not known", 1)
    elif action == "remove":
        del market[args[3]]
    save()
    say(f"{action}: done")

if action == "list":
    gone = [f"`{n}` at {p}: marketplace root does not contain a supported manifest" for n, p in market.items() if not Path(p).exists()]
    if tool == "codex":
        if gone:
            sys.exit("Warning: failed to list remote marketplace plugins: " + "request failed with status 401 Unauthorized; " * 9
                     + "\nError: failed to load configured marketplace snapshot(s):\n" + "\n".join("- " + g for g in gone))
    if "--json" not in args:
        say("\n".join(f"{p['id']}  installed" for p in plugins))
    if tool == "codex":
        say(json.dumps({"installed": [{"pluginId": p["id"], "enabled": p["enabled"]} for p in plugins]}))
    if tool == "omp":
        found = [p for p in plugins if p["scope"] == "user" or p["projectPath"] == here]
        say(json.dumps({"npm": [], "marketplace": [{"id": p["id"], "scope": p["scope"], "entries": [p]} for p in found]}))
    if gone:
        plugins = [{**p, "errors": ["Marketplace failed to load: cache-miss"]} for p in plugins]
    say(json.dumps(plugins))

key = next(a for a in args[2:] if "@" in a)
name, place = key.split("@")
same = [p for p in plugins if p["id"] == key and p["scope"] == scope and (scope == "user" or p["projectPath"] == here)]
copy = base / "plugins/cache" / place / name
if tool != "omp" and place in market and (Path(market[place]) / ".codex-plugin/plugin.json").exists():
    copy /= json.loads((Path(market[place]) / ".codex-plugin/plugin.json").read_text())["version"]
if action in ("install", "add"):
    if place not in market or not Path(market[place]).exists():
        say(f"{place} is not there", 1)
    shutil.rmtree(copy, ignore_errors=True)
    shutil.copytree(market[place], copy)
    if not same:
        plugins.append({"id": key, "scope": scope, "enabled": True, "projectPath": here if scope == "project" else "",
                        "installPath": str(copy)})
    elif tool != "omp":
        same[0]["enabled"] = True
elif action in ("uninstall", "remove"):
    if not same:
        say(f"{key} is not installed", 0 if tool == "codex" else 1)
    plugins.remove(same[0])
    if tool != "claude":
        shutil.rmtree(copy, ignore_errors=True)
elif action == "enable":
    same[0]["enabled"] = True
else:
    say(f"unknown action {action}", 2)
if tool == "claude":
    settings(scope, lambda on: on.update({key: True}) if action == "install" else on.pop(key, None))
save()
say(f"{action}: done")
