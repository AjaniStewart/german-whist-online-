"""FastAPI app: REST room lifecycle, the WebSocket game channel, and static serving.

The server is authoritative. Clients send intents (validated Pydantic messages); the
server runs the pure rules engine, then broadcasts a per-seat redacted snapshot. Clients
are never trusted to enforce rules and never receive hidden information.
"""

from __future__ import annotations

import asyncio
import contextlib
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from .logging_conf import configure_logging
from .messages import (
    ClientMessage,
    PlayCardMsg,
    NextGameMsg,
    ReadyMsg,
    RequestSnapshotMsg,
    build_player_view,
)
from .room import GRACE_SECONDS_DEFAULT, InMemoryRoomStore, Room, _now
from .rules import IllegalMove
from .state import Seat

configure_logging()

ALLOWED_BEST_OF = {1, 3, 5, 7}
GC_INTERVAL_SECONDS = 15.0

@asynccontextmanager
async def lifespan(app: FastAPI):
    gc_task = asyncio.create_task(_gc_loop())
    try:
        yield
    finally:
        gc_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await gc_task


app = FastAPI(title="German Whist", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # name-only identity; tokens travel in the body/query
    allow_methods=["*"],
    allow_headers=["*"],
)

store = InMemoryRoomStore()
_client_adapter: TypeAdapter[ClientMessage] = TypeAdapter(ClientMessage)


# ------------------------------------------------------------------ REST schemas


class CreateRoomReq(BaseModel):
    name: str = Field(min_length=1, max_length=24)
    best_of: int = 3


class JoinRoomReq(BaseModel):
    name: str = Field(min_length=1, max_length=24)


# ------------------------------------------------------------------ REST routes


@app.post("/api/rooms")
def create_room(req: CreateRoomReq) -> dict:
    if req.best_of not in ALLOWED_BEST_OF:
        return JSONResponse(
            status_code=400,
            content={"error": f"best_of must be one of {sorted(ALLOWED_BEST_OF)}"},
        )
    room, seat, token = store.create(req.name.strip(), req.best_of)
    return {"code": room.code, "seat": seat, "token": token, "best_of": room.best_of}


@app.get("/api/rooms/{code}")
def room_status(code: str) -> dict:
    room = store.get(code.upper())
    if room is None or room.abandoned:
        return JSONResponse(status_code=404, content={"error": "room not found"})
    if room.match is not None:
        status = "in_progress"
    elif room.is_full():
        status = "full"
    else:
        status = "joinable"
    return {
        "code": room.code,
        "status": status,
        "best_of": room.best_of,
        "players": [info.name for info in room.seats.values()],
    }


@app.post("/api/rooms/{code}/join")
def join_room(code: str, req: JoinRoomReq) -> dict:
    room = store.get(code.upper())
    if room is None or room.abandoned:
        return JSONResponse(status_code=404, content={"error": "room not found"})
    if room.is_full():
        return JSONResponse(status_code=409, content={"error": "room is full"})
    seat, token = room.add_seat(req.name.strip())
    return {"code": room.code, "seat": seat, "token": token, "best_of": room.best_of}


# ----------------------------------------------------------------- broadcasting


async def _send(room: Room, seat: Seat, payload: dict) -> None:
    info = room.seats.get(seat)
    if info and info.connected and info.ws is not None:
        with contextlib.suppress(Exception):
            await info.ws.send_json(payload)


async def send_snapshot(room: Room, seat: Seat) -> None:
    if room.match is None:
        # Pre-game lobby snapshot.
        await _send(
            room,
            seat,
            {
                "type": "lobby",
                "code": room.code,
                "you": seat,
                "best_of": room.best_of,
                "players": [
                    {"seat": s, "name": room.seats[s].name,
                     "connected": room.seats[s].connected}
                    for s in sorted(room.seats)
                ],
                "ready": {str(s): room.ready.get(s, False) for s in (0, 1)},
                "both_seated": room.both_seated(),
            },
        )
        return
    view = build_player_view(room.match, seat, room.names(), room.connected_map())
    await _send(room, seat, view.model_dump())


async def broadcast(room: Room) -> None:
    for seat in list(room.seats):
        await send_snapshot(room, seat)


async def notify_opponent_connection(room: Room, changed_seat: Seat, connected: bool) -> None:
    opp = 1 - changed_seat
    await _send(room, opp, {"type": "opponent_connection", "connected": connected})


# -------------------------------------------------------------- WebSocket route


@app.websocket("/ws/{code}")
async def game_ws(ws: WebSocket, code: str) -> None:
    await ws.accept()
    room = store.get(code.upper())
    token = ws.query_params.get("token")

    if room is None or room.abandoned:
        await ws.send_json({"type": "error", "code": "no_room", "message": "room not found"})
        await ws.close()
        return

    seat = room.seat_for_token(token)
    if seat is None:
        # A visitor without a valid seat token (e.g. the third person) cannot play.
        await ws.send_json({"type": "room_full"})
        await ws.close()
        return

    # Attach / reconnect.
    info = room.seats[seat]
    info.connected = True
    info.ws = ws
    info.disconnected_at = None
    room.empty_since = None
    room.logger.event("connected", seat=seat)
    await notify_opponent_connection(room, seat, True)
    await broadcast(room)  # sends a fresh snapshot to every connected seat

    try:
        while True:
            raw = await ws.receive_json()
            await _handle_client_message(room, seat, raw)
    except WebSocketDisconnect:
        pass
    except Exception:  # pragma: no cover - defensive; never crash the room
        room.logger.event("ws_error", seat=seat)
    finally:
        # Only release the seat if this exact socket is still the active one.
        if room.seats.get(seat) and room.seats[seat].ws is ws:
            room.seats[seat].connected = False
            room.seats[seat].disconnected_at = _now()
            room.seats[seat].ws = None
            if not room.any_connected():
                room.empty_since = _now()
            room.logger.event("disconnected", seat=seat)
            await notify_opponent_connection(room, seat, False)
            await broadcast(room)


async def _handle_client_message(room: Room, seat: Seat, raw: dict) -> None:
    try:
        msg: ClientMessage = _client_adapter.validate_python(raw)
    except ValidationError:
        await _send(room, seat, {"type": "error", "code": "bad_message",
                                 "message": "could not parse message"})
        return

    if isinstance(msg, ReadyMsg):
        room.mark_ready(seat)
        if room.can_start():
            room.start_match()
        await broadcast(room)
        return

    if isinstance(msg, RequestSnapshotMsg):
        await send_snapshot(room, seat)
        return

    if isinstance(msg, PlayCardMsg):
        try:
            room.play(seat, msg.card)
        except IllegalMove as exc:
            # Reject without mutating; surface as a non-blocking client error.
            await _send(room, seat, {"type": "error", "code": exc.code,
                                     "message": exc.message})
            # Re-send the true state so the client can recover from any optimism.
            await send_snapshot(room, seat)
            return
        await broadcast(room)
        return

    if isinstance(msg, NextGameMsg):
        room.next_game()
        await broadcast(room)
        return


# -------------------------------------------------------- background GC / grace


async def _reap_rooms() -> None:
    now = _now()
    for room in store.all():
        if room.abandoned:
            store.delete(room.code)
            continue
        # A seat disconnected longer than the grace period abandons the match.
        grace = room.grace_seconds
        expired = any(
            info.disconnected_at is not None and (now - info.disconnected_at) > grace
            for info in room.seats.values()
        )
        empty_expired = (
            room.empty_since is not None and (now - room.empty_since) > grace
        )
        if expired or empty_expired:
            room.abandoned = True
            room.logger.event("room_abandoned", reason="grace_expired")
            for seat in list(room.seats):
                await _send(room, seat, {"type": "room_abandoned",
                                         "reason": "opponent did not return"})
            store.delete(room.code)


async def _gc_loop() -> None:
    while True:
        await asyncio.sleep(GC_INTERVAL_SECONDS)
        with contextlib.suppress(Exception):
            await _reap_rooms()


# --------------------------------------------------------------- static serving

# In production the built frontend is copied to ./static and served from the same
# process. In local dev the frontend runs under Vite, so this directory is absent.
# We serve hashed build assets from /assets and fall back to index.html for every
# other path so client-side routes (e.g. the shared /r/<code> links) resolve on a
# direct visit or refresh.
_static_dir = Path(__file__).resolve().parent.parent.parent / "static"
if _static_dir.is_dir():
    _assets = _static_dir / "assets"
    if _assets.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets)), name="assets")

    _index = _static_dir / "index.html"

    @app.get("/{full_path:path}")
    async def spa_fallback(full_path: str):
        # API/WS routes are registered above and take precedence over this catch-all.
        candidate = _static_dir / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(_index))
