#!/usr/bin/env bash
# build_test: prove the build, the validator and the installer, without touching the live harnesses.
#
#   tests/build_test.sh            build, validate, settings, copy-install, guards
#   tests/build_test.sh --claude   also load the built plugin in Claude Code and run /swe (uses a few tokens, on
#                                  $CLAUDE_TEST_MODEL if set, else your Claude Code default)
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cd "$root"
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1"; exit 1; }

# 1. the default settings and other ones both build and validate; no setting changes the name
unset PLUGIN_NAME PLUGIN_TITLE PLUGIN_DOMAIN PLUGIN_HOMEPAGE
python3 scripts/build.py >/dev/null
python3 dist/swe/scripts/validate_skills.py >/dev/null || fail "validate swe"
[ -f dist/swe/skills/swe/SKILL.md ] || fail "router not renamed to swe"
grep -q '"name": "swe-skills"' dist/swe/.claude-plugin/marketplace.json || fail "swe marketplace"
! grep -q 'example\.com' dist/swe/.claude-plugin/plugin.json || fail "the home page is a placeholder address"
mkdir "$tmp/source" && cp -R cli scripts src Makefile CHANGELOG.md config.example.json "$tmp/source/" # a copy: harnesses may read dist/ here
{ cat plugin.env; echo 'PLUGIN_NAME ?= qa'; } >"$tmp/source/plugin.env"
echo 'PLUGIN_NAME ?= qa' >"$tmp/source/plugin.local.env"
PLUGIN_NAME=qa PLUGIN_DOMAIN=acme.test PLUGIN_HOMEPAGE=https://acme.test/qa make -s -C "$tmp/source" build >/dev/null || fail "build with other settings"
other="$tmp/source/dist/swe"
[ "$(ls "$tmp/source/dist")" = swe ] || fail "PLUGIN_NAME changed the folder of the build"
[ "$(PLUGIN_NAME=qa "$tmp/source/cli/bin/main" name)" = swe ] || fail "PLUGIN_NAME changed the name in the command"
! PLUGIN_NAME=qa make -n -C "$tmp/source" cli claude package | grep -qE '\bqa\b' || fail "PLUGIN_NAME changed a make target"
for command in "$tmp/source/cli/bin/main" "$other/skills/bot-orchestration/scripts/agent_table.py"; do
  [ "$(PLUGIN_NAME=qa XDG_CONFIG_HOME=/none python3 "$command" $([[ $command = */main ]] && echo agents) path 2>&1 | grep -o '/none/[a-z]*')" = /none/swe ] \
    || fail "PLUGIN_NAME changed the settings folder: $command"
done
python3 "$other/scripts/validate_skills.py" >/dev/null || fail "validate with other settings"
grep -q '^name: swe$' "$other/skills/swe/SKILL.md" || fail "router name"
grep -q '"name": "swe"' "$other/.claude-plugin/plugin.json" || fail "plugin manifest name"
grep -q '"homepage": "https://acme.test/qa"' "$other/.claude-plugin/plugin.json" || fail "PLUGIN_HOMEPAGE in the manifest"
grep -q '"name": "swe-skills"' "$other/.claude-plugin/marketplace.json" || fail "marketplace name"
grep -q '`/swe:go-code`' "$other/skills/swe/SKILL.md" || fail "skill index"
grep -q '^\*\*Start here\*\*$' "$other/skills/swe/SKILL.md" || fail "grouped index"
grep -q 'PUBLIC_DOMAIN=acme.test' "$other/skills/deployment-setup/assets/templates/deploy/prod.env" || fail "PLUGIN_DOMAIN in templates"
! grep -rqE '@(PLUGIN|DOMAIN|OWNER|HOMEPAGE|SKILL_INDEX)@' "$other" || fail "placeholder left"
pass "build: the default settings and PLUGIN_DOMAIN=acme.test, both valid; PLUGIN_NAME changes nothing"

# 1b. subagents: rendered, with no model of their own: only the team's agent table sets one
[ -f "$other/agents/worker.md" ] && [ -f "$other/agents/adversary.md" ] || fail "agents not shipped"
! grep -q '^model:' "$other"/agents/*.md || fail "a shipped subagent names a model"
[ ! -e "$other/config.json" ] || fail "the build ships somebody's config.json"
grep -q 'swe' "$other/agents/adversary.md" || fail "adversary not rendered"
[ -f "$other/LICENSE" ] && grep -q '/swe <task>' "$other/README.md" || fail "LICENSE or README"
[ -f "$other/CHANGELOG.md" ] || fail "CHANGELOG in the plugin"
[ ! -e "$other/install.sh" ] && [ ! -e install.sh ] || fail "install.sh is back: INSTALL.md and scripts/install.py do its job"
pass "agents: shipped without a model; LICENSE, README, CHANGELOG shipped, no config.json"

# 1c. the owner's rule: no org name and no vq anywhere in the source, docs or build (a lockfile's hashes are random text)
hits="$(grep -rIniE 'vietquant|viet-quant|\bvq\b|vq-|VQ_' --exclude-dir=.git --exclude-dir=dist --exclude=package-lock.json . "$other" | grep -v '^./tests/build_test.sh:' || true)"
[ -z "$hits" ] || { echo "$hits" | head -20; fail "org name or vq found"; }
pass "no org name or vq in source, docs or build"

# 1d. the README.md of a skill is for people who look through the repository: no agent gets it
[ -z "$(find dist/swe/skills -mindepth 2 -maxdepth 2 -name README.md)" ] || fail "a skill's README.md is for people: the build ships it to agents"
[ -f dist/swe/skills/ui-design/assets/design-app/README.md ] || fail "the README.md of a template is part of it: the build leaves it out"
pass "the README.md of a skill stays out of the build"

# 1e. the skill reference is generated from the skills and must be current
python3 scripts/gen_docs.py --check >/dev/null || fail "docs/skills.md is out of date: make docs"
pass "docs: skills.md matches the skills"

# 2. a skill with the name of the entry skill is refused, and a build that fails leaves the working one
cp -R "$tmp/source/src/skills/how" "$tmp/source/src/skills/swe"
! make -s -C "$tmp/source" build >/dev/null 2>&1 || fail "accepted a skill called swe beside the entry skill"
rm -r "$tmp/source/src/skills/swe"
[ -f "$other/skills/go-code/SKILL.md" ] || fail "a build that failed took the working one away"
[ -z "$(find dist "$tmp/source/dist" -maxdepth 1 -name '.*-build-*')" ] || fail "a build left its temporary folder"
pass "build: a second skill called swe refused"

# 3. copy install (Hermes / OpenCode style): router unprefixed, others prefixed, every link resolves, uninstall is clean
PLUGIN_HOME="$tmp/home" python3 "$other/scripts/install.py" install --agent hermes --plugin no >/dev/null
base="$tmp/home/.hermes/skills/swe"
[ -f "$base/swe/SKILL.md" ] || fail "router dir"
[ -f "$base/swe-go-code/SKILL.md" ] || fail "prefixed dir"
python3 - "$base" <<'EOF' || fail "installed links or names"
import pathlib, re, sys
base = pathlib.Path(sys.argv[1])
for md in base.rglob("*.md"):
    for target in re.findall(r"\]\(([^)#\s]+)", md.read_text()):
        if not target.startswith(("http", "mailto")) and not (md.parent / target).resolve().exists():
            sys.exit(f"broken link {md.relative_to(base)} -> {target}")
for skill_md in base.glob("*/SKILL.md"):
    name = re.search(r"^name:\s*(\S+)", skill_md.read_text(), re.M).group(1)
    if name != skill_md.parent.name:
        sys.exit(f"name {name} != dir {skill_md.parent.name}")
EOF
PLUGIN_HOME="$tmp/home" python3 "$other/scripts/install.py" uninstall --agent hermes >/dev/null
[ -z "$(find "$tmp/home" -name SKILL.md)" ] || fail "uninstall left skills"
pass "install: copy mode, links and names valid, uninstall clean"

# 4. the validator catches what it is meant to catch (in a scratch copy)
cp -r "$other" "$tmp/broken"
printf '\nUse the **arena** skill and `AskQuestion`. See the **nope** principle and [x](missing.md).\n' \
  >>"$tmp/broken/skills/tdd/SKILL.md"
sed -i 's/^metadata:$/disable-model-invocation: true\nmetadata:/' "$tmp/broken/skills/how/SKILL.md"
long="$(printf 'x%.0s' {1..221})"
sed -i "s/^description: .*/description: $long/" "$tmp/broken/skills/deslop/SKILL.md" "$tmp/broken/skills/delegate/SKILL.md"
out="$(python3 "$tmp/broken/scripts/validate_skills.py" || true)"
for expected in "disable-model-invocation stops the router" "**arena** skill is not in this stack" "tool- or repository-specific term" "**nope** principle is no page" "broken link missing.md"; do
  grep -qF "$expected" <<<"$out" || fail "validator missed: $expected"
done
[ "$(grep -c 'description is 221 characters (max 220)' <<<"$out")" = 1 ] || fail "validator: a description over 220 characters is refused, except in LONG"
sed -i '/^  summary:/d' "$tmp/broken/skills/how/SKILL.md"
out="$(python3 "$tmp/broken/scripts/validate_skills.py" || true)"
grep -qF "metadata.summary is required" <<<"$out" || fail "validator missed a missing summary"
pass "validator: dangling skill, non-portable term, dangling principle, broken link, long description"

# 5. optional: Claude Code loads the built plugin and /<name> answers with the stack index
if [ "${1:-}" = "--claude" ]; then
  model=(); [ -z "${CLAUDE_TEST_MODEL:-}" ] || model=(--model "$CLAUDE_TEST_MODEL")
  (cd "$tmp" && timeout 180 claude -p "${model[@]}" --plugin-dir "$other" "/swe") >"$tmp/claude.txt" 2>&1 \
    || { cat "$tmp/claude.txt"; fail "claude run"; }
  grep -q "/swe:go-code" "$tmp/claude.txt" || { cat "$tmp/claude.txt"; fail "/swe did not print the index"; }
  (cd "$tmp" && timeout 180 claude -p "${model[@]}" --plugin-dir "$other" \
    "List the subagent types available to you whose names start with swe. Reply with only the names, one per line.") \
    >"$tmp/agents.txt" 2>&1 || { cat "$tmp/agents.txt"; fail "claude agents run"; }
  grep -q "swe:worker" "$tmp/agents.txt" && grep -q "swe:adversary" "$tmp/agents.txt" \
    || { cat "$tmp/agents.txt"; fail "plugin agents not visible"; }
  pass "claude: /swe prints the stack; agents swe:worker and swe:adversary are loaded"
fi
echo "all passed"
