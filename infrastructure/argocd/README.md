# Argo CD

GitOps controller: it keeps the cluster in sync with this repository. It deploys
**Log output** (exercise 4.7) and **the todo project** from `main` (exercise 4.8).
Ping-pong and the project's branch environments are still deployed by GitHub Actions.

```
infrastructure/argocd/
├── install.sh          # helm upgrade --install, chart version pinned
├── values.yaml         # no Dex/notifications, small resources, UI via port-forward only
└── apps/
    ├── log-output.yaml  # Application: syncs log_output/ on main to the "exercises" namespace
    └── the-project.yaml # Application: syncs the_project/ on main to the "project" namespace
```

## 1. Install

```bash
./infrastructure/argocd/install.sh
```

## 2. Open the UI

Get the initial admin password (user `admin`):

```bash
kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}" | base64 -d; echo
```

```bash
kubectl port-forward svc/argocd-server -n argocd 8080:80
```

Then open http://localhost:8080.

## 3. Add the apps

### Log output

```bash
kubectl apply -f infrastructure/argocd/apps/log-output.yaml
```

Argo CD takes over the existing Log output resources in `exercises` (same names) and from then on
syncs `log_output/` automatically: `prune` deletes resources removed from Git, `selfHeal` reverts
manual changes made with `kubectl`.

```bash
kubectl -n argocd get application log-output
```

`SYNC STATUS` should be `Synced` and `HEALTH STATUS` `Healthy`.

### The project

```bash
kubectl apply -f infrastructure/argocd/apps/the-project.yaml
```

Argo CD adopts the existing resources in `project`. The secrets there (`todo-postgres-secret`,
`broadcaster-secret`, `storage-sa-key`) are not in Git, so Argo CD leaves them alone.

```bash
kubectl -n argocd get application the-project
```

## How a change is deployed

1. Push a change under `log_output/` or `the_project/` to `main`.
2. `.github/workflows/log-output-gitops.yaml` (Log output) or `.github/workflows/main.yaml`
   (the project) builds the images tagged with the commit SHA, pushes them to Artifact Registry and
   commits the new tags to that app's `kustomization.yaml`.
3. Argo CD notices the commit (it polls Git every ~3 minutes; press **Refresh** in the UI to
   check now) and rolls out the new image.

For `main` the workflows don't touch the cluster: Git is the only way changes get deployed.
