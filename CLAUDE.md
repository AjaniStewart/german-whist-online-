# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

Two-player German Whist played over WebSockets. One player creates a room, shares the
`/r/<CODE>` link, both pick names, they play a best-of-N match. No accounts, no
persistence beyond a room's in-memory lifetime.

## Commands

All backend commands run from `backend/`, all frontend commands from `frontend/`.

```bash
# Backend (Python 3.12, managed with uv)
uv sync --extra dev                                # install deps incl. test extras
uv run uvicorn german_whist.server:app --reload    # dev server on :8000
uv run pytest                                       # all tests
uv run pytest tests/test_rules.py                   # one file
uv run pytest tests/test_rules.py::test_name -x     # one test, stop on first failure

# Frontend (TypeScript + React + Vite)
npm install
npm run dev          # dev server on :5173, proxies /api and /ws to :8000
npm run build        # tsc --noEmit + vite build
npm run typecheck    # tsc --noEmit only
```

Local development: run backend and frontend in separate terminals, then only ever open
`http://localhost:5173` — Vite proxies `/api` and `/ws` to the backend. There is no
backend lint/format step configured.

## Architecture

Three top-level dirs: `backend/` (FastAPI + pure rules engine), `frontend/` (React
client), `shared/` (hand-maintained TS mirror of the wire contract).

### Authoritative server, redacted views — the core invariant

The server is authoritative and clients are never trusted. Clients send *intents*
(validated Pydantic messages); the server runs the pure rules engine and broadcasts a
**per-seat redacted snapshot**. Hidden information — your opponent's hand, the face-down
stock contents — never reaches a client. `build_player_view` (`messages.py`) is the only
function that produces a game payload sent to a client, and `PlayerView` is the only
game type on the wire: it exposes `your_hand` but only `opponent_card_count` and
`stock_count`. When touching game state sent to clients, preserve this — never add a
field that leaks the opponent's cards or stock order.

`your_legal_moves` in `PlayerView` is a client *affordance hint*, not a trust boundary;
the server re-validates every play regardless.

### Backend layering (do not collapse these)

1. **Pure rules engine** — `cards.py`, `state.py`, `rules.py`. No FastAPI, no I/O, fully
   unit-testable. This is the single source of truth for game logic. State-advancing
   functions in `rules.py` are **copy-on-write**: they `deepcopy` their input, mutate the
   copy, return it, and raise `IllegalMove` (with a stable `.code`) *before* any copy or
   mutation — so a rejected move leaves the caller's state untouched. `state.py` holds
   plain dataclasses (`GameState`, `MatchState`).
2. **Room / connection layer** — `room.py`. Wraps the rules engine and **never
   duplicates rule logic** (it imports `play_card` etc. lazily to keep the engine the
   source of truth). Holds authoritative `MatchState`, the two `SeatInfo`s, session
   tokens, live WebSocket handles, and reconnect-with-grace bookkeeping. State lives
   behind the `RoomStore` Protocol (`InMemoryRoomStore` today) so a Redis-backed store
   can be swapped in later without touching callers.
3. **Transport** — `server.py`. REST for room lifecycle (`/api/rooms*`), the
   `/ws/{code}` game channel, a background GC loop, and SPA static serving. Each seat
   authenticates by a `token` (issued at create/join, sent as a WebSocket query param);
   a visitor with no valid token gets a `room_full` message. The catch-all
   `/{full_path:path}` SPA fallback is registered last so it never shadows API/WS routes.

If you change game rules, change `rules.py` only; `room.py` and `server.py` should not
need rule-aware edits.

### Game flow specifics

- A game is 26 tricks: 13 phase-1 (draw from stock) + 13 phase-2 (scoring). Trump is
  fixed by the card flipped after the deal. **Non-dealer leads.** Dealer alternates each
  game in a match.
- **Legal-play house rule** (`legal_moves` in `rules.py`): responding to a led card you
  may play the led suit *or any trump*, regardless of holdings. You may discard an
  off-suit non-trump only if you hold neither the led suit nor any trump. Holding the led
  suit does **not** force following — trumping instead is legal.
- Phase 1: trick winner takes the face-up card, loser takes the next face-down card, then
  a new card flips. The final phase-1 trick has no flip (stock exhausts cleanly), which
  transitions to phase 2.

### Frontend

Plain React (no router/state library). `App.tsx` does manual path-based routing on
`/r/<CODE>` via `history.pushState` + `popstate`. `net.ts`'s `GameSocket` is a
long-lived socket with exponential-backoff reconnect that sends `request_snapshot` on
every (re)connect — this is also the desync-recovery path. `types.ts` is the local copy
of the wire types; `@shared` aliases the repo-root `shared/` dir.

### Wire contract sync (manual)

`shared/messages.ts` is a **hand-maintained** mirror of the Pydantic models in
`backend/src/german_whist/messages.py` — there is no codegen. When you change a Pydantic
message model, update the matching TS interface; field names and `type` discriminator
literals must match exactly. The frontend's own `src/types.ts` must stay aligned too.

## Reconnect, GC, and diagnostics

- A disconnected seat is held for a grace period (`GRACE_SECONDS_DEFAULT`, 120s). On
  reconnect within grace the seat is restored with full state. The seat is only released
  on disconnect if the closing socket is still the active one (guards against a stale
  socket evicting a freshly reconnected one).
- `_gc_loop` in `server.py` (every `GC_INTERVAL_SECONDS`) reaps rooms whose grace expired
  or that have sat empty past grace.
- Every state-changing event is logged via `RoomLogger` (`logging_conf.py`) with the room
  id and a per-room monotonic sequence number — the primary tool for debugging rule bugs
  after the fact.

## Deploy

`Dockerfile` (repo root) is multi-stage: it builds the frontend and copies it to
`backend/static`, which `server.py` serves from the same FastAPI process — one container,
one port. The container binds to `$PORT` (injected by Railway, default 8000). `railway.toml`
pins a single always-on instance (`numReplicas = 1`) because match state is in-memory and
must not be evicted mid-game; the in-memory `RoomStore` is single-instance only.
