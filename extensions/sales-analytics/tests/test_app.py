import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app  # noqa: E402

T = "retail/orders/created/v1/1"


def payload(oid):
    return json.dumps({"order": {"id": oid}})


def test_counts_each_order_once():
    s = app.Stats()
    assert app.handle(T, payload("1"), s) == app.ACK
    assert app.handle(T, payload("2"), s) == app.ACK
    assert s.orders == 2


def test_duplicate_is_acked_not_counted():
    s = app.Stats()
    app.handle(T, payload("1"), s)
    assert app.handle(T, payload("1"), s) == app.ACK
    assert s.orders == 1


def test_malformed_is_rejected_and_not_counted():
    s = app.Stats()
    assert app.handle(T, "oops", s) == app.REJECT
    assert app.handle(T, "{}", s) == app.REJECT
    assert s.orders == 0
