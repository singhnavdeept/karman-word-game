import pytest

from app.events.bus import DomainEvent, EventBus


@pytest.mark.asyncio
async def test_event_bus_isolates_failing_subscribers():
    bus = EventBus()
    received: list[str] = []

    async def failing_handler(event: DomainEvent) -> None:
        raise RuntimeError("boom")

    async def healthy_handler(event: DomainEvent) -> None:
        received.append(event.payload["answer"])

    bus.subscribe("answer.submitted", failing_handler)
    bus.subscribe("answer.submitted", healthy_handler)

    await bus.publish(DomainEvent(event_type="answer.submitted", payload={"answer": "beacon"}))
    assert received == ["beacon"]
