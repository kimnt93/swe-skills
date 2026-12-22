# Driving the browser with agent-browser

To look at the app before the plan, to go through a failure by hand, and for a function with a step the plan has no
action for. On production you may only look ([safety](safety.md)). Its own guide, for the installed version, has every
command; read it before you do more than look:

```bash
npm install -g agent-browser && agent-browser install --with-deps   # once per machine: the tool and its browser
agent-browser skills get core                                        # the guide
```

## Look

```bash
s="$(agent-browser session id --scope worktree --prefix test)"   # your own browser: no other agent drives it
hosts="shop.stg.example.test,shop-api.stg.example.test"          # the target's host and allow_hosts, without ports
ab() { agent-browser --session "$s" --allowed-domains "$hosts" "$@"; }

ab set viewport 1280 800                                          # the size web_test.py uses
ab open https://shop.stg.example.test/products/42
ab snapshot -i                                                    # every control: button "Get quote" [ref=e14]
ab close                                                          # the next open has no cookies and no storage
```

Every command goes through `ab`. `--allowed-domains` blocks every other host, assets included: a blocked request the app
needs is a finding, and a host is added only when the request covers it. The roles and names in the snapshot are what the
plan's `on` takes.

## A function by hand, with its evidence

Write it before you run it, in a plan of its own: `web_test.py` cannot run it. A step the plan has no action for is
written as the `click` a user makes, with its expected result. Each function starts in a fresh browser: `ab close`, then
`ab open`. Act on the refs of the snapshot; after a page load the old refs are gone, so take a new one. Every step gets a
screenshot, `$run/<function>/<NN>-<action>.png`; one a user waits on also gets a video and its time:

```bash
run=~/test-evidence/shop-stg/web-2; mkdir -p "$run/quote"         # a new directory, outside any repository
ab console --clear; ab errors --clear; ab network requests --clear
ab record start "$run/quote/03-click.webm" --contact-sheet
now() { python3 -c 'import time; print(time.time_ns() // 1000000)'; }   # `date +%s%3N` is wrong on some systems
t0=$(now); ab click @e14 && ab wait --text "Total: 29.97" --timeout 10000 && echo "$(( $(now) - t0 )) ms"
ab wait 500; ab record stop                                       # half a second more, so the video holds the answer
ab screenshot --full "$run/quote/03-click.png"
ab console; ab errors; ab network requests --status 400-599
```

- `--timeout` is the step's `timeout_ms`. A wait that ends without the text exits 1 and prints no time.
- `type` is `ab fill @e7 ""`, then `ab type @e7 -- "3"`, so the app sees each key.
- An `alert` is accepted by itself. A `confirm` or `prompt` waits for `ab dialog accept` or `ab dialog dismiss`.
- The time includes the tool's own overhead: it errs slow, never fast.

Judge the step as [analysis](analysis.md) says and record it. A function stops at its first step that does not pass.

```bash
python3 <this skill>/scripts/record_step.py plan.json --out "$run" --step quote/3 --verdict PASS \
    --observed "Total: 29.97 in the quote box" --ms 729 --evidence "$run/quote/03-click.png" "$run/quote/03-click.webm"
python3 <this skill>/scripts/record_step.py plan.json --out "$run" --step coupon/3 --verdict FAIL \
    --observed "No coupon applied" --reason "failed request: POST /api/coupon -> 500" --evidence "$run/coupon/03-click.png"
```

`FAIL` and `NOT-RUN` need a `--reason`, in the words of [analysis](analysis.md). It writes `results.json` and
`report.md` like `web_test.py`: a step not recorded yet is `NOT RUN`. It refuses a production plan, a step out of order, a
`PASS` without evidence or over its budget, and evidence outside `$run/<function>/`.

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

- **How long a request took, or which are still open.** When that decides a verdict, run the function with
  `web_test.py`.
- **Every frame that matters:** the contact sheet can miss one new line of text. The screenshot shows the answer.
