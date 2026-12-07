"""RabbitMQ -> Solace bridge for the retail store orders events.

The orders service publishes order events to the RabbitMQ fanout exchange
`orders-exchange`. This service consumes them from its own durable queue and
republishes each one to Solace on a hierarchical topic:

    retail/orders/<created|cancelled>/v1/<orderId>

RabbitMQ is only acknowledged after Solace confirms the publish, so an event is
never dropped between the two brokers.
"""
import json
import logging
import os
import signal
import sys
import time

log = logging.getLogger("solace-bridge")

TOPIC_PREFIX = os.getenv("SOLACE_TOPIC_PREFIX", "retail/orders")
PUBLISH_TIMEOUT_MS = int(os.getenv("SOLACE_PUBLISH_TIMEOUT_MS", "10000"))


def event_kind(type_id):
    """Map the Spring `__TypeId__` header to 'created' or 'cancelled'."""
    if "OrderCancelledEvent" in (type_id or ""):
        return "cancelled"
    return "created"


def build_topic(type_id, body, prefix=TOPIC_PREFIX):
    """Build the Solace topic for an order event. Falls back to 'unknown' for the id."""
    try:
        order_id = str(json.loads(body)["order"]["id"])
    except (ValueError, KeyError, TypeError):
        order_id = "unknown"
    # '/', '*' and '>' have meaning in topics; never let them leak in from a payload.
    order_id = "".join(c if c.isalnum() or c in "-_" else "_" for c in order_id)
    return f"{prefix}/{event_kind(type_id)}/v1/{order_id}"


def forward(channel, method, properties, body, publish):
    """Forward one RabbitMQ message. `publish(topic, payload_str)` must raise on failure.

    Acks only after publish succeeds; nacks with requeue otherwise.
    Returns True if forwarded.
    """
    type_id = (getattr(properties, "headers", None) or {}).get("__TypeId__", "")
    topic = build_topic(type_id, body)
    try:
        publish(topic, body.decode("utf-8"))
    except Exception:
        log.exception("Publish to %s failed; requeueing", topic)
        channel.basic_nack(method.delivery_tag, requeue=True)
        return False
    channel.basic_ack(method.delivery_tag)
    log.info("Forwarded order event to Solace topic %s", topic)
    return True


def retry(what, fn, delay=5):
    while True:
        try:
            return fn()
        except Exception as exc:  # brokers can take minutes to start
            log.warning("%s not ready (%s); retrying in %ss", what, exc, delay)
            time.sleep(delay)


def connect_solace():
    from solace.messaging.messaging_service import MessagingService
    from solace.messaging.config.solace_properties.message_properties import PERSISTENT_DMQ_ELIGIBLE
    from solace.messaging.resources.topic import Topic

    props = {
        "solace.messaging.transport.host": os.getenv("SOLACE_HOST", "tcp://solace:55555"),
        "solace.messaging.service.vpn-name": os.getenv("SOLACE_VPN", "default"),
        "solace.messaging.authentication.scheme.basic.username": os.getenv("SOLACE_USERNAME", "default"),
        "solace.messaging.authentication.scheme.basic.password": os.getenv("SOLACE_PASSWORD", "default"),
    }
    service = MessagingService.builder().from_properties(props).build()
    service.connect()
    publisher = service.create_persistent_message_publisher_builder().build()
    publisher.start()
    log.info("Connected to Solace at %s", props["solace.messaging.transport.host"])

    def publish(topic, payload):
        # DMQ-eligible so rejected/over-redelivered messages land in retail-dmq.
        message = (
            service.message_builder()
            .with_property(PERSISTENT_DMQ_ELIGIBLE, True)
            .build(payload)
        )
        publisher.publish_await_acknowledgement(message, Topic.of(topic), PUBLISH_TIMEOUT_MS)

    return service, publisher, publish


def connect_rabbit():
    import pika

    exchange = os.getenv("RABBITMQ_EXCHANGE", "orders-exchange")
    queue = os.getenv("RABBITMQ_QUEUE", "solace-bridge-queue")
    creds = pika.PlainCredentials(
        os.getenv("RABBITMQ_USER", "guest"), os.getenv("RABBITMQ_PASSWORD", "guest")
    )
    params = pika.ConnectionParameters(
        os.getenv("RABBITMQ_HOST", "rabbitmq"),
        int(os.getenv("RABBITMQ_PORT", "5672")),
        credentials=creds,
        heartbeat=30,
    )
    conn = pika.BlockingConnection(params)
    channel = conn.channel()
    # Must match how the orders service declares it (Spring FanoutExchange: durable).
    channel.exchange_declare(exchange, exchange_type="fanout", durable=True)
    channel.queue_declare(queue, durable=True)
    channel.queue_bind(queue, exchange)
    channel.basic_qos(prefetch_count=10)
    log.info("Connected to RabbitMQ, consuming queue %s", queue)
    return conn, channel, queue


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # PID 1 ignores SIGTERM by default
    while True:
        service, publisher, publish = retry("Solace", connect_solace)
        conn, channel, queue = retry("RabbitMQ", connect_rabbit)
        channel.basic_consume(
            queue,
            lambda ch, m, p, b: forward(ch, m, p, b, publish),
        )
        try:
            channel.start_consuming()
        except Exception:
            # Connection lost on either side: tear down and reconnect.
            log.exception("Consumer stopped; reconnecting")
            time.sleep(5)
        finally:
            for closer in (conn.close, publisher.terminate, service.disconnect):
                try:
                    closer()
                except Exception:
                    pass


if __name__ == "__main__":
    main()
