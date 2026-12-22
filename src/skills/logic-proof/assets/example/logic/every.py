"""`@every(cases)` runs a test on LOGIC_CASES drawn cases: a few in `make
verify`, 100,000 when the gate asks.

Hypothesis spends about a millisecond on each example it makes, and far less on
a number inside it. So an example is a list of 25 cases here. A failure still
names the one case that fails.
"""

from __future__ import annotations

import math
import os
from collections.abc import Callable

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

CASES = int(os.environ.get("LOGIC_CASES", "1000"))
AT_ONCE = 25


def known_broken(link: str) -> pytest.MarkDecorator:
    """Marks the test of a rule the code is known to break: an ordinary run
    skips it and names the link, the gate (it sets LOGIC_CASES) runs it. The
    rule in `logic.json` has the same link."""
    return pytest.mark.skipif(
        "LOGIC_CASES" not in os.environ, reason=f"known broken: {link}"
    )


def every(cases: st.SearchStrategy, *fixed: tuple) -> Callable:
    """`cases` draws the arguments of the test as a tuple; `fixed` are cases
    that always run."""

    def decorate(test: Callable) -> Callable:
        def run(drawn: list[tuple]) -> None:
            for case in drawn:
                test(*case)

        run.__name__, run.__doc__ = test.__name__, test.__doc__
        run.__module__ = test.__module__
        run = given(st.lists(cases, min_size=AT_ONCE, max_size=AT_ONCE))(run)
        for case in fixed:
            run = example([case])(run)
        return settings(
            max_examples=math.ceil(CASES / AT_ONCE),
            deadline=None,
            database=None,
        )(run)

    return decorate
