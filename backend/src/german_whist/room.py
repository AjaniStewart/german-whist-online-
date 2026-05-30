"""Room and connection layer. Wraps the pure rules engine; never duplicates rule logic.

Holds authoritative match state, the two seats, their session tokens, and live
WebSocket connections. Handles reconnect-with-grace and per-seat redacted broadcasts.
State lives in memory behind the :class:`RoomStore` protocol so Redis can be swapped in
later without touching callers.
"""

from __future__ import annotations

import random
import secrets
import string
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from .cards import build_deck, card_from_code
from .logging_conf import RoomLogger
from .messages import (
    ErrorMsg,
    MatchOverMsg,
    OpponentConnectionMsg,
    RoomAbandonedMsg,
    build_player_view,
)
from .rules import (
    IllegalMove,
    is_game_over,
    new_match,
    record_game_end,
    start_next_game,
)
from .state import MatchState, Seat

GRACE_SECONDS_DEFAULT = 120.0  # seat held this long after a disconnect


def _now() -> float:
    return time.monotonic()


def shuffled_deck() -> list:
    deck = build_deck()
    random.shuffle(deck)
    return deck


@dataclass
class SeatInfo:
    name: str
    token: str
    connected: bool = False
    ws: Any | None = None  # starlette WebSocket, kept loosely typed
    disconnected_at: float | None = None


@dataclass
class Room:
    code: str
    best_of: int
    grace_seconds: float = GRACE_SECONDS_DEFAULT
    seats: dict[Seat, SeatInfo] = field(default_factory=dict)
    ready: dict[Seat, bool] = field(default_factory=lambda: {0: False, 1: False})
    match: MatchState | None = None
    abandoned: bool = False
    deck_factory: Any = shuffled_deck  # injectable for deterministic tests
    logger: RoomLogger | None = None
    empty_since: float | None = None

    def __post_init__(self) -> None:
        if self.logger is None:
            self.logger = RoomLogger(self.code)

    # ------------------------------------------------------------------ seating

    def is_full(self) -> bool:
        return len(self.seats) >= 2

    def both_seated(self) -> bool:
        return len(self.seats) == 2

    def seat_for_token(self, token: str | None) -> Seat | None:
        if not token:
            return None
        for seat, info in self.seats.items():
            if info.token == token:
                return seat
        return None

    def add_seat(self, name: str) -> tuple[Seat, str]:
        """Seat a new player. Raises if the room is already full."""
        if self.is_full():
            raise ValueError("room is full")
        seat: Seat = 0 if 0 not in self.seats else 1
        token = secrets.token_urlsafe(16)
        self.seats[seat] = SeatInfo(name=name, token=token)
        self.logger.event("player_seated", seat=seat, name=name)
        return seat, token

    def names(self) -> dict[Seat, str]:
        return {s: info.name for s, info in self.seats.items()}

    def connected_map(self) -> dict[Seat, bool]:
        return {s: self.seats[s].connected if s in self.seats else False for s in (0, 1)}

    def any_connected(self) -> bool:
        return any(info.connected for info in self.seats.values())

    # ------------------------------------------------------------- match control

    def mark_ready(self, seat: Seat) -> None:
        self.ready[seat] = True

    def can_start(self) -> bool:
        return (
            self.match is None
            and self.both_seated()
            and self.ready.get(0)
            and self.ready.get(1)
        )

    def start_match(self) -> None:
        self.match = new_match(self.best_of, self.deck_factory(), first_dealer=0)
        self.logger.event("match_started", best_of=self.best_of)

    def play(self, seat: Seat, card_code: str) -> None:
        """Apply a card play to the authoritative state. Raises IllegalMove on reject.

        Imports happen lazily so the rules engine stays the single source of truth.
        """
        from .rules import play_card

        if self.match is None or self.match.match_over:
            raise IllegalMove("no_active_game", "there is no active game")
        card = card_from_code(card_code)
        seq = self.logger.event("play_attempt", seat=seat, card=card_code)
        new_game_state = play_card(self.match.game, seat, card)
        self.match.game = new_game_state
        self.logger.event(
            "card_played", seat=seat, card=card_code, ref=seq, phase=new_game_state.phase
        )
        if is_game_over(new_game_state):
            winner = 0 if new_game_state.phase2_won[0] > new_game_state.phase2_won[1] else 1
            self.match = record_game_end(self.match)
            self.logger.event(
                "game_ended",
                winner=winner,
                games_won=dict(self.match.games_won),
                match_over=self.match.match_over,
            )

    def next_game(self) -> None:
        """Deal the next game of the match. No-op if the game isn't over / match over."""
        if self.match is None or self.match.match_over:
            return
        if not is_game_over(self.match.game):
            return
        self.match = start_next_game(self.match, self.deck_factory())
        self.logger.event("next_game_dealt", dealer=self.match.dealer)


class RoomStore(Protocol):
    """Storage interface for rooms. In-memory now; Redis-backed later, same surface."""

    def create(self, name: str, best_of: int, grace_seconds: float = ...) -> tuple[Room, Seat, str]: ...
    def get(self, code: str) -> Room | None: ...
    def delete(self, code: str) -> None: ...
    def all(self) -> list[Room]: ...


_CODE_ALPHABET = string.ascii_uppercase + string.digits


class InMemoryRoomStore:
    def __init__(self, deck_factory: Any = shuffled_deck) -> None:
        self._rooms: dict[str, Room] = {}
        self._deck_factory = deck_factory

    def _new_code(self) -> str:
        while True:
            code = "".join(random.choice(_CODE_ALPHABET) for _ in range(6))
            if code not in self._rooms:
                return code

    def create(
        self, name: str, best_of: int, grace_seconds: float = GRACE_SECONDS_DEFAULT
    ) -> tuple[Room, Seat, str]:
        code = self._new_code()
        room = Room(
            code=code,
            best_of=best_of,
            grace_seconds=grace_seconds,
            deck_factory=self._deck_factory,
        )
        seat, token = room.add_seat(name)
        self._rooms[code] = room
        return room, seat, token

    def get(self, code: str) -> Room | None:
        return self._rooms.get(code)

    def delete(self, code: str) -> None:
        self._rooms.pop(code, None)

    def all(self) -> list[Room]:
        return list(self._rooms.values())
