"""Breaks the clean-up rules; ruff must report each."""

import os  # noqa

# total = total + 1


def show(value: int) -> str:
    print(value)
    return value  # type: ignore


LIMIT = 1  # noqa: E501
