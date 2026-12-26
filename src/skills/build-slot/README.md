# build-slot

You get a queue for heavy builds on a shared machine: two run at once, up to two more while the machine has room, and the others wait for their turn.
The command is `swe-build-slot`. It can also run a build on another computer that you registered, and on Linux it can keep all jobs together under one memory limit.

**Use it when:** a compile, an image build or a heavy test run is about to start on a machine that other agents use too, when such jobs already fill it, or when a new computer is to take builds.

**Ask for it like this:** "Build the Rust workspace on our other build computer" or "Which builds are running on this machine, and which ones wait?", or run `/swe:build-slot`.

**In this folder:**
- `scripts/@PLUGIN@-build-slot.py`: the command itself, for Linux, macOS and Windows. The build puts swe in its name.
- `scripts/computers.py`: registers the computers that build for each other. The command is swe-cli computers.
- `references/another-computer.md`: how to register one, what it needs, and what the status tells.
