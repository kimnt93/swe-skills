"""The rules of pipeline/sales.py on the real functions. One test per rule; a failure names the rule.

A case is the history of one shop. The functions work per shop, so one table holds 50 cases: a call on a small table
costs as much as a call on a big one.
"""

from __future__ import annotations

import math
import os
from datetime import date, timedelta

import polars as pl
from hypothesis import example, given, settings
from hypothesis import strategies as st

from pipeline.sales import TOLERANCE, WINDOW, combine, replace_day, totals, with_trend

CASES = int(os.environ.get("LOGIC_CASES", "1000"))  # small in `make verify`; the gate asks for many
SHOPS = 50
SETTINGS = settings(max_examples=math.ceil(CASES / SHOPS), deadline=None, database=None)

FIRST = date(2026, 1, 1)
DAYS = 7
SCHEMA = {"shop": pl.String, "day": pl.Date, "amount": pl.Float64}
AMOUNTS = (None, 0.0, 0.1, 0.2, 0.7, 1.0, 19.99, 1e-3, 1e6)  # None: no row that day; some have no exact float

History = dict[int, float]  # day -> amount


def history(number: int) -> History:
    """One drawn number is a whole history, because drawing costs time. 0 is a shop without rows."""
    days = {}
    for day in range(DAYS):
        number, pick = divmod(number, len(AMOUNTS))
        if AMOUNTS[pick] is not None:
            days[day] = AMOUNTS[pick]
    return days


NUMBERS = st.integers(0, len(AMOUNTS) ** DAYS - 1)
SALES = st.lists(NUMBERS, min_size=SHOPS, max_size=SHOPS).map(lambda numbers: [history(n) for n in numbers])
DAY = st.integers(0, DAYS - 1)


def table(shops: list[History], days: range = range(DAYS)) -> pl.DataFrame:
    """The newest row first: a table comes in any order."""
    rows = [(f"s{shop:02}", FIRST + timedelta(day), days_of[day])
            for shop, days_of in enumerate(shops) for day in reversed(days) if day in days_of]  # fmt: skip
    return pl.DataFrame(rows, schema=SCHEMA, orient="row")


def by_shop(frame: pl.DataFrame, column: str) -> list[list[tuple[int, float | None]]]:
    """shop -> (day, value), in the order of the table."""
    found = [[] for _ in range(SHOPS)]
    for shop, day, value in frame.select("shop", "day", column).iter_rows():
        found[int(shop[1:])].append(((day - FIRST).days, value))
    return found


def close(a: float | None, b: float | None) -> bool:
    return a is b if a is None or b is None else math.isclose(a, b, rel_tol=TOLERANCE, abs_tol=TOLERANCE)


@SETTINGS
@given(SALES, DAY, st.sampled_from(AMOUNTS[1:]))
@example([{0: 1.0, 1: 0.7, 2: 0.1}], 1, 1e6)
def test_data_r1_the_trend_never_looks_ahead(sales, today, other):
    """What happens today or later must not change the trend of today or an earlier day."""
    changed = [{day: other if day >= today else amount for day, amount in shop.items()} for shop in sales]
    was, now = (by_shop(with_trend(table(shops)), "trend") for shops in (sales, changed))
    for shop, one, two in zip(sales, was, now):
        one, two = ([pair for pair in pairs if pair[0] <= today] for pairs in (one, two))
        assert one == two, f"DATA-R1: {shop}, all from day {today} on set to {other}, expected {one}, got {two}"


@SETTINGS
@given(SALES)
@example([{0: 1.0, 1: 2.0, 2: 3.0, 3: 4.0, 4: 5.0}])
def test_data_r2_the_trend_is_the_mean_of_the_last_days_before(sales):
    for shop, got in zip(sales, by_shop(with_trend(table(sales)), "trend")):
        want = []
        for day in sorted(shop):
            before = [shop[d] for d in sorted(shop) if d < day][-WINDOW:]
            want.append((day, sum(before) / len(before) if before else None))
        same = [d for d, _ in got] == [d for d, _ in want] and all(close(a[1], b[1]) for a, b in zip(got, want))
        assert same, f"DATA-R2: {shop}, expected {want}, got {got}"


@SETTINGS
@given(SALES, SALES, DAY)
@example([{0: 1.0, 1: 2.0}], [{1: 3.0}], 1)
def test_data_r3_a_day_that_runs_again_replaces_its_rows(saved, new, day):
    when, rows = FIRST + timedelta(day), table(new, range(day, day + 1))
    once = replace_day(table(saved), when, rows)
    twice = replace_day(once, when, rows)
    for runs, got in (("one run", once), ("two runs", twice)):
        for shop, run, found in zip(saved, new, by_shop(got, "amount")):
            want = {d: amount for d, amount in shop.items() if d != day} | ({day: run[day]} if day in run else {})
            assert found == sorted(want.items()), (
                f"DATA-R3: saved {shop}, day {day} is now {run.get(day)}, {runs}, expected {sorted(want.items())}, got {found}"
            )


@SETTINGS
@given(SALES, st.integers(0, DAYS), st.integers(0, DAYS))
@example([{0: 0.1, 1: 0.2, 2: 0.7}], 1, 2)
def test_data_r4_parts_give_the_same_totals(sales, first, second):
    cut, end = sorted((first, second))
    whole = {shop: tuple(row) for shop, *row in totals(table(sales)).iter_rows()}
    parts = combine([totals(table(sales, days)) for days in (range(cut), range(cut, end), range(end, DAYS))])
    parts = {shop: tuple(row) for shop, *row in parts.iter_rows()}
    for n, shop in enumerate(sales):
        want, got = (found.get(f"s{n:02}", (0, 0.0)) for found in (whole, parts))
        same = want[0] == got[0] == len(shop) and close(want[1], got[1])
        assert same, f"DATA-R4: {shop}, cut at days {cut} and {end}, expected {want}, got {got}"
