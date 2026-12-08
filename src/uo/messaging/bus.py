"""Event bus port with two adapters: in-memory (tests, the study) and RabbitMQ (topic exchange)."""

from __future__ import annotations

import json
from typing import Protocol

from uo.domain.events import Event

EXCHANGE = "underwriting.events"


class EventBus(Protocol):
    def publish(self, event: Event) -> None: ...


class InMemoryBus:
    def __init__(self) -> None:
        self.events: list[Event] = []

    def publish(self, event: Event) -> None:
        self.events.append(event)


class RabbitMQBus:
    """Publishes each event to a durable topic exchange, routing key = event name (e.g. DocumentsRequested)."""

    def __init__(self, url: str):
        import pika

        self._pika = pika
        self._conn = pika.BlockingConnection(pika.URLParameters(url))
        self._ch = self._conn.channel()
        self._ch.exchange_declare(exchange=EXCHANGE, exchange_type="topic", durable=True)
        self._ch.confirm_delivery()

    def publish(self, event: Event) -> None:
        self._ch.basic_publish(
            exchange=EXCHANGE,
            routing_key=event.name,
            body=json.dumps(event.payload()).encode(),
            properties=self._pika.BasicProperties(content_type="application/json", delivery_mode=2),
            mandatory=False,
        )

    def close(self) -> None:
        self._conn.close()


def from_env(url: str | None) -> EventBus:
    return RabbitMQBus(url) if url else InMemoryBus()
