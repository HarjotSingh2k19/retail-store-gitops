#!/usr/bin/env bash
# Build the three extension images locally and load them into a kind cluster.
# Usage: scripts/build-and-load-extensions.sh <kind-cluster-name>
set -euo pipefail

CLUSTER="${1:?usage: $0 <kind-cluster-name>   (see: kind get clusters)}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

build() { # <dir> <image>
  docker build -t "$2:local" "$ROOT/extensions/$1"
  kind load docker-image "$2:local" --name "$CLUSTER"
}

build solace-bridge   retail-store-solace-bridge
build order-notifier  retail-store-order-notifier
build sales-analytics retail-store-sales-analytics
echo "Loaded 3 images into kind cluster '$CLUSTER'."
