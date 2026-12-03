# Wikipedia app (exercise 5.4)

One pod, three containers sharing an `emptyDir` volume (`www`), which is nginx's public directory:

| Container | Image | Does |
|---|---|---|
| `fetch-kubernetes-page` (init) | `curlimages/curl` | before nginx starts, downloads https://en.wikipedia.org/wiki/Kubernetes into `www/index.html` |
| `nginx` (main) | `nginx:1.27-alpine` | serves whatever is in `www` (mounted at `/usr/share/nginx/html`, read-only) |
| `random-page-sidecar` | `curlimages/curl` | loops: waits a random 5–15 minutes, downloads https://en.wikipedia.org/wiki/Special:Random (following the redirect to a random article) and replaces `www/index.html` |

The sidecar downloads to a temporary file and then renames it, so nginx never serves a half-written
page; a failed download keeps the current page. The wait range is set by `MIN_WAIT_SECONDS` (300) and
`MAX_WAIT_SECONDS` (900). Only the HTML is copied, so the pages' styles and images don't load.

## Run

```bash
kubectl apply -f wikipedia-app/manifests/
```

```bash
kubectl -n exercises port-forward svc/wikipedia-app-svc 8080:80
```

Open http://localhost:8080: first the Kubernetes article, later random ones.

Logs:

```bash
kubectl -n exercises logs deploy/wikipedia-app -c fetch-kubernetes-page
```

```bash
kubectl -n exercises logs deploy/wikipedia-app -c random-page-sidecar -f
```
