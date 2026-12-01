# Separate code and configuration repositories (exercise 4.10)

The todo project now uses two repositories:

| Repository | Contains | Written by |
|---|---|---|
| [devops-course](https://github.com/alirezamor2021/devops-course) (this one) | application code, Dockerfiles, CI workflow | developers |
| [devops-course-config](https://github.com/alirezamor2021/devops-course-config) | Kubernetes manifests (base, components, staging/production overlays) and the Argo CD Applications | developers for manifest changes, the CI bot for image tags |

Argo CD only watches the config repository. Moved there from `the_project/`:

| Before (here) | Now in devops-course-config |
|---|---|
| `base/`, `overlays/` | `the-project/base/`, `the-project/overlays/` |
| `manifests/` | `the-project/components/shared/` |
| `<component>/manifests/` | `the-project/components/<component>/` |
| `db-backup-cronjob/` | `the-project/components/db-backup-cronjob/` |
| `infrastructure/argocd/apps/the-project-*.yaml` | `argocd/the-project-*.yaml` |

## Release flow

1. Push code to `devops-course`: a commit to `main` (staging) or a git tag (production).
2. [`.github/workflows/main.yaml`](../.github/workflows/main.yaml) builds and pushes the images,
   clones `devops-course-config` with a deploy key and commits the new image tags to
   `the-project/overlays/staging` or `the-project/overlays/production` (the commit message links
   back to the code commit).
3. Argo CD sees the commit in the config repository and syncs that environment.

The code repository's workflow now only *reads* this repository (`contents: read`), so the bot no
longer commits here and `git pull` before pushing is no longer needed for the project.
(Log output, exercise 4.7, still commits its tag to this repository.)

Branch environments still work the same way: the workflow builds the branch's images and applies the
config repository's `the-project/base` with `kubectl` to a namespace named after the branch.

## Setup (once)

### 1. Create the config repository on GitHub

Create an empty **public** repository `alirezamor2021/devops-course-config` (no README, no
license), then push the prepared local copy:

```bash
cd ../devops-course-config && git commit -m "Kubernetes configuration of the todo project" && git remote add origin git@github.com:alirezamor2021/devops-course-config.git && git push -u origin main
```

### 2. Give the workflow write access with a deploy key

Create a key pair (no passphrase) outside both repositories:

```bash
ssh-keygen -t ed25519 -N "" -C "devops-course CI" -f ~/.ssh/devops-course-config-deploy
```

- **devops-course-config** → Settings → Deploy keys → Add deploy key: paste
  `~/.ssh/devops-course-config-deploy.pub`, tick **Allow write access**.
- **devops-course** → Settings → Secrets and variables → Actions → New repository secret:
  name `CONFIG_REPO_DEPLOY_KEY`, value = the contents of `~/.ssh/devops-course-config-deploy`
  (the private key).

Then delete the local private key; it only has to live in the GitHub secret:

```bash
rm ~/.ssh/devops-course-config-deploy ~/.ssh/devops-course-config-deploy.pub
```

### 3. Point Argo CD at the config repository

The Applications keep their names, so applying them only changes their source; the running
workloads are not recreated.

```bash
kubectl apply -f ../devops-course-config/argocd/the-project-staging.yaml
```

```bash
kubectl apply -f ../devops-course-config/argocd/the-project-production.yaml
```

```bash
kubectl -n argocd get applications the-project-staging the-project-production -o custom-columns=NAME:.metadata.name,REPO:.spec.source.repoURL,SYNC:.status.sync.status,HEALTH:.status.health.status
```

Both should show `devops-course-config.git`, `Synced`, `Healthy`.

### 4. Test

Push a code change under `the_project/` to `main`: a new commit by `github-actions[bot]` appears in
devops-course-config, and Argo CD rolls it out to staging. Tag it to release to production.
