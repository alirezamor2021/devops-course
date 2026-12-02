# Istio ambient mode on GKE (exercise 5.2)

Istio in **ambient mode** (no sidecars: a per-node `ztunnel` for L4 mTLS, optional per-namespace
`waypoint` proxies for L7), the **Bookinfo** sample app, and **Kiali** reading the cluster's existing
kube-prometheus-stack Prometheus.

Follows https://istio.io/latest/docs/ambient/getting-started/ up to *Clean up*.
Run everything from the repository root unless a step says otherwise.

## 1. Install the Istio CLI

The Istio release contains both the CLI and the samples (Bookinfo, Kiali). Download the latest into
your home directory and put its `istioctl` on the `PATH` (for this terminal):

```bash
cd ~ && curl -L https://istio.io/downloadIstio | sh - && cd -
```

```bash
export ISTIO_DIR=$(ls -d ~/istio-* | sort -V | tail -1) && export PATH="$ISTIO_DIR/bin:$PATH" && istioctl version --remote=false
```

Check that the cluster can run Istio:

```bash
istioctl x precheck
```

## 2. Install Istio (ambient profile) on GKE

GKE already has the Gateway API CRDs (the cluster has Gateway API enabled); check:

```bash
kubectl get crd gateways.gateway.networking.k8s.io
```

Install. `platform=gke` puts the Istio CNI node agent where GKE allows it; istiod's default
requests (500m CPU, 2Gi memory) are lowered to fit the e2-standard-2 nodes:

```bash
istioctl install --set profile=ambient --set values.global.platform=gke --set values.pilot.resources.requests.cpu=100m --set values.pilot.resources.requests.memory=512Mi --skip-confirmation
```

```bash
kubectl get pods -n istio-system
```

Expect `istiod`, `istio-cni-node` (one per node) and `ztunnel` (one per node) `Running`.

## 3. Deploy the sample app

```bash
kubectl apply -f $ISTIO_DIR/samples/bookinfo/platform/kube/bookinfo.yaml
```

```bash
kubectl apply -f $ISTIO_DIR/samples/bookinfo/platform/kube/bookinfo-versions.yaml
```

```bash
kubectl get pods
```

Expose it through an Istio-managed Gateway. The annotation makes it a ClusterIP Service, so GKE does
not create a load balancer for it (no extra cost); it's reached with port-forward:

```bash
kubectl apply -f $ISTIO_DIR/samples/bookinfo/gateway-api/bookinfo-gateway.yaml
```

```bash
kubectl annotate gateway bookinfo-gateway networking.istio.io/service-type=ClusterIP --namespace=default
```

```bash
kubectl get gateway bookinfo-gateway
```

```bash
kubectl port-forward svc/bookinfo-gateway-istio 8080:80
```

Open http://localhost:8080/productpage (keep the port-forward running in its own terminal).

## 4. Add the app to the mesh

```bash
kubectl label namespace default istio.io/dataplane-mode=ambient
```

No pod restarts: ztunnel now carries the traffic of every pod in `default` with mTLS.

## 5. Visualize with Kiali (using the existing Prometheus)

The cluster's Prometheus is kube-prometheus-stack in the `prometheus` namespace
([../monitoring](../monitoring/README.md)), not the `prometheus` chart in `monitoring` that the course
assumes. Two differences to handle:

1. **Scraping.** kube-prometheus-stack doesn't scrape `prometheus.io/*`-annotated pods on its own, so
   add a PodMonitor for Istio's ztunnel, waypoints and gateways
   ([istio-podmonitor.yaml](istio-podmonitor.yaml)):

   ```bash
   kubectl apply -f infrastructure/istio/istio-podmonitor.yaml
   ```

2. **Kiali's Prometheus URL.** Copy the sample's Kiali manifest into this directory and edit it:

   ```bash
   cp $ISTIO_DIR/samples/addons/kiali.yaml infrastructure/istio/kiali.yaml
   ```

   In the `kiali` ConfigMap's `config.yaml`, under `external_services:`, add (or change) the
   `prometheus` block so it points at kube-prometheus-stack:

   ```yaml
   external_services:
     prometheus:
       enabled: true
       url: http://kube-prometheus-stack-prometheus.prometheus:9090
   ```

   ```bash
   grep -n -A3 "prometheus:" infrastructure/istio/kiali.yaml
   ```

   ```bash
   kubectl apply -f infrastructure/istio/kiali.yaml
   ```

Generate traffic in another terminal (needs the port-forward from step 3):

```bash
for i in $(seq 1 100); do curl -s -o /dev/null http://localhost:8080/productpage; done
```

Open Kiali:

```bash
istioctl dashboard kiali
```

**Traffic Graph** → namespace `default`: the Bookinfo services with locks (mTLS) on the edges.

If the graph stays empty, check that Prometheus has the metrics (Prometheus port-forward
`kubectl port-forward svc/kube-prometheus-stack-prometheus -n prometheus 9090:9090`, then
**Status → Targets** shows `podMonitor/istio-system/istio-dataplane` UP, and this query returns data):

```promql
sum by (source_workload, destination_workload) (rate(istio_tcp_connections_opened_total[5m]))
```

## 6. Enforce authorization policies

L4 policy, enforced by ztunnel: only the Bookinfo gateway may call `productpage`:

```bash
kubectl apply -f - <<EOF
apiVersion: security.istio.io/v1
kind: AuthorizationPolicy
metadata:
  name: productpage-ztunnel
  namespace: default
spec:
  selector:
    matchLabels:
      app: productpage
  action: ALLOW
  rules:
  - from:
    - source:
        principals:
        - cluster.local/ns/default/sa/bookinfo-gateway-istio
EOF
```

The browser still works; a direct call from another pod is refused:

```bash
kubectl apply -f $ISTIO_DIR/samples/curl/curl.yaml
```

```bash
kubectl exec deploy/curl -- curl -s "http://productpage:9080/productpage" | grep -o "<title>.*</title>"
```

(`command terminated with exit code 56`: the connection is reset.)

L7 policy needs a **waypoint** proxy for the namespace:

```bash
istioctl waypoint apply --enroll-namespace --wait
```

```bash
kubectl get gtw waypoint
```

Allow only `GET` from the `curl` service account, through the waypoint:

```bash
kubectl apply -f - <<EOF
apiVersion: security.istio.io/v1
kind: AuthorizationPolicy
metadata:
  name: productpage-waypoint
  namespace: default
spec:
  targetRefs:
  - kind: Service
    group: ""
    name: productpage
  action: ALLOW
  rules:
  - from:
    - source:
        principals:
        - cluster.local/ns/default/sa/curl
    to:
    - operation:
        methods: ["GET"]
EOF
```

Update the L4 policy to also allow the waypoint:

```bash
kubectl apply -f - <<EOF
apiVersion: security.istio.io/v1
kind: AuthorizationPolicy
metadata:
  name: productpage-ztunnel
  namespace: default
spec:
  selector:
    matchLabels:
      app: productpage
  action: ALLOW
  rules:
  - from:
    - source:
        principals:
        - cluster.local/ns/default/sa/bookinfo-gateway-istio
        - cluster.local/ns/default/sa/waypoint
EOF
```

`DELETE` is denied, `GET` from `curl` is allowed:

```bash
kubectl exec deploy/curl -- curl -s "http://productpage:9080/productpage" -X DELETE
```

```bash
kubectl exec deploy/curl -- curl -s "http://productpage:9080/productpage" | grep -o "<title>.*</title>"
```

## 7. Manage traffic

Send 90% of `reviews` traffic to v1 and 10% to v2 (handled by the waypoint; the per-version
Services come from `bookinfo-versions.yaml` in step 3):

```bash
kubectl apply -f $ISTIO_DIR/samples/bookinfo/gateway-api/route-reviews-90-10.yaml
```

```bash
kubectl exec deploy/curl -- sh -c "for i in \$(seq 1 100); do curl -s http://productpage:9080/productpage | grep reviews-v.-; done" | sort | uniq -c
```

Roughly 90 `reviews-v1` and 10 `reviews-v2`; Kiali's graph shows the split.

## 8. Clean up (when done)

Istio, Bookinfo and Kiali use a fair amount of the nodes' capacity, so remove them after the exercise
(the PodMonitor can stay or go):

```bash
kubectl label namespace default istio.io/dataplane-mode-
```

```bash
istioctl waypoint delete --all
```

```bash
kubectl delete -f $ISTIO_DIR/samples/bookinfo/gateway-api/route-reviews-90-10.yaml -f $ISTIO_DIR/samples/bookinfo/gateway-api/bookinfo-gateway.yaml -f $ISTIO_DIR/samples/bookinfo/platform/kube/bookinfo.yaml -f $ISTIO_DIR/samples/bookinfo/platform/kube/bookinfo-versions.yaml -f $ISTIO_DIR/samples/curl/curl.yaml --ignore-not-found
```

```bash
kubectl delete authorizationpolicy productpage-ztunnel productpage-waypoint --ignore-not-found
```

```bash
kubectl delete -f infrastructure/istio/kiali.yaml -f infrastructure/istio/istio-podmonitor.yaml --ignore-not-found
```

```bash
istioctl uninstall -y --purge && kubectl delete namespace istio-system
```
