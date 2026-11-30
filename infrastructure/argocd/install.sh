#!/usr/bin/env bash
# Installs or upgrades Argo CD into the "argocd" namespace.
set -euo pipefail

CHART_VERSION="10.20.2"   # app version v3.6.3
RELEASE="argocd"
NAMESPACE="argocd"
DIR="$(cd "$(dirname "$0")" && pwd)"

helm repo add argo https://argoproj.github.io/argo-helm >/dev/null 2>&1 || true
helm repo update argo

helm upgrade --install "$RELEASE" argo/argo-cd \
  --version "$CHART_VERSION" \
  --namespace "$NAMESPACE" --create-namespace \
  -f "$DIR/values.yaml" \
  --wait --timeout 10m

kubectl -n "$NAMESPACE" get pods
