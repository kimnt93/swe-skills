#!/usr/bin/env python3
"""Install, update and remove the skill stack in any agent harness. Run it from a built stack (dist/<name>/).

    python3 scripts/install.py install   --agent claude --agent codex --agent omp    # plugins: /<name>:go-code, $<name>:go-code
    python3 scripts/install.py install   --agent opencode,hermes           # skills copied with the prefix: <name>-go-code
    python3 scripts/install.py install   --detected                        # every harness found on this machine
    python3 scripts/install.py install   --all --scope project --project-dir ~/code/app
    python3 scripts/install.py install   --dir ~/some/harness/skills      # any harness that reads a skills directory
    python3 scripts/install.py install   --installed                       # refresh every harness that has it, no other
    python3 scripts/install.py status | agents | uninstall --agent codex

How the `<name>:` name is produced
  * Claude Code, Codex and oh-my-pi (omp) support plugins, and a plugin's skills are namespaced `<plugin>:<skill>`: the repo is a plugin
    named `<name>`, so the skills appear as `/<name>:go-code` (Claude Code) and `$<name>:go-code` (Codex); omp loads them from
    the same marketplace (`omp plugin install <name>@<name>-skills`).
  * Harnesses without plugin namespaces (OpenCode, Hermes, Gemini CLI, Cursor, ...) require skill names of lower-case letters, digits and
    hyphens that equal the directory name, so a colon is impossible. The installer copies each skill as `<prefix>-<skill>` (default
    `<name>-go-code`), rewriting the `name:` field and the links between skills.
  * The router skill `<name>` keeps its own name everywhere, so the entry command is `/<name>` (Claude Code accepts a
    plugin skill named like its plugin as `/<name>`), `$<name>:<name>` (Codex), `/skill:<name>` (omp) and `<name>` elsewhere.
Every installed directory carries a `.<name>-install` marker that names its skill; uninstall and updates touch only
directories that have it under the name it was installed as, so a skill the person wrote or copied stays.
Claude Code reads the plugin where the build lies, but keeps a copy of it in its plugins/cache, where agents look for the
skills. An install and an update bring that copy to this build, too: only what its own list names, and only in that folder.
Every install and uninstall ends by asking the harness what it has now, and exits 1 when that is not what was asked for.

Commands on PATH (the table COMMANDS): `<name>-build-slot` (a copy of the build-slot skill's script), and two
launchers that start a script in this build, which needs the files beside it: `<name>-work` (work.py of the github skill) and
`<name>-logic-gate` (logic_gate.py of the logic-proof skill; not on Windows, where it does not run). One whose script the
build does not have is left out. A user-scope install writes them into a bin directory: --bin-dir, default ~/.local/bin (on Windows the
same path under %USERPROFILE%, with a `.cmd` launcher each). Uninstall removes them when no harness has the skills any
more. The installer never overwrites a file it did not write, warns when the directory is not on PATH and edits no shell
profile. --no-bin skips them; --bin-only does only that (the native way on Windows, where make may be missing):
    python scripts/build.py && python dist/<name>/scripts/install.py install --bin-only
PLUGIN_HOME=<dir> uses another home, for the harnesses' own commands too (tests).
Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKILLS = REPO / "skills"
_STACK_FILE = REPO / "build.json"
if not _STACK_FILE.exists():
    sys.exit("install.py runs from a built stack: make build (or python3 scripts/build.py), then use dist/<name>/scripts/install.py")
STACK = json.loads(_STACK_FILE.read_text(encoding="utf-8"))
PLUGIN = STACK["name"]
MARKETPLACE = STACK["marketplace"]
MARKER = STACK["marker"]
ROUTER = STACK["router"]
IGNORED = shutil.ignore_patterns("__pycache__", "*.pyc", "target", ".pytest_cache", ".ruff_cache", ".venv", "node_modules", ".git")


@dataclass(frozen=True)
class Agent:
    label: str
    user: str  # global skills directory ("~" expanded)
    project: str  # project-relative skills directory
    # executables whose presence means "installed"; none where another program has the same name (goose and forge are also
    # a migration tool and a build tool, zed a ZFS daemon, bob an editor's version manager, cmd the Windows shell)
    commands: tuple[str, ...] = ()
    home_dirs: tuple[str, ...] = ()  # directories whose presence means "installed"
    plugin: str = ""  # "claude" | "codex" | "omp": supports plugin install with a namespace
    subdir: str = ""  # extra category directory inside the skills directory (Hermes)


# Skill directories per harness. Sources: each harness's documentation, the directories present on a real machine
# (claude, codex, opencode, hermes) and the agent table of github.com/vercel-labs/skills for the others.
AGENTS: dict[str, Agent] = {
    "claude": Agent("Claude Code", "~/.claude/skills", ".claude/skills", ("claude",), ("~/.claude",), plugin="claude"),
    "codex": Agent("Codex", "~/.agents/skills", ".agents/skills", ("codex",), ("~/.codex",), plugin="codex"),
    "omp": Agent("oh-my-pi (omp)", "~/.omp/agent/skills", ".omp/skills", ("omp",), ("~/.omp",), plugin="omp"),
    "devin": Agent("Devin for Terminal", "~/.config/devin/skills", ".devin/skills", ("devin",), ("~/.config/devin",)),
    "opencode": Agent("OpenCode", "~/.config/opencode/skills", ".opencode/skills", ("opencode",), ("~/.config/opencode", "~/.opencode")),
    "hermes": Agent("Hermes Agent", "~/.hermes/skills", ".hermes/skills", ("hermes",), ("~/.hermes",), subdir=PLUGIN),
    "universal": Agent("Universal (.agents: Amp, Cline, Warp, Zed, Pi, Replit, ...)", "~/.agents/skills", ".agents/skills"),
    "amp": Agent("Amp", "~/.config/agents/skills", ".agents/skills", ("amp",), ("~/.config/amp",)),
    "gemini-cli": Agent("Gemini CLI", "~/.gemini/skills", ".agents/skills", ("gemini",), ("~/.gemini",)),
    "cursor": Agent("Cursor", "~/.cursor/skills", ".agents/skills", ("cursor-agent", "cursor"), ("~/.cursor",)),
    "github-copilot": Agent("GitHub Copilot", "~/.copilot/skills", ".agents/skills", ("copilot",), ("~/.copilot",)),
    "windsurf": Agent("Windsurf", "~/.codeium/windsurf/skills", ".windsurf/skills", ("windsurf",), ("~/.codeium/windsurf",)),
    "goose": Agent("Goose", "~/.config/goose/skills", ".goose/skills", (), ("~/.config/goose",)),
    "cline": Agent("Cline", "~/.agents/skills", ".agents/skills", ("cline",), ("~/.cline",)),
    "roo": Agent("Roo Code", "~/.roo/skills", ".roo/skills", (), ("~/.roo",)),
    "kilo": Agent("Kilo Code", "~/.kilo/skills", ".agents/skills", ("kilo",), ("~/.kilo",)),
    "droid": Agent("Droid (Factory)", "~/.factory/skills", ".agents/skills", ("droid",), ("~/.factory",)),
    "qwen-code": Agent("Qwen Code", "~/.qwen/skills", ".qwen/skills", ("qwen",), ("~/.qwen",)),
    "trae": Agent("Trae", "~/.trae/skills", ".trae/skills", (), ("~/.trae",)),
    "continue": Agent("Continue", "~/.continue/skills", ".continue/skills", (), ("~/.continue",)),
    "augment": Agent("Augment", "~/.augment/skills", ".augment/skills", ("auggie",), ("~/.augment",)),
    "crush": Agent("Crush", "~/.config/crush/skills", ".crush/skills", ("crush",), ("~/.config/crush",)),
    "junie": Agent("Junie", "~/.junie/skills", ".junie/skills", (), ("~/.junie",)),
    "kiro-cli": Agent("Kiro CLI", "~/.kiro/skills", ".kiro/skills", ("kiro-cli",), ("~/.kiro",)),
    "openhands": Agent("OpenHands", "~/.openhands/skills", ".openhands/skills", (), ("~/.openhands",)),
    "mistral-vibe": Agent("Mistral Vibe", "~/.vibe/skills", ".vibe/skills", ("vibe",), ("~/.vibe",)),
    "antigravity": Agent("Antigravity", "~/.gemini/antigravity/skills", ".agents/skills", (), ("~/.gemini/antigravity",)),
    "qoder": Agent("Qoder", "~/.qoder/skills", ".qoder/skills", (), ("~/.qoder",)),
    "codebuddy": Agent("CodeBuddy", "~/.codebuddy/skills", ".codebuddy/skills", (), ("~/.codebuddy",)),
    "iflow-cli": Agent("iFlow CLI", "~/.iflow/skills", ".iflow/skills", ("iflow",), ("~/.iflow",)),
    "openclaw": Agent("OpenClaw", "~/.openclaw/skills", "skills", ("openclaw",), ("~/.openclaw",)),
    "pi": Agent("Pi", "~/.agents/skills", ".agents/skills", (), ("~/.pi",)),
    "warp": Agent("Warp", "~/.agents/skills", ".agents/skills", (), ("~/.warp",)),
    "zed": Agent("Zed", "~/.agents/skills", ".agents/skills", (), ("~/.config/zed",)),
    "kimi-code-cli": Agent("Kimi Code CLI", "~/.agents/skills", ".agents/skills", ("kimi",), ("~/.kimi",)),
    "antigravity-cli": Agent("Antigravity CLI", "~/.gemini/antigravity-cli/skills", ".agents/skills", (), ("~/.gemini/antigravity-cli",)),
    "bob": Agent("IBM Bob", "~/.bob/skills", ".bob/skills", (), ("~/.bob",)),
    "cortex": Agent("Cortex Code (Snowflake)", "~/.snowflake/cortex/skills", ".cortex/skills", (), ("~/.snowflake/cortex",)),
    "forgecode": Agent("ForgeCode", "~/.forge/skills", ".forge/skills", (), ("~/.forge",)),
    "grok": Agent("Grok Build", "~/.grok/skills", ".grok/skills", ("grok",), ("~/.grok",)),
    "tabnine-cli": Agent("Tabnine CLI", "~/.tabnine/agent/skills", ".tabnine/agent/skills", ("tabnine",), ("~/.tabnine",)),
    "rovodev": Agent("Rovo Dev (Atlassian)", "~/.rovodev/skills", ".rovodev/skills", (), ("~/.rovodev",)),
    "zencoder": Agent("Zencoder", "~/.zencoder/skills", ".zencoder/skills", (), ("~/.zencoder",)),
    "command-code": Agent("Command Code", "~/.commandcode/skills", ".commandcode/skills", (), ("~/.commandcode",)),
    "lingma": Agent("Lingma (Alibaba)", "~/.lingma/skills", ".lingma/skills", (), ("~/.lingma",)),
    "deepagents": Agent("Deep Agents", "~/.deepagents/agent/skills", ".agents/skills", ("deepagents",), ("~/.deepagents",)),
    "neovate": Agent("Neovate", "~/.neovate/skills", ".neovate/skills", ("neovate",), ("~/.neovate",)),
    "pochi": Agent("Pochi", "~/.pochi/skills", ".pochi/skills", ("pochi",), ("~/.pochi",)),
    "mux": Agent("Mux", "~/.mux/skills", ".mux/skills", ("mux",), ("~/.mux",)),
    "aider-desk": Agent("AiderDesk", "~/.aider-desk/skills", ".aider-desk/skills", (), ("~/.aider-desk",)),
    "trae-cn": Agent("Trae CN", "~/.trae-cn/skills", ".trae/skills", (), ("~/.trae-cn",)),
    "qoder-cn": Agent("Qoder CN", "~/.qoder-cn/skills", ".qoder/skills", (), ("~/.qoder-cn",)),
    "firebender": Agent("Firebender", "~/.firebender/skills", ".agents/skills", (), ("~/.firebender",)),
    "kimchi": Agent("Kimchi", "~/.config/kimchi/harness/skills", ".kimchi/skills", (), ("~/.config/kimchi",)),
    "adal": Agent("AdaL", "~/.adal/skills", ".adal/skills", (), ("~/.adal",)),
}


@dataclass(frozen=True)
class Command:
    name: str
    source: Path
    copied: bool  # True: the script stands alone and is copied. False: a launcher starts it inside this build

    @property
    def mark(self) -> str:
        return f"{self.name}: installed by the {PLUGIN} installer; uninstall removes it"


COMMANDS = (
    Command(f"{PLUGIN}-build-slot", SKILLS / "build-slot" / "scripts" / f"{PLUGIN}-build-slot.py", copied=True),
    Command(f"{PLUGIN}-work", SKILLS / "github" / "scripts" / "work.py", copied=False),
    *([] if os.name == "nt" else [Command(f"{PLUGIN}-logic-gate", SKILLS / "logic-proof" / "scripts" / "logic_gate.py", copied=False)]),
)
LAUNCHER = '''#!/usr/bin/env python3
# {mark}
import os
import subprocess
import sys

SCRIPT = {script!r}
if not os.path.isfile(SCRIPT):
    print("{name}: " + SCRIPT + " is gone: the source folder was moved or deleted; install the skills again", file=sys.stderr)
    sys.exit(2)
COMMAND = [sys.executable, SCRIPT] + sys.argv[1:]
if os.name == "nt":
    sys.exit(subprocess.call(COMMAND))
os.execv(sys.executable, COMMAND)
'''
# Windows: find the py launcher, else python; pass every argument and the exit code through. No ( ) block:
# an unquoted ) in the arguments would end it.
CMD_LAUNCHER = """@echo off
rem {mark}
setlocal
set "SCRIPT=%~dp0{command}.py"
where py >nul 2>nul || goto python
py -3 "%SCRIPT%" %*
exit /b %ERRORLEVEL%
:python
python "%SCRIPT%" %*
exit /b %ERRORLEVEL%
"""


def file_names(command: Command) -> list[str]:
    return [f"{command.name}.py", f"{command.name}.cmd"] if os.name == "nt" else [command.name]


def command_files(command: Command) -> dict[str, bytes]:
    if command.copied:
        shebang, rest = command.source.read_text(encoding="utf-8").split("\n", 1)
        script = f"{shebang}\n# {command.mark}\n{rest}"
    else:
        script = LAUNCHER.format(mark=command.mark, name=command.name, script=str(command.source))
    launcher = CMD_LAUNCHER.format(mark=command.mark, command=command.name).replace("\n", "\r\n")
    return dict(zip(file_names(command), (script.encode("utf-8"), launcher.encode("ascii"))))


def written_by_us(path: Path, command: Command) -> bool:
    return path.is_file() and not path.is_symlink() and command.mark.encode() in path.read_bytes()


def command_state(command: Command, bin_dir: Path) -> str:
    files = [bin_dir / n for n in file_names(command)]
    if not all(written_by_us(f, command) for f in files):
        return "not installed"
    if not command.source.exists() or [f.read_bytes() for f in files] != list(command_files(command).values()):
        return "installed, but not from this build"
    return "installed"


def on_path(directory: Path) -> bool:
    want = os.path.normcase(os.path.realpath(directory))
    entries = [e for e in os.environ.get("PATH", "").split(os.pathsep) if e]
    return any(os.path.normcase(os.path.realpath(os.path.expanduser(e))) == want for e in entries)


def path_hint(directory: Path, names: list[str]) -> None:
    if on_path(directory):
        return
    listed = " and ".join(f"`{n}`" for n in names)
    print(f"  warning: {directory} is not on PATH, so {listed} is not found by name. This installer edits no shell "
          "profile; add it yourself, then open a new shell:")
    if os.name == "nt":
        print(f"    PowerShell: [Environment]::SetEnvironmentVariable('Path', "
              f"[Environment]::GetEnvironmentVariable('Path', 'User') + ';{directory}', 'User')")
    else:
        print(f"    bash: echo 'export PATH=\"{directory}:$PATH\"' >> ~/.bashrc")
        print(f"    zsh:  echo 'export PATH=\"{directory}:$PATH\"' >> ~/.zshrc")
        print(f"    fish: fish_add_path {directory}")
    print(f"  Until then run it by its full path: {directory / (names[0] + ('.cmd' if os.name == 'nt' else ''))}")


def install_commands(bin_dir: Path, dry: bool) -> int:
    code, written = 0, []
    for command in COMMANDS:
        if not command.source.exists():
            continue  # this build has no such script
        files = command_files(command)
        foreign = [bin_dir / n for n in files if ((bin_dir / n).exists() or (bin_dir / n).is_symlink())
                   and not written_by_us(bin_dir / n, command)]
        for path in foreign:
            print(f"  {command.name}: NOT installed: {path} exists and this installer did not write it; "
                  "remove it yourself or pass --bin-dir <another directory>")
        if foreign:
            code = 1
            continue
        for name, data in files.items():
            target = bin_dir / name
            if dry:
                print(f"  would write {target}")
                continue
            bin_dir.mkdir(parents=True, exist_ok=True)
            temporary = target.with_name(f".{name}.tmp")
            temporary.write_bytes(data)
            if os.name != "nt":
                os.chmod(temporary, 0o755)
            os.replace(temporary, target)
        written.append(command.name)
        print(f"  -> {'would install' if dry else 'installed'} the command {command.name} in {bin_dir}")
    if written:
        path_hint(bin_dir, written)
    return code


def uninstall_commands(bin_dir: Path, dry: bool) -> int:
    for command in COMMANDS:
        removed = 0
        for name in file_names(command):
            target = bin_dir / name
            if written_by_us(target, command):
                if dry:
                    print(f"  would remove {target}")
                else:
                    target.unlink()
                removed += 1
            elif target.exists() or target.is_symlink():
                print(f"  kept {target}: this installer did not write it")
        if removed:
            print(f"  -> {'would remove' if dry else 'removed'} the command {command.name} from {bin_dir}")
    link = bin_dir / f"{PLUGIN}-cli"  # made by `make cli`, not by this installer
    if link.is_symlink() and REPO.parents[1] in Path(os.readlink(link)).parents:
        print(f"  note: {link} points into {REPO.parents[1]}; when you delete that folder, delete this link too")
    return 0


def home() -> Path:
    return Path(os.environ.get("PLUGIN_HOME") or Path.home())


def expand(path: str) -> Path:
    return home() / path[2:] if path.startswith("~/") else Path(path)


def skill_names(only: list[str] | None) -> list[str]:
    names = sorted(p.parent.name for p in SKILLS.glob("*/SKILL.md"))
    if only:
        unknown = sorted(set(only) - set(names))
        if unknown:
            sys.exit(f"unknown skill(s): {', '.join(unknown)} (see: make skills)")
        names = [n for n in names if n in only]
    return names


def detected(agent: Agent) -> bool:
    return any(shutil.which(c) for c in agent.commands) or any(expand(d).exists() for d in agent.home_dirs)


def target_dir(agent: Agent, scope: str, project_dir: Path) -> Path:
    base = expand(agent.user) if scope == "user" else project_dir / agent.project
    return base / agent.subdir if agent.subdir else base


# ---------------------------------------------------------------------------------------------------------------------
# skills-directory install (copy with the prefix, or symlink without one)


def rewrite(skill_dir: Path, name: str, prefix: str, all_names: list[str]) -> None:
    """Prefix the `name:` field and the links between skills in the copied files."""
    others = [n for n in all_names if n != ROUTER]
    link = re.compile(r"\((\.\./)+(" + "|".join(map(re.escape, others)) + r")/")
    for md in skill_dir.rglob("*.md"):
        text = md.read_text(encoding="utf-8")
        if md.name == "SKILL.md" and md.parent == skill_dir and name != ROUTER:
            text = re.sub(r"^name:\s*.*$", f"name: {prefix}-{name}", text, count=1, flags=re.M)
        text = link.sub(lambda m: m.group(0).replace(f"/{m.group(2)}/", f"/{prefix}-{m.group(2)}/"), text)
        md.write_text(text, encoding="utf-8")


def owned(entry: Path) -> dict | None:
    """What this tool recorded about a directory it installed; None for anything else. A person's own link, and a copy of
    an installed skill under another name (the marker comes along), are theirs."""
    if entry.is_symlink():
        target = Path(os.readlink(entry))
        return {"skill": target.name, "prefix": "", "link": True} if target.parent == SKILLS else None
    try:
        meta = json.loads((entry / MARKER).read_text(encoding="utf-8"))
        name = folder_name(meta["skill"], meta.get("prefix", PLUGIN))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return meta if name == entry.name else None


def folder_name(skill: str, prefix: str) -> str:
    return f"{prefix}-{skill}" if prefix and skill != ROUTER else skill


def owned_folders(base: Path) -> dict[Path, dict]:
    if not base.is_dir():
        return {}
    return {entry: meta for entry in sorted(base.iterdir()) if (meta := owned(entry)) is not None}


def remove(path: Path) -> None:
    shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink()


def install_skills(agent: Agent, scope: str, project_dir: Path, names: list[str], prefix: str, mode: str, dry: bool,
                   chosen: bool) -> tuple[int, list[str]]:
    """Returns how many skills are installed, and the names that belong to somebody else."""
    base = target_dir(agent, scope, project_dir)
    all_names = skill_names(None)
    count, skipped = 0, []
    if mode == "symlink" and prefix:
        sys.exit("--mode symlink needs --prefix '' (a prefixed skill must be rewritten, so it is copied)")
    for name in names:
        dest = base / folder_name(name, prefix)
        exists = dest.exists() or dest.is_symlink()
        if exists and owned(dest) is None:
            print(f"  skip {dest}: exists and was not installed by this tool")
            skipped.append(dest.name)
            continue
        print(f"  {'would install' if dry else 'install'} {dest.name}")
        count += 1
        if dry:
            continue
        base.mkdir(parents=True, exist_ok=True)
        if mode == "symlink":
            if exists:
                remove(dest)
            dest.symlink_to(SKILLS / name, target_is_directory=True)
            continue
        new = base / f".{dest.name}.new"  # complete beside the old one first, so a stop in between loses nothing
        shutil.rmtree(new, ignore_errors=True)
        shutil.copytree(SKILLS / name, new, ignore=IGNORED)
        if prefix:
            rewrite(new, name, prefix, all_names)
        meta = {"source": str(REPO), "skill": name, "prefix": prefix, **({"chosen": True} if chosen else {})}
        (new / MARKER).write_text(json.dumps(meta) + "\n", encoding="utf-8")
        if exists:
            remove(dest)
        new.rename(dest)
    return count, skipped


def prune_stale(agent: Agent, scope: str, project_dir: Path, prefix: str, dry: bool) -> int:
    """Remove directories this tool installed earlier for skills that were renamed or deleted since (or that used another prefix),
    so `make <harness>` after a rename/removal leaves exactly the current set. Foreign directories are never touched."""
    current = set(skill_names(None))
    removed = 0
    for entry, meta in owned_folders(target_dir(agent, scope, project_dir)).items():
        if meta["skill"] in current and (meta.get("link") or meta.get("prefix", prefix) == prefix):
            continue
        print(f"  {'would remove' if dry else 'remove'} {entry.name} (no longer in this repository)")
        if not dry:
            remove(entry)
        removed += 1
    return removed


def uninstall_skills(agent: Agent, scope: str, project_dir: Path, dry: bool) -> int:
    base = target_dir(agent, scope, project_dir)
    folders = owned_folders(base)
    for entry in folders:
        print(f"  {'would remove' if dry else 'remove'} {entry}")
        if not dry:
            remove(entry)
    if not dry and agent.subdir and base.is_dir() and not any(base.iterdir()):
        base.rmdir()
    return len(folders)


# ---------------------------------------------------------------------------------------------------------------------
# plugin install (Claude Code, Codex, omp): the namespace `<name>:<skill>`

KEY = f"{PLUGIN}@{MARKETPLACE}"
HALF = f".{PLUGIN}-new"  # how the name of a file ends that is being written into a copy
# per harness: the variable that moves its settings folder, that folder, and the file in it that names what is installed
CONFIG = {"claude": ("CLAUDE_CONFIG_DIR", ".claude", "plugins/installed_plugins.json"),
          "codex": ("CODEX_HOME", ".codex", "config.toml"),
          "omp": ("", ".omp", "plugins/installed_plugins.json")}


@dataclass(frozen=True)
class State:
    kind: str  # absent | ok | off (switched off by the person) | broken
    detail: str = ""  # broken: why; else: why the harness could not say it itself, so that its files had to
    source: Path | None = None  # the folder it was installed from, when the harness says so

    def __str__(self) -> str:
        text = {"absent": "not installed", "ok": "installed", "off": "installed, but switched off",
                "broken": f"BROKEN: {self.detail}"}[self.kind]
        return text + (f", from {self.source}" if self.source and self.source != REPO else "")


def config_dir(tool: str) -> Path:
    variable, folder, _ = CONFIG[tool]
    moved = os.environ.get(variable) if variable and not os.environ.get("PLUGIN_HOME") else None
    return Path(moved) if moved else home() / folder


def names_it(tool: str) -> bool:
    """The harness's own file names the plugin, for when the harness cannot answer."""
    try:
        return f'"{KEY}"' in (config_dir(tool) / CONFIG[tool][2]).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False


def codex_files() -> str:
    """ok, off or '' (not proved), by Codex's own files. Its list fails as a whole when the folder of any marketplace is gone,
    also one of another plugin, but it still loads this plugin from its cache."""
    source = marketplace_source("codex")
    if not source or (source.is_absolute() and not source.is_dir()):
        return ""  # our own folder is the one that is gone: a new install repairs that
    try:
        text = (config_dir("codex") / "config.toml").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""
    table = re.search(rf'^\[plugins\."{re.escape(KEY)}"\][^\n]*\n((?!\[).*\n?)*', text, re.M)
    if not table:
        return ""
    if re.search(r"^enabled\s*=\s*false\b", table.group(0), re.M):
        return "off"
    cached = config_dir("codex") / "plugins" / "cache" / MARKETPLACE / PLUGIN / STACK["version"] / "skills"
    return "ok" if all((cached / name / "SKILL.md").is_file() for name in skill_names(None)) else ""


def reason(listed: subprocess.CompletedProcess) -> str:
    """What the harness said; when it names an error, without the warnings that it prints first."""
    said = " ".join((listed.stderr or listed.stdout).split())
    return said[max(said.find("Error: "), 0):][:300]


def harness(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    if env.get("PLUGIN_HOME"):  # another home: the harness must not reach the real one
        for variable in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "PI_CODING_AGENT_DIR", "PI_CONFIG_DIR"):
            env.pop(variable, None)
        env["HOME"] = env["USERPROFILE"] = str(home())
    try:
        return subprocess.run([shutil.which(cmd[0]) or cmd[0], *cmd[1:]], cwd=cwd, env=env, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL)
    except OSError as error:
        return subprocess.CompletedProcess(cmd, 127, "", str(error))


def run(cmd: list[str], dry: bool, cwd: Path) -> int:
    print(f"  {'would run: ' if dry else ''}$ " + " ".join(cmd))
    if dry:
        return 0
    result = harness(cmd, cwd)
    for line in (result.stdout + result.stderr).strip().splitlines()[-4:]:
        print("    " + line)
    if result.returncode:
        print(f"  command failed ({result.returncode})")
    return result.returncode


def marketplace_source(tool: str) -> Path | None:
    """The folder (or repository) the harness knows our marketplace by; None when it does not know it."""
    try:
        if tool == "claude":
            known = json.loads((config_dir(tool) / "plugins" / "known_marketplaces.json").read_text(encoding="utf-8"))
            source = known[MARKETPLACE]["source"]
            return Path(source.get("path") or source.get("repo") or source["url"])
        if tool == "codex":
            text = (config_dir(tool) / "config.toml").read_text(encoding="utf-8")
            table = re.search(rf"^\[marketplaces\.\"?{re.escape(MARKETPLACE)}\"?\]\n((?!\[).*\n?)*", text, re.M)
            value = re.search(r"^source\s*=\s*(\".*\"|'.*')\s*$", table.group(0), re.M).group(1)
            return Path(json.loads(value) if value[0] == '"' else value[1:-1])
        listed = harness(["omp", "plugin", "marketplace", "list"], home()).stdout
        return Path(re.search(rf"^\s*{re.escape(MARKETPLACE)}\s+(\S.*?)\s*$", listed, re.M).group(1))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def plugin_state(tool: str, scope: str | None, project_dir: Path) -> State:
    """What the harness itself says about the plugin; scope None means in any scope."""
    if not config_dir(tool).is_dir() and not (scope != "user" and (project_dir / f".{tool}").is_dir()):
        return State("absent")  # this harness has never run here
    if tool == "codex" and scope == "project":
        return State("absent")
    if not shutil.which(tool):
        return State("broken", f"the command `{tool}` is not on PATH") if names_it(tool) else State("absent")
    listed = harness([tool, "plugin", "list", "--json"], project_dir if scope == "project" else home())
    try:
        data = json.loads(listed.stdout)
        if tool == "claude":
            found = [e for e in data if e["id"] == KEY and scope in (None, e["scope"])
                     and (scope != "project" or os.path.realpath(e.get("projectPath", "")) == str(project_dir))]
        elif tool == "codex":
            found = [e for e in data["installed"] if e["pluginId"] == KEY]
        else:
            found = [e for m in data["marketplace"] if m["id"] == KEY for e in m["entries"] if scope in (None, e["scope"])]
    except (ValueError, KeyError, TypeError):
        plain = harness([tool, "plugin", "list"], project_dir if scope == "project" else home())  # an older one: no --json
        line = plain.stdout.partition(KEY)[1:]
        if not plain.returncode and line[0] and not re.search("not installed|failed to load", line[1][:300]):
            return State("ok", "", marketplace_source(tool))
        text = reason(listed) or f"`{tool} plugin list --json` gave no answer"
        if not names_it(tool):
            return State("absent")
        return State((tool == "codex" and codex_files()) or "broken", text, marketplace_source(tool))
    source = marketplace_source(tool)
    if not found:
        lost = tool == "codex" and names_it(tool)  # its marketplace is gone: Codex then lists nothing
        return State("broken", "its marketplace is gone", source) if lost else State("absent")
    entry = found[0]
    if entry.get("errors"):
        return State("broken", "; ".join(map(str, entry["errors"])), source)
    if tool == "omp" and not Path(entry.get("installPath", ".")).exists():
        return State("broken", f"{entry['installPath']} is gone", source)
    return State("ok" if entry.get("enabled", True) else "off", "", source)


def differences(copy: Path) -> tuple[list[Path], list[Path], list[Path]]:
    """By their path inside a copy of this build: the files that it lacks or has otherwise, what of another kind (as a link) stands
    in the place of one or of its folder, and what this build does not have."""
    write, blocked, gone = [], [], []
    for folder, folders, files in os.walk(REPO):
        skip = IGNORED(folder, folders + files)
        folders[:] = [name for name in folders if name not in skip]
        inside = Path(folder).relative_to(REPO)
        there = {}
        if (copy / inside).is_dir() and not {inside, *inside.parents} & set(blocked):  # never through a link
            there = {entry.name: entry for entry in os.scandir(copy / inside)}
        for name in sorted(set(files) - skip):
            old, new = there.pop(name, None), REPO / inside / name
            if old and old.is_dir(follow_symlinks=False):
                blocked.append(inside / name)
            if not (old and old.is_file(follow_symlinks=False) and Path(old).read_bytes() == new.read_bytes()
                    and os.access(old, os.X_OK) == os.access(new, os.X_OK)):
                write.append(inside / name)
        for name in folders:
            if (old := there.pop(name, None)) and not old.is_dir(follow_symlinks=False):
                blocked.append(inside / name)
        for name in sorted(set(there) - IGNORED(folder, list(there))):
            # on top of the copy the harness keeps marks of its own, such as .in_use
            if inside.parts or not name.startswith(".") or name.endswith(HALF):
                gone.append(inside / name)
    return write, blocked, gone


def renew_copy(copy: Path, dry: bool) -> bool:
    """Whether there was something to renew. Somebody may be reading there: each file changes in one step, and what this build
    does not have goes last."""
    write, blocked, gone = differences(copy)
    if not dry:
        for path in blocked:
            remove(copy / path)
        for path in write:
            target = copy / path
            target.parent.mkdir(parents=True, exist_ok=True)
            half = target.with_name(f".{target.name}.{os.getpid()}{HALF}")
            try:
                shutil.copy2(REPO / path, half)
                os.replace(half, target)
            finally:
                half.unlink(missing_ok=True)
        for path in gone:
            remove(copy / path)
    return bool(write or blocked or gone)


def renew_copies(dry: bool) -> None:
    """Claude Code reads the plugin where the build lies, and an update of ours never reaches the copy that it made when it was
    installed. But agents look there for the skills, by path. Its settings and its list stay as they are."""
    cache = config_dir("claude") / "plugins" / "cache"
    root = Path(os.path.realpath(cache))
    try:
        entries = json.loads((config_dir("claude") / CONFIG["claude"][2]).read_text(encoding="utf-8"))["plugins"][KEY]
        copies = dict.fromkeys(Path(entry["installPath"]) for entry in entries if entry.get("installPath"))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return
    for copy in copies:
        real = Path(os.path.realpath(copy))
        if root not in real.parents or copy not in (cache / real.relative_to(root), root / real.relative_to(root)):
            continue  # not in the cache, or a link
        try:
            if json.loads((copy / "build.json").read_text(encoding="utf-8"))["name"] != PLUGIN:
                continue
        except (OSError, ValueError, KeyError, TypeError):
            continue  # not a build of ours
        try:
            if renew_copy(copy, dry):
                print(f"  -> {'would renew' if dry else 'renewed'} the copy that Claude Code keeps in {copy}")
        except OSError as error:
            print(f"  note: the copy that Claude Code keeps in {copy} is NOT renewed: {error}")


def install_plugin(tool: str, scope: str, project_dir: Path, dry: bool) -> int:
    cwd = project_dir if scope == "project" else home()
    source, before = marketplace_source(tool), plugin_state(tool, scope, project_dir)
    add, drop = [tool, "plugin", "marketplace", "add", str(REPO)], [tool, "plugin", "marketplace", "remove", MARKETPLACE]
    if source and source != REPO:
        print(f"  it was installed from {source}; from now on it is installed from {REPO}")
    if tool == "claude":  # `add` moves a marketplace that it knows from another folder
        commands = [[*add, "--scope", scope], ["claude", "plugin", "install", KEY, "--scope", scope]]
    elif tool == "omp":
        # `add` fails when the name exists; refresh the catalog instead. `install --force` re-copies the plugin (a rename or
        # removal shows up without a version bump) and keeps it switched off when it was.
        commands = [[*drop[:3], "update", MARKETPLACE]] if source == REPO else [drop, add] if source else [add]
        commands.append(["omp", "plugin", "install", "--force", "--scope", scope, KEY])
        if before.kind == "off":
            commands.append(["omp", "plugin", "enable", KEY])
    else:  # Codex refuses a second folder under a name it knows
        commands = ([drop] if source and source != REPO else []) + [add, ["codex", "plugin", "add", KEY]]
    for cmd in commands:
        if run(cmd, dry, cwd):
            print("  -> NOT installed (see the failed command above)")
            return 1
    if not dry and (state := plugin_state(tool, scope, project_dir)).kind != "ok":
        print(f"  -> NOT installed: {tool} says: {state}")
        return 1
    if tool == "claude":
        renew_copies(dry)
    entry = f"/{PLUGIN}"
    own = config_dir(tool) / "skills" / PLUGIN
    if tool == "claude" and (own / "SKILL.md").exists() and owned(own) is None:
        entry = f"/{PLUGIN}:{PLUGIN} (/{PLUGIN} is a skill of your own)"
    hint = {"claude": f"{entry}, every other skill as /{PLUGIN}:<skill>",
            "codex": f"${PLUGIN}:{PLUGIN}, every other skill as ${PLUGIN}:<skill>",
            "omp": f"/skill:{PLUGIN}, every other skill as /skill:<skill>"}[tool]
    print(f"  -> {'would be installed' if dry else f'installed, {len(skill_names(None))} skills'}; in a new session start with {hint}")
    return 0


def elsewhere(source: Path | None) -> bool:
    """Installed from another folder that is still there, or from a repository: not ours to update."""
    if not source or source == REPO or (source.is_absolute() and not (source / "build.json").exists()):
        return False
    print(f"  -> left as it is: it is installed from {source}, not from {REPO}")
    return True


def refresh_plugin(tool: str, state: State, dry: bool) -> str:
    """An update: only what the person has and has switched on, and only from this folder. Returns ok, left or failed."""
    if elsewhere(state.source):
        return "left"
    if state.kind in ("ok", "off") and tool == "claude" and state.source == REPO:
        print(f"  -> {'would read' if dry else 'reads'} the new build where it lies ({REPO}); "
              + ("start a new session" if state.kind == "ok" else "it is switched off and stays so"))
        renew_copies(dry)
        return "ok"
    if state.kind == "off":
        print("  -> left as it is: it is switched off")
        return "left"
    return "failed" if install_plugin(tool, "user", home(), dry) else "ok"


def uninstall_plugin(tool: str, scope: str, project_dir: Path, dry: bool) -> int:
    cwd = project_dir if scope == "project" else home()
    state, source = plugin_state(tool, scope, project_dir), marketplace_source(tool)
    if state.kind == "absent" and (not source or scope == "project"):
        print("  the plugin is not installed: nothing to remove")
        return 0
    scoped = [] if tool == "codex" else ["--scope", scope]
    if state.kind != "absent":
        run([tool, "plugin", "remove" if tool == "codex" else "uninstall", *scoped, KEY], dry, cwd)
        if not dry and (state := plugin_state(tool, scope, project_dir)).kind != "absent":
            print(f"  -> NOT removed: {tool} says: {state}")
            return 1
    if tool == "claude" or dry or plugin_state(tool, None, project_dir).kind == "absent":  # omp: both scopes share it
        run([tool, "plugin", "marketplace", "remove", MARKETPLACE, *(scoped if tool == "claude" else [])], dry, cwd)
    print(f"  -> {'would remove' if dry else 'removed'} the plugin")
    return 0


def notes(key: str, state: State, scope: str, project_dir: Path) -> None:
    """What the person should repair though the plugin is installed. Only said: nothing here is ours to change."""
    if state.kind not in ("ok", "off"):
        return
    if state.detail:
        print(f"  note: {key} cannot list its plugins, so its files were read; repair this: {state.detail}")
    base = target_dir(AGENTS[key], scope, project_dir)
    copies = {meta["skill"] for meta in owned_folders(base).values()} & set(skill_names(None))
    if state.kind == "off" or not copies:
        return
    shared = any(other != key and target_dir(agent, scope, project_dir) == base for other, agent in AGENTS.items())
    many = "every skill" if len(copies) == len(skill_names(None)) else f"{len(copies)} skills"
    print(f"  note: {key} lists {many} twice, from the plugin and from the copies in {base}; to end it: "
          f"{key} plugin {'remove' if key == 'codex' else 'uninstall'} {KEY}"
          + (" (the copies stay: other harnesses read that folder)" if shared else ""))


def all_notes(scope: str, project_dir: Path) -> None:
    """After an install or an update, for every harness with the plugin: copies for one harness can double another's."""
    for key, agent in AGENTS.items():
        if agent.plugin and names_it(agent.plugin):
            notes(key, plugin_state(agent.plugin, scope, project_dir), scope, project_dir)


def holders(but: set[str], but_dirs: set[Path]) -> list[str]:
    """The harnesses of this user that have the skills, as a plugin in any scope or as folders."""
    left = []
    for key, agent in AGENTS.items():
        base = target_dir(agent, "user", home())
        if (base not in but_dirs and owned_folders(base)) or (
                agent.plugin and key not in but and plugin_state(agent.plugin, None, home()).kind != "absent"):
            left.append(key)
    return left


# ---------------------------------------------------------------------------------------------------------------------


def select_agents(args: argparse.Namespace) -> list[str]:
    chosen: list[str] = []
    for item in args.agent or []:
        chosen += [a.strip() for a in item.split(",") if a.strip()]
    if args.all:
        chosen = list(AGENTS)
    elif args.detected or not chosen:
        chosen += [key for key, a in AGENTS.items() if detected(a)]
        chosen = [c for c in chosen if c != "universal" or not args.detected]
    unknown = sorted(set(chosen) - set(AGENTS))
    if unknown:
        sys.exit(f"unknown agent(s): {', '.join(unknown)} (see: make harness)")
    seen: list[str] = []
    for key in chosen:
        if key not in seen:
            seen.append(key)
    return seen


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["install", "uninstall", "status", "agents"])
    parser.add_argument("--agent", action="append", help="harness name or comma list (see `make harness`); repeatable")
    parser.add_argument("--all", action="store_true", help="every known harness")
    parser.add_argument("--detected", action="store_true", help="every harness found on this machine (default when no --agent)")
    parser.add_argument("--installed", action="store_true",
                        help="with install: refresh the harnesses that have it, the way they have it, and no other")
    parser.add_argument("--scope", choices=["user", "project"], default="user", help="user = global, project = ./<agent>/skills")
    parser.add_argument("--project-dir", default=".", help="project root for --scope project")
    parser.add_argument("--prefix", default=PLUGIN, help="skill name prefix for non-plugin installs ('' keeps the original names)")
    parser.add_argument("--mode", choices=["copy", "symlink"], default="copy", help="symlink needs --prefix '' (development)")
    parser.add_argument("--skill", action="append", help="only these skills (names without the prefix); repeatable or comma list")
    parser.add_argument("--plugin", choices=["auto", "yes", "no"], default="auto",
                        help="Claude Code / Codex: install as the namespaced plugin (auto: when the CLI exists)")
    parser.add_argument("--dir", help="install into this skills directory (any harness that reads one); skills are copied with --prefix")
    parser.add_argument("--names", action="store_true", help="with `agents`: print only the harness names (used by the Makefile)")
    parser.add_argument("--bin-dir", help="where the commands go (default: ~/.local/bin)")
    parser.add_argument("--no-bin", action="store_true", help="do not install or remove the commands")
    parser.add_argument("--bin-only", action="store_true", help="install or remove only the commands")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.dir:
        AGENTS["custom"] = Agent("custom directory", args.dir, args.dir)
        args.agent = ["custom"]
    project_dir = Path(args.project_dir).expanduser().resolve()
    only = [s for item in (args.skill or []) for s in item.split(",") if s] or None

    if args.command == "agents":
        if args.names:
            print(" ".join(AGENTS))
            return 0
        for key, agent in AGENTS.items():
            mark = "detected" if detected(agent) else "        "
            kind = f"plugin {PLUGIN}:<skill> or " if agent.plugin else ""
            print(f"{key:15} {mark}  {kind}{agent.user}  (project: {agent.project})  {agent.label}")
        return 0

    bin_dir = Path(args.bin_dir).expanduser() if args.bin_dir else home() / ".local" / "bin"
    if args.scope == "project" and not project_dir.is_dir():
        sys.exit(f"no such project folder: {project_dir}")
    if args.command == "status":
        for command in COMMANDS:
            state = command_state(command, bin_dir)
            if command.source.exists() or state != "not installed":
                print(f"{command.name:15} {state} in {bin_dir}" + ("" if on_path(bin_dir) else " (not on PATH)"))
    commands = install_commands if args.command == "install" else uninstall_commands
    if args.bin_only:
        return commands(bin_dir, args.dry_run) if args.command != "status" else 0

    if args.installed:
        if args.command != "install" or args.scope != "user" or args.all or args.detected:
            sys.exit("--installed goes with install, the user scope, and at most --agent or --dir")
        return refresh(args, bin_dir)
    agents = select_agents(args)
    if not agents:
        print("no harness detected: pass --agent <name> (see `make harness`) or --all")
        return 1
    if args.command == "status":
        return status(agents, args.scope, project_dir)

    names = skill_names(only)
    failed: list[str] = []
    plugins: set[str] = set()
    done_dirs: set[Path] = set()
    for key in agents:
        agent = AGENTS[key]
        print(f"{key}: {agent.label}")
        use_plugin = agent.plugin and (args.plugin == "yes" or (args.plugin == "auto" and (
            shutil.which(agent.plugin) or args.command == "uninstall")))
        if use_plugin and key == "codex" and args.scope == "project":
            print("  Codex installs a plugin for the user only, not for a project; "
                  "`--plugin no` copies the skills into the project's .agents/skills")
            if args.command == "install":
                print("  -> NOT installed")
                failed.append(key)
                continue
            use_plugin = False
        target = target_dir(agent, args.scope, project_dir)
        if args.command == "install":
            if use_plugin:
                if install_plugin(agent.plugin, args.scope, project_dir, args.dry_run):
                    failed.append(key)
            elif target in done_dirs:
                print(f"  {target} already handled by another selected harness")
            else:
                done_dirs.add(target)
                install_folders(agent, args.scope, project_dir, names, args.prefix, args.mode, args.dry_run, bool(only))
            continue
        if use_plugin:
            plugins.add(key)
            if uninstall_plugin(agent.plugin, args.scope, project_dir, args.dry_run):
                failed.append(key)
        if target not in done_dirs:
            done_dirs.add(target)
            n = uninstall_skills(agent, args.scope, project_dir, args.dry_run)
            if n or not use_plugin:
                print(f"  -> {'would remove' if args.dry_run else 'removed'} {n} skill dir(s) from {target}")

    code = 1 if failed else 0
    if args.scope == "user" and not args.no_bin and len(failed) < len(agents):
        print("commands:")
        left = holders(plugins, done_dirs) if args.command == "uninstall" and args.dry_run else \
            holders(set(), set()) if args.command == "uninstall" else []
        if left:
            print(f"  kept: {', '.join(left)} still {'has' if len(left) == 1 else 'have'} the skills")
        else:
            code |= commands(bin_dir, args.dry_run)
    if args.command == "install":
        all_notes(args.scope, project_dir)
    if failed:
        print(f"FAILED for: {', '.join(failed)}")
    return code


def install_folders(agent: Agent, scope: str, project_dir: Path, names: list[str], prefix: str, mode: str, dry: bool,
                    chosen: bool) -> None:
    target = target_dir(agent, scope, project_dir)
    n, skipped = install_skills(agent, scope, project_dir, names, prefix, mode, dry, chosen)
    gone = prune_stale(agent, scope, project_dir, prefix, dry)
    print(f"  -> {'would install ' if dry else ''}{n} skill(s) in {target}"
          + (f", {len(skipped)} skipped (not ours: {', '.join(skipped)})" if skipped else "")
          + (f", {gone} stale {'would be ' if dry else ''}removed" if gone else "")
          + ("; start with " + ROUTER if ROUTER not in skipped else "")
          + f"; others as {folder_name('<skill>', prefix)}")


def refresh(args: argparse.Namespace, bin_dir: Path) -> int:
    """`install --installed`: bring every harness that has the skills to this build, with the options it has."""
    asked = select_agents(args) if args.agent else []
    results: dict[str, set[str]] = {}
    dirs: dict[Path, str] = {}
    for key, agent in sorted(AGENTS.items(), key=lambda item: bool(item[1].plugin)):  # a shared folder: not under a plugin's name
        if asked and key not in asked:
            continue
        state = plugin_state(agent.plugin, "user", home()) if agent.plugin else State("absent")
        if key == "claude" and state.kind == "absent" and (found := plugin_state(key, None, home())).kind in ("ok", "off"):
            state = found  # only projects have it: they read this build, too
        base = target_dir(agent, "user", home())
        folders = list(owned_folders(base).values())
        if state.kind != "absent":
            print(f"{key}: {agent.label}")
            results.setdefault(key, set()).add(refresh_plugin(agent.plugin, state, args.dry_run))
        if not folders:
            continue
        if base in dirs:
            results.setdefault(key, set()).add(dirs[base])
            continue
        print(f"{key}: {agent.label}")
        other = next((Path(m["source"]) for m in folders if m.get("source", str(REPO)) != str(REPO)), None)
        dirs[base] = "left" if elsewhere(other) else "ok"
        results.setdefault(key, set()).add(dirs[base])
        if dirs[base] == "left":
            continue
        link = all(m.get("link") for m in folders)
        chosen = all(m.get("chosen") for m in folders)
        names = skill_names(None)
        if link or chosen:
            names = [n for n in names if n in {m["skill"] for m in folders}]
        prefix = "" if link else next(m.get("prefix", PLUGIN) for m in folders if not m.get("link"))
        install_folders(agent, "user", home(), names, prefix, "symlink" if link else "copy", args.dry_run, chosen)
    missing = [key for key in asked if key not in results]
    updated = [key for key, result in results.items() if "ok" in result]
    code = 0
    if missing or not results:
        code = 1
        print(f"NOT updated: {'the skills are not in ' + ', '.join(missing) if missing else 'no harness has the skills'}; "
              "to add them: install --agent <name>")
    for result, text in (("failed", "FAILED for: "), ("left", "NOT updated, see above: ")):
        keys = [key for key, found in results.items() if result in found]
        if keys and (result == "failed" or asked or not updated):  # left alone: an error only when nothing else was meant
            code = 1
            print(text + ", ".join(keys))
    if updated and not args.no_bin:
        if any(command_state(c, bin_dir) != "not installed" for c in COMMANDS):
            print("commands:")
            code |= install_commands(bin_dir, args.dry_run)
    all_notes("user", home())
    return code


def status(agents: list[str], scope: str, project_dir: Path) -> int:
    code = 0
    for key in agents:
        agent = AGENTS[key]
        base = target_dir(agent, scope, project_dir)
        folders = owned_folders(base)
        prefix = next((m.get("prefix", PLUGIN) for m in folders.values() if not m.get("link")), PLUGIN)
        taken = [d.name for n in skill_names(None) if (d := base / folder_name(n, prefix)).exists() and d not in folders]
        parts = [f"{len(folders)} skill dir(s) in {base}" + (f", not ours: {', '.join(taken)}" if folders and taken else "")]
        if agent.plugin:
            state = plugin_state(agent.plugin, scope, project_dir)
            code |= state.kind == "broken"
            parts = (parts if folders else []) + [f"plugin: {state}"]
        print(f"{key:15} {'; '.join(parts)}")
        if agent.plugin:
            notes(key, state, scope, project_dir)
    return int(code)


if __name__ == "__main__":
    sys.exit(main())
