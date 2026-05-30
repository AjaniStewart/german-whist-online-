# Shared message contracts

`messages.ts` is a **hand-maintained** TypeScript mirror of the Pydantic models in
`backend/src/german_whist/messages.py`. The two must be kept in sync by convention.

Why hand-maintained: the wire surface is small (a handful of message types), so manual
mirroring is simpler than wiring a JSON-Schema → TS codegen step into the build, and it
keeps the frontend build dependency-free of the Python toolchain.

When you change a Pydantic model:

1. Update `messages.py` (the source of truth — the server is authoritative).
2. Update the matching interface in `messages.ts`.
3. Field names and the `type` discriminator literals must match exactly.

Redaction lives on the server (`build_player_view`); the TS `PlayerView` only ever
describes the redacted, per-seat payload — there is deliberately no field for the
opponent's hand or the face-down stock contents.
