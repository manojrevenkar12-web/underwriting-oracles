import json
import os

import pytest

from uo.domain.events import DocumentsRequested
from uo.messaging.bus import EXCHANGE, RabbitMQBus

URL = os.environ.get("RABBITMQ_URL")


@pytest.mark.integration
@pytest.mark.skipif(not URL, reason="set RABBITMQ_URL to run against a broker")
def test_events_reach_a_subscriber():
    import pika

    conn = pika.BlockingConnection(pika.URLParameters(URL))
    ch = conn.channel()
    ch.exchange_declare(exchange=EXCHANGE, exchange_type="topic", durable=True)
    q = ch.queue_declare(queue="", exclusive=True).method.queue
    ch.queue_bind(queue=q, exchange=EXCHANGE, routing_key="DocumentsRequested")
    bus = RabbitMQBus(URL)
    bus.publish(DocumentsRequested("A-1", ("identity_check",), ("identity_check: test",), "v1", False))
    body = None
    for _ in range(50):
        method, _, body = ch.basic_get(q, auto_ack=True)
        if method:
            break
        conn.sleep(0.1)
    assert body is not None
    msg = json.loads(body)
    assert msg["event"] == "DocumentsRequested" and msg["documents"] == ["identity_check"]
    bus.close()
    conn.close()
