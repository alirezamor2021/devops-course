"""DummySite controller.

Watches DummySite objects (stable.dwk/v1) in every namespace. For each one it
creates, in the DummySite's namespace:

  Deployment dummysite-<name>  an init container downloads spec.website_url into
                               an emptyDir (adding <base href> so relative links,
                               images and styles still point at the original site),
                               and nginx serves that copy
  Service    dummysite-<name>  ClusterIP, port 80

Both are owned by the DummySite (ownerReferences), so deleting the DummySite
deletes them through Kubernetes garbage collection. Changing website_url rolls
the Deployment, which downloads the new page.
"""
import logging
import os
import signal
import sys
import time

from kubernetes import client, config, watch
from kubernetes.client.rest import ApiException

GROUP = "stable.dwk"
VERSION = "v1"
PLURAL = "dummysites"
KIND = "DummySite"

FETCH_IMAGE = os.environ.get("FETCH_IMAGE", "curlimages/curl:8.11.1")
SERVE_IMAGE = os.environ.get("SERVE_IMAGE", "nginx:1.27-alpine")
WATCH_TIMEOUT_SECONDS = int(os.environ.get("WATCH_TIMEOUT_SECONDS", "300"))

logging.basicConfig(
    stream=sys.stdout,
    level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("dummysite-controller")

# Downloads the page and inserts <base href="..."> right after <head ...>.
FETCH_SCRIPT = r"""
set -eu
echo "Downloading $WEBSITE_URL"
curl -fsSL --max-time 30 --retry 3 -A "Mozilla/5.0 (DummySite controller)" "$WEBSITE_URL" -o /tmp/page.html
sed -e "s|<head\([^>]*\)>|<head\1>$BASE_TAG|" -e "s|<HEAD\([^>]*\)>|<HEAD\1>$BASE_TAG|" /tmp/page.html > /site/index.html
echo "Saved $(wc -c < /site/index.html) bytes"
"""


def child_name(name: str) -> str:
    # Services need a DNS-1035 label (max 63 chars, starts with a letter).
    return f"dummysite-{name}"[:63].rstrip("-")


def base_tag_for_sed(url: str) -> str:
    """<base href="url"> escaped for an HTML attribute and a sed replacement using '|'."""
    html = url.replace("&", "&amp;").replace('"', "&quot;")
    tag = f'<base href="{html}">'
    return tag.replace("\\", "\\\\").replace("&", "\\&").replace("|", "\\|")


def owner_reference(ds: dict) -> dict:
    return {
        "apiVersion": f"{GROUP}/{VERSION}",
        "kind": KIND,
        "name": ds["metadata"]["name"],
        "uid": ds["metadata"]["uid"],
        "controller": True,
        "blockOwnerDeletion": True,
    }


def desired_objects(ds: dict) -> tuple[dict, dict]:
    name = ds["metadata"]["name"]
    url = ds["spec"]["website_url"]
    child = child_name(name)
    labels = {
        "app.kubernetes.io/name": "dummysite",
        "app.kubernetes.io/managed-by": "dummysite-controller",
        "dummysite": name,
    }
    meta = {"name": child, "labels": labels, "ownerReferences": [owner_reference(ds)]}

    deployment = {
        "apiVersion": "apps/v1",
        "kind": "Deployment",
        "metadata": meta,
        "spec": {
            "replicas": 1,
            "selector": {"matchLabels": {"dummysite": name}},
            "template": {
                "metadata": {"labels": labels},
                "spec": {
                    "initContainers": [{
                        "name": "fetch",
                        "image": FETCH_IMAGE,
                        "command": ["sh", "-c", FETCH_SCRIPT],
                        "env": [
                            {"name": "WEBSITE_URL", "value": url},
                            {"name": "BASE_TAG", "value": base_tag_for_sed(url)},
                        ],
                        "volumeMounts": [{"name": "site", "mountPath": "/site"}],
                        "resources": {"requests": {"cpu": "10m", "memory": "16Mi"},
                                      "limits": {"memory": "64Mi"}},
                    }],
                    "containers": [{
                        "name": "nginx",
                        "image": SERVE_IMAGE,
                        "ports": [{"containerPort": 80}],
                        "volumeMounts": [{"name": "site", "mountPath": "/usr/share/nginx/html",
                                          "readOnly": True}],
                        "readinessProbe": {"httpGet": {"path": "/", "port": 80},
                                           "periodSeconds": 5},
                        "resources": {"requests": {"cpu": "10m", "memory": "16Mi"},
                                      "limits": {"memory": "64Mi"}},
                    }],
                    "volumes": [{"name": "site", "emptyDir": {}}],
                },
            },
        },
    }

    service = {
        "apiVersion": "v1",
        "kind": "Service",
        "metadata": meta,
        "spec": {
            "type": "ClusterIP",
            "selector": {"dummysite": name},
            "ports": [{"name": "http", "port": 80, "targetPort": 80}],
        },
    }
    return deployment, service


def create_or_patch(create, patch, namespace: str, body: dict) -> str:
    try:
        create(namespace=namespace, body=body)
        return "created"
    except ApiException as e:
        if e.status != 409:  # 409 Conflict: it already exists
            raise
    patch(name=body["metadata"]["name"], namespace=namespace, body=body)
    return "updated"


def set_status(custom: client.CustomObjectsApi, ds: dict, status: dict) -> None:
    md = ds["metadata"]
    status["observedGeneration"] = md.get("generation")
    try:
        custom.patch_namespaced_custom_object_status(
            GROUP, VERSION, md["namespace"], PLURAL, md["name"], {"status": status})
    except ApiException as e:
        if e.status != 404:  # deleted meanwhile
            log.warning("Could not update status of %s/%s: %s", md["namespace"], md["name"], e.reason)


def reconcile(ds: dict, apps: client.AppsV1Api, core: client.CoreV1Api,
              custom: client.CustomObjectsApi) -> None:
    md = ds["metadata"]
    ns, name = md["namespace"], md["name"]
    url = ds.get("spec", {}).get("website_url", "")
    deployment, service = desired_objects(ds)
    try:
        d = create_or_patch(apps.create_namespaced_deployment, apps.patch_namespaced_deployment, ns, deployment)
        s = create_or_patch(core.create_namespaced_service, core.patch_namespaced_service, ns, service)
        log.info("DummySite %s/%s (%s): deployment %s, service %s", ns, name, url, d, s)
        set_status(custom, ds, {
            "phase": "Created",
            "service": f"{service['metadata']['name']}.{ns}.svc.cluster.local",
            "message": f"Serving a copy of {url}",
        })
    except ApiException as e:
        log.error("DummySite %s/%s: %s %s", ns, name, e.status, e.reason)
        set_status(custom, ds, {"phase": "Error", "message": f"{e.status} {e.reason}"})


def already_handled(ds: dict) -> bool:
    """Status patches also produce MODIFIED events; skip those (generation unchanged)."""
    observed = ds.get("status", {}).get("observedGeneration")
    return observed is not None and observed == ds["metadata"].get("generation")


def run() -> None:
    # As PID 1 in the container, Python ignores SIGTERM unless it has a handler,
    # so pods would linger for the whole grace period on every rollout.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()  # running locally
    apps, core, custom = client.AppsV1Api(), client.CoreV1Api(), client.CustomObjectsApi()

    resource_version = None
    while True:
        try:
            if resource_version is None:
                # (Re)list: make sure every existing DummySite has its resources.
                listing = custom.list_cluster_custom_object(GROUP, VERSION, PLURAL)
                for ds in listing["items"]:
                    reconcile(ds, apps, core, custom)
                resource_version = listing["metadata"]["resourceVersion"]
                log.info("Watching DummySites (%d existing)", len(listing["items"]))

            stream = watch.Watch().stream(
                custom.list_cluster_custom_object, GROUP, VERSION, PLURAL,
                resource_version=resource_version, timeout_seconds=WATCH_TIMEOUT_SECONDS,
                allow_watch_bookmarks=True,
            )
            for event in stream:
                kind, ds = event["type"], event["object"]
                if kind == "ERROR":
                    if ds.get("code") == 410:  # resourceVersion too old: list again
                        resource_version = None
                        break
                    raise RuntimeError(ds.get("message", "watch error"))
                resource_version = ds["metadata"]["resourceVersion"]
                if kind in ("ADDED", "MODIFIED") and not already_handled(ds):
                    reconcile(ds, apps, core, custom)
                elif kind == "DELETED":
                    md = ds["metadata"]
                    log.info("DummySite %s/%s deleted; its resources are garbage collected",
                             md["namespace"], md["name"])
        except ApiException as e:
            if e.status == 410:
                resource_version = None
                continue
            log.error("Kubernetes API error: %s %s, retrying", e.status, e.reason)
            time.sleep(5)
        except Exception as e:  # keep the controller alive
            log.exception("Watch failed: %s, retrying", e)
            time.sleep(5)


if __name__ == "__main__":
    run()
