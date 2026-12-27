#!/usr/bin/env python3
"""Tests of building, installing, updating and removing the skills, as a person or an agent does it.

    python3 tests/install_test.py [-v] [name ...]

Each test has a home, a source repository and a clone of its own in a temporary folder; the real home and the real
settings of a harness are never used, and nothing needs a login or a network. The harness commands are stand-ins
(tests/fixtures/fake_harness.py). InstallMdTest runs the command blocks of INSTALL.md word for word, with the stand-ins
and, when it is on this machine, with the real command of each harness. Standard library only.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
FAKE = ROOT / "tests" / "fixtures" / "fake_harness.py"
URL = "https://github.com/kimnt93/swe-skills.git"
TOOLS = ("claude", "codex", "omp")
MOVED = ("PLUGIN_", "SWE_", "CLAUDE", "CODEX", "PI_", "OMP_", "XDG_", "GIT_", "BIN_DIR", "MAKE", "MFLAGS")
STAND_IN = '''#!/usr/bin/env python3
import pathlib, sys
print(pathlib.Path(__file__).resolve().parent.name, *sys.argv[1:], sep="|")
sys.exit(3)
'''
PLUGIN_DIR = {"claude": ".claude", "codex": ".codex", "omp": ".omp"}


def tree(folder: Path, skip: tuple[str, ...] = ()) -> dict[str, str]:
    found = {}
    for path in sorted(folder.rglob("*")):
        name = path.relative_to(folder).as_posix()
        if name.startswith(skip) if skip else False:
            continue
        if path.is_symlink():
            found[name] = "link " + os.readlink(path)
        elif path.is_file():
            found[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return found


@unittest.skipIf(os.name == "nt", "bash and POSIX file names; tests/build_slot_test.py covers the commands on Windows")
class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.shared = Path(tempfile.mkdtemp(prefix="install-test-"))
        cls.addClassCleanup(shutil.rmtree, cls.shared, True)
        origin = cls.shared / "origin"
        listed = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "-co", "--exclude-standard"], check=True,
                                capture_output=True, text=True).stdout
        for name in filter(None, listed.split("\0")):
            if (ROOT / name).is_file():
                (origin / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / name, origin / name)
        (origin / "src/skills/github/scripts/work.py").write_text(STAND_IN)
        cls.git(origin, "init", "-q", "-b", "main")
        cls.git(origin, "add", "-A")
        cls.git(origin, "commit", "-q", "-m", "first")

    @staticmethod
    def git(folder: Path, *args: str) -> str:
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_AUTHOR_NAME="Test", GIT_COMMITTER_NAME="Test",
                   GIT_AUTHOR_EMAIL="test@agents.invalid", GIT_COMMITTER_EMAIL="test@agents.invalid")
        return subprocess.run(["git", "-C", str(folder), *args], env=env, check=True, capture_output=True, text=True).stdout

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(dir=self.shared)).resolve()
        self.home, self.origin = self.tmp / "home", self.tmp / "origin"
        self.home.mkdir()
        self.bin, self.fakes = self.home / ".local" / "bin", self.tmp / "fakes"
        self.fakes.mkdir()
        # a clone of a local folder makes hard links, and with Apple's git it then ends with "unable to read tree"
        self.git(self.shared, "clone", "-q", "--no-hardlinks", str(self.shared / "origin"), str(self.origin))
        (self.home / ".gitconfig").write_text(f'[url "{self.origin}"]\n\tinsteadOf = {URL}\n')
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(MOVED)}
        system = [str(Path(shutil.which(c)).parent) for c in ("git", "bash")]
        python = self.tmp / "python"
        python.mkdir()
        (python / "python3").symlink_to(sys.executable)
        self.env.update(HOME=str(self.home), PATH=os.pathsep.join([str(self.fakes), str(python), *system]),
                        DISABLE_AUTOUPDATER="1", PYTHONDONTWRITEBYTECODE="1")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    # --- helpers

    def fake(self, *tools: str) -> None:
        for tool in tools:
            (self.fakes / tool).write_text(f"#!{sys.executable}\n" + FAKE.read_text().split("\n", 1)[1])
            (self.fakes / tool).chmod(0o755)
            (self.home / PLUGIN_DIR[tool]).mkdir(exist_ok=True)

    def clone(self, where: str = ".local/share/swe-skills") -> Path:
        self.source = self.home / where
        self.git(self.tmp, "clone", "-q", "--no-hardlinks", str(self.origin), str(self.source))
        self.ok([sys.executable, "scripts/build.py"], cwd=self.source)
        return self.source

    def call(self, command: list[str], cwd: Path | None = None, **env: str) -> subprocess.CompletedProcess:
        return subprocess.run(command, cwd=cwd or self.home, env={**self.env, **env}, text=True, timeout=120,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def ok(self, command: list[str], cwd: Path | None = None, code: int = 0, **env: str) -> str:
        result = self.call(command, cwd, **env)
        self.assertEqual(result.returncode, code, f"{command}\n{result.stdout}")
        return result.stdout

    def installer(self, *args: str, code: int = 0, source: Path | None = None) -> str:
        return self.ok([sys.executable, str((source or self.source) / "dist/swe/scripts/install.py"), *args], code=code)

    def update(self, *args: str, code: int = 0) -> str:
        return self.ok([sys.executable, str(self.source / "cli/bin/main"), "update", *args], code=code)

    def publish(self, change=lambda origin: None) -> str:
        """A new commit in the source repository: a changed skill, a new one, a dropped one."""
        skills = self.origin / "src/skills"
        with (skills / "tdd/SKILL.md").open("a") as text:
            text.write("\nNews.\n")
        shutil.copytree(skills / "deslop", skills / "fresh")
        (skills / "fresh/SKILL.md").write_text((skills / "deslop/SKILL.md").read_text().replace("name: deslop", "name: fresh"))
        shutil.rmtree(skills / "ketchup")
        change(self.origin)
        self.git(self.origin, "add", "-A")
        self.git(self.origin, "commit", "-q", "-m", "second")
        return self.git(self.origin, "rev-parse", "--short", "HEAD").strip()

    def own_skill(self, folder: Path) -> Path:
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text(f"---\nname: {folder.name}\ndescription: My own notes.\n---\nSort log.txt.\n")
        return folder

    def codex_cache(self) -> Path:
        [version] = (self.home / ".codex/plugins/cache/swe-skills/swe").iterdir()
        return version

    def claude_copy(self) -> Path:
        [version] = (self.home / ".claude/plugins/cache/swe-skills/swe").iterdir()
        return version

    def commands(self) -> list[str]:
        return sorted(p.name for p in self.bin.iterdir()) if self.bin.is_dir() else []


class BuildTest(Case):
    def test_a_failed_build_leaves_the_working_one(self) -> None:
        source = self.clone()
        before = tree(source / "dist")
        skill = source / "src/skills/tdd/SKILL.md"
        text = skill.read_text()
        for broken, said in ((text + "\n@SKILL_INDEX@\n", "placeholders left"),
                             (re.sub(r"(?m)^  summary:.*\n", "", text), "no metadata.summary"),
                             (re.sub(r"(?m)^  group:.*$", "  group: nope", text), "metadata.group")):
            skill.write_text(broken)
            self.assertIn(said, self.ok([sys.executable, "scripts/build.py"], cwd=source, code=1))
            self.assertEqual(tree(source / "dist"), before, "the old build changed, or a temporary folder is left")
        skill.write_text(text + "\nNews.\n")
        self.ok([sys.executable, "scripts/build.py"], cwd=source)
        self.assertIn("News.", (source / "dist/swe/skills/tdd/SKILL.md").read_text())
        self.assertEqual([p.name for p in (source / "dist").iterdir()], ["swe"])

    def module(self):
        spec = importlib.util.spec_from_file_location("build_under_test", ROOT / "scripts" / "build.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def folders(self) -> tuple[Path, Path]:
        new, old = self.tmp / "work" / "swe", self.tmp / "dist"
        for folder, text in ((new, "new"), (old, "old")):
            folder.mkdir(parents=True)
            (folder / "build.json").write_text(text)
        return new, old

    def test_there_is_no_moment_without_a_complete_build(self) -> None:
        build = self.module()
        new, old = self.folders()
        if not build.exchange(new, old):
            self.skipTest("this file system cannot swap two folders in one step")
        self.assertEqual((old / "build.json").read_text(), "new")
        missing, stop = [], threading.Event()

        def watch() -> None:
            while not stop.is_set():
                if not os.path.exists(old / "build.json"):
                    missing.append(1)

        watcher = threading.Thread(target=watch)
        watcher.start()
        try:
            for _ in range(3000):
                build.swap_in(new, old)
                shutil.rmtree(new.with_name("swe.old"), ignore_errors=True)
                new.mkdir(exist_ok=True)
        finally:
            stop.set()
            watcher.join()
        self.assertEqual(missing, [])

    def test_without_that_step_a_failed_swap_puts_the_old_build_back(self) -> None:
        build = self.module()
        new, old = self.folders()
        with mock.patch.object(build, "exchange", return_value=False):
            build.swap_in(new, old)
            self.assertEqual((old / "build.json").read_text(), "new")
            with self.assertRaises(OSError):
                build.swap_in(self.tmp / "work" / "missing", old)
        self.assertEqual((old / "build.json").read_text(), "new")


class FolderTest(Case):
    def test_what_the_person_wrote_stays(self) -> None:
        self.clone()
        skills = self.home / ".config/opencode/skills"
        own = self.own_skill(skills / "swe-tdd")
        elsewhere = self.own_skill(self.home / "notes/ts-code")
        (skills / "swe-ts-code").symlink_to(elsewhere)
        before = tree(skills)
        out = self.installer("install", "--agent", "opencode")
        self.assertIn(f"skip {own}: exists", out)
        self.assertIn("2 skipped (not ours: swe-tdd, swe-ts-code)", out)
        shutil.copytree(skills / "swe-deslop", skills / "my-deslop")  # a copy to work on: the marker comes along
        before.update({f"my-deslop/{k}": v for k, v in tree(skills / "my-deslop").items()})
        self.assertIn("not ours: swe-tdd, swe-ts-code", self.installer("status", "--agent", "opencode"))
        self.installer("install", "--agent", "opencode")
        self.installer("uninstall", "--agent", "opencode")
        self.assertEqual(tree(skills), before)
        self.assertTrue((elsewhere / "SKILL.md").is_file())

    def test_another_program_with_the_same_name_is_no_harness(self) -> None:
        self.clone()
        for name in ("goose", "forge", "zed", "bob", "cmd"):
            (self.fakes / name).write_text("#!/bin/sh\n")
            (self.fakes / name).chmod(0o755)
        self.assertIn("no harness detected", self.installer("install", code=1))
        self.assertEqual(self.commands(), [], "nothing was installed, so no command either")
        (self.home / ".config/goose").mkdir(parents=True)
        self.assertIn("goose: Goose", self.installer("install", "--dry-run"))

    def test_a_dry_run_changes_nothing_and_does_not_speak_as_if_it_had(self) -> None:
        self.fake("claude", "omp")
        self.clone()
        agents = ("--agent", "claude,omp,opencode")
        for command in ("install", "uninstall"):
            before = tree(self.home)
            out = self.installer(command, *agents, "--dry-run")
            self.assertEqual(tree(self.home), before)
            self.assertNotRegex(out, r"-> (installed|removed|enabled|\d)")
            self.assertRegex(out, rf"-> would {'install 68' if command == 'install' else 'remove [1-9]'}".replace(
                "68", str(len(list((self.source / "dist/swe/skills").iterdir())))))
            self.installer("install", *agents)


class CommandTest(Case):
    def test_the_commands_stay_until_no_harness_has_the_skills(self) -> None:
        self.fake("claude")
        self.clone()
        self.installer("install", "--agent", "claude,opencode,hermes")
        self.assertEqual(self.commands(), ["swe-build-slot", "swe-logic-gate", "swe-work"])
        self.assertIn("kept: opencode, hermes still have", self.installer("uninstall", "--agent", "claude"))
        self.assertIn("kept: hermes still has", self.installer("uninstall", "--agent", "opencode", "--dry-run"))
        self.installer("uninstall", "--agent", "opencode")
        self.assertIn("would remove the command swe-work", self.installer("uninstall", "--agent", "hermes", "--dry-run"))
        self.assertEqual(self.commands(), ["swe-build-slot", "swe-logic-gate", "swe-work"])
        self.installer("uninstall", "--agent", "hermes")
        self.assertEqual(self.commands(), [])

    def test_work_runs_the_script_of_this_build(self) -> None:
        self.clone()
        work = [str(self.bin / "swe-work")]
        self.installer("install", "--bin-only")
        self.assertEqual(self.ok([*work, "start", "a b", "--dry-run"], cwd=self.tmp, code=3), "scripts|start|a b|--dry-run\n")
        self.assertRegex(self.installer("status", "--bin-only"), r"swe-work +installed in")
        self.source.rename(self.tmp / "moved")
        said = self.ok(work, code=2)
        self.assertRegex(said, r"^swe-work: .*work\.py is gone: the source folder was moved or deleted; install the skills again\n$")
        moved = self.tmp / "moved"
        self.assertIn("installed, but not from this build", self.installer("status", "--bin-only", source=moved))
        self.installer("install", "--bin-only", source=moved)
        self.ok(work, code=3)

    def test_the_logic_gate_is_a_command(self) -> None:
        """What it does behind this name, here and on another computer: tests/logic_there_test.py."""
        self.clone()
        self.installer("install", "--bin-only")
        gate, project = str(self.bin / "swe-logic-gate"), self.source / "src/skills/logic-proof/assets/example"
        self.assertEqual(self.ok([gate, "check"], cwd=project), "logic.json: usable\n")
        self.assertIn("swe-logic-gate run --full --there ", " ".join(self.ok([gate, "--help"], cwd=self.tmp).split(" " * 2)))
        self.source.rename(self.tmp / "moved")
        self.assertRegex(self.ok([gate, "check"], code=2), r"^swe-logic-gate: .*logic_gate\.py is gone: the source folder was moved")

    def test_a_build_without_the_script_gets_no_command(self) -> None:
        self.clone()
        (self.source / "dist/swe/skills/github/scripts/work.py").unlink()
        self.assertNotIn("swe-work", self.installer("install", "--bin-only"))
        self.assertEqual(self.commands(), ["swe-build-slot", "swe-logic-gate"])
        self.assertNotIn("swe-work", self.installer("status", "--bin-only"))

    def test_a_file_of_the_person_stays_and_the_other_command_comes(self) -> None:
        self.clone()
        self.bin.mkdir(parents=True)
        (self.bin / "swe-work").write_text("mine\n")
        self.assertIn("swe-work: NOT installed", self.installer("install", "--bin-only", code=1))
        self.assertEqual(self.commands(), ["swe-build-slot", "swe-logic-gate", "swe-work"])
        self.assertIn("kept", self.installer("uninstall", "--bin-only"))
        self.assertEqual((self.bin / "swe-work").read_text(), "mine\n")

    def test_no_bin(self) -> None:
        self.clone()
        self.installer("install", "--agent", "opencode", "--no-bin")
        self.update("--no-pull")
        self.assertEqual(self.commands(), [], "an update brings no command that the person left out")


class PluginTest(Case):
    def test_project_scope_is_the_project(self) -> None:
        self.fake(*TOOLS)
        self.clone()
        project = self.tmp / "app"
        project.mkdir()
        scope = ("--scope", "project", "--project-dir", str(project))
        before = tree(self.source)
        self.installer("install", "--agent", "claude", *scope)
        self.assertIn("swe@swe-skills", (project / ".claude/settings.json").read_text())
        self.assertEqual(tree(self.source), before)
        self.assertIn("plugin: installed", self.installer("status", "--agent", "claude", *scope))
        self.assertIn("plugin: not installed", self.installer("status", "--agent", "claude"))
        out = self.installer("install", "--agent", "codex", *scope, code=1)
        self.assertIn("not for a project", out)
        self.assertFalse((self.home / ".codex/config.toml").exists())
        self.installer("install", "--agent", "codex")
        self.installer("uninstall", "--agent", "codex", *scope)
        self.assertIn("plugin: installed", self.installer("status", "--agent", "codex"), "the user's plugin went with the project's")
        self.installer("uninstall", "--agent", "claude", *scope)
        self.assertNotIn("swe@swe-skills", (project / ".claude/settings.json").read_text())
        self.assertIn("no such project folder", self.installer("install", "--agent", "claude", "--scope", "project",
                                                               "--project-dir", str(self.tmp / "none"), code=1))

    def test_status_passes_on_what_the_harness_says(self) -> None:
        self.fake(*TOOLS)
        self.clone()
        self.installer("install", "--agent", ",".join(TOOLS))
        moved = self.tmp / "moved"
        self.source.rename(moved)
        out = self.installer("status", "--agent", ",".join(TOOLS), source=moved, code=1)
        self.assertRegex(out, r"claude .*plugin: BROKEN: .*cache-miss.*, from ")
        self.assertRegex(out, r"codex .*plugin: BROKEN: .*supported manifest.*, from ")
        self.assertRegex(out, r"omp .*plugin: installed, from ")
        out = self.installer("install", "--agent", ",".join(TOOLS), source=moved)
        self.assertEqual(out.count("from now on it is installed from " + str(moved)), 3)
        self.assertEqual(self.installer("status", "--agent", ",".join(TOOLS), source=moved).count("plugin: installed\n"), 3)

    def test_codex_with_a_lost_marketplace_of_another_plugin(self) -> None:
        self.fake("codex")
        self.clone()
        other = self.tmp / "gone"
        (other / ".claude-plugin").mkdir(parents=True)
        (other / ".claude-plugin/marketplace.json").write_text('{"name": "gone-skills"}')
        self.ok([str(self.fakes / "codex"), "plugin", "marketplace", "add", str(other)])
        shutil.rmtree(other)
        why = rf"repair this: Error: failed to load .*`gone-skills` at {re.escape(str(other))}: .*supported manifest\n"
        for out in (self.installer("install", "--agent", "codex"), self.update("--no-pull")):
            self.assertRegex(out, r"-> installed, \d+ skills")
            self.assertRegex(out, why)
        self.assertRegex(self.installer("status", "--agent", "codex"), r"plugin: installed\n.*" + why)
        self.ok([str(self.fakes / "codex"), "switch-off"])
        self.assertIn("left as it is: it is switched off", self.update("--no-pull", code=1))
        self.assertIn("plugin: installed, but switched off\n", self.installer("status", "--agent", "codex"))
        self.installer("install", "--agent", "codex")
        shutil.rmtree(self.codex_cache() / "skills/tdd")  # not every skill of this build
        self.assertRegex(self.installer("status", "--agent", "codex", code=1), r"plugin: BROKEN: Error: failed to load .*gone-skills")

    def test_every_skill_twice_is_said_and_left(self) -> None:
        self.fake("codex")
        self.clone()
        end = "to end it: codex plugin remove swe@swe-skills (the copies stay: other harnesses read that folder)\n"
        self.assertNotIn("twice", self.installer("install", "--agent", "codex"))
        copies = self.home / ".agents/skills"
        for out in (self.installer("install", "--agent", "pi"), self.update("--no-pull"), self.installer("status", "--agent", "codex")):
            self.assertEqual(out.count(f"note: codex lists every skill twice, from the plugin and from the copies in {copies}; {end}"), 1)
        self.ok([str(self.fakes / "codex"), "plugin", "remove", "swe@swe-skills"])
        self.assertNotIn("twice", self.update("--no-pull"))
        self.assertTrue((copies / "swe-tdd").is_dir())

    def test_a_harness_that_refuses_is_reported(self) -> None:
        self.fake(*TOOLS)
        self.clone()
        for tool in TOOLS:
            (self.home / PLUGIN_DIR[tool] / "refuse").write_text("install add\n")
        out = self.installer("install", "--agent", ",".join(TOOLS), code=1)
        self.assertIn("FAILED for: claude, codex, omp", out)
        self.assertEqual(self.commands(), [])
        for tool in TOOLS:
            (self.home / PLUGIN_DIR[tool] / "refuse").unlink()
        self.installer("install", "--agent", ",".join(TOOLS))
        for tool in TOOLS:
            (self.home / PLUGIN_DIR[tool] / "refuse").write_text("uninstall remove\n")
        self.assertIn("NOT removed", self.installer("uninstall", "--agent", ",".join(TOOLS), code=1))
        self.assertEqual(self.commands(), ["swe-build-slot", "swe-logic-gate", "swe-work"])


class UpdateTest(Case):
    def test_only_the_harnesses_that_have_it_the_way_they_have_it(self) -> None:
        self.fake(*TOOLS)
        self.clone()
        (self.home / ".config/opencode").mkdir(parents=True)  # found on the machine, never asked for
        self.installer("install", "--agent", "claude")
        self.installer("install", "--agent", "hermes", "--prefix", "acme")
        self.installer("install", "--agent", "roo", "--skill", "tdd,ketchup,deslop")
        self.installer("install", "--dir", str(self.home / "other"))
        old = self.git(self.source, "rev-parse", "--short", "HEAD").strip()
        new = self.publish()
        self.assertIn("would run pull", self.update("--dry-run"))
        self.assertEqual(self.git(self.source, "rev-parse", "--short", "HEAD").strip(), old)
        out = self.update()
        self.assertIn(f"swe is up to date: {old} -> {new}", out)
        self.assertIn("second", out)
        self.assertEqual(sorted(p.name for p in (self.home / ".codex").iterdir()), [])
        self.assertEqual(sorted(p.name for p in (self.home / ".omp").iterdir()), [])
        self.assertEqual(sorted(p.name for p in (self.home / ".config/opencode").iterdir()), [])
        hermes = self.home / ".hermes/skills/swe"
        self.assertIn("News.", (hermes / "acme-tdd/SKILL.md").read_text())
        self.assertTrue((hermes / "acme-fresh").is_dir())
        self.assertFalse((hermes / "acme-ketchup").exists())
        self.assertEqual(sorted(p.name for p in (self.home / ".roo/skills").iterdir()), ["swe-deslop", "swe-tdd"])
        self.assertFalse((self.home / "other/swe-fresh").exists())
        self.update("--dir", str(self.home / "other"))
        self.assertTrue((self.home / "other/swe-fresh").is_dir())
        self.assertFalse((self.bin / "swe-cli").exists(), "an update links no command")
        self.assertIn("NOT updated: the skills are not in codex", self.update("codex", code=1))
        self.assertEqual(sorted(p.name for p in (self.home / ".codex").iterdir()), [])

    def test_it_stops_at_the_step_that_fails(self) -> None:
        self.fake("codex")
        self.clone()
        self.installer("install", "--agent", "codex")
        copy = self.codex_cache() / "skills/tdd/SKILL.md"
        old = self.git(self.source, "rev-parse", "--short", "HEAD").strip()
        built = tree(self.source / "dist")

        def check(step: str, back: bool) -> None:
            out = self.update(code=1)
            self.assertIn(f"update: FAILED at the step {step}", out)
            self.assertNotIn("is up to date", out)
            self.assertEqual(f"reset --keep {old}" in out, back, out)
            self.assertNotIn("News.", copy.read_text())

        self.git(self.origin, "checkout", "-q", "-b", "away")
        self.git(self.origin, "branch", "-D", "main")
        check("pull", back=False)
        self.git(self.origin, "checkout", "-q", "-b", "main")
        skill = self.origin / "src/skills/deslop/SKILL.md"
        good = skill.read_text()
        self.publish(lambda origin: skill.write_text(good + "\n@SKILL_INDEX@\n"))
        check("build", back=True)
        self.assertEqual(tree(self.source / "dist"), built, "a failed build took the working one away")
        skill.write_text(good)
        self.git(self.origin, "commit", "-qam", "third")
        (self.home / ".codex/refuse").write_text("add\n")
        old = self.git(self.source, "rev-parse", "--short", "HEAD").strip()
        check("install", back=True)
        (self.home / ".codex/refuse").write_text("--json\n")  # a version that has no --json
        self.assertIn("is up to date", self.update())
        self.assertIn("News.", copy.read_text())

    def test_switched_off_or_from_another_folder_stays_so(self) -> None:
        self.fake(*TOOLS)
        other = self.clone("other")
        self.installer("install", "--agent", "omp,opencode")
        self.clone()
        self.installer("install", "--agent", "claude,codex")
        for tool in ("claude", "codex"):
            self.ok([str(self.fakes / tool), "switch-off"])
        before = tree(self.home, (".local/share",))
        out = self.update("--no-pull")
        self.assertEqual(out.count("left as it is: it is switched off"), 1)
        self.assertEqual(out.count("it is switched off and stays so"), 1)
        self.assertEqual(out.count(f"left as it is: it is installed from {other / 'dist/swe'}"), 2)
        self.assertEqual({k: v for k, v in tree(self.home, (".local/share",)).items() if not re.search("bin/swe-(work|logic-gate)", k)},
                         {k: v for k, v in before.items() if not re.search("bin/swe-(work|logic-gate)", k)})
        for name in ("codex", "omp", "opencode"):
            self.assertIn(f"NOT updated, see above: {name}", self.update(name, "--no-pull", code=1))
        self.installer("install", "--agent", "codex")
        self.assertIn("plugin: installed\n", self.installer("status", "--agent", "codex"))

    def test_a_plugin_from_a_repository_is_not_ours(self) -> None:
        self.fake("claude")
        self.clone()
        self.installer("install", "--agent", "claude,opencode")
        known = self.home / ".claude/plugins/known_marketplaces.json"
        known.write_text(json.dumps({"swe-skills": {"source": {"source": "github", "repo": "acme/swe-plugin"}}}))
        self.assertIn("left as it is: it is installed from acme/swe-plugin", self.update("--no-pull"))
        self.assertIn("acme/swe-plugin", known.read_text())

    def test_nothing_to_pull_and_nothing_installed_are_no_success(self) -> None:
        source = self.clone()
        self.assertIn("NOT updated: no harness has the skills", self.update(code=1))
        shutil.rmtree(source / ".git")
        self.assertIn("not a git checkout", self.update(code=1))


class CopyTest(Case):
    """Claude Code reads the build where it lies and never renews its copy of it, but agents look for the skills there."""

    def setUp(self) -> None:
        super().setUp()
        self.fake("claude")
        self.clone()
        self.installer("install", "--agent", "claude")
        self.copy, self.build = self.claude_copy(), self.source / "dist/swe"
        self.list = self.home / ".claude/plugins/installed_plugins.json"

    def entries(self, *paths: Path) -> None:
        """The list of Claude Code with one entry for each path, as projects have them."""
        data = json.loads(self.list.read_text())
        [entry] = data["plugins"]["swe@swe-skills"]
        data["plugins"]["swe@swe-skills"] = [{**entry, "installPath": str(path)} for path in paths]
        self.list.write_text(json.dumps(data, indent=2))
        store = self.home / ".claude/fake.json"  # from which the stand-in writes the list again
        store.write_text(json.dumps({**json.loads(store.read_text()), "plugins": data["plugins"]["swe@swe-skills"]}))

    def outdated(self, copy: Path) -> Path:
        """A copy of an older build: a skill that is gone since, one that is not there yet, and one with another text."""
        if not copy.exists():
            shutil.copytree(self.build, copy)
        (copy / "skills/tdd/SKILL.md").write_text("old\n")
        shutil.rmtree(copy / "skills/build-slot")
        shutil.copytree(copy / "skills/deslop", copy / "skills/gone")
        (copy / "agents/gone.md").write_text("old\n")
        (copy / "old-page.md").write_text("old\n")
        return copy

    def renewed(self, out: str, *copies: Path) -> None:
        said = re.findall(r"-> renewed the copy that Claude Code keeps in (.*)", out)
        self.assertEqual(sorted(said), sorted(map(str, copies)), out)
        for copy in copies:
            self.assertEqual(tree(copy), tree(self.build))

    def test_an_update_and_an_install_renew_the_copy(self) -> None:
        self.outdated(self.copy)
        self.publish()
        self.renewed(self.update(), self.copy)
        self.assertIn("News.", (self.copy / "skills/tdd/SKILL.md").read_text())
        self.renewed(self.update("--no-pull"))
        other = self.outdated(self.copy.with_name("1.0.0"))  # the harness renews its own at an install, and not this one
        self.entries(self.copy, other)
        self.renewed(self.installer("install", "--agent", "claude"), other)

    def test_only_the_files_change_that_differ_and_each_in_one_step(self) -> None:
        same, other = self.copy / "skills/deslop/SKILL.md", self.copy / "skills/tdd/SKILL.md"
        self.outdated(self.copy)
        script = self.copy / "skills/build-slot/scripts/swe-build-slot.py"
        before = same.stat().st_ino, same.stat().st_mtime_ns
        with other.open() as reader:  # an agent that reads it just now
            self.renewed(self.update("--no-pull"), self.copy)
            self.assertEqual(reader.read(), "old\n")
        self.assertEqual((same.stat().st_ino, same.stat().st_mtime_ns), before)
        (self.build / script.relative_to(self.copy)).chmod(0o755)
        script.chmod(0o644)
        self.installer("install", "--installed", "--agent", "claude")
        self.assertTrue(os.access(script, os.X_OK))

    def test_the_new_files_are_there_before_the_old_ones_go(self) -> None:
        self.outdated(self.copy)
        (self.copy / "agents").chmod(0o500)  # its gone.md cannot be removed, and it comes first
        self.addCleanup((self.copy / "agents").chmod, 0o700)
        if os.access(self.copy / "agents", os.W_OK):
            self.skipTest("root may write everywhere")
        self.assertIn("is NOT renewed", self.update("--no-pull"))
        self.assertTrue((self.copy / "skills/build-slot/SKILL.md").is_file())

    def test_what_the_harness_and_python_put_there_stays(self) -> None:
        self.outdated(self.copy)
        (self.copy / ".in_use").mkdir()
        (self.copy / ".in_use/4711").write_text("{}")
        (self.copy / ".orphaned_at").write_text("1")
        (self.copy / ".build.json.1.swe-new").write_text("half")  # of an update that was ended
        (self.copy / "skills/tdd/.old.md").write_text("old\n")
        python = self.copy / "skills/github/scripts/__pycache__"
        python.mkdir()
        (python / "calls.pyc").write_text("x")
        gone = self.copy / "skills/gone/scripts/__pycache__"
        gone.mkdir(parents=True)
        (gone / "x.pyc").write_text("x")
        self.assertIn("-> renewed", self.update("--no-pull"))
        self.assertEqual(set(tree(self.copy)) - set(tree(self.build)),
                         {".in_use/4711", ".orphaned_at", "skills/github/scripts/__pycache__/calls.pyc"})
        self.assertFalse((self.copy / "skills/gone").exists())
        self.renewed(self.update("--no-pull"))

    def test_nothing_is_written_through_a_link(self) -> None:
        notes = self.own_skill(self.home / "notes/tdd")
        (notes / "references").mkdir()
        (notes / "references/mine.md").write_text("mine\n")
        shutil.copy2(self.copy / "agents/worker.md", notes / "worker.md")
        before = tree(self.home / "notes")
        shutil.rmtree(self.copy / "skills")
        (self.copy / "skills").symlink_to(self.home / "notes")  # a folder of the build
        (self.copy / "agents/worker.md").unlink()
        (self.copy / "agents/worker.md").symlink_to(notes / "worker.md")  # a file of the build, with the same text
        (self.copy / "LICENSE").unlink()
        (self.copy / "LICENSE").mkdir()
        self.renewed(self.update("--no-pull"), self.copy)
        self.assertEqual(tree(self.home / "notes"), before)

    def test_only_a_copy_of_ours_in_the_cache_of_the_harness(self) -> None:
        cache = self.home / ".claude/plugins/cache"
        far = self.outdated(self.home / "work/swe")
        linked = cache / "swe-skills/swe/0.9.0"
        linked.symlink_to(far)
        parent = cache / "linked"
        parent.symlink_to(far.parent)
        foreign = self.outdated(cache / "other/tool/1.0.0")
        (foreign / "build.json").write_text('{"name": "tool"}')
        unnamed = self.outdated(cache / "other/tool/2.0.0")
        (unnamed / "build.json").unlink()
        not_listed = self.outdated(cache / "swe-skills/swe/0.8.0")
        self.entries(far, linked, parent / "swe", foreign, unnamed, cache / "../../../work/swe", cache / "nowhere")
        before = tree(self.home, (".local",))
        self.renewed(self.update("--no-pull"))
        self.assertEqual(tree(self.home, (".local",)), before)
        self.assertTrue((not_listed / "skills/gone").is_dir())

    def test_many_entries_with_one_copy_and_the_files_of_the_harness_stay(self) -> None:
        self.ok([str(self.fakes / "claude"), "switch-off"])
        self.outdated(self.copy)
        self.entries(*[self.copy] * 16)
        files = [p for p in (self.home / ".claude").rglob("*.json") if self.copy not in p.parents]
        self.assertIn(self.list, files)
        self.assertIn(self.home / ".claude/settings.json", files)
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in files}
        self.assertEqual(self.installer("install", "--installed", "--dry-run").count("would renew"), 1)
        out = self.update("--no-pull")
        self.renewed(out, self.copy)
        self.assertIn("it is switched off and stays so", out)
        self.assertEqual({p: (p.read_bytes(), p.stat().st_mtime_ns) for p in files}, before)

    def test_a_plugin_that_only_projects_have(self) -> None:
        project = self.tmp / "app"
        project.mkdir()
        self.installer("uninstall", "--agent", "claude")
        self.installer("install", "--agent", "claude", "--scope", "project", "--project-dir", str(project))
        self.outdated(self.copy)
        out = self.update("--no-pull")
        self.renewed(out, self.copy)
        self.assertIn("is up to date", out)
        self.assertNotIn('"user"', self.list.read_text(), "the update installed it for the user")

    def test_a_dry_run_says_it_and_changes_nothing(self) -> None:
        self.outdated(self.copy)
        before = tree(self.home)
        for command in (("install", "--installed"), ("install", "--agent", "claude")):
            self.assertIn(f"-> would renew the copy that Claude Code keeps in {self.copy}\n", self.installer(*command, "--dry-run"))
            self.assertEqual(tree(self.home), before)
        self.update("--no-pull")
        self.assertNotIn("would renew", self.installer("install", "--installed", "--dry-run"))

    def test_a_copy_that_cannot_be_written_is_named_and_no_failure(self) -> None:
        other = self.outdated(self.copy.with_name("1.0.0"))
        self.outdated(self.copy)
        self.entries(self.copy, other)
        (self.copy / "skills/tdd").chmod(0o500)
        self.addCleanup((self.copy / "skills/tdd").chmod, 0o700)
        if os.access(self.copy / "skills/tdd", os.W_OK):
            self.skipTest("root may write everywhere")
        out = self.update("--no-pull")
        self.assertRegex(out, rf"note: the copy that Claude Code keeps in {re.escape(str(self.copy))} is NOT renewed: .*Permission denied")
        self.assertIn("is up to date", out)
        self.renewed(out, other)

    def test_a_copy_of_another_folder_is_left(self) -> None:
        self.outdated(self.copy)
        before = tree(self.copy)
        self.clone("second")
        self.renewed(self.update("--no-pull", code=1))
        self.assertEqual(tree(self.copy), before)

    def test_a_list_that_cannot_be_read_stops_nothing(self) -> None:
        for text in ("", "[]", '{"plugins": {"swe@swe-skills": {"scope": "user"}}}', '{"plugins": {"swe@swe-skills": [{}, 3]}}'):
            self.list.write_text(text)
            self.assertIn("is up to date", self.update("--no-pull"))


class InstallMdTest(Case):
    """An agent follows INSTALL.md: install, update after a new commit, uninstall, in a home with things of the person."""

    def blocks(self, heading: str) -> list[str]:
        text = (ROOT / "INSTALL.md").read_text(encoding="utf-8")
        part = re.search(rf"^## {heading}\n(.*?)(?=^## |\Z)", text, re.M | re.S).group(1)
        return re.findall(r"^```bash\n(.*?)^```$", part, re.M | re.S)

    def follow(self, block: str, name: str) -> str:
        project = self.home / "project"
        project.mkdir(exist_ok=True)
        return self.ok(["bash", "-euo", "pipefail", "-c", block.replace("<name>", name)], cwd=project)

    def walk(self, name: str) -> None:
        plugin = PLUGIN_DIR.get(name)
        skills = {"opencode": self.home / ".config/opencode/skills", "claude": self.home / ".claude/skills",
                  "codex": self.home / ".agents/skills", "omp": self.home / ".omp/agent/skills"}[name]
        own = self.own_skill(skills / "swe-tdd")
        settings = {"claude": (".claude/settings.json", '{\n  "theme": "dark"\n}\n'),
                    "codex": (".codex/config.toml", '# my notes\nmodel_reasoning_effort = "low"\n'),
                    "omp": (".omp/agent/notes.md", "mine\n"),
                    "opencode": (".config/opencode/opencode.json", '{"theme": "system"}\n')}[name]
        computers = {".config/swe/config.json": '{"agent_table": "", "computers": "computers.json"}\n',
                     ".config/swe/computers.json": '{"computers": []}\n'}
        for file, text in (settings, (".bashrc", "export EDITOR=vi\n"), *computers.items()):
            (self.home / file).parent.mkdir(parents=True, exist_ok=True)
            (self.home / file).write_text(text)
        source = self.home / ".local/share/swe-skills"

        look, install = self.blocks("Install")
        self.follow(look, name)
        self.assertEqual(self.commands(), [], "the dry run wrote something")
        out = self.follow(install, name)
        count = len(list((source / "dist/swe/skills").iterdir()))
        self.assertIn("plugin: installed\n" if plugin else f"{count - 1} skill dir(s)", out)
        self.assertEqual(self.commands(), ["swe-build-slot", "swe-logic-gate", "swe-work"])

        new = self.publish()
        [update] = self.blocks("Update")
        out = self.follow(update, name)
        self.assertRegex(out, rf"swe is up to date: \w+ -> {new}")
        self.assertEqual({file: (self.home / file).read_text() for file in computers}, computers, "an update changed the list")
        loaded = {"claude": source / "dist/swe/skills", "opencode": skills}.get(name, self.home / str(plugin) / "plugins")
        read = [p.read_text() for p in loaded.rglob("SKILL.md") if p.parent.name in ("tdd", "swe-tdd") and p.parent != own]
        self.assertTrue(all("News." in text for text in read) if plugin else not read, "the update is not there")
        self.assertTrue([p for p in loaded.rglob("SKILL.md") if p.parent.name in ("fresh", "swe-fresh")])
        if name == "claude":
            self.assertEqual(tree(self.claude_copy()), tree(source / "dist/swe"), "Claude Code keeps an old copy")

        uninstall, last = self.blocks("Uninstall")
        out = self.follow(uninstall, name)
        self.assertIn("plugin: not installed" if plugin else " 0 skill dir(s)", out)
        self.assertEqual(self.commands(), [])
        self.assertEqual(self.git(source, "status", "--short"), "")
        self.follow(last, name)
        self.assertFalse(source.exists())
        self.assertEqual(sorted(p.name for p in skills.iterdir()), ["swe-tdd"])
        self.assertIn("My own notes.", (own / "SKILL.md").read_text())
        self.assertEqual((self.home / ".bashrc").read_text(), "export EDITOR=vi\n")
        kept = (self.home / settings[0]).read_text()
        self.assertEqual(json.loads(kept)["theme"], "dark") if name == "claude" else self.assertEqual(kept.strip(), settings[1].strip())

    def real(self, name: str) -> None:
        if not shutil.which(name):
            self.skipTest(f"skipped: {name} is not on this machine")
        self.env["PATH"] += os.pathsep + os.environ["PATH"]
        self.walk(name)

    def test_opencode_folders(self) -> None:
        self.walk("opencode")

    def test_claude_stand_in(self) -> None:
        self.fake("claude")
        self.walk("claude")

    def test_codex_stand_in(self) -> None:
        self.fake("codex")
        self.walk("codex")

    def test_omp_stand_in(self) -> None:
        self.fake("omp")
        self.walk("omp")

    def test_claude_real(self) -> None:
        self.real("claude")

    def test_codex_real(self) -> None:
        self.real("codex")

    def test_omp_real(self) -> None:
        self.real("omp")


if __name__ == "__main__":
    unittest.main()
