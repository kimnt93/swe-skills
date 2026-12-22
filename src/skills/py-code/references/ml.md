# ML

ML code is ordinary engineering: a package, tests, a review, and proof by a number.

```
src/<package>/ml/
  data.py       load and validate raw data (polars), one function per source
  features.py   pure functions: frame in, frame out; no I/O, no clock
  split.py      train / validation / test splits
  train.py      fit a model from a config; returns the model and its training report
  evaluate.py   metrics on a split; returns a typed report
  artefact.py   save / load the model + its model card (S3)
  serve.py      inference: load once, predict on validated input
```

Notebooks are for exploration: what runs twice moves into the package with a test.

## Rules

- **No look-ahead.** Time-ordered data splits **by time**, never at random: train on the past, validate on the next
  window, test on a later one. A feature at time t uses only data available before t (shift, then roll). Watch for
  lists that hold only the entities that still exist.
- **Reproducible:** a config (a `msgspec.Struct`) holds every hyperparameter and the data snapshot id; every seed is
  set (`random`, `numpy`, the framework's); `uv.lock` is committed.
- **The model card** is saved next to the model: commit, config, data snapshot id and row counts, split boundaries,
  metrics per split, library versions.
- **Evaluate like a benchmark** (the **explain-the-number** principle): a fixed split, a baseline (last value, moving
  average, the current model), the metric over several seeds or with an interval. A model ships only when it beats the
  current one on the test window.
- **Serving:** batch predictions written to PostgreSQL or a topic by a worker; or a small Litestar service the Go API
  calls; or ONNX in the Go or Rust service when latency matters. Validate input exactly as training did.
- **One feature function** serves training and inference.

## Tests

| What | Test |
|---|---|
| feature functions | small hand-built frames, with NaN, empty and one-row inputs |
| no look-ahead | changing future rows does not change past features |
| the pipeline runs | train and evaluate on a tiny fixture in CI (seconds) |
| quality does not regress | the metric on a frozen small dataset, within a tolerance |
| serving matches training | the same rows through `serve.predict` and the training path give equal output |
