# Knative Serving on k3d (exercise 5.5)

Knative Serving v1.24.1 with Kourier and Magic DNS (sslip.io) on a local k3d cluster.

## Setup

```bash
k3d cluster create knative --port 8082:30080@agent:0 -p 8081:80@loadbalancer --agents 2 --k3s-arg "--disable=traefik@server:0" --image rancher/k3s:v1.34.1-k3s1
```

```bash
kubectl apply -f https://github.com/knative/serving/releases/download/knative-v1.24.1/serving-crds.yaml
kubectl apply -f https://github.com/knative/serving/releases/download/knative-v1.24.1/serving-core.yaml
kubectl apply -f https://github.com/knative-extensions/net-kourier/releases/download/knative-v1.24.2/kourier.yaml
kubectl patch configmap/config-network -n knative-serving --type merge -p '{"data":{"ingress-class":"kourier.ingress.networking.knative.dev"}}'
kubectl apply -f https://github.com/knative/serving/releases/download/knative-v1.24.1/serving-default-domain.yaml
```

## The crashing pods

`controller`, `webhook` and `net-kourier-controller` crash-looped. Their logs:

```
kubernetes version "1.34.1+k3s1" is not compatible, need at least "1.35.0-0"
(this can be overridden with the env var "KUBERNETES_MIN_VERSION")
```

Fix: set that variable, then re-run the Magic DNS job (it failed while the webhook was down):

```bash
kubectl -n knative-serving set env deployment --all KUBERNETES_MIN_VERSION=1.34.0
kubectl -n knative-serving delete job default-domain
kubectl apply -f https://github.com/knative/serving/releases/download/knative-v1.24.1/serving-default-domain.yaml
```

(Creating the cluster with `--image rancher/k3s:v1.35.5-k3s1` avoids the problem.)

## Examples

Services are reached on `localhost:8081` with the URL from `kubectl get ksvc` as the `Host` header:

```bash
curl -H "Host: hello.default.172.20.0.3.sslip.io" http://localhost:8081
```

- **First service**: `hello` (`ghcr.io/knative/helloworld-go`) → `Hello World!`
- **Autoscaling**: scaled to zero after ~1.5 min idle; the next request started it again in ~1.4 s
- **Traffic splitting**: second revision with `TARGET=Knative`, 50/50 with `hello-00001` → 21 × `Hello Knative!`, 19 × `Hello World!` out of 40
