# the_project/broadcaster/main.py
"""Forwards todo events from NATS to an external chat service ("Generic" webhook).

Every replica subscribes with the same NATS queue group, so NATS hands each
message to exactly one replica: scaling out never sends a message twice.
Failed webhook calls are not retried, because a retry after a request that
actually arrived would create a duplicate; a missed message is acceptable.
"""
import asyncio
import json
import logging
import os
import socket
import sys
from contextlib import asynccontextmanager

import httpx
import nats
import uvicorn
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from nats.aio.client import Client as NatsClient
from nats.aio.msg import Msg


def require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


PORT = int(require_env("PORT"))
NATS_URL = require_env("NATS_URL")
NATS_SUBJECT = require_env("NATS_SUBJECT")
NATS_QUEUE = require_env("NATS_QUEUE")
NATS_RETRY_SECONDS = float(require_env("NATS_RETRY_SECONDS"))
BOT_USER = require_env("BOT_USER")
WEBHOOK_TIMEOUT_SECONDS = float(require_env("WEBHOOK_TIMEOUT_SECONDS"))
LOG_LEVEL = require_env("LOG_LEVEL")
# Optional: without a URL the broadcaster only logs the messages (e.g. branch environments).
WEBHOOK_URL = os.environ.get("WEBHOOK_URL", "")

REPLICA = socket.gethostname()

logging.basicConfig(
    stream=sys.stdout,
    level=LOG_LEVEL.upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("broadcaster")

nc: NatsClient | None = None
http: httpx.AsyncClient | None = None


def format_message(event: dict) -> str:
    todo = event["todo"]
    if event["event"] == "created":
        return f"A todo was created: {todo['text']}"
    if event["event"] == "updated":
        state = "done" if todo["done"] else "not done"
        return f"A todo was marked {state}: {todo['text']}"
    return f"A todo was {event['event']}: {todo['text']}"


async def handle(msg: Msg) -> None:
    try:
        event = json.loads(msg.data)
        payload = {"user": BOT_USER, "message": format_message(event)}
    except (ValueError, KeyError, TypeError) as e:
        log.warning("Ignoring malformed event on %s: %s", msg.subject, e)
        return

    todo_id = event["todo"].get("id")
    if not WEBHOOK_URL:
        log.info("WEBHOOK_URL not set, not sending: replica=%s id=%s payload=%s",
                 REPLICA, todo_id, json.dumps(payload))
        return

    try:
        resp = await http.post(WEBHOOK_URL, json=payload)
        resp.raise_for_status()
        log.info("Message sent: replica=%s id=%s status=%d message=%r",
                 REPLICA, todo_id, resp.status_code, payload["message"])
    except httpx.HTTPError as e:
        log.warning("Sending message failed (dropped): replica=%s id=%s error=%s", REPLICA, todo_id, e)


async def connect_and_subscribe() -> None:
    """Connect in the background, retrying until NATS is reachable."""
    global nc

    async def on_error(e: Exception) -> None:
        log.warning("NATS error: %s", e)

    async def on_disconnected() -> None:
        log.warning("Disconnected from NATS")

    async def on_reconnected() -> None:
        log.info("Reconnected to NATS")

    while True:
        try:
            nc = await nats.connect(
                NATS_URL,
                name=f"broadcaster-{REPLICA}",
                connect_timeout=2,
                max_reconnect_attempts=-1,
                error_cb=on_error,
                disconnected_cb=on_disconnected,
                reconnected_cb=on_reconnected,
            )
            # Queue group: one message -> one replica.
            await nc.subscribe(NATS_SUBJECT, queue=NATS_QUEUE, cb=handle)
            log.info("Subscribed: replica=%s subject=%s queue=%s webhook=%s",
                     REPLICA, NATS_SUBJECT, NATS_QUEUE, "set" if WEBHOOK_URL else "not set")
            return
        except Exception as e:
            log.warning("NATS not reachable (%s), retrying in %.0fs", e, NATS_RETRY_SECONDS)
            await asyncio.sleep(NATS_RETRY_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global http
    http = httpx.AsyncClient(timeout=WEBHOOK_TIMEOUT_SECONDS)
    task = asyncio.create_task(connect_and_subscribe())
    yield
    task.cancel()
    if nc is not None and nc.is_connected:
        await nc.drain()   # finish messages already received before exiting
    await http.aclose()


app = FastAPI(lifespan=lifespan)


@app.get("/livez")
def livez():
    return {"status": "ok"}


@app.get("/healthz")
def healthz():
    """Ready once subscribed to NATS."""
    if nc is None or not nc.is_connected:
        return JSONResponse(status_code=503, content={"status": "nats unavailable"})
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=PORT, log_level=LOG_LEVEL.lower())
