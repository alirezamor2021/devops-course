"""Greeter: answers every GET with a greeting that names its version.

The same image runs as v1 and v2; only the VERSION environment variable differs.
"""
import os
import signal
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer


def require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


PORT = int(require_env("PORT"))
VERSION = require_env("VERSION")
GREETING = f"Hello from version {VERSION}"


class GreeterHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = ("ok" if self.path == "/healthz" else GREETING).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


if __name__ == "__main__":
    # As PID 1, Python ignores SIGTERM without a handler: pods would linger 30s on every rollout.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    print(f"Greeter v{VERSION} listening on port {PORT}", flush=True)
    HTTPServer(("", PORT), GreeterHandler).serve_forever()
