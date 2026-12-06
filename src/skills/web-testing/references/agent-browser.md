# Driving the browser with agent-browser

You run each step of the [plan](plan.md) yourself in a real browser, keep its evidence and record its verdict. The
tool is **agent-browser**, a command-line browser for agents. Its own guide, for the installed version, beats any
copy of it:

```bash
npm install -g agent-browser && agent-browser install --with-deps   # once per machine: the tool and its browser
agent-browser skills get core                                        # read it once per task
```

`local` and `staging` only: production runs through `web_test.py` ([safety](safety.md)).

## Your session, the plan's hosts only

```bash
s="$(agent-browser session id --scope worktree --prefix test)"   # your own browser: no other agent drives it
hosts="shop.stg.example.test,shop-api.stg.example.test"          # the target's host and allow_hosts, without ports
ab() { agent-browser --session "$s" --allowed-domains "$hosts" "$@"; }
run=~/test-evidence/shop-stg/web-1                                # a new directory per run, outside any repository
```

Every command goes through `ab`. `--allowed-domains` blocks the page from loading or sending anything to another
host, its assets included: a blocked request the app needs is a finding, and a host is added only when the request
covers it. Each function starts in a fresh browser: `ab close` after it, and the next `open` has no cookies and no
storage.

## The loop: snapshot, act on a ref, snapshot again

```bash
ab set viewport 1280 800                       # the size web_test.py uses
ab open https://shop.stg.example.test/products/42
ab snapshot -i                                 # every control with its ref: button "Get quote" [ref=e14]
```

Find the plan's control in the snapshot by its role and name, act on its ref, then snapshot again: **refs change
after every page load**, and a ref from an old snapshot fails or finds another control. Two controls that match the
plan's `on` are an `ambiguous` failure of the plan, as in `web_test.py`.

| Plan `action` | Command |
|---|---|
| `goto` | `ab open <target + url>` |
| `type` | `ab fill @e7 ""`, then `ab type @e7 -- "3"`: key by key |
| `fill` | `ab fill @e7 -- "<text>"`; a variable [on stdin](#credentials) |
| `click`, `check` | `ab click @e14`, `ab check @e9` |
| `select` | `ab select @e11 "Express" --by label` |
| `press` | `ab focus @e7` when the step has `on`, then `ab press Enter` |
| `expect` | nothing: only the wait |

| `expect` key | Wait for it, or read it |
|---|---|
| `text` | `ab wait --text "Total: 29.97"` |
| `gone` | `ab wait --fn "!document.body.innerText.includes('Loading')"` |
| `url_contains` | `ab wait --url "**/account**"` |
| `in` | `ab get text "#quote"`: this is the observed output |
| `value` | `ab get value @e7`, never on a password field |
| `status` | `ab network requests --filter /quote`: method, address, type, status |

A wait gives up after 25 seconds and exits non-zero: the expected result was not seen.

## A click: its video, its time, its evidence

The steps a user waits on (`click`, `press`, `check`, `select`) each get a video. Name the evidence of step 3 of
function `quote` `$run/quote/03-click.*`, as `web_test.py` does.

```bash
mkdir -p "$run/quote"
ab console --clear; ab errors --clear; ab network requests --clear
ab record start "$run/quote/03-click.webm" --contact-sheet
t0=$(date +%s%3N); ab click @e14; ab wait --text "Total: 29.97"; echo "$(( $(date +%s%3N) - t0 )) ms"
ab wait 500                                    # half a second more, so the video holds the answer
ab record stop                                 # and 03-click.contact-sheet.png: the big changes, each with its time
ab screenshot --full "$run/quote/03-click.png"
ab console; ab errors; ab network requests --status 400-599
ab snapshot -i                                 # the new refs
```

The time runs from just before the action until the expected result is there. The tool's own overhead is in it, so
it errs slow, never fast. Every other step gets its screenshot, `$run/<function>/<NN>-<action>.png`.

## Record the verdict

Judge the step as [analysis](analysis.md) says, then record it. A function stops at its first step that does not
pass.

```bash
python3 <this skill>/scripts/record_step.py plan.json --out "$run" --step quote/3 --verdict PASS \
    --observed "Total: 29.97 in the quote box" --ms 729 \
    --evidence "$run/quote/03-click.png" "$run/quote/03-click.webm" "$run/quote/03-click.contact-sheet.png"
python3 <this skill>/scripts/record_step.py plan.json --out "$run" --step coupon/3 --verdict FAIL \
    --observed "No coupon applied" --reason "failed request: POST /api/coupon -> 500" \
    --evidence "$run/coupon/03-click.png" "$run/coupon/03-click.webm"
```

- **PASS** only with the expected result seen, `--ms` within the step's budget, no console or page error and no
  failed request. It needs its evidence.
- **FAIL** with the reason in the words of [analysis](analysis.md): `slow: 2310 ms, budget 1500`, `failed request:`,
  `console error:`, `expected result not seen:`, `no response:` for a click that changed nothing and sent nothing.
- **NOT-RUN** with why: the step could not run, or the page left the allowed hosts.

After each call the run has `results.json` and `report.md`, the same as a `web_test.py` run: a step not recorded yet
is `NOT RUN`, and `testkit.py report` merges the runs. It refuses a production plan, a step out of order, a PASS
without evidence or over budget, and evidence outside `$run/<function>/`.

## Credentials

A step's `secret` or `env` variable goes in on stdin, never as an argument: arguments show in the process list.

```bash
jq -n --arg ref @e5 '[["fill", $ref, env.SHOP_TEST_PASSWORD]]' | ab batch --bail
```

The snapshot shows a password as dots, but `get value` and `eval` print it: never read a password field back.
`record_step.py` cuts the values of the plan's variables out of what it writes, so run it in the shell that has them
set; it refuses when one is unset. Leave the full request list (`network requests --json`) out of the evidence: it
holds headers and cookies.

## What it does not tell you

- **How long a request took, or which are still open:** it lists requests with their status only. When that decides
  a verdict, run the function with `web_test.py`.
- **Every frame that matters:** the contact sheet keeps only frames where much of the picture changed, and can miss
  one new line of text. The screenshot after the step shows the answer; the video has every moment.
