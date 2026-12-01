# NATS

A single NATS server (no JetStream) shared by the cluster, used by the todo project:
the backend publishes todo events and the broadcaster forwards them to a chat webhook.

Apps connect to `nats://nats.nats.svc.cluster.local:4222`. Each environment publishes to its
own subject `todos.<namespace>`, so branch environments don't receive each other's events.

## Install / upgrade

```bash
./infrastructure/nats/install.sh
```

## Metrics in Prometheus

The NATS pod runs a `prometheus-nats-exporter` sidecar (port `7777`) that reads the NATS monitoring
endpoint, and the chart creates a `PodMonitor` for it. The kube-prometheus-stack Prometheus picks up
PodMonitors from every namespace, so nothing else is needed. Install
[monitoring](../monitoring/README.md) first (it provides the `PodMonitor` CRD).

Check that the target is up: port-forward Prometheus and open http://localhost:9090/targets
(look for `podMonitor/nats/nats`).

```bash
kubectl port-forward svc/kube-prometheus-stack-prometheus -n prometheus 9090:9090
```

Useful queries:

```promql
nats_varz_connections                     # connected clients (backend + broadcasters)
rate(nats_varz_in_msgs[5m])               # messages per second received by NATS
rate(nats_varz_out_msgs[5m])              # messages per second delivered to subscribers
nats_varz_subscriptions                   # active subscriptions
```

Each environment (staging, production) connects 1 backend and 6 broadcasters, so
`nats_varz_connections` should be 14 with both running. Each todo event adds 1 to `in_msgs` and
1 to `out_msgs` (the queue group delivers it to a single broadcaster of that environment).

## Debug

Watch the todo events of every environment (`todos.staging`, `todos.production`, branches):

```bash
kubectl run nats-box -n nats --rm -it --image=natsio/nats-box -- nats sub -s nats://nats:4222 'todos.>'
```
