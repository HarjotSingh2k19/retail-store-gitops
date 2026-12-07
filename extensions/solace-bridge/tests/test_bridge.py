import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import bridge  # noqa: E402


def body(order_id="123"):
    return json.dumps({"order": {"id": order_id}}).encode()


def test_created_topic():
    t = bridge.build_topic("com.amazon.sample.events.orders.OrderCreatedEvent", body("abc"))
    assert t == "retail/orders/created/v1/abc"


def test_cancelled_topic():
    t = bridge.build_topic("com.amazon.sample.events.orders.OrderCancelledEvent", body("abc"))
    assert t == "retail/orders/cancelled/v1/abc"


def test_missing_id_falls_back_to_unknown():
    assert bridge.build_topic("OrderCreatedEvent", b"{}").endswith("/unknown")
    assert bridge.build_topic("OrderCreatedEvent", b"not json").endswith("/unknown")


def test_order_id_cannot_inject_topic_levels_or_wildcards():
    t = bridge.build_topic("OrderCreatedEvent", body("a/b>*"))
    assert t == "retail/orders/created/v1/a_b__"


def _msg(type_id="OrderCreatedEvent"):
    channel = MagicMock()
    method = SimpleNamespace(delivery_tag=7)
    props = SimpleNamespace(headers={"__TypeId__": type_id})
    return channel, method, props


def test_ack_only_after_successful_publish():
    channel, method, props = _msg()
    calls = []
    channel.basic_ack.side_effect = lambda *_: calls.append("ack")
    publish = MagicMock(side_effect=lambda *_: calls.append("publish"))
    assert bridge.forward(channel, method, props, body(), publish) is True
    assert calls == ["publish", "ack"]
    channel.basic_nack.assert_not_called()


def test_nack_and_requeue_when_publish_fails():
    channel, method, props = _msg()
    publish = MagicMock(side_effect=RuntimeError("solace down"))
    assert bridge.forward(channel, method, props, body(), publish) is False
    channel.basic_nack.assert_called_once_with(7, requeue=True)
    channel.basic_ack.assert_not_called()
