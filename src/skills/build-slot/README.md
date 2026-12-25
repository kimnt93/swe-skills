# build-slot

You get a queue for heavy builds on a shared machine: two run at once, the others wait for their turn.
The command is `swe-build-slot`. On Linux it can also keep all jobs together under one memory limit.

**Use it when:** a compile, an image build or a heavy test run is about to start on a machine that other agents use too, or such jobs already fill it.

**Ask for it like this:** "Build the Rust workspace without slowing down the other agents on this machine" or "Which builds are running on this machine, and which ones wait?", or run `/swe:build-slot`.

**In this folder:**
- `scripts/@PLUGIN@-build-slot.py`: the command itself, for Linux, macOS and Windows. The build puts swe in its name.
