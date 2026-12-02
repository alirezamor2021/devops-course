# Cluster infrastructure

Installed with Helm, one directory per tool, each with a pinned chart version (`install.sh`) and
its overrides (`values.yaml`). Install in this order:

| Tool | Namespace | Install | Access (port-forward only) |
|---|---|---|---|
| [kube-prometheus-stack](monitoring/README.md) | `prometheus` | `./infrastructure/monitoring/install.sh` | Prometheus `9090:9090`, Grafana `3000:80` |
| [NATS](nats/README.md) | `nats` | `./infrastructure/nats/install.sh` | – |
| [Argo Rollouts](argo-rollouts/README.md) | `argo-rollouts` | `./infrastructure/argo-rollouts/install.sh` | dashboard `3100:3100` |
| [Argo CD](argocd/README.md) | `argocd` | `./infrastructure/argocd/install.sh` | UI `8080:80` |
| [Istio](istio/README.md) (ambient, exercise 5.2) | `istio-system` | `istioctl install` (see its README) | Kiali: `istioctl dashboard kiali` |

Run the scripts from the repository root.

## What deploys the apps

| App | Namespace | Deployed by |
|---|---|---|
| Log output | `exercises` | Argo CD, see [argocd/README.md](argocd/README.md) |
| The todo project, staging (commits to `main`) | `staging` | Argo CD from [devops-course-config](https://github.com/alirezamor2021/devops-course-config), see [the_project/ENVIRONMENTS.md](../the_project/ENVIRONMENTS.md) |
| The todo project, production (git tags) | `production` | Argo CD from [devops-course-config](https://github.com/alirezamor2021/devops-course-config), see [the_project/ENVIRONMENTS.md](../the_project/ENVIRONMENTS.md) |
| The todo project (other branches) | branch name | GitHub Actions: [`main.yaml`](../.github/workflows/main.yaml) |
| Ping-pong | `exercises` | GitHub Actions: [`exercises.yaml`](../.github/workflows/exercises.yaml) |
