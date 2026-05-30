# German Whist Online

Two people play [German Whist](https://en.wikipedia.org/wiki/German_Whist) against each
other over the web. One player creates a room, shares the link, both enter a name, and
they play a best-of-N match. No accounts, no persistence beyond a room's lifetime.

- **Backend:** Python 3.12 · FastAPI · WebSockets · Pydantic · uvicorn (managed with `uv`)
- **Frontend:** TypeScript · React · Vite
- **Authoritative server:** clients send intents; the server validates with a pure rules
  engine and broadcasts a per-seat **redacted** snapshot. Hidden information (your hand,
  the face-down stock) never reaches the opponent's client.

## Rules implemented

- 52-card deck, two players, 26 tricks per game (13 phase-1 + 13 phase-2).
- Trump is fixed for the game by the card flipped after the deal.
- **Legal-play house rule:** responding to a led card you may play the led suit **or any
  trump**, regardless of holdings. You may discard an off-suit non-trump only if you hold
  *neither* the led suit nor any trump. (Holding the led suit does **not** force following
  suit — trumping instead is legal.)
- Phase 1: winner takes the face-up stock card, loser takes the next face-down card, then
  a new card is flipped. The final phase-1 trick has no flip (stock exhausts cleanly).
- Phase 2: each trick won scores 1 point; more tricks wins the game.
- Best-of-N match (N ∈ {1, 3, 5, 7}); dealer alternates each game; non-dealer leads.

## Layout

```
backend/    FastAPI server + pure rules engine (german_whist package) + pytest
frontend/   React + Vite client
shared/     hand-maintained TS mirror of the Pydantic wire contracts
Dockerfile  multi-stage: builds the frontend, serves it from the FastAPI process
railway.toml Railway deploy config
```

The **rules engine** (`backend/src/german_whist/{cards,state,rules}.py`) is pure — no
FastAPI, no I/O — and is the single source of truth. The room/networking layer wraps it
without duplicating rule logic.

## Local development

Run the two sides in separate terminals. The Vite dev server proxies `/api` and `/ws` to
the backend, so you only ever open `http://localhost:5173`.

**Backend** (terminal 1):

```bash
cd backend
uv sync --extra dev
uv run uvicorn german_whist.server:app --reload   # http://localhost:8000
```

**Frontend** (terminal 2):

```bash
cd frontend
npm install
npm run dev                                        # http://localhost:5173
```

Open `http://localhost:5173`, create a room, and share the `/r/<CODE>` link with the
second player (or open it in a second browser profile).

## Tests

```bash
cd backend
uv run pytest
```

- `tests/test_rules.py` — pure-engine unit tests: the legal-play house rule (including
  trump-instead-of-follow and forced-trump), trick-winner with trump interactions, the
  phase 1 → phase 2 transition (incl. the no-flip final trick), phase-2 scoring, and
  dealer alternation across games.
- `tests/test_integration.py` — drives two WebSocket clients through the real server and
  asserts that **hidden information never leaks** and that an **illegal move is rejected**
  with a structured error and no state change.

### Manual two-client check

1. Start both servers (above).
2. Browser profile A: create a best-of-3 room, note the link.
3. Browser profile B: open the link, enter a name, both click **Ready**.
4. Play. To exercise reconnect, close profile B mid-game — profile A shows an
   "opponent disconnected" banner — then reopen the same link within the grace period
   (default 2 min); B is restored to its seat with full state.
5. A third visitor opening the link sees a **room full** screen.

## Diagnostics

- Every state-changing event (card played, trick resolved, game ended, connect/disconnect)
  is logged via the standard `logging` module with the room id and a per-room monotonic
  sequence number — the primary tool for debugging rule bugs after the fact.
- Clients recover from desync (or reconnect) by requesting a full snapshot and re-rendering.
- Rooms with no connected players past the grace period are garbage-collected from memory.

## State storage & scaling

Room/game state is in-memory behind a `RoomStore` interface (`InMemoryRoomStore`). This is
sufficient for a single-instance deployment. To scale to multiple instances later, provide
a Redis-backed `RoomStore` and pin WebSocket sessions — no rewrite of callers required.
The `railway.toml` keeps a single always-on instance (`numReplicas = 1`), which the
in-memory model requires.

## Deploy (Railway)

The `Dockerfile` (repo root) builds the frontend and serves it as static files from the
same FastAPI process that hosts the API and WebSocket — one container, one port. Railway
injects a `$PORT` the process binds to; locally it defaults to 8000.

```bash
# one-time: install the Railway CLI and authenticate
npm i -g @railway/cli
railway login

# from the repo root: create/link a project, then deploy
railway init
railway up
```

Notes:

- `railway.toml` sets `numReplicas = 1`. The single process holds in-memory match state,
  so do **not** enable horizontal scaling or app-sleeping in the Railway dashboard —
  either would drop live rooms mid-game.
- The same image runs anywhere that supports a persistent process + WebSockets:
  `docker build -t german-whist . && docker run -p 8000:8000 german-whist`.
