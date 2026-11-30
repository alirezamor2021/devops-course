#!/usr/bin/env bash
# Installs or upgrades a single NATS server into the "nats" namespace.
# Apps reach it at nats://nats.nats.svc.cluster.local:4222
set -euo pipefail

CHART_VERSION="2.15.3"
RELEASE="nats"
NAMESPACE="nats"
DIR="$(cd "$(dirname "$0")" && pwd)"

helm repo add nats https://nats-io.github.io/k8s/helm/charts/ >/dev/null 2>&1 || true
helm repo update nats

helm upgrade --install "$RELEASE" nats/nats \
  --version "$CHART_VERSION" \
  --namespace "$NAMESPACE" --create-namespace \
  -f "$DIR/values.yaml" \
  --wait --timeout 5m

kubectl -n "$NAMESPACE" get pods,svc
