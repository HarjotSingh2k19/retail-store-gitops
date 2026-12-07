# sales-analytics

Consumes only **new** orders from Solace queue `analytics-queue` (subscription `retail/orders/created/>`) and keeps a running count (logged). State is in memory, for demo purposes.

Same acknowledgement, idempotency and reject-to-DMQ behaviour as [order-notifier](../order-notifier/README.md).

Env: `SOLACE_HOST`, `SOLACE_VPN`, `SOLACE_USERNAME`, `SOLACE_PASSWORD`, `SOLACE_QUEUE` (default `analytics-queue`).

Test: `python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt && .venv/bin/python -m pytest -q`
