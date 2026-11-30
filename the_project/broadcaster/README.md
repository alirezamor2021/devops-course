# Broadcaster

Subscribes to the todo events the backend publishes to NATS (`todos.<namespace>`) and forwards
each one to a "Generic" chat webhook:

```json
{ "user": "bot", "message": "A todo was created: Learn Kubernetes basics" }
```

## Scaling without duplicates

All replicas subscribe with the same NATS **queue group** (`broadcaster`), so NATS delivers each
event to exactly one replica. The Deployment runs 6 replicas. Failed webhook calls are logged
and dropped, not retried: a retry could duplicate a message that did arrive, while a missed
message is acceptable.

## Webhook URL

The URL comes from the optional `broadcaster-secret`. Without it the broadcaster only logs the
messages (branch environments run like that).

```bash
kubectl -n project create secret generic broadcaster-secret --from-literal=WEBHOOK_URL='https://<your-webhook-url>'
```

```bash
kubectl -n project rollout restart deployment/broadcaster-dep
```

## Check

```bash
kubectl -n project logs -l app=broadcaster --prefix | grep "Message sent"
```
