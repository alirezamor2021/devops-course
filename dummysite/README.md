# DummySite (exercise 5.1)

A `DummySite` custom resource and a controller that turns it into a copy of a web page.

```yaml
apiVersion: stable.dwk/v1
kind: DummySite
metadata:
  name: example-com
spec:
  website_url: https://example.com/
```

```
dummysite/
├── controller/        # Python controller (kubernetes client), Dockerfile
├── manifests/
│   ├── crd.yaml                 # DummySite: string property website_url (must start with http:// or https://)
│   ├── serviceaccount.yaml      # namespace dummysite-system + ServiceAccount
│   ├── clusterrole.yaml         # watch DummySites, write their status, create Deployments/Services
│   ├── clusterrolebinding.yaml
│   └── deployment.yaml          # the controller
└── examples/          # example-com.yaml, wikipedia-kubernetes.yaml
```

## How it works

The controller watches DummySites in every namespace. For each one it creates, in the same namespace:

- **Deployment `dummysite-<name>`**: an init container (`curl`) downloads `website_url` into an
  `emptyDir` and inserts `<base href="<website_url>">` after `<head>`, so relative links, images and
  styles still resolve against the original site; `nginx` serves that copy.
- **Service `dummysite-<name>`**: ClusterIP, port 80.

Both are owned by the DummySite (`ownerReferences`), so `kubectl delete dummysite <name>` removes
them. Changing `website_url` rolls the Deployment, which downloads the new page. The controller writes
`status.phase` (shown by `kubectl get dummysites`) and the generation it handled, so its own status
updates don't trigger it again. Complex pages are copied as HTML only: their scripts and some
styles may not work in the copy.

## Run

The controller image is built and pushed to Artifact Registry by
[`.github/workflows/dummysite.yaml`](../.github/workflows/dummysite.yaml) with the tag written in
`manifests/deployment.yaml`.

1. Apply the role, account and binding (with the CRD):

   ```bash
   kubectl apply -f dummysite/manifests/crd.yaml -f dummysite/manifests/serviceaccount.yaml -f dummysite/manifests/clusterrole.yaml -f dummysite/manifests/clusterrolebinding.yaml
   ```

2. Apply the controller deployment:

   ```bash
   kubectl apply -f dummysite/manifests/deployment.yaml
   ```

3. Apply a DummySite:

   ```bash
   kubectl apply -f dummysite/examples/example-com.yaml
   ```

Check it:

```bash
kubectl get dummysites
```

```bash
kubectl port-forward svc/dummysite-example-com 8080:80
```

Then open http://localhost:8080. The Wikipedia example works the same way
(`svc/dummysite-wikipedia-kubernetes`).

Controller logs:

```bash
kubectl -n dummysite-system logs deploy/dummysite-controller
```
