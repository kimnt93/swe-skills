"""Send each saved job once. A worker leases a job, sends it, then marks it
done. Every store method is one transaction."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Lease:
    job: int
    body: str
    token: int  # grows with every lease of the job


class Gateway(Protocol):
    def send(self, key: str, body: str) -> None:
        """Deliver `body`. A second call with the same key delivers nothing."""


class Store:
    def __init__(self, path: str = ":memory:") -> None:
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS jobs ("
            " id INTEGER PRIMARY KEY,"
            " body TEXT NOT NULL,"
            " done INTEGER NOT NULL DEFAULT 0,"
            " token INTEGER NOT NULL DEFAULT 0,"
            " until INTEGER NOT NULL DEFAULT 0)"
        )

    def save(self, body: str) -> int:
        insert = "INSERT INTO jobs (body) VALUES (?)"
        return int(self.db.execute(insert, (body,)).lastrowid or 0)

    def claim(self, now: int, lease: int) -> Lease | None:
        """Lease the first job that is not done and that nobody holds."""
        row = self.db.execute(
            "UPDATE jobs SET token = token + 1, until = ? WHERE id ="
            " (SELECT id FROM jobs WHERE done = 0 AND until <= ?"
            " ORDER BY id LIMIT 1)"
            " RETURNING id, body, token",
            (now + lease, now),
        ).fetchone()
        return Lease(*row) if row else None

    def finish(self, lease: Lease) -> bool:
        """Mark the job done; False when a later lease was given."""
        changed = self.db.execute(
            "UPDATE jobs SET done = 1 WHERE id = ? AND token = ?",
            (lease.job, lease.token),
        )
        return changed.rowcount == 1


def work_once(
    store: Store,
    gateway: Gateway,
    clock: Callable[[], int],
    lease_seconds: int = 30,
) -> bool:
    """Handle one job; False when no job is free."""
    lease = store.claim(clock(), lease_seconds)
    if lease is None:
        return False
    gateway.send(f"job-{lease.job}", lease.body)
    store.finish(lease)
    return True
