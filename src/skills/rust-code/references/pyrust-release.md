# pyo3 package: build, test, release

*Verified on 2026-11-02 with: maturin 1.15 in a Rust container (abi3 wheel for Python >= 3.11). The CI and publish steps
follow maturin's documentation: dry-run them in the target CI first.*

`maturin develop --release` installs the extension; run it after every Rust change. **Benchmark and compare only
`--release`:** a debug build is 10 to 100 times slower.

## Before every merge

The skill's checks, and:

```bash
python -c "import <pkg>, importlib.resources as r; print(r.files('<pkg>').joinpath('py.typed').is_file())"   # py.typed is shipped
```

Every native symbol is in `_native.pyi` and `__init__.__all__` (a test can compare `dir(_native)` with the stub).
`cargo tree -d -i polars` is empty when polars is used. `Cargo.lock` is committed.

## Wheels

```bash
maturin build --release --strip              # <pkg>-<ver>-cp311-abi3-<platform>.whl
maturin sdist
```

- **Linux:** build in a manylinux image (`ghcr.io/pyo3/maturin`, or `maturin-action` with `manylinux: auto`), so that
  the wheel runs on an older glibc; musl is its own target (`--target x86_64-unknown-linux-musl`). **macOS:** `x86_64`
  and `aarch64`, or `universal2`. **Windows:** MSVC.
- A native dependency (librdkafka, OpenSSL) is vendored (`cmake-build`, `vendored`), or its system package is documented.

## CI

1. `lint`: fmt, clippy, ruff. 2. `test`: `cargo test`, then `maturin develop` and pytest on Python 3.11, 3.12 and 3.13.
   3. `wheels`: a matrix of OS and architecture, artifacts uploaded. 4. `publish`, on a version tag only: trusted
   publishing (OIDC), **never a long-lived token in the repository**. Third-party actions are pinned to a commit.

**Image:** a builder stage (`rust:1`, `python3-dev`, `maturin`, `cmake` for rdkafka) runs `maturin build --release`; the
runtime stage installs the wheel into a slim Python image as a non-root user. Copy `Cargo.lock`, and cache
`~/.cargo/registry` and `target` (`deployment-setup`).

## Release

1. The same version in `Cargo.toml` (workspace) and `pyproject.toml`; changelog; license files.
2. A wheel for every target, each **installed in a clean venv and tried**: the import and one call per public symbol.
3. Tag, publish from CI, then `pip install <pkg>==<ver>` from the index in a clean environment.
