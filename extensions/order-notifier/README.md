# order-notifier

Consumes **all** order events (created and cancelled) from Solace queue `notifications-queue` (subscription `retail/orders/>`) and "sends" a customer notification (logs it).

- Acknowledges a message only after processing it.
- Idempotent: a redelivered `(kind, orderId)` is acknowledged but not processed again.
- Malformed payloads or unexpected topics are **rejected**, so the broker moves them to the dead-message queue `retail-dmq`.

Env: `SOLACE_HOST`, `SOLACE_VPN`, `SOLACE_USERNAME`, `SOLACE_PASSWORD`, `SOLACE_QUEUE` (default `notifications-queue`).

Test: `python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt && .venv/bin/python -m pytest -q`
