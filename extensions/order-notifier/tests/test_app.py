import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app  # noqa: E402

T = "retail/orders/created/v1/42"


def payload(oid="42"):
    return json.dumps({"order": {"id": oid}})


def test_valid_event_is_notified_and_acked():
    sent = []
    assert app.handle(T, payload(), set(), lambda k, o: sent.append((k, o))) == app.ACK
    assert sent == [("created", "42")]


def test_duplicate_is_acked_but_not_processed_twice():
    sent, seen = [], set()
    notify = lambda k, o: sent.append((k, o))  # noqa: E731
    app.handle(T, payload(), seen, notify)
    assert app.handle(T, payload(), seen, notify) == app.ACK
    assert len(sent) == 1


def test_created_and_cancelled_for_same_order_are_distinct():
    sent, seen = [], set()
    notify = lambda k, o: sent.append(k)  # noqa: E731
    app.handle("retail/orders/created/v1/42", payload(), seen, notify)
    app.handle("retail/orders/cancelled/v1/42", payload(), seen, notify)
    assert sent == ["created", "cancelled"]


def test_malformed_payload_is_rejected():
    assert app.handle(T, "not json", set()) == app.REJECT
    assert app.handle(T, "{}", set()) == app.REJECT


def test_unexpected_topic_is_rejected():
    assert app.handle("retail/orders/refunded/v1/42", payload(), set()) == app.REJECT
