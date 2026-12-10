# iOS on a Mac over SSH

Scripts: `<this skill>/scripts/ios.py`. Set the Mac first ([SKILL](../SKILL.md#the-mac-setting)). It runs only the
mobile steps below, each as a script sent to `/bin/sh -s` on the Mac with its own PATH (Homebrew's folders first): the Mac's
login shell (zsh, fish, bash) never parses it, and values with spaces or quotes arrive as one word. Everything lives
under `~/mobile-builds` on the Mac; a folder outside it is refused.

```bash
i="python3 <this skill>/scripts/ios.py"
$i check                                 # reachable, Xcode, an iOS runtime, 20 GB free, node, rsync: exit 5 = it cannot do the job
```

`check` failing means **stop and say what is missing** (exit 255 = ssh could not connect: say so, do not repair it).
Real devices and signing for a store are out of scope: a simulator build is signed ad hoc (`CODE_SIGN_IDENTITY=-`, no account or
certificate). That matters: an unsigned simulator app has no entitlements, and the Keychain, so a secure store, refuses it.

## Send the project, install dependencies

```bash
$i sync <worktree dir>                   # git's tracked and untracked-not-ignored files only -> ~/mobile-builds/<name>-<hash>
$i deps <worktree dir>                   # npm ci / yarn / pnpm (by lockfile), expo prebuild if needed, pod install
```

- The folder name is the worktree's name plus a hash of its full path: **one folder per worktree**, so two worktrees
  never share or wipe each other. `sync` deletes on the Mac only files it sent earlier and that are no longer in the
  work tree (it keeps a manifest); what the Mac built (`node_modules`, `Pods`, `.derived`) is never removed by a sync.
- A `.env` or any ignored file does not travel. A secret that is *tracked* travels, as it is in the repository anyway.
- Submodules are not sent. No pnpm on the Mac: the version comes from `packageManager` and runs through `npx`.
- The first `deps` takes minutes; run it in the background. It waits for the Mac's one build slot.

## Your own simulator

```bash
$i device --kind phone                   # or tablet; makes mobrun-<id>-<kind>, boots it, prints "udid"
```

It picks the newest iOS runtime and a fitting device type (`--device-type`, `--runtime` override), claims the simulator
and boots it. Every later command takes `--udid`; there is no way to say `booted`.

## Build, install, launch, look

```bash
$i build <worktree dir> --udid <UDID> [--scheme S] [--workspace ios/App.xcworkspace] [--action test]
                                         # prints scheme, app (relative path), bundle id, the log, the last lines
$i install --udid <UDID> --project <worktree dir> <app path from build>
$i launch  --udid <UDID> <bundle id>
$i shot    --udid <UDID> ~/evidence/ios-first.png     # open it
$i logs    --udid <UDID> --since 5m --process <name>  # error and fault lines
$i pull    --project <worktree dir> .logs/<file> --out ~/evidence/mac   # a file or folder from the project folder
```

- A workspace or scheme that is not unambiguous is a stop that lists the choices: name it. A CocoaPods workspace lists a
  scheme for every pod: the app's own scheme (the workspace's name) is picked.
- Expo and React Native build **Release** by default (Debug needs Metro and shows nothing without it); `--configuration`
  overrides. `--action test` runs `xcodebuild test` with a result bundle you can `pull`.
- Derived data is in the project folder (`.derived`), so builds of two worktrees do not mix.

## Shut down

```bash
$i down --udid <UDID>                    # shuts down and deletes the simulator (it checks the name on the Mac too)
$i clean <worktree dir>                  # removes this worktree's folder on the Mac, and only that
```

`down` refuses a UDID without your claim. Other simulators on the Mac are never touched.

## The Mac must stay awake

A Mac that sleeps (the factory setting can be 1 minute idle) drops the connection and stops the simulators. While a run
holds a simulator, or `deps` or `build` runs, the scripts keep it awake with `caffeinate -i`: the system's own tool, no
sudo, no setting changed. Each command that names your simulator renews the hold; a hold always has a time limit (30
minutes after the last command, 120 for a build; `MOBILE_MAC_AWAKE_MINUTES` changes the first), so a lost run never keeps
the Mac awake for good. `down` ends the simulator's hold and `cleanup --yes` ends every hold; `ios.py awake` shows what is
held and what the system says. `check` warns about the Mac's sleep setting. It cannot wake a Mac that is already asleep:
touch it, then run again.

## When the connection is lost

Exit 255 = ssh could not reach the Mac: stop and say so (a message that says *timed out* usually means it fell asleep). What this user made there is still owed, and the claims know
it: `ios.py list` shows the simulators and the folders. Once the Mac answers, `ios.py cleanup --yes` shuts down and
deletes them (one already gone is fine; without `--yes` it only lists, because claims are per user, not per run).
Do not wait for the Mac: report which steps were done and what is owed.
