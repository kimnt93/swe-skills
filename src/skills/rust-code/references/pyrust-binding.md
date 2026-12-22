# pyo3 bindings

Reference: `assets/pyrust-template/crates/example-ta-python/src/lib.rs`. The binding crate **converts types and errors
and nothing else**.

## Add a symbol

1. **Core first:** implement and test it in `<name>-core` (typed error, no pyo3). A `pyfunction` that computes is a bug.
2. **Adapter:** a `#[pyclass]` around the core state (`inner`), a `#[pyfunction]` for a one-shot;
   `#[pyo3(signature = (...))]` for defaults and keyword-only arguments; `///` becomes the Python docstring.
3. **Register** it in the `#[pymodule]` (`m.add_class`, `m.add_function(wrap_pyfunction!(..))`, exception classes).
4. **Python side:** `python/<pkg>/__init__.py` (the import and `__all__`) and `_native.pyi` with exact types
   (`npt.NDArray[np.float64]`, `float | None`).
5. **Tests** (pytest): bulk and scalar give the same, warm-up and `None`, `NaN`, every exception, input that is not
   contiguous or has the wrong dtype, and for a long call that the GIL is released.

## Rules

- **Release the GIL around real work:** `py.detach(|| core_call(slice))` (before pyo3 0.26: `allow_threads`). What runs
  inside is `Send` and touches no Python object.
- **No copy in, one allocation out:** `PyReadonlyArray1<f64>` and `as_slice()?`; input that is not contiguous gets a
  clear `ValueError`, not a silent copy; return `PyArray1::from_vec(py, out)`. For 2-D: `PyReadonlyArray2`,
  `as_array()`. Never loop over Python objects.
- **Errors:** one Python base exception (`create_exception!(_native, PkgError, PyException)`), one subclass per core
  variant, mapped by a `match` in `to_py`, so that a new variant forces a mapping. A message names the parameter, never
  data or a secret. pyo3 itself raises for a wrong argument type (`OverflowError` for a negative `usize`): test it.
- **The boundary checks shape, dtype and range** (`ValueError`, `TypeError`); the core checks the domain rules.
- **State types** have `update`, `value`, `reset`, `extend`, a `__repr__`, and
  `#[pyclass(module = "<pkg>._native", name = "<PublicName>")]`, so that pickling and `repr` show the public path.
- No global mutable state. The same input gives the same output, whatever the threads do.
- **Time:** UTC integers or aware datetimes, converted once by shared helpers, with the unit in the argument's name
  (`ts_ns`).

## Versions

`pyo3`, `numpy`, `pyo3-polars` and `polars` move **as one set** (tested: pyo3 0.29, numpy 0.29, pyo3-polars 0.28, polars
=0.55.2). One raised alone breaks the build or, worse, the ABI between Rust and Python polars.
