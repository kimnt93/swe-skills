#!/usr/bin/env bash
# selftest: prove the simplified swe-cli command without touching live environment.
set -euo pipefail

here="$(cd "$(dirname "$0")/.." && pwd)"
cli="$here/bin/main"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

pass() { echo "PASS $1"; }
fail() { echo "FAIL $1"; exit 1; }

# 1. Plugin name
[ "$("$cli" name)" = "swe" ] || fail "name"
pass "cli: name outputs plugin name"

# 2. Playbooks listing
out="$("$cli" playbooks)"
grep -q "playbook-plan" <<<"$out" || fail "playbooks list missing playbook-plan"
for name in build plan quick solo refactor-plan review ship test security design; do
  grep -q "/swe:playbook-$name" <<<"$out" || fail "playbooks list missing /swe:playbook-$name"
done
[ "$(grep -c '| /swe:playbook-' <<<"$out")" = 10 ] || fail "playbooks list must show exactly ten pipelines"
grep -q "^playbook-build .*DEFAULT" <<<"$out" || fail "playbooks list must mark playbook-build as the default"
grep -q "^playbook-quick .*Only when named" <<<"$out" || fail "playbooks list must say quick runs only when named"
! grep -qE "/swe:playbook( |$)" <<<"$out" || fail "playbooks list still shows the removed dispatcher"
! grep -q "playbook-deliver" <<<"$out" || fail "playbooks list still shows the removed playbook-deliver"
! grep -q "playbook-complete" <<<"$out" || fail "playbooks list still shows the removed playbook-complete"
grep -q "^playbook-solo .*Only when named" <<<"$out" || fail "playbooks list must say solo runs only when named"
grep -q "^playbook-solo .*no review" <<<"$out" || fail "playbooks list must say solo has no review"
grep -q "^playbook-test .*fixes nothing" <<<"$out" || fail "playbooks list must say the test pipeline fixes nothing"
grep -q "^playbook-quick .*no review" <<<"$out" || fail "playbooks list must say quick has no review"
grep -q "^playbook-security .*changes nothing" <<<"$out" || fail "playbooks list must say the security audit changes nothing"
grep -q "^playbook-design .*owner iterates and accepts" <<<"$out" || fail "playbooks list must say the owner accepts the design"
pass "cli: playbooks lists the ten pipelines, build as the default, quick and solo only when named"

# 3. Config management
cfg_file="$tmp/test_config.json"
"$cli" config init "$cfg_file" >/dev/null || fail "config init"
[ -f "$cfg_file" ] || fail "config init did not create file"
grep -q '"agent_table"' "$cfg_file" || fail "config init contents invalid"
! "$cli" config init "$cfg_file" >/dev/null 2>&1 || fail "config init overwrote an existing file"

export SWE_CONFIG="$cfg_file"
[ "$("$cli" config path)" = "$cfg_file" ] || fail "config path resolution with SWE_CONFIG"
"$cli" config show | grep -q "agent_table" || fail "config show"
pass "cli: config show, path, and init work with config.json"

# 4. The agent table: no table stops, a filled row answers, there is no models command
unset AGENT_TABLE
export XDG_CONFIG_HOME="$tmp/xdg"
! "$cli" agents row medium >/dev/null 2>"$tmp/stop.txt" || fail "agents row without a table"
grep -q "^STOP" "$tmp/stop.txt" || fail "agents row must say STOP"
"$cli" agents init "$tmp/table.md" >/dev/null || fail "agents init"
! "$cli" agents check --table "$tmp/table.md" >/dev/null 2>&1 || fail "an unfilled table must stop"
sed -i -e 's/<harness>/harness-a/' -e 's/<model>/model-a/' -e 's/<effort>/high/' "$tmp/table.md"
"$cli" agents check --table "$tmp/table.md" >/dev/null || fail "a filled table"
"$cli" agents row medium --table "$tmp/table.md" | grep -qx "Run on: harness harness-a, model model-a, reasoning effort high" \
  || fail "agents row"
printf '| coding | harness-c | model-c | max |\n| Night research (loop) | harness-d | model-d | none |\n| data desk | harness-d |\n' >>"$tmp/table.md"
"$cli" agents row "night research (loop)" --table "$tmp/table.md" | grep -qx "Row: Night research (loop)" || fail "a row of the team's own"
"$cli" agents row Medium --table "$tmp/table.md" | grep -qx "Row: medium" || fail "one broken row stops another row"
! "$cli" agents check --table "$tmp/table.md" >/dev/null 2>"$tmp/stop.txt" || fail "agents check passes a broken row"
grep -q "'data desk' has 2 cells" "$tmp/stop.txt" || fail "agents check does not name the broken row"
sed -i '/^| data desk/d' "$tmp/table.md"
"$cli" agents check --table "$tmp/table.md" | grep -q "own rows.*: coding, Night research (loop)$" || fail "agents check does not name the team's rows"
! "$cli" models show >/dev/null 2>&1 || fail "the removed models command still answers"
pass "cli: agents reads only the team's table and stops without it"

# 5. The computers that build for each other (tests/computers_test.py registers some)
SWE_CONFIG="$tmp/none.json" "$cli" computers | grep -q "^No computer is registered .*every build runs where it was started" \
  || fail "computers without a list"
"$cli" computers --help | grep -q "^swe-cli computers: " || fail "computers --help"
code=0; "$cli" computers add >/dev/null 2>&1 || code=$?
[ "$code" = 2 ] || fail "computers add without a name must be a usage error"
[ ! -e "$tmp/none.json" ] && [ ! -e "$tmp/computers.json" ] || fail "computers wrote a file to show an empty list"
pass "cli: computers shows the list, and says so when there is none"

# 6. Doctor health check
"$cli" doctor >"$tmp/doctor.txt" || fail "doctor"
grep -q "Doctor Health Check" "$tmp/doctor.txt" || fail "doctor output format"
pass "cli: doctor executes environment and tool discovery"

# 7. Delegate command
"$cli" delegate --self-test >/dev/null || fail "delegate --self-test"
printf 'Row: coding\nbuild it\n' >"$tmp/brief.md"
printf '#!/bin/sh\nexit 99\n' >"$tmp/orca-shim" && chmod +x "$tmp/orca-shim"  # a dry run starts nothing
plan="$(ORCA_CLI_COMMAND="$tmp/orca-shim" "$cli" delegate --brief "$tmp/brief.md" --table "$tmp/table.md" --dry-run)"
grep -q "orchestration worker-start .*--agent harness-c --model model-c --effort max" <<<"$plan" || fail "delegate dry-run"
printf 'Row: medium\nbuild it\n' >"$tmp/brief.md"
! ORCA_CLI_COMMAND="$tmp/orca-shim" "$cli" delegate --brief "$tmp/brief.md" --table "$tmp/table.md" --dry-run >/dev/null 2>"$tmp/stop.txt" \
  || fail "delegate takes a rating for a coding brief though the table has the row coding"
grep -qx "Row: coding" "$tmp/stop.txt" && grep -qx "Run on: harness harness-c, model model-c, reasoning effort max" "$tmp/stop.txt" \
  || fail "delegate does not give the lines to write"
! ORCA_CLI_COMMAND="$tmp/orca-shim" "$cli" delegate --brief "$tmp/brief.md" --table "$tmp/none.md" --dry-run >/dev/null 2>&1 \
  || fail "delegate ran without a table"
pass "cli: delegate starts one Orca worker from the table's row, and nothing without a table"

# 8. Update command dry-run (tests/install_test.py runs it for real)
mkdir -p "$tmp/src/scripts" "$tmp/src/dist/swe/scripts" && cp -R "$here" "$tmp/src/cli" && git init -q "$tmp/src"
built="$tmp/src/dist/swe/scripts/install.py"
dry() { "$tmp/src/cli/bin/main" update --dry-run 2>&1; }
echo 'print("two harnesses")' | tee "$built" >"$tmp/src/scripts/install.py"
up="$(dry)" || fail "update --dry-run"
for step in pull build install; do
  grep -q "^would run $step:" <<<"$up" || fail "update --dry-run does not show the step $step"
done
grep -q "^two harnesses" <<<"$up" || fail "update --dry-run does not list the harnesses"
echo 'raise SystemExit("usage: an older one")' >"$built"
up="$(dry)" || fail "update --dry-run fails only because the build is older"
grep -q "listed only after the build" <<<"$up" && ! grep -q "usage" <<<"$up" || fail "update --dry-run with an older build"
cp "$built" "$tmp/src/scripts/install.py"
! up="$(dry)" || fail "update --dry-run ends with 0 though a step fails"
grep -q "the step install would fail" <<<"$up" || fail "update --dry-run does not name the step that fails"
pass "cli: update --dry-run shows its three steps, waits for a build that is older, and fails when a step would"

# 9. The change log is the one of the project you stand in, never the plugin's
mkdir -p "$tmp/app/deep" "$tmp/bare" && git init -q "$tmp/app"
printf '# Changelog\n- Cancel an order ([#54](https://example.com/pull/54))\n' >"$tmp/app/CHANGELOG.md"
cd "$tmp/app/deep"
[ "$("$cli" changelog show)" = "$(cat ../CHANGELOG.md)" ] || fail "changelog show reads another file"
"$cli" changelog check 54 >/dev/null || fail "changelog check 54"
! "$cli" changelog check 5 >/dev/null || fail "changelog check takes #5 for #54"
code=0; "$cli" changelog check >/dev/null 2>&1 || code=$?
[ "$code" = 2 ] || fail "changelog check without a number must be a usage error"
cd "$tmp/bare"
! "$cli" changelog show >/dev/null 2>&1 || fail "changelog show in a project without the file"
pass "cli: changelog reads the project it is run in"

echo "all passed"
