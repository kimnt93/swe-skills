# pyo3 + polars

*Verified on 2026-12-22 with: pyo3 0.29, pyo3-polars 0.28, polars =0.55.2 (Rust) and the newest Python polars, built by
maturin. Test again when one of the set changes.*

Reference: `assets/pyrust-polars/lib_with_polars.rs` (`ema_frame`), `test_frame.py` and `polars.toml.snippet` beside it.
A frame crosses the boundary as shared Arrow memory, so nothing is converted row by row; never pandas.

```toml
polars = { version = "=0.55.2", default-features = false }                       # exact pin, features only as needed
pyo3-polars = { version = "0.28", default-features = false, features = ["derive", "lazy"] }
```

`pyo3-polars`, `polars` and `pyo3` are released together: copy the set the repository already pins, and add features
(`lazy`, `dtype-datetime`) as you use them. `cargo tree -d -i polars` must print nothing: two polars versions in one
binary cannot exchange data.

```rust
#[pyfunction]
fn ema_frame(py: Python<'_>, df: PyDataFrame, column: &str, period: usize) -> PyResult<PyDataFrame> {
    let mut frame: DataFrame = df.into();
    let series = frame.column(column).map_err(bad)?.as_materialized_series().cast(&DataType::Float64).map_err(bad)?;
    let xs: Vec<f64> = series.f64().map_err(bad)?.iter().map(|v| v.unwrap_or(f64::NAN)).collect();
    let out = py.detach(|| core_compute(&xs, period)).map_err(to_py)?;       // GIL released
    let values: Vec<Option<f64>> = out.into_iter().map(|v| if v.is_nan() { None } else { Some(v) }).collect();
    frame.with_column(Series::new("name".into(), values).into()).map_err(bad)?;
    Ok(PyDataFrame(frame))
}
```

- **`null` is missing, `NaN` is a number.** Map `null` to `NaN` for the numeric core, and the core's warm-up `NaN` back
  to `null`. Never `0`.
- **Large data:** borrow the array (`series.f64()?`, `.cont_slice()` when it is contiguous and has no nulls) instead of
  collecting a `Vec`.
- **No callback per row into Python** (`map_elements`, `apply`).
- UTC `Datetime("ns", "UTC")`. Keep the input's schema and column order; a new column has a documented suffix.
- **Lazy:** take a `PyLazyFrame` when the work is a pure transformation that belongs in the caller's query plan.
- **Expression plugins** (`#[polars_expr]`, `pyo3_polars::derive`) run inside polars' engine, in parallel over chunks.
  They ship in a cdylib of their own and register with `register_plugin_function`; follow the guide of the pinned
  version.
- **Errors:** a polars error becomes a `ValueError` with its message; domain errors keep their classes.
- **Tests:** tiny inline frames; `columns`, values, `null_count()`, dtype, the same result twice, and an unchanged input
  frame.
