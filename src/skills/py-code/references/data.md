# Python data and speed

Choose the library from the job, then **measure on the target machine** (`python3 <this skill>/scripts/bench.py`).
Measured on Python 3.12 with one tick of about 250 bytes, median:

| Job | Result (x = slower than the fastest) |
|---|---|
| decode JSON to a typed object | `msgspec` Struct 0.95 us (1.0x) · `orjson` dict 1.06 us (1.1x) · stdlib `json` 4.3 us (4.5x) |
| encode JSON | `orjson` 0.41 us (1.0x) · `msgspec` 0.67 us (1.6x) · stdlib 5.1 us (12x) |
| parse `2026-10-07T03:14:15.926Z` | `ciso8601` 0.14 us (1.0x) · `datetime.fromisoformat` 0.23 us (1.6x) · `dateutil` 6.4 us (45x) · `strptime` 6.5 us (46x) |
| group-by over 2M rows x 500 keys | polars lazy 11 ms (1.0x) · polars eager 32 ms (2.9x) · pandas 160 ms (14x) |
| per-row Python callback, 200k rows | polars expression 0.14 ms · pandas `apply(axis=1)` 2.5 s (about 17,000x) |

## JSON and messages

- **You own the schema** (Kafka, queues, files): a `msgspec.Struct` and one reused `msgspec.json.Decoder(T)`.
  `frozen=True`, `omit_defaults=True` for compact output, `array_like=True` for positional formats, `tag=` for
  families of messages, `msgspec.msgpack` for MessagePack.
- **Dict-shaped or unknown JSON:** `orjson` (`OPT_SERIALIZE_NUMPY`, `OPT_NAIVE_UTC`, a `default=` hook for the rest).
- **API edges and settings:** `msgspec` too: `msgspec.convert(data, T)` for a decoded dict, `strict=False` for text
  from the environment.
- **Forward, do not parse:** a frame you only relay stays `bytes`. A few fields of a big document: a `Struct` with
  only those fields.

## Timestamps

- UTC-aware from edge to edge: parse once on the way in, format once on the way out. A source's local time is
  converted at the boundary, by a documented rule.
- `ciso8601.parse_datetime` in hot loops; `datetime.fromisoformat` elsewhere is enough.
- Between your own services prefer an integer epoch, with the unit in the field name (`ts_ns`).
- In polars: `pl.Datetime("ns", "UTC")`, `str.to_datetime` and `dt.convert_time_zone`, no Python callback.

## Tables: polars

- Lazy first: `pl.scan_parquet(path).filter(...).group_by(...).agg(...).collect()`, one `collect()` at the end,
  `collect(engine="streaming")` for data larger than memory.
- Expressions only: no `map_elements` or `iter_rows` on a hot path.
- Explicit dtypes, UTC datetimes, `null` for missing (never `0` or `NaN` as a marker unless the contract says so).
- Point-in-time joins: `join_asof`, backward, with `by=`. Never fill forward into the past.
- Parquet (zstd) and Arrow IPC for storage; `to_pandas()` only where a third-party library demands it.
- From pandas: `groupby().agg` is `group_by().agg`, `df[col] = ...` is `with_columns`, `merge` is `join`, `merge_asof` is
  `join_asof`, `apply(axis=1)` is an expression, `pd.to_datetime` is `str.to_datetime`.
- Pin polars exactly in the project and rerun the tests on an upgrade.

## Other levers

`blake3` for content digests, `xxhash` for non-cryptographic hashes, `zstandard` for storage, `lz4` on the wire.
Profile before you tune (`py-spy`, `cProfile`, `python -X importtime`), and report medians.
