import logging
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DomainEvent:
    event_type: str
    payload: dict[str, Any]
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_type": self.event_type,
            "payload": self.payload,
            "occurred_at": self.occurred_at.isoformat(),
        }


EventHandler = Callable[[DomainEvent], Awaitable[None]]


class EventBus:
    """In-process async pub/sub bus so submission emits events once and consumers react independently."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[EventHandler]] = defaultdict(list)

    def subscribe(self, event_type: str, handler: EventHandler) -> None:
        if handler not in self._subscribers[event_type]:
            self._subscribers[event_type].append(handler)

    def clear(self) -> None:
        self._subscribers.clear()

    async def publish(self, event: DomainEvent) -> None:
        handlers = list(self._subscribers.get(event.event_type, []))
        handlers.extend(self._subscribers.get("*", []))
        for handler in handlers:
            try:
                await handler(event)
            except Exception:
                logger.exception(
                    "Event handler %s failed for event %s",
                    getattr(handler, "__name__", repr(handler)),
                    event.event_type,
                )


def make_answer_submitted_event(
    *,
    raw_answer_id: str,
    climb_id: str,
    player_id: str,
    day_date: str,
    step_index: int,
    prompt_id: str,
    normalized_answer: str,
    is_valid: bool,
    timed_out: bool,
    predicted_rarity: float,
    net_lift_km: float,
    cumulative_altitude_km: float,
) -> DomainEvent:
    return DomainEvent(
        event_type="answer.submitted",
        payload={
            "raw_answer_id": raw_answer_id,
            "climb_id": climb_id,
            "player_id": player_id,
            "day_date": day_date,
            "step_index": step_index,
            "prompt_id": prompt_id,
            "normalized_answer": normalized_answer,
            "is_valid": is_valid,
            "timed_out": timed_out,
            "predicted_rarity": predicted_rarity,
            "net_lift_km": net_lift_km,
            "cumulative_altitude_km": cumulative_altitude_km,
        },
    )


def make_climb_completed_event(
    *,
    climb_id: str,
    player_id: str,
    day_date: str,
    scoring_version: str,
    base_altitude_km: float,
    layer_reached: str,
) -> DomainEvent:
    return DomainEvent(
        event_type="climb.completed",
        payload={
            "climb_id": climb_id,
            "player_id": player_id,
            "day_date": day_date,
            "scoring_version": scoring_version,
            "base_altitude_km": base_altitude_km,
            "layer_reached": layer_reached,
        },
    )


def make_midnight_bonus_event(
    *,
    day_date: str,
    climbs_awarded: int,
    total_bonus_km: float,
) -> DomainEvent:
    return DomainEvent(
        event_type="midnight_bonus.computed",
        payload={
            "day_date": day_date,
            "climbs_awarded": climbs_awarded,
            "total_bonus_km": total_bonus_km,
        },
    )


__all__ = [
    "DomainEvent",
    "EventBus",
    "EventHandler",
    "asdict",
    "make_answer_submitted_event",
    "make_climb_completed_event",
    "make_midnight_bonus_event",
]
