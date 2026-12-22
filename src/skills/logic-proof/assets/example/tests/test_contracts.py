"""What the rules assume about others. In a project, run this against the provider's sandbox, not only the fake."""

from __future__ import annotations

from logic.outbox_world import FakeGateway


def test_contract_gateway_delivers_a_key_once():
    gateway = FakeGateway()
    for _ in range(3):
        gateway.send("job-1", "message 1")
    gateway.send("job-2", "message 2")
    assert gateway.delivered == ["message 1", "message 2"]
