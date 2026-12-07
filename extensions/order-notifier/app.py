"""order-notifier: consumes every order event from Solace queue `notifications-queue`.

Subscription on the queue: retail/orders/>   (created and cancelled)
Pretends to send a customer notification (logs it). Demonstrates:
  - client acknowledgement (ack only after processing)
  - idempotency (a redelivered event is acknowledged but not processed twice)
  - rejecting poison messages so the broker moves them to the dead-message queue
"""
import json
import logging
import os
import signal
import sys
import time

log = logging.getLogger("order-notifier")

ACK, REJECT = "ack", "reject"


def parse_event(topic, payload):
    """Return (kind, order_id) or raise ValueError for a malformed event."""
    try:
        order_id = str(json.loads(payload)["order"]["id"])
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError(f"malformed order event: {exc}") from exc
    parts = topic.split("/")
    # retail/orders/<kind>/v1/<id>
    kind = parts[2] if len(parts) > 2 and parts[2] in ("created", "cancelled") else None
    if kind is None:
        raise ValueError(f"unexpected topic {topic}")
    return kind, order_id


def handle(topic, payload, seen, notify=lambda kind, oid: log.info("NOTIFY customer: order %s %s", oid, kind)):
    """Process one message and return ACK or REJECT."""
    try:
        kind, order_id = parse_event(topic, payload)
    except ValueError as exc:
        log.error("Rejecting message on %s: %s", topic, exc)
        return REJECT
    key = (kind, order_id)
    if key in seen:
        log.info("Duplicate %s for order %s ignored", kind, order_id)
        return ACK
    notify(kind, order_id)
    seen.add(key)
    return ACK


def run():
    from solace.messaging.config.message_acknowledgement_configuration import Outcome
    from solace.messaging.config.missing_resources_creation_configuration import (
        MissingResourcesCreationStrategy,
    )
    from solace.messaging.messaging_service import MessagingService
    from solace.messaging.receiver.message_receiver import MessageHandler
    from solace.messaging.resources.queue import Queue

    props = {
        "solace.messaging.transport.host": os.getenv("SOLACE_HOST", "tcp://solace:55555"),
        "solace.messaging.service.vpn-name": os.getenv("SOLACE_VPN", "default"),
        "solace.messaging.authentication.scheme.basic.username": os.getenv("SOLACE_USERNAME", "default"),
        "solace.messaging.authentication.scheme.basic.password": os.getenv("SOLACE_PASSWORD", "default"),
    }
    queue_name = os.getenv("SOLACE_QUEUE", "notifications-queue")

    while True:  # the broker and its queues may not exist yet at startup
        try:
            service = MessagingService.builder().from_properties(props).build()
            service.connect()
            receiver = (
                service.create_persistent_message_receiver_builder()
                .with_missing_resources_creation_strategy(MissingResourcesCreationStrategy.DO_NOT_CREATE)
                .with_required_message_outcome_support(Outcome.REJECTED)
                .build(Queue.durable_exclusive_queue(queue_name))
            )
            receiver.start()
            break
        except Exception as exc:
            log.warning("Solace/queue not ready (%s); retrying in 5s", exc)
            time.sleep(5)

    seen = set()

    class Handler(MessageHandler):
        def on_message(self, message):
            topic = message.get_destination_name()
            payload = message.get_payload_as_string() or ""
            if handle(topic, payload, seen) == ACK:
                receiver.ack(message)
            else:
                receiver.settle(message, Outcome.REJECTED)

    receiver.receive_async(Handler())
    log.info("Consuming from queue %s", queue_name)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # PID 1 ignores SIGTERM by default
    try:
        while True:
            time.sleep(60)
    finally:
        receiver.terminate()
        service.disconnect()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    run()
