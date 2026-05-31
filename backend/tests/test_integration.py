"""Two-WebSocket-client integration test driving the server through real exchanges.

Covers the two contractual guarantees that unit tests can't: hidden information never
leaks to the opponent, and illegal moves are rejected with a structured error and leave
state unchanged.
"""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from german_whist.cards import Suit, build_deck
from german_whist import server


def read_until(ws, type_: str, limit: int = 30) -> dict:
    """Read messages until one of ``type_`` arrives (discarding earlier ones)."""
    return read_until_pred(ws, lambda m: m.get("type") == type_, limit, type_)


def read_until_pred(ws, pred, limit: int = 30, what: str = "matching") -> dict:
    """Read messages until ``pred`` is satisfied (discarding earlier ones)."""
    for _ in range(limit):
        msg = ws.receive_json()
        if pred(msg):
            return msg
    raise AssertionError(f"did not receive a {what} message within {limit} reads")


def diamond_codes() -> list[str]:
    return [c.code() for c in build_deck() if c.suit == Suit.DIAMONDS]


def setup_two_player_game(client: TestClient):
    """Create + join a best-of-1 room with a deterministic (ordered) deck."""
    server.store._deck_factory = build_deck  # ordered: seat0=clubs, seat1=diamonds, trump=H
    created = client.post("/api/rooms", json={"name": "Alice", "best_of": 1}).json()
    code, t0 = created["code"], created["token"]
    joined = client.post(f"/api/rooms/{code}/join", json={"name": "Bob"}).json()
    t1 = joined["token"]
    return code, t0, t1


def test_room_full_for_third_visitor():
    with TestClient(server.app) as client:
        code, _t0, _t1 = setup_two_player_game(client)
        resp = client.post(f"/api/rooms/{code}/join", json={"name": "Carol"})
        assert resp.status_code == 409
        # And a websocket without a valid token is told the room is full.
        with client.websocket_connect(f"/ws/{code}?token=bogus") as ws:
            assert ws.receive_json()["type"] == "room_full"


def test_hidden_information_never_leaks_and_illegal_move_rejected():
    with TestClient(server.app) as client:
        code, t0, t1 = setup_two_player_game(client)

        with client.websocket_connect(f"/ws/{code}?token={t0}") as ws0, \
             client.websocket_connect(f"/ws/{code}?token={t1}") as ws1:

            # Both seated -> ready up -> match starts.
            ws0.send_json({"type": "ready"})
            ws1.send_json({"type": "ready"})

            view0 = read_until(ws0, "snapshot")
            view1 = read_until(ws1, "snapshot")

            # --- Redaction: each player sees only their own hand. ---
            assert all(c.endswith("C") for c in view0["your_hand"])  # Alice holds clubs
            assert all(c.endswith("D") for c in view1["your_hand"])  # Bob holds diamonds
            assert view0["opponent_card_count"] == 13
            assert "opponent_hand" not in view0  # no such field exists at all

            # Alice's snapshot must not contain ANY of Bob's diamonds (none are public yet).
            blob0 = json.dumps(view0)
            for d in diamond_codes():
                assert d not in blob0, f"leaked opponent card {d} to Alice"

            # --- Illegal move: non-dealer (seat 1 / Bob) leads first, so Alice can't play. ---
            assert view0["to_play"] == 1
            alice_card = view0["your_hand"][0]
            ws0.send_json({"type": "play_card", "card": alice_card})
            err = read_until(ws0, "error")
            assert err["code"] == "not_your_turn"

            # State unchanged: request a fresh snapshot and confirm nothing moved.
            ws0.send_json({"type": "request_snapshot"})
            after = read_until(ws0, "snapshot")
            assert after["to_play"] == 1
            assert after["current_trick"] == []
            assert len(after["your_hand"]) == 13

            # --- A legal lead by Bob is accepted and broadcast to both. ---
            bob_card = view1["your_hand"][0]
            ws1.send_json({"type": "play_card", "card": bob_card})
            after0 = read_until_pred(
                ws0,
                lambda m: m.get("type") == "snapshot" and m["current_trick"],
                what="snapshot-with-trick",
            )
            assert {"seat": 1, "card": bob_card} in after0["current_trick"]
            assert after0["to_play"] == 0  # now Alice responds

            # --- Completing the trick exposes a redaction-safe last_trick. ---
            alice_resp = view0["your_hand"][0]  # Alice is void, any card is legal
            ws0.send_json({"type": "play_card", "card": alice_resp})
            resolved = read_until_pred(
                ws0,
                lambda m: m.get("type") == "snapshot" and m["last_trick"],
                what="snapshot-with-last-trick",
            )
            lt = resolved["last_trick"]
            assert {"seat": 1, "card": bob_card} in lt["cards"]
            assert {"seat": 0, "card": alice_resp} in lt["cards"]
            assert len(lt["cards"]) == 2
            assert lt["winner"] == 1  # a diamond lead beats an off-suit club discard
            assert resolved["current_trick"] == []  # trick cleared after resolution
            # Still no leak: only the one diamond Bob actually played is now public.
            blob = json.dumps(resolved)
            leaked = [d for d in diamond_codes() if d != bob_card and d in blob]
            assert leaked == [], f"leaked unseen opponent cards {leaked}"
