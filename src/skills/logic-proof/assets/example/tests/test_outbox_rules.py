"""The rules of docs/payouts.md, section 2, on the real worker, with a crash or a slow call at any step."""

from __future__ import annotations

from hypothesis import strategies as st

from logic.every import every
from logic.outbox_world import MOMENTS, World

JOBS = 3
STEPS = 10  # the longest script


def story(number: int) -> tuple[int, list[str]]:
    """How many jobs, and one moment per call: all from one drawn number, which shrinks to a short script."""
    number, jobs = divmod(number, JOBS)
    script = []
    while number:
        number, moment = divmod(number, len(MOMENTS))
        script.append(MOMENTS[moment])
    return jobs + 1, script


STORIES = st.integers(0, JOBS * len(MOMENTS) ** STEPS - 1).map(story)


@every(STORIES, (1, ["ok", "dies_after"]), (1, ["ok", "slow"]))
def test_out_r1_one_message_per_job(jobs, script):
    world = World(jobs, script).play(4)
    for job in world.jobs:
        count = world.deliveries(job)
        assert count <= 1, f"OUT-R1: {jobs} jobs, script {script}, expected job {job} sent once, got {count} times"


@every(STORIES, (1, ["dies_after"]))
def test_out_r2_every_saved_job_is_sent(jobs, script):
    world = World(jobs, script).play(4)
    for job in world.jobs:
        assert world.deliveries(job) >= 1, f"OUT-R2: {jobs} jobs, script {script}, expected job {job} sent, got nothing"


@every(STORIES, (1, ["ok", "ok", "dies_after"]))
def test_out_r3_done_only_after_the_message(jobs, script):
    sent = set()
    for event in World(jobs, script).play(4).events:
        if event["event"] == "send":
            sent.add(event["job"])
        if event["event"] == "finish" and event["ok"]:
            assert event["job"] in sent, (
                f"OUT-R3: {jobs} jobs, script {script}, expected job {event['job']} sent before done, got done first"
            )


@every(STORIES, (1, ["ok", "slow"]))
def test_out_r4_only_the_latest_lease_may_finish(jobs, script):
    latest = {}
    for event in World(jobs, script).play(4).events:
        if event["event"] == "claim":
            latest[event["job"]] = event["token"]
        if event["event"] == "finish" and event["ok"]:
            job, token = event["job"], event["token"]
            assert token == latest[job], (
                f"OUT-R4: {jobs} jobs, script {script}, expected lease {token} of job {job} refused"
                f" after lease {latest[job]}, got done"
            )
