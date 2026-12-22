"""The daily sales pipeline: pure functions of tables. Reading, writing and the
clock stay in the assets that call them.

1. The trend of a day is the mean of the last three days before it. It never
   uses the day itself or a later one: the forecast for a day is made before
   that day is over.
2. A day that runs again replaces its rows. The other days stay as they are.
3. The totals are the same whether the rows come in one go or in parts. Counts
   are exact. A sum of floats depends on the order of the additions, so it may
   differ by one part in 1,000,000,000.
"""

from __future__ import annotations

from datetime import date

import polars as pl

WINDOW = 3
TOLERANCE = 1e-9  # relative; the source of the number is point 3 above


def with_trend(sales: pl.DataFrame) -> pl.DataFrame:
    """Adds `trend` to one row per shop and day (`shop`, `day`, `amount`). A
    shop's first day has none."""
    before = pl.col("amount").shift(1).rolling_mean(WINDOW, min_samples=1)
    return sales.sort("shop", "day").with_columns(trend=before.over("shop"))


def replace_day(
    saved: pl.DataFrame, day: date, rows: pl.DataFrame
) -> pl.DataFrame:
    """The saved table after the run of one day. `rows` holds only that day. In
    PostgreSQL: delete the day and insert its rows in one transaction."""
    return pl.concat([saved.filter(pl.col("day") != day), rows]).sort(
        "shop", "day"
    )


def totals(sales: pl.DataFrame) -> pl.DataFrame:
    """Count and sum per shop, of a part or of everything."""
    return (
        sales.group_by("shop")
        .agg(count=pl.len(), amount=pl.col("amount").sum())
        .sort("shop")
    )


def combine(parts: list[pl.DataFrame]) -> pl.DataFrame:
    """The totals of everything, from the totals of its parts."""
    return (
        pl.concat(parts)
        .group_by("shop")
        .agg(pl.col("count").sum(), pl.col("amount").sum())
        .sort("shop")
    )
