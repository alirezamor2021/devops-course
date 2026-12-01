# Staging and production (exercise 4.9)

> Since exercise 4.10 the Kubernetes configuration described here lives in
> [devops-course-config](https://github.com/alirezamor2021/devops-course-config) under
> `the-project/`, see [CONFIG-REPOSITORY.md](CONFIG-REPOSITORY.md). Paths below are in that repository.

The todo project runs in two environments, each in its own namespace, both deployed by Argo CD:

| | Staging | Production |
|---|---|---|
| Namespace | `staging` | `production` |
| Deployed on | every commit to `main` | every pushed git tag |
| Argo CD Application | [`the-project-staging`](https://github.com/alirezamor2021/devops-course-config/blob/main/argocd/the-project-staging.yaml) | [`the-project-production`](https://github.com/alirezamor2021/devops-course-config/blob/main/argocd/the-project-production.yaml) |
| Kustomize overlay | [`overlays/staging`](https://github.com/alirezamor2021/devops-course-config/blob/main/the-project/overlays/staging/kustomization.yaml) | [`overlays/production`](https://github.com/alirezamor2021/devops-course-config/blob/main/the-project/overlays/production/kustomization.yaml) |
| Broadcaster | only logs the messages | forwards them to the webhook |
| Database backup | none | daily `todo-db-backup` CronJob |

## Layout

```
the-project/                      # in devops-course-config
├── base/                         # everything shared, namespace "project"
├── components/                   # shared/, todo-app/, todo-backend/, broadcaster/, wiki-todo-cronjob/, db-backup-cronjob/
└── overlays/
    ├── staging/                  # namespace "staging", log-only broadcaster, no backup CronJob
    │   └── broadcaster-log-only.yaml
    └── production/               # namespace "production", unchanged base
```

Staging differs from production only through its overlay:

- **Broadcaster only logs**: [`broadcaster-log-only.yaml`](https://github.com/alirezamor2021/devops-course-config/blob/main/the-project/overlays/staging/broadcaster-log-only.yaml)
  replaces `WEBHOOK_URL` with an empty value (and drops the secret reference), and with no URL the
  broadcaster logs each message instead of sending it.
- **No backup**: the overlay deletes the `todo-db-backup` CronJob.

## How a release reaches each environment

[`.github/workflows/main.yaml`](../.github/workflows/main.yaml) builds `todo-app`, `todo-backend`,
`wiki-todo-cronjob` and `broadcaster`, pushes them to Artifact Registry, and commits the new image tags
to an overlay in devops-course-config as `github-actions[bot]`. It never touches the cluster for these two
environments; Argo CD sees the commit and syncs.

| Push | Images tagged | Tags committed to |
|---|---|---|
| commit to `main` | `main-<sha>` | `overlays/staging` |
| git tag, e.g. `4.9` | `4.9-<sha>` (built from the tagged commit) | `overlays/production` |

So a release goes: merge to `main` → check it in staging → tag that commit → production.

```bash
git tag 4.9 && git push origin 4.9
```

Branches other than `main` are still deployed directly with `kubectl` (the base, in a namespace
named after the branch). Branches named `staging` or `production` are refused, so they can't
overwrite these environments.

## Secrets (outside Argo CD)

Secrets are applied by hand and are not in Git, so Argo CD never changes or deletes them.

| Secret | Staging | Production |
|---|---|---|
| `todo-postgres-secret` | yes | yes |
| `broadcaster-secret` (`WEBHOOK_URL`) | not needed | yes |
| `storage-sa-key` (backup upload) | not needed | yes |

## Setup (once)

Install Argo CD first ([infrastructure/argocd](../infrastructure/argocd/README.md)).

1. Create the namespaces and apply the secrets. The database secret from SOPS (needs the age key),
   with its namespace replaced:

   ```bash
   kubectl create namespace staging && kubectl create namespace production
   ```

   ```bash
   for ns in staging production; do sops --decrypt the_project/secrets/todo-postgres-secret.enc.yaml | sed "s/^\([[:space:]]*namespace:\).*/\1 $ns/" | kubectl apply -f -; done
   ```

   Without the age key on your machine `sops` fails and no secret is created; the backend and
   Postgres pods then never start (`CreateContainerConfigError`) and the todo-app reports
   `Backend health check failed: ... Connection refused`. In that case copy the secret from the
   old `project` namespace instead (before step 3 deletes it):

   ```bash
   for ns in staging production; do kubectl -n project get secret todo-postgres-secret -o yaml | sed -e "s/^\([[:space:]]*namespace:\).*/\1 $ns/" -e '/resourceVersion:/d' -e '/uid:/d' -e '/creationTimestamp:/d' | kubectl apply -f -; done
   ```

   Production only: copy the webhook and backup secrets from the old `project` namespace
   (or create them again as in [broadcaster](broadcaster/README.md) and
   [db-backup-cronjob](https://github.com/alirezamor2021/devops-course-config/blob/main/the-project/components/db-backup-cronjob/README.md)):

   ```bash
   for s in broadcaster-secret storage-sa-key; do kubectl -n project get secret $s -o yaml | sed -e 's/^\([[:space:]]*namespace:\).*/\1 production/' -e '/resourceVersion:/d' -e '/uid:/d' -e '/creationTimestamp:/d' | kubectl apply -f -; done
   ```

2. Add the Argo CD apps:

   ```bash
   kubectl apply -f ../devops-course-config/argocd/the-project-staging.yaml
   ```

   ```bash
   kubectl apply -f ../devops-course-config/argocd/the-project-production.yaml
   ```

   ```bash
   kubectl -n argocd get applications
   ```

   Both should become `Synced` and `Healthy`. Each environment has its own Gateway, so each gets
   its own external IP:

   ```bash
   kubectl get gateway -n staging && kubectl get gateway -n production
   ```

3. Remove the old single environment (exercise 4.8), once staging and production are healthy and
   their secrets are copied. Remove any cascade finalizer first, so deleting the Application can't
   delete its resources through Argo CD; deleting the namespace then removes them, including the
   old Gateway's load balancer and the old database (its todos are not migrated):

   ```bash
   kubectl -n argocd patch application the-project --type merge -p '{"metadata":{"finalizers":null}}'
   ```

   ```bash
   kubectl -n argocd delete application the-project
   ```

   ```bash
   kubectl delete namespace project
   ```

## Check the differences

Staging broadcaster logs instead of sending:

```bash
kubectl -n staging logs -l app=broadcaster --prefix | grep "WEBHOOK_URL not set"
```

Backup CronJob only in production:

```bash
kubectl get cronjobs -n staging && kubectl get cronjobs -n production
```
