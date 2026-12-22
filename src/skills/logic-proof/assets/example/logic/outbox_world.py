"""Runs the real worker in a world where any step can go wrong. The tests and
the recorder share it.

The worker talks to its store, its gateway and its clock through ports. Here
every port call first takes the next moment of a script: the call works, the
worker dies just before or just after it, or it is slow: the lease runs out and
another worker does a whole round before the call lands. The product code is
not changed for this.
"""

from __future__ import annotations

from collections.abc import Iterable

from shop.outbox import Lease, Store, work_once

MOMENTS = ("ok", "dies_before", "dies_after", "slow")
LEASE = 30


class Died(BaseException):
    """Not an Exception, so no `except Exception` in the product can survive
    it: a dead process runs nothing."""


class FakeGateway:
    """Delivers each key once, as the provider promises (guarded by
    tests/test_contracts.py)."""

    def __init__(self) -> None:
        self.keys: set[str] = set()
        self.delivered: list[str] = []

    def send(self, key: str, body: str) -> None:
        if key not in self.keys:
            self.keys.add(key)
            self.delivered.append(body)


# one database for all worlds: opening one costs more than a whole round
EMPTY = Store()


class World:
    def __init__(self, jobs: int, script: Iterable[str] = ()) -> None:
        self.now = 0
        self.store = EMPTY
        self.store.db.execute("DELETE FROM jobs")
        self.gateway = FakeGateway()
        self.script = iter(script)
        self.busy = 0  # workers in a round; a slow call starts the next one
        self.events: list[dict[str, object]] = []
        self.jobs = [self.store.save(f"message {n + 1}") for n in range(jobs)]

    def deliveries(self, job: int) -> int:
        return self.gateway.delivered.count(f"message {job}")

    def pass_time(self) -> None:
        """The clock moves past every lease."""
        held = self.store.db.execute(
            "SELECT id FROM jobs WHERE done = 0 AND until > ? ORDER BY id",
            (self.now,),
        )
        self.events += [{"event": "expire", "job": job} for (job,) in held]
        self.now += LEASE

    def round(self) -> bool:
        """One worker handles one job; True when it found one and lived."""
        self.busy += 1
        worker = Ports(self, f"w{self.busy}")
        try:
            return work_once(worker, worker, lambda: self.now, LEASE)
        except Died:
            self.events.append({"event": "crash", "worker": worker.name})
            return False
        finally:
            self.busy -= 1

    def play(self, rounds: int) -> World:
        """`rounds` rounds of the script, then healthy workers until nothing is
        left to do."""
        for _ in range(rounds):
            self.round()
            self.pass_time()
        self.script = iter(())
        while self.round():
            pass
        return self


class Ports:
    """The store and the gateway as one worker sees them."""

    def __init__(self, world: World, name: str) -> None:
        self.world, self.name = world, name

    def call(self, action):
        moment = next(self.world.script, "ok")
        if moment == "dies_before":
            raise Died
        if moment == "slow":
            self.world.pass_time()
            self.world.round()
        answer = action()
        if moment == "dies_after":
            raise Died
        return answer

    def log(self, event: str, **values: object) -> None:
        self.world.events.append(
            {"event": event, "worker": self.name, **values}
        )

    def claim(self, now: int, lease: int) -> Lease | None:
        def action() -> Lease | None:
            got = self.world.store.claim(self.world.now, lease)
            if got:
                self.log("claim", job=got.job, token=got.token)
            return got

        return self.call(action)

    def send(self, key: str, body: str) -> None:
        def action() -> None:
            before = len(self.world.gateway.delivered)
            self.world.gateway.send(key, body)
            new = len(self.world.gateway.delivered) > before
            self.log("send", job=int(body.split()[-1]), new=new)

        self.call(action)

    def finish(self, lease: Lease) -> bool:
        def action() -> bool:
            done = self.world.store.finish(lease)
            self.log("finish", job=lease.job, token=lease.token, ok=done)
            return done

        return self.call(action)
