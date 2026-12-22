# Python package with a Rust core: scaffold

**Rust owns the logic, Python is an adapter.** Start from `assets/pyrust-template`.

```text
Cargo.toml                   [workspace] crates/*; one version set for pyo3 (+ numpy, pyo3-polars, polars), lints, profiles
pyproject.toml               maturin: manifest-path, python-source, module-name, features
crates/<name>-core/          PURE Rust: the one implementation (state types), typed errors, unit tests. No pyo3.
crates/<name>-python/        cdylib `_native`: #[pyclass]/#[pyfunction] adapters, error -> exception. No arithmetic.
python/<pkg>/__init__.py     re-exports from ._native, no logic; __all__
python/<pkg>/_native.pyi     type stubs for every native symbol;  py.typed
tests/                       pytest against the installed extension
```

- **One implementation per concept, in core,** with the lifecycle `new(..) -> Result`, `update`, `value`, `reset`, and a
  bulk `extend` that leaves the same state as one `update` per value. Python never repeats arithmetic, warm-up or
  repair.
- Missing data is `NaN` or `null` at the boundary, never `0`.

## Why the build is set up this way

- `pyo3 = { features = ["abi3-py311"] }`: one wheel per platform for every Python from 3.11.
- `extension-module` is **off** in Cargo and **on** only through maturin
  (`[tool.maturin] features = ["pyo3/extension-module"]`). With it on, `cargo test --workspace` fails to link (undefined
  `Py*` symbols).
- `crate-type = ["cdylib"]`, `[lib] name = "_native"`, `module-name = "<pkg>._native"`: the private extension sits
  inside the public package.

## Steps

1. Copy `assets/pyrust-template/.`; rename `example-ta` and `example_ta`; keep the sample `ExponentialMovingAverage` as
   the pattern, or replace it.
2. `python -m venv .venv && . .venv/bin/activate && pip install maturin pytest numpy ruff && maturin develop --release`
3. Add a symbol with [pyrust-binding](pyrust-binding.md), a frame with [pyrust-polars](pyrust-polars.md), and release
   with [pyrust-release](pyrust-release.md).
