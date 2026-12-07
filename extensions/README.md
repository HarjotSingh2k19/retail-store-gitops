# 📨 Solace messaging extension

An optional, event-driven add-on for the retail store. When a customer places an order, the order event is delivered to a **Solace PubSub+** broker, and independent services react to it. Everything is off by default and runs locally on **kind** using the free Solace PubSub+ Standard Docker image.

The store application code is **not modified**. All changes live in this GitOps repo.

## Architecture

```mermaid
flowchart LR
  ui --> checkout --> orders
  orders -- AMQP 0-9-1 --> rmq[(RabbitMQ<br/>orders-exchange)]
  rmq --> bridge[solace-bridge]
  bridge -- "Solace SMF API<br/>retail/orders/{created|cancelled}/v1/{id}" --> solace[(Solace broker)]
  solace -- "notifications-queue<br/>retail/orders/>" --> notifier[order-notifier]
  solace -- "analytics-queue<br/>retail/orders/created/>" --> analytics[sales-analytics]
  solace -. "rejected or 3x failed" .-> dmq[(retail-dmq)]
```

| Part | What it does | Where |
| --- | --- | --- |
| orders (existing) | Publishes events to RabbitMQ when `messaging.enabled=true` | `helm/templates/orders-deployment.yaml` |
| RabbitMQ | Receives the orders events | `helm/templates/rabbitmq.yaml` |
| Solace broker | Topics, durable queues, dead-message queue | `helm/templates/solace.yaml` |
| `solace-setup` Job | Creates queues, subscriptions and DMQ through the SEMP v2 REST API | `helm/templates/solace-setup-job.yaml` |
| [solace-bridge](solace-bridge/README.md) | RabbitMQ to Solace. Why: [ADR-001](../docs/ADR-001-solace-bridge.md) | `extensions/solace-bridge` |
| [order-notifier](order-notifier/README.md) | Handles all order events | `extensions/order-notifier` |
| [sales-analytics](sales-analytics/README.md) | Handles created orders only | `extensions/sales-analytics` |

Event contract: [docs/asyncapi.yaml](../docs/asyncapi.yaml).

## Requirements

- Docker Desktop with about 4 GB or more free memory (the Solace broker needs about 2.5 GB; the broker refuses to start with a lower memory limit).
- `kind`, `kubectl`, `helm`.
- On Apple Silicon the Solace image is amd64-only and runs under emulation. Expect a start-up of several minutes.

## Deploy on kind

```bash
# 1. Pick the kind cluster (check the context before continuing)
kind get clusters
kubectl config use-context kind-<cluster-name>

# 2. Build the three images and load them into kind
scripts/build-and-load-extensions.sh <cluster-name>

# 3. Install the chart with the extension enabled
helm upgrade --install retail helm \
  --set messaging.enabled=true --set solace.enabled=true

# 4. Wait for everything (the broker is slow to start)
kubectl -n retail get pods -w
```

With Argo CD, set the same two values in `helm/values.yaml` (or Argo `helm.parameters`) and push. The images must still be loaded into the cluster manually, because they are not published to a registry.

Open the broker UI by forwarding the port (`kubectl -n retail port-forward svc/solace 8080:8080`) and visit http://localhost:8080 (login `admin` / `admin`, a local dev default).
Under *Queues* you should see `notifications-queue`, `analytics-queue` and `retail-dmq`.

## Demo script

Place orders through the store UI (forward the UI with `kubectl -n retail port-forward svc/ui 8888:8080`, then open http://localhost:8888).

1. **Happy path.** Place an order, then run `kubectl -n retail logs deploy/order-notifier` and `deploy/sales-analytics`. Both log it. The `solace-bridge` logs show the topic `retail/orders/created/v1/<id>`.
2. **Topic filtering.** Cancelled events reach only `order-notifier`, because `analytics-queue` subscribes to `retail/orders/created/>`. The store app defines `OrderCancelledEvent` but never publishes it, so inject one to demo this:
   ```bash
   kubectl -n retail run inj --rm -i --restart=Never --image=curlimages/curl:8.11.1 --command -- \
     curl -s -u guest:guest -X POST http://rabbitmq:15672/api/exchanges/%2F/orders-exchange/publish \
     -H 'content-type: application/json' \
     -d '{"properties":{"headers":{"__TypeId__":"com.amazon.sample.events.orders.OrderCancelledEvent"}},"routing_key":"","payload":"{\"order\":{\"id\":\"cancel-1\"}}","payload_encoding":"string"}'
   ```
3. **Resilience.**
   ```bash
   kubectl -n retail scale deploy/order-notifier --replicas=0
   # place 3 orders: checkout still succeeds
   ```
   In the broker UI, `notifications-queue` shows 3 messages waiting.
   ```bash
   kubectl -n retail scale deploy/order-notifier --replicas=1
   ```
   The queue drains and the notifier logs the 3 orders.
4. **Dead-message queue.** Forward Solace's REST messaging port (`kubectl -n retail port-forward svc/solace 9000:9000`) and publish a malformed event:
   ```bash
   curl -u default:default -X POST http://localhost:9000/retail/orders/created/v1/bad \
     -H 'Content-Type: text/plain' -H 'Solace-Delivery-Mode: persistent' \
     -H 'Solace-DMQ-Eligible: true' -d 'this is not json'
   ```
   Both consumers reject it. `retail-dmq` shows the messages in the UI.
5. **Idempotency.** Redeliver a message (for example by copying it back from the UI). Logs show "Duplicate ... ignored" instead of a second notification.

## Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| `ImagePullBackOff` with `no match for platform in manifest` on store pods | The published `:6` store images are amd64-only. On Apple Silicon, load arm64 images into kind and pass `--set ui.tag=<tag> --set catalog.tag=<tag> --set cart.tag=<tag> --set orders.tag=<tag> --set checkout.tag=<tag>`. |
| Store pods restart repeatedly (liveness probe, exit 137) and `kubectl` times out | Docker Desktop is out of CPU or memory, mostly from the emulated Solace broker. Raise Docker resources (6 GB or more, 6 CPUs), or temporarily `kubectl -n retail scale deploy/ui deploy/cart deploy/catalog --replicas=0`. |
| Solace pod not Ready for minutes | Normal under emulation on Apple Silicon. Check `kubectl -n retail logs deploy/solace`. |
| Solace pod OOMKilled or restarting, or log says `POST Violation ... cgroup virtual memory required` | Docker Desktop memory too low. Raise it to 6 GB or more. The broker needs a 2.42 GiB memory limit at minimum (the chart sets 3 GiB). |
| `ErrImageNeverPull` on bridge or consumers | Images were not loaded. Re-run `scripts/build-and-load-extensions.sh`. |
| Consumers log "Solace/queue not ready" | The `solace-setup` Job has not finished. `kubectl -n retail logs job/solace-setup`. |
| No events in Solace | Check `orders` has `RETAIL_ORDERS_MESSAGING_PROVIDER=rabbitmq` and restarted after enabling. |
| Auth failure for the messaging user | The default VPN user is `default`. Change `solace.clientUsername` and `clientPassword` if your broker differs. |

## Security note

Passwords in `values.yaml` and the Kubernetes Secrets are **local dev defaults**. Do not reuse them anywhere shared. Not suitable for EKS or production as is.

## Interview talking points

- **Why a broker:** services are decoupled. A slow or crashed consumer does not affect checkout, and events wait in a durable queue.
- **Topics versus fanout:** Solace topics are hierarchical, so consumers filter with wildcards (`*` for one level, `>` for the rest). A RabbitMQ fanout exchange sends everything to everyone.
- **Guaranteed delivery:** persistent publish with acknowledgement (bridge) and client acknowledgement (consumers). RabbitMQ is acked only after Solace confirms.
- **Retries and DMQ:** a queue redelivers up to 3 times, then moves the message to `retail-dmq`. Rejected messages go there at once. Messages must be marked DMQ-eligible by the publisher.
- **Idempotency:** delivery is at-least-once, so consumers ignore a `(kind, orderId)` they have already processed.
- **Config as code:** queues and subscriptions are created by a Job using the SEMP v2 REST API.
- **Why a bridge:** the orders app speaks AMQP 0-9-1 and Solace supports AMQP 1.0. See ADR-001.
- **Known limits:** consumer state is in memory, single broker (no HA), events carry only the order id, and images are local-only.
