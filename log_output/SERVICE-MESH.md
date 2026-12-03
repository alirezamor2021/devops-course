# Log output in the service mesh (exercise 5.3)

Log output runs in the Istio ambient mesh ([installed in 5.2](../infrastructure/istio/README.md))
and shows a greeting from a new **greeter** service, which runs in two versions with traffic split
75% / 25%.

```
log-output ──GET──▶ greeter-svc ──HTTPRoute──┬── 75% ──▶ greeter-svc-1 ──▶ greeter-v1 pods
                                             └── 25% ──▶ greeter-svc-2 ──▶ greeter-v2 pods
```

## Pieces

| File | What |
|---|---|
| [`greeter/server.py`](greeter/server.py) | answers `GET` with `Hello from version <VERSION>` (one image, version from an env var) |
| [`greeter/manifests/deployment-v1.yaml`](greeter/manifests/deployment-v1.yaml), [`-v2`](greeter/manifests/deployment-v2.yaml) | the two versions, labelled `app: greeter` + `version: v1`/`v2` (Kiali groups them into one app) |
| [`greeter/manifests/services.yaml`](greeter/manifests/services.yaml) | `greeter-svc` (all versions; Log output calls this), `greeter-svc-1` (v1), `greeter-svc-2` (v2) |
| [`greeter/manifests/httproute.yaml`](greeter/manifests/httproute.yaml) | `parentRefs: Service greeter-svc`, backends `greeter-svc-1` weight 75, `greeter-svc-2` weight 25 |
| [`manifests/namespace.yaml`](manifests/namespace.yaml) | `exercises` joins the mesh (`istio.io/dataplane-mode: ambient`) and uses the waypoint (`istio.io/use-waypoint: waypoint`) |
| [`manifests/waypoint.yaml`](manifests/waypoint.yaml) | the namespace's Istio waypoint proxy, which applies L7 rules such as the HTTPRoute |
| [`server.py`](server.py) | Log output fetches `GREETER_URL` (`http://greeter-svc:2345/`) and prints `greetings: …` |

In ambient mode ztunnel only handles L4 (mTLS), so an HTTP-level traffic split needs a waypoint:
the namespace's services send their traffic through it, and it applies the HTTPRoute attached to
`greeter-svc`.

Everything is part of the Log output Argo CD app (`log_output/kustomization.yaml`). The GitOps
workflow builds both images (`log-output`, `greeter`) and commits their tags, as in 4.7.

The greeter is optional for Log output: if it's down the page shows `greetings: unavailable`, and
Log output stays ready (readiness still depends only on Ping-pong).

## Deploy

Istio (ambient) must be installed. Then push to `main`: the workflow builds the images and commits
the tags, and Argo CD syncs. Check:

```bash
kubectl get namespace exercises --show-labels
```

```bash
kubectl -n exercises get pods,gateway,httproute
```

Expect `greeter-v1`, `greeter-v2`, and a `waypoint` pod, the Gateway `waypoint` with `PROGRAMMED True`,
and the HTTPRoute `greeter-split`.

## Check the split

```bash
kubectl -n exercises port-forward svc/log-output-svc 8080:2345
```

In another terminal, 100 requests:

```bash
for i in $(seq 1 100); do curl -s localhost:8080/ | grep greetings; done | sort | uniq -c
```

Roughly 75 `Hello from version 1` and 25 `Hello from version 2`.

## Kiali

```bash
istioctl dashboard kiali
```

**Traffic Graph** → namespace `exercises`, *Versioned app graph*, with the traffic loop above running:
`log-output` → `greeter-svc` → `greeter` app box with `v1` and `v2`, and Ping-pong / Postgres behind
`pingpong-svc` and `postgres-svc`. Enable **Display → Traffic Distribution** to see the ~75% / 25%
on the edges to v1 and v2.
