"""Game and match state containers.

Plain dataclasses (no I/O). The rules engine treats these copy-on-write: every
state-advancing function deep-copies before mutating and returns the new state, so a
caller's input is never modified — and an illegal move leaves state untouched because
validation happens before any copy/mutation.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .cards import Card, Suit

Seat = int  # 0 or 1


def other_seat(seat: Seat) -> Seat:
    return 1 - seat


@dataclass
class GameState:
    """State of a single game (one full deal: 13 phase-1 + 13 phase-2 tricks)."""

    trump: Suit
    dealer: Seat
    hands: dict[Seat, list[Card]]
    stock: list[Card]  # face-down cards beneath the face-up card; stock[0] is the top
    face_up: Card | None  # the visible top card during phase 1; None once exhausted
    leader: Seat  # who leads the current trick
    to_play: Seat  # whose turn it is to play
    phase: int = 1  # 1 or 2
    current_trick: list[tuple[Seat, Card]] = field(default_factory=list)
    phase2_won: dict[Seat, int] = field(default_factory=lambda: {0: 0, 1: 0})
    # The just-resolved trick (both cards, leader first) and its winner. Set when a
    # trick completes, cleared on the next (incomplete) play. Lets a client replay the
    # resolution the atomic engine would otherwise never expose. Both cards are public.
    last_trick: list[tuple[Seat, Card]] = field(default_factory=list)
    last_trick_winner: Seat | None = None

    def opponent_of(self, seat: Seat) -> Seat:
        return other_seat(seat)


@dataclass
class MatchState:
    """State of a best-of-N match between the same two seats."""

    best_of: int
    dealer: Seat  # dealer of the current game; alternates each game
    game: GameState
    games_won: dict[Seat, int] = field(default_factory=lambda: {0: 0, 1: 0})
    match_over: bool = False
    match_winner: Seat | None = None
