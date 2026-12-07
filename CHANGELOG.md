# Changelog

## Unreleased

### Added
- Optional Solace messaging extension (`messaging.enabled`, `solace.enabled`, both default `false`): RabbitMQ and Solace broker deployments, `solace-bridge`, `order-notifier`, `sales-analytics`, SEMP provisioning Job. See `extensions/README.md`.
- `docs/asyncapi.yaml` event contract and `docs/ADR-001-solace-bridge.md`.
- `scripts/build-and-load-extensions.sh`.
