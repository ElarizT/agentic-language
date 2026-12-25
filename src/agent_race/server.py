"""Local web server: `uv run agent-race`."""

import asyncio
import contextlib
import json
import os
import socket
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from .config import ConfigError, Settings, load_settings
from .race import Race, last_completed, load_last_completed, recorded_spend, test_catalog

INDEX = Path(__file__).parent / "static" / "index.html"


def _local_only(request: Request) -> None:
    """Keep other websites open in the same browser from starting paid races."""
    if request.url.hostname not in ("localhost", "127.0.0.1"):
        raise HTTPException(403, "Open the app on localhost.")
    # A cross-site page can't send this header without a CORS preflight, which is never granted.
    if request.method == "POST" and request.headers.get("x-agent-race") != "1":
        raise HTTPException(403, "Missing X-Agent-Race header.")


def create_app(settings: Settings) -> FastAPI:
    race: Race | None = None

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        yield
        if race:
            await race.stop()

    app = FastAPI(lifespan=lifespan, dependencies=[Depends(_local_only)], docs_url=None, redoc_url=None, openapi_url=None)

    def running() -> bool:
        return race is not None and race.running

    @app.get("/")
    async def index():
        return FileResponse(INDEX, headers={"Cache-Control": "no-store"})

    @app.get("/api/state")
    async def state():
        return {
            "model": settings.model,
            "lane_cap": settings.lane_cap,
            "has_key": bool(os.environ.get("ANTHROPIC_API_KEY")),
            "has_replay": last_completed() is not None,
            "recorded_spend": recorded_spend(),
            "running": running(),
            "elapsed": race.elapsed if running() else 0,
            "tests": test_catalog(),
        }

    @app.post("/api/race")
    async def start():
        nonlocal race
        if running():
            raise HTTPException(409, "A race is already running.")
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise HTTPException(400, "Set ANTHROPIC_API_KEY and restart to race.")
        race = Race(settings)
        try:
            await race.start()
        except Exception as e:
            raise HTTPException(500, f"Could not set up the race: {e}") from e
        return {"ok": True}

    @app.post("/api/stop")
    async def stop():
        if running():
            await race.stop()
        return {"ok": True}

    @app.get("/api/live")
    async def live(request: Request):
        if race is None:
            raise HTTPException(404, "No race has run yet.")
        current = race
        last_id = request.headers.get("last-event-id", "")

        async def stream():
            async for index, event in current.follow(int(last_id) + 1 if last_id.isdigit() else 0):
                yield f"id: {index}\ndata: {json.dumps(event)}\n\n"

        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})

    @app.get("/api/replay")
    async def replay():
        events = await asyncio.to_thread(load_last_completed)
        if events is None:
            raise HTTPException(404, "No completed race to replay yet.")
        return JSONResponse(events)

    return app


def main() -> None:
    try:
        settings = load_settings()
    except ConfigError as e:
        sys.exit(f"agent-race: {e}")

    # Bind first, so that a busy port is a clear message and the browser never opens too early.
    sock = socket.socket()
    if os.name == "posix":
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind(("127.0.0.1", settings.port))
    except OSError:
        sys.exit(f"agent-race: port {settings.port} is in use. Stop the other program or set RACE_PORT.")
    sock.listen()

    url = f"http://localhost:{settings.port}"
    print(f"\n  Agent Race  {url}\n  {settings.model}, ${settings.lane_cap:.2f} cap per lane. Ctrl+C to stop.", flush=True)
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("  ANTHROPIC_API_KEY is not set: replays work, new races don't.", flush=True)
    print(flush=True)
    if "--no-open" not in sys.argv[1:]:
        threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()

    config = uvicorn.Config(create_app(settings), log_level="warning", timeout_graceful_shutdown=2)
    with contextlib.suppress(KeyboardInterrupt):
        uvicorn.Server(config).run(sockets=[sock])


if __name__ == "__main__":
    main()
