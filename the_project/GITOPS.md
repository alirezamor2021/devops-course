# GitOps for the project (exercise 4.8)

> **Superseded in exercise 4.9:** the single `project` environment below was replaced by separate
> `staging` and `production` environments, see [ENVIRONMENTS.md](ENVIRONMENTS.md). This page
> describes the 4.8 setup.

The `main` branch of the todo project is deployed by Argo CD. GitHub Actions only builds and pushes
the images and commits their new tags to Git; for `main` it never touches the cluster.

| | |
|---|---|
| Argo CD Application | [`the-project`](../infrastructure/argocd/apps/the-project.yaml) |
| Git path | [`the_project/`](kustomization.yaml) on `main` |
| Namespace | `project` |
| Tag-updating workflow | [`.github/workflows/main.yaml`](../.github/workflows/main.yaml) |

## How a change reaches the cluster

1. Push a change under `the_project/` to `main`.
2. `main.yaml` builds `todo-app`, `todo-backend`, `wiki-todo-cronjob` and `broadcaster`, tags them
   `main-<commit sha>`, pushes them to Artifact Registry and commits the new tags to
   [`kustomization.yaml`](kustomization.yaml) as `github-actions[bot]`.
3. Argo CD sees the commit (it polls Git every ~3 minutes; **Refresh** in the UI checks at once) and
   syncs the app: `prune` deletes resources removed from Git, `selfHeal` reverts manual changes.

Because the bot commits to `main`, run `git pull` before your next push
(or once: `git config pull.rebase true`).

## Setup

Install Argo CD first ([infrastructure/argocd](../infrastructure/argocd/README.md)), then add the app
once, after the workflow has committed the first image tags:

```bash
kubectl apply -f infrastructure/argocd/apps/the-project.yaml
```

```bash
kubectl -n argocd get application the-project
```

`SYNC STATUS` should be `Synced` and `HEALTH STATUS` `Healthy`.

## Not in Git

Secrets are created by hand in the `project` namespace and are not managed by Argo CD:
`todo-postgres-secret` (from SOPS), `broadcaster-secret` and `storage-sa-key`. To update the
database secret (needs the age key):

```bash
sops --decrypt the_project/secrets/todo-postgres-secret.enc.yaml | kubectl apply -f -
```

## Branch environments

Only `main` uses GitOps. `main.yaml` still deploys every other branch directly with `kubectl` to a
namespace named after the branch, and `delete-environment.yaml` removes it when the branch is deleted.
