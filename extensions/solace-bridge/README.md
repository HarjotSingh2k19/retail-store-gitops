# solace-bridge

Copies order events from RabbitMQ to Solace.

The orders service (not modified) publishes to the RabbitMQ fanout exchange `orders-exchange`. Solace does not speak AMQP 0-9-1, so this service sits in between. See [ADR-001](../../docs/ADR-001-solace-bridge.md).

```
orders -> RabbitMQ orders-exchange -> solace-bridge-queue -> solace-bridge -> Solace topic
```

Topic: `retail/orders/<created|cancelled>/v1/<orderId>`

Delivery guarantee: the RabbitMQ message is acknowledged only after Solace confirms the persistent publish. On failure it is requeued.

## Configuration (env)

| Variable | Default |
| --- | --- |
| `RABBITMQ_HOST` / `RABBITMQ_PORT` | `rabbitmq` / `5672` |
| `RABBITMQ_USER` / `RABBITMQ_PASSWORD` | `guest` / `guest` |
| `RABBITMQ_EXCHANGE` / `RABBITMQ_QUEUE` | `orders-exchange` / `solace-bridge-queue` |
| `SOLACE_HOST` | `tcp://solace:55555` |
| `SOLACE_VPN` | `default` |
| `SOLACE_USERNAME` / `SOLACE_PASSWORD` | `default` / `default` |
| `SOLACE_TOPIC_PREFIX` | `retail/orders` |

## Test

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```
