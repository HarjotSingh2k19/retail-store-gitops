# ADR-001: Bridge RabbitMQ to Solace instead of adding a Solace provider to orders

- Status: accepted
- Date: 2026-12-06

## Context

The orders service publishes `OrderCreatedEvent` and `OrderCancelledEvent` through a `MessagingProvider` with `in-memory`, `sqs` and `rabbitmq` implementations. We want these events on a Solace PubSub+ broker.

- The `rabbitmq` provider speaks AMQP 0-9-1. Solace supports AMQP 1.0, JMS, MQTT, REST and its native SMF API, so the provider cannot be pointed at Solace.
- The application source (`retail-store-sample-app`) is not owned by this project, and the GitOps repo is.

## Options

1. Add a Solace provider to orders (Java/JMS). Cleanest runtime path, but forks code we do not own and needs a new image build.
2. Run RabbitMQ and a small bridge service that republishes to Solace. No app change; one more hop.
3. Intercept at checkout or ingress level. More fragile and does not use the existing event seam.

## Decision

Option 2. Orders is configured with env vars only (`RETAIL_ORDERS_MESSAGING_PROVIDER=rabbitmq`). `solace-bridge` consumes `orders-exchange` and publishes to Solace with the official `solace-pubsubplus` API.

## Consequences

- Adds RabbitMQ and one service to run.
- Delivery is at-least-once (bridge acks RabbitMQ only after Solace confirms), so consumers must be idempotent. They are.
- The event contract only exposes the order `id`, so topics contain no region or payment type.
- If the app later gains a Solace provider, the bridge and RabbitMQ can be removed without changing consumers.
