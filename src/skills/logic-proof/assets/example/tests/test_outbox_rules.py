"""The rules of docs/payouts.md, section 2, on the real worker, with a crash or
a slow call at any step. The last test compares it with the accepted runs."""

from __future__ import annotations

from hypothesis import strategies as st

from logic import saved
from logic.every import every
from logic.outbox_record import record
from logic.outbox_world import MOMENTS, World

JOBS = 3
STEPS = 10  # the longest script


def story(number: int) -> tuple[int, list[str]]:
    """How many jobs, and one moment per call: all from one drawn number, which
    shrinks to a short script."""
    number, jobs = divmod(number, JOBS)
    script = []
    while number:
        number, moment = divmod(number, len(MOMENTS))
        script.append(MOMENTS[moment])
    return jobs + 1, script


def text(rule: str, jobs: int, script: list[str], what: str) -> str:
    return f"{rule}: {jobs} jobs, script {script}, expected {what}"


STORIES = st.integers(0, JOBS * len(MOMENTS) ** STEPS - 1).map(story)


@every(STORIES, (1, ["ok", "dies_after"]), (1, ["ok", "slow"]))
def test_out_r1_one_message_per_job(jobs, script):
    world = World(jobs, script).play(4)
    for job in world.jobs:
        count = world.deliveries(job)
        what = f"job {job} sent once, got {count} times"
        assert count <= 1, text("OUT-R1", jobs, script, what)


@every(STORIES, (1, ["dies_after"]))
def test_out_r2_every_saved_job_is_sent(jobs, script):
    world = World(jobs, script).play(4)
    for job in world.jobs:
        what = f"job {job} sent, got nothing"
        assert world.deliveries(job) >= 1, text("OUT-R2", jobs, script, what)


@every(STORIES, (1, ["ok", "ok", "dies_after"]))
def test_out_r3_done_only_after_the_message(jobs, script):
    sent = set()
    for event in World(jobs, script).play(4).events:
        if event["event"] == "send":
            sent.add(event["job"])
        if event["event"] == "finish" and event["ok"]:
            what = f"job {event['job']} sent before done, got done first"
            assert event["job"] in sent, text("OUT-R3", jobs, script, what)


@every(STORIES, (1, ["ok", "slow"]))
def test_out_r4_only_the_latest_lease_may_finish(jobs, script):
    latest = {}
    for event in World(jobs, script).play(4).events:
        if event["event"] == "claim":
            latest[event["job"]] = event["token"]
        if event["event"] == "finish" and event["ok"]:
            job, token = event["job"], event["token"]
            newer = latest[job]
            what = f"lease {token} refused after lease {newer}, got done"
            assert token == newer, text("OUT-R4", jobs, script, what)


def test_saved_outbox_runs():
    expected, got = saved.runs("outbox"), record()
    assert sorted(got) == sorted(expected), saved.ADVICE
    for name, events in got.items():
        wrong = saved.difference(expected[name], events)
        assert not wrong, f"the run {name}, {wrong}. {saved.ADVICE}"
