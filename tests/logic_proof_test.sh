#!/usr/bin/env bash
# logic_proof_test: the logic-proof skill. Always: the gate's own self-test, every manifest, the text of its report in a
# pull request and a verdict, the pages that lead to the skill, the merge rules left alone, and per language that has its tool
# chain (logic_proof_examples.py) the linters of its template, the saved answers and a known broken rule. With Lean, everystate and TLC in the
# cache (`setup` of the gate) also the real thing: the example holds with every planted fault noticed, broken copies are refused, only
# the full run starts Java, and the two TLA+ checkers agree on planted mistakes (tla_checkers.py).
#
#   tests/logic_proof_test.sh                            part of make test; one SKIP line when the tools are missing
#   LOGIC_TOOLS_REQUIRED=1 tests/logic_proof_test.sh     missing tools are a failure
#   LOGIC_TOOLS=<dir> tests/logic_proof_test.sh          the cache to use; without it the one of the installed skill
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
skills="$root/src/skills"
skill="$skills/logic-proof"
gate="$skill/scripts/logic_gate.py"
lint="$skills/work-package/scripts/package_lint.py"
base="${XDG_CACHE_HOME:-$HOME/.cache}"
mkdir -p "$base"
tmp="$(mktemp -d "$base/logic-proof-test.XXXXXX")" # on disk: /tmp may be memory, and this holds build output
trap 'rm -rf "$tmp"' EXIT
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1"; exit 1; }
export PYTHONDONTWRITEBYTECODE=1
# the source copy of the gate still has the placeholder of the plugin's name in its cache folder: use the folder of the built one
if [ -z "${LOGIC_TOOLS:-}" ]; then
  LOGIC_TOOLS="$base/swe-logic"
fi
export LOGIC_TOOLS
unset AGENT_NAME AGENT_TEMPLATES

# in the background from the start, because it needs nothing of what follows: see 4
python3 "$root/tests/logic_proof_examples.py" "$tmp/ordinary" >"$tmp/ordinary.txt" 2>&1 &
ordinary=$!

# 1. every safeguard refuses what it must (stand-ins for Lean, everystate and TLC), and every shipped manifest is sound
python3 "$gate" --self-test >"$tmp/self.txt" 2>&1 || { cat "$tmp/self.txt"; fail "the gate's self-test"; }
pass "$(tail -1 "$tmp/self.txt")"
for manifest in "$skill"/assets/example/logic.json "$skill"/assets/properties/*/logic.json; do
  python3 "$gate" check --manifest "$manifest" >"$tmp/check.txt" 2>&1 || { cat "$tmp/check.txt"; fail "${manifest#"$skill"/}"; }
done
pass "every shipped manifest is sound"

# 2. every page that must lead to the skill still does
while read -r page; do
  [ -z "$page" ] || grep -q 'logic-proof' "$root/$page" || fail "$page no longer leads to the logic-proof skill"
done <<'PAGES'
STACK.md
docs/skills.md
src/skills/router/SKILL.md
src/skills/developer/SKILL.md
src/skills/tdd/SKILL.md
src/skills/reviewer/SKILL.md
src/skills/architect/SKILL.md
src/skills/interrogate/SKILL.md
src/skills/verify-create/SKILL.md
src/skills/replay-test/SKILL.md
src/skills/go-code/SKILL.md
src/skills/go-code/references/test.md
src/skills/py-code/SKILL.md
src/skills/py-code/references/test.md
src/skills/rust-code/SKILL.md
src/skills/rust-code/references/test.md
src/skills/ts-code/SKILL.md
src/skills/ts-code/references/testing.md
src/skills/mobile-code/SKILL.md
src/skills/mobile-code/references/testing.md
src/skills/data-pathway/SKILL.md
src/skills/data-dagster/SKILL.md
src/skills/data-dagster/references/testing.md
src/skills/playbook-plan/SKILL.md
src/skills/playbook-build/SKILL.md
src/skills/playbook-ship/SKILL.md
src/skills/playbook-quick/SKILL.md
src/skills/playbook-solo/SKILL.md
src/skills/principles/references/money-path.md
src/skills/principles/SKILL.md
src/skills/write-issue/assets/package.template.md
src/skills/write-issue/references/kinds.md
src/skills/write-comment/assets/plan.template.md
src/skills/write-comment/assets/pr-comment.template.md
src/skills/write-comment/references/plan.md
src/skills/work-package/assets/pr.template.md
PAGES
for block in 'PostgreSQL transaction' 'SKIP LOCKED' 'Redis lock' 'Kafka consumer' 'Kafka producer' 'Outbox table' \
  'HTTP call that times out' 'Dagster run started twice' 'Pathway writer' 'Two service replicas'; do
  grep -q "^| \*\*.*$block" "$skill/references/stack.md" || fail "references/stack.md has no row for: $block"
done
pass "every page leads to the skill, and the stack page has every building block"
if grep -rqi 'formal-verify' "$root/src" "$root/docs" "$root/STACK.md"; then fail "formal-verify is still named"; fi
if grep -qi 'logic' "$skills/github/scripts/pr_loop.py" "$skills/github/scripts/issue_gate.py"; then
  fail "a merge script reads the logic proof: it must stay a report"
fi
pass "no merge script reads the logic proof"

# the security scan of a pull request lists a file with a longer line as unread
python3 - "$skills" <<'PY' || fail "a saved file the security scan does not read"
import sys
from pathlib import Path
skills = Path(sys.argv[1])
sys.path[:0] = [str(skills / "security-review/scripts"), str(skills / "logic-proof/scripts")]
import logic_gate, security_scan
files = [p for p in (skills / "logic-proof/assets").glob("**/saved/**/*") if p.is_file()]
long = [str(p) for p in files if max(map(len, p.read_text(encoding="utf-8").splitlines())) > security_scan.LONG_LINE]
if long or not files or logic_gate.SAVED_WIDTH > security_scan.LONG_LINE:
    sys.exit(f"{len(files)} saved files, longer than {security_scan.LONG_LINE}: {long}; SAVED_WIDTH is {logic_gate.SAVED_WIDTH}")
PY
pass "the security scan reads every saved file"

# 3. what the gate prints lints clean in a pull request body and in a verdict, and both lint clean without it
sha="$(printf 'a1b2c3d4%.0s' 1 2 3 4 5)"
wrap() { # <pr|verdict> <file with the section, or /dev/null>
  if [ "$1" = pr ]; then
    printf 'Closes #12\n\n## Why\nw\n\n## What changed\n- c\n\n## Scope\ns\n\n## Blast radius\nb\n\n## Verification\n'
    printf -- '- **Unit tests:** `make unit`: pass\n- **Functional tests:** `make e2e`: pass\n\n'
    cat "$2"
  else
    printf 'Verdict: PASS at %s\n\nPR #3.\n\n## Verified\n1. **Scope & Diff:** `a.py`\n\n## Security\n' "$sha"
    printf -- '- **Scan:** `security_scan.py --base origin/main --head %s`: exit 0, no item\n' "$sha"
    printf -- '- **Outbound data:** none added or widened\n- **Risk:** no proven finding\n- **Not checked:** none\n\n'
    cat "$2"
    printf '\n## Gate\n```text\nmake verify\n  ok\n```\n\n## Residual\n- none\n'
  fi
  printf '\nCreated: Someone\n'
}
lints() { # <name> <section file>
  wrap pr "$2" >"$tmp/pr.md"
  wrap verdict "$2" >"$tmp/verdict.md"
  python3 "$lint" pr-body --body-file "$tmp/pr.md" >"$tmp/lint.txt" 2>&1 || { cat "$tmp/lint.txt"; fail "$1 in a pull request body"; }
  python3 "$lint" comment --kind verdict --body-file "$tmp/verdict.md" >"$tmp/lint.txt" 2>&1 || { cat "$tmp/lint.txt"; fail "$1 in a verdict"; }
}
lints "a text without the section" /dev/null
# from a small project of its own, committed, so that the section names a commit; property tests need no tool
mkdir -p "$tmp/small"
cat >"$tmp/small/code.py" <<'PY'
def least(a, b):
    return a if a < b else b
PY
cat >"$tmp/small/rules_test.py" <<'PY'
from code_under_test import least
def test_min_r1():
    for a in range(9):
        for b in range(9):
            got = least(a, b)
            if got > a or got > b:
                print(f"MIN-R1: a {a}, b {b}, expected at most {min(a, b)}, got {got}")
                return False
    return True
print(("PASSED" if test_min_r1() else "FAILED") + " rules_test.py::test_min_r1")
PY
mv "$tmp/small/code.py" "$tmp/small/code_under_test.py"
cat >"$tmp/small/logic.json" <<'JSON'
{"covered": ["code_under_test.py"], "compile": [["python3", "-c", "import code_under_test"]],
 "tests": [{"command": ["python3", "rules_test.py"], "results": "pytest", "files": ["rules_test.py"]}],
 "rules": [{"id": "MIN-R1", "rule": "never above a or b", "source": "this test", "allowed": "1, 2: 1", "refused": "1, 2: 2",
            "tests": ["test_min_r1"]}],
 "faults": [{"id": "MIN-F1", "file": "code_under_test.py", "find": "a < b", "replace": "a > b", "noticed_by": ["MIN-R1"]}]}
JSON
(
  cd "$tmp/small"
  git init -q . && git add . && git -c user.name=t -c user.email=t@example.test -c commit.gpgsign=false commit -qm x
  LOGIC_TOOLS="$tmp/no-tools" python3 "$gate" run --full --base HEAD >"$tmp/section.md" 2>"$tmp/section.log"
) || { cat "$tmp/section.md" "$tmp/section.log"; fail "the gate on a small project without Lean and Java"; }
grep -q '1 of 1 noticed' "$tmp/section.md" || { cat "$tmp/section.md"; fail "the planted fault of the small project"; }
sed -E "s/ at [0-9a-f]{40}/ at $sha/" "$tmp/section.md" >"$tmp/on-head.md"
lints "the section the gate printed" "$tmp/on-head.md"
pass "the gate's section lints clean in a pull request body and in a verdict; so do both without it"

# 4. the examples as ordinary projects, Lean and Java out of reach: the linters of each language's template, a fault that only
# the saved answers see, a rule that is known to be broken
wait "$ordinary" || { cat "$tmp/ordinary.txt"; fail "an example as an ordinary project"; }
cat "$tmp/ordinary.txt"
rm -rf "$tmp/ordinary"

# 5. the real tools
if ! python3 "$gate" setup --check >"$tmp/tools.txt" 2>&1 || ! command -v uv >/dev/null; then
  [ "${LOGIC_TOOLS_REQUIRED:-}" != 1 ] || { cat "$tmp/tools.txt"; fail "LOGIC_TOOLS_REQUIRED=1, but Lean, everystate, TLC, Java or uv is missing"; }
  echo "SKIP the logic-proof examples with real Lean, everystate and TLC: a tool is missing; needs uv, Java 11+ and, once: LOGIC_TOOLS=$LOGIC_TOOLS python3 src/skills/logic-proof/scripts/logic_gate.py setup"
  exit 0
fi
# a normal run and `save` start no Java: there it is one that fails and leaves a trace
mkdir -p "$tmp/no-java"
printf '#!/bin/sh\necho "java $*" >>"%s"\nexit 127\n' "$tmp/java-called" >"$tmp/no-java/java"
chmod +x "$tmp/no-java/java"
run() { # <folder> <wanted exit> <log> <gate options...>: compares the exit code
  local folder="$1" wanted="$2" log="$3" got=0 path="$tmp/no-java:$PATH"
  shift 3
  case " $* " in *" --full "*) [ "$log" = java-less ] || path="$PATH" ;; esac
  (cd "$folder" && PATH="$path" python3 "$gate" run "$@") >"$tmp/$log" 2>"$tmp/$log.err" || got=$?
  [ "$got" = "$wanted" ] || { cat "$tmp/$log.err" "$tmp/$log"; fail "$log: exit $got, wanted $wanted"; }
}
says() { grep -qE -- "$2" "$tmp/$1" || { cat "$tmp/$1"; fail "$1 does not say: $2"; }; }
damaged() { # <name> <file> <python expression on s, the file's text>: a copy of the example, changed in one place
  mkdir -p "$tmp/bad"
  cp -R "$skill/assets/example" "$tmp/bad/$1"
  rm -rf "$tmp/bad/$1/lean/.lake"
  python3 - "$tmp/bad/$1/$2" "$3" <<'PY'
import sys
from pathlib import Path
path, s = Path(sys.argv[1]), Path(sys.argv[1]).read_text(encoding="utf-8")
new = eval(sys.argv[2])
assert new != s, "the change changes nothing"
path.write_text(new, encoding="utf-8")
PY
}

run "$skill/assets/example" 0 example --full
says example '^- \*\*Broken:\*\* none$'
says example '^- \*\*Not proved:\*\* none$'
says example '^- \*\*Planted faults:\*\* 10 of 10 noticed$'
says example ', TLC [0-9.]+, everystate [0-9.]+; seed'
if grep "not the pinned" "$tmp/example.err"; then fail "the full run calls a file of its own pin old"; fi
pass "the example with real Lean, everystate and TLC: every rule holds, every planted fault is noticed"
run "$skill/assets/example" 2 java-less --full --kind tla --kind runs
says java-less '^- \*\*Not proved:\*\* `OUT-R1`, `OUT-R2`, `OUT-R3`, `OUT-R4` TLA\+: the final check needs Java'
rm "$tmp/java-called" || fail "the stand-in for Java was not asked, so it proves nothing below"
pass "the full run without Java: the final check is missing, and the report says so"

# the two pieces of Lean on the page for Lean compile, and rest on nothing invented
python3 - "$skill/references/lean.md" "$tmp" "$skill/assets/example/lean/Payout/Rule.lean" <<'PY'
import re, sys
from pathlib import Path
blocks = re.findall(r"^```lean\n(.*?)^```$", Path(sys.argv[1]).read_text(encoding="utf-8"), re.M | re.S)
assert len(blocks) == 2, f"{len(blocks)} blocks"
for n, (block, most) in enumerate(zip(blocks, (20, 50)), 1):
    assert len(block.splitlines()) <= most, f"block {n} has more than {most} lines"
    names = re.findall(r"^theorem (\w+)", block, re.M)
    Path(sys.argv[2], f"Block{n}.lean").write_text(Path(sys.argv[3]).read_text(encoding="utf-8") + block + "".join(f"#print axioms {name}\n" for name in names), encoding="utf-8")
PY
lean="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import logic_gate; print(logic_gate.cache())' "$skill/scripts")"
lean="$(ls -d "$lean"/elan/toolchains/*/bin/lean | head -1)"
for block in 1 2; do
  "$lean" "$tmp/Block$block.lean" >"$tmp/block.txt" 2>&1 || { cat "$tmp/block.txt"; fail "block $block of references/lean.md does not compile"; }
  if grep -E 'warning|sorry|depends on' "$tmp/block.txt" | grep -vqE '\[(propext|Classical\.choice|Quot\.sound|, )+\]'; then
    cat "$tmp/block.txt"; fail "block $block of references/lean.md rests on something else"
  fi
done
pass "real Lean: both pieces of the page compile"

# what `lake build` accepts and the gate must not: one build each
proof='s[:s.index("theorem pay_r5 :")] + "theorem pay_r5 : PAY_R5.Always := by\n  %s\n\n" + s[s.index("theorem pay_r1_reached"):]'
damaged sorry lean/Payout/Proofs.lean "${proof/\%s/sorry}"
damaged axiom lean/Payout/Proofs.lean "$(printf '%s' "${proof/\%s/exact trust_me}" | sed 's/"theorem pay_r5 : /"axiom trust_me : PAY_R5.Always\\n\\ntheorem pay_r5 : /')"
damaged weaker lean/Payout/Proofs.lean 's.replace("theorem pay_r5 : PAY_R5.Always := by", "theorem pay_r5 : PAY_R5.Always ∨ True := by\n  right; trivial\n\ntheorem other : PAY_R5.Always := by")'
damaged native lean/Payout/Proofs.lean 's.replace("theorem pay_r5_reached : PAY_R5.Reached := ⟨⟨0, 100, 100, 1⟩, by simp only [PAY_R5]; decide⟩", "theorem pay_r5_reached : PAY_R5.Reached := ⟨⟨0, 100, 100, 1⟩, by simp only [PAY_R5]; native_decide⟩")'
# and what only the TLA+ model and the recorded runs can see: a worker without its token check
damaged fence shop/outbox.py 's.replace("AND token = ?\"", "AND token >= ?\"")'
for cheat in sorry axiom weaker native; do
  run "$tmp/bad/$cheat" 1 "$cheat" --root . --kind lean --kind cases &
done
run "$tmp/bad/fence" 1 fence --root . --kind property --kind tla --kind runs &
for job in $(jobs -p); do wait "$job" || fail "a broken copy (see above)"; done
says sorry 'sorry'
says axiom 'trust_me'
says weaker 'not exactly'
says native 'native_decide|ofReduceBool|trustCompiler|_native'
pass "real Lean: sorry, a new axiom, a weaker theorem and native_decide are refused"
says fence '^- \*\*Broken:\*\* `OUT-R4`: '
pass "real everystate: a worker without its token check breaks OUT-R4"
# a bug nobody may fix now, in a calculation that has a model: code and model both forget the balance, Lean refutes the rule
damaged known shop/payout.py 's.replace("min(asked, balance, limit)", "min(asked, limit)")'
python3 - "$tmp/bad/known" <<'PY'
import json, sys
from pathlib import Path
root, link = Path(sys.argv[1]), "https://example.test/issues/12"
def change(file, *pairs):
    text = (root / file).read_text(encoding="utf-8")
    for old, new in pairs:
        assert old in text, f"{file}: no {old!r}"
        text = text.replace(old, new)
    (root / file).write_text(text, encoding="utf-8")
room = ("min (min r.asked r.balance) r.limit", "min r.asked r.limit")
proofs = (root / "lean/Payout/Proofs.lean").read_text(encoding="utf-8")
proof = proofs[proofs.index("theorem pay_r1 :"):proofs.index("theorem pay_r2 :")]
refuted = """theorem pay_r1 : ¬ PAY_R1.Always := by
  intro always
  have := always ⟨100, 0, 100, 1⟩ (by simp only [PAY_R1]; decide)
  revert this
  simp only [PAY_R1]
  decide

"""
change("lean/Payout/Model.lean", room)
change("lean/Payout/Proofs.lean", (proof, refuted), room)
change("tests/test_payout_rules.py", ("import every\n", "import every, known_broken\n"),
       ("@every(REQUESTS, (500, 900, 300, 100))\ndef test_pay_r1", f'@known_broken("{link}")\n@every(REQUESTS, (500, 900, 300, 100))\ndef test_pay_r1'))
manifest = json.loads((root / "logic.json").read_text(encoding="utf-8"))
next(r for r in manifest["rules"] if r["id"] == "PAY-R1")["known_broken"] = link
for fault in manifest["faults"]:  # the texts they look for changed with the bug
    fault["find"] = fault["find"].replace("min(asked, balance, limit)", "min(asked, limit)").replace(*room)
(root / "logic.json").write_text(json.dumps(manifest), encoding="utf-8")
PY
(
  cd "$tmp/bad/known"
  git init -q . && git add . && git -c user.name=t -c user.email=t@example.test -c commit.gpgsign=false commit -qm x
  PATH="$tmp/no-java:$PATH" python3 "$gate" save
) >"$tmp/known.save" 2>&1 || { cat "$tmp/known.save"; fail "save with a known bug in code and model"; }
run "$tmp/bad/known" 0 known --base HEAD
says known '^- \*\*Broken:\*\* `PAY-R1`: known, https://example\.test/issues/12$'
(
  cd "$tmp/bad/known"
  env -u LOGIC_CASES uv run --no-project --with hypothesis==6.177.1 --with pytest==9.2.0 python -m pytest -p no:cacheprovider -q tests/test_payout_rules.py
) >"$tmp/known.txt" 2>&1 || { cat "$tmp/known.txt"; fail "the ordinary tests beside a known bug"; }
grep -q '^5 passed, 1 skipped' "$tmp/known.txt" || { cat "$tmp/known.txt"; fail "the ordinary tests beside a known bug: not 5 passed, 1 skipped"; }
pass "real Lean: a known bug in code and model is refuted, saved and shown as known; the ordinary tests pass"
rm -rf "$tmp/bad"

# a planted fault that is noticed ends the build of its other test, before, after and while the compiler works; the next ones build
# all again. The fourth is noticed only by the test whose builds were ended, the fifth by nobody.
ended_builds() {
  local project="$tmp/ended-builds" log
  mkdir -p "$project/src" "$project/tests" "$project/tools"
  python3 - "$project" <<'PY'
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
(root / "Cargo.toml").write_text('[package]\nname = "ended"\nversion = "0.1.0"\nedition = "2024"\n')
(root / "src/lib.rs").write_text("pub const LIMIT: u32 = 1;\n")
(root / "tests/fast.rs").write_text("""use std::{fs, path::Path, thread, time::Duration};
#[test]
fn fast() {
    fs::write("fast-runs", "").unwrap();
    if (2..=4).contains(&ended::LIMIT) {
        for _ in 0..1200 {
            if Path::new("slow-builds").exists() { panic!("noticed") }
            thread::sleep(Duration::from_millis(50));
        }
    }
}
""")
(root / "tests/slow.rs").write_text("#[test]\nfn slow() { assert_ne!(ended::LIMIT, 5) }\n" + "".join(
    f"#[test]\nfn more_{n}() {{ assert_eq!(format!(\"{{:?}}\", vec![{n}, 1]).len() > 3, true) }}\n" for n in range(1500)))
(root / "slow.sh").write_text("until [ -e fast-runs ]; do sleep 0.05; done\nexec cargo test --offline --test slow\n")
wrap = root / "wrap.sh"
wrap.write_text("""#!/bin/sh
case " $* " in
*" --crate-name slow "*)
  touch slow-builds
  case "$(cat src/lib.rs)" in
  *"= 2;") sleep 60 ;;
  *"= 3;") "$@" && sleep 60 ;;
  esac ;;
esac
exec "$@"
""")
wrap.chmod(0o755)
(root / "logic.json").write_text(json.dumps({
    "covered": ["src/lib.rs"], "compile": [["rm", "-f", "fast-runs", "slow-builds"]],
    "tests": [{"command": ["env", "RUSTC_WRAPPER=./wrap.sh", "cargo", "test", "--offline", "--test", "fast"], "results": "cargo", "files": ["tests/fast.rs"]},
              {"command": ["env", "RUSTC_WRAPPER=./wrap.sh", "sh", "slow.sh"], "results": "cargo", "files": ["tests/slow.rs"]}],
    "rules": [{"id": "A-R1", "rule": "x", "source": "x", "allowed": "x", "refused": "x", "tests": ["slow", "fast"]}],
    "faults": [{"id": f"A-F{n}", "file": "src/lib.rs", "find": "= 1", "replace": f"= {n + 1}", "noticed_by": ["A-R1"]} for n in range(1, 6)]}))
PY
  LOGIC_TOOLS="$project/tools" run "$project" 1 ended --full --base HEAD
  says ended '^- \*\*Planted faults:\*\* 4 of 5 noticed; `A-F5` was not noticed by A-R1$'
  for log in 1 2 3; do
    log="$(ls "$project"/tools/work/*/logs/*fault-A-F$log-tests-2.log)"
    [ "$(tail -1 "$log" | cut -c1-23)" = "logic_gate: ended here:" ] || { cat "$log"; fail "the build of the other test was not ended"; }
  done
  pass "rust: three builds ended because the fault was noticed, and the next two faults get the right answer"
}
if command -v cargo >/dev/null; then ended_builds; else echo "SKIP builds that are ended: no cargo"; fi

# the other languages, two at a time: each needs its own tool chain
example() { # <language> <the command it needs>
  command -v "$2" >/dev/null || { echo "SKIP the $1 example: no $2"; return 0; }
  if grep -q '"tla"' "$skill/assets/properties/$1/logic.json"; then
    run "$skill/assets/properties/$1" 0 "$1-quick" --kind tla --kind runs
  fi
  run "$skill/assets/properties/$1" 0 "$1" --full
  says "$1" '^- \*\*Planted faults:\*\* ([0-9]+) of \1 noticed$'
  pass "$1: $(sed -n 's/^- \*\*Planted faults:\*\* //p' "$tmp/$1"), $(sed -nE 's/.*exit 0, ([^;]*).*/\1/p' "$tmp/$1")"
}
(example go go; example polars uv) &
(example rust cargo; example typescript npm) &
python3 "$root/tests/tla_checkers.py" --count 18 --seed 1 >"$tmp/checkers.txt" 2>&1 &
checkers=$!
for job in $(jobs -p); do
  [ "$job" = "$checkers" ] || wait "$job" || fail "an example (see above)"
done
[ ! -e "$tmp/java-called" ] || { cat "$tmp/java-called"; fail "a normal run or save started Java"; }
pass "no normal run and no save started Java"
wait "$checkers" || { cat "$tmp/checkers.txt"; fail "the two TLA+ checkers"; }
sed 's/^/     /' "$tmp/checkers.txt"
pass "TLC finds the mistake in each rare form, and both checkers agree on the planted ones"
