"""sales-analytics: consumes only new orders from Solace queue `analytics-queue`.

Subscription on the queue: retail/orders/created/>
Keeps a running count of orders and logs it. Same ack / idempotency / reject
behaviour as order-notifier. State is in memory (demo only).
"""
import json
import logging
import os
import signal
import sys
import time

log = logging.getLogger("sales-analytics")

ACK, REJECT = "ack", "reject"


class Stats:
    def __init__(self):
        self.seen = set()
        self.orders = 0


def handle(topic, payload, stats):
    """Process one message and return ACK or REJECT."""
    try:
        order_id = str(json.loads(payload)["order"]["id"])
    except (ValueError, KeyError, TypeError) as exc:
        log.error("Rejecting message on %s: malformed order event (%s)", topic, exc)
        return REJECT
    if order_id in stats.seen:
        log.info("Duplicate for order %s ignored", order_id)
        return ACK
    stats.seen.add(order_id)
    stats.orders += 1
    log.info("ANALYTICS total orders so far: %d (latest %s)", stats.orders, order_id)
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
    queue_name = os.getenv("SOLACE_QUEUE", "analytics-queue")

    while True:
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

    stats = Stats()

    class Handler(MessageHandler):
        def on_message(self, message):
            topic = message.get_destination_name()
            payload = message.get_payload_as_string() or ""
            if handle(topic, payload, stats) == ACK:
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
