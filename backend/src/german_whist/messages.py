"""WebSocket message schemas (Pydantic) and the per-seat redacted view.

These types are the wire contract. They are mirrored by hand in ``shared/messages.ts``
on the frontend — keep the two in sync (see ``shared/README.md``).

The single most important type here is :class:`PlayerView`: it is the ONLY game payload
ever sent to a client, and it is built per-seat so a player never receives the
opponent's hand or the face-down stock contents.
"""

from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field

from .cards import Card, Suit
from .rules import is_game_over, target_wins
from .state import GameState, MatchState, Seat


# --------------------------------------------------------------------- card wire

def card_to_str(card: Card) -> str:
    return card.code()


# ------------------------------------------------------- client -> server messages


class PlayCardMsg(BaseModel):
    type: Literal["play_card"] = "play_card"
    card: str  # compact code, e.g. "AS"


class RequestSnapshotMsg(BaseModel):
    type: Literal["request_snapshot"] = "request_snapshot"


class ReadyMsg(BaseModel):
    type: Literal["ready"] = "ready"


class NextGameMsg(BaseModel):
    """Acknowledge a finished game and deal the next one in the match."""

    type: Literal["next_game"] = "next_game"


ClientMessage = Annotated[
    Union[PlayCardMsg, RequestSnapshotMsg, ReadyMsg, NextGameMsg],
    Field(discriminator="type"),
]


class ClientEnvelope(BaseModel):
    """Validation entry point for anything arriving from a client."""

    message: ClientMessage = Field(discriminator="type")


# ------------------------------------------------------- server -> client messages


class PlayerSummary(BaseModel):
    seat: Seat
    name: str
    connected: bool


class TrickCard(BaseModel):
    seat: Seat
    card: str


class LastTrick(BaseModel):
    """The just-resolved trick. Both cards were played openly, so this is public."""

    cards: list[TrickCard]  # exactly 2, leader first
    winner: Seat


class PlayerView(BaseModel):
    """Everything one specific seat is allowed to see. Hidden info is omitted here."""

    type: Literal["snapshot"] = "snapshot"

    # Identity / seating
    you: Seat
    players: list[PlayerSummary]

    # Match-level
    best_of: int
    games_won: dict[str, int]  # seat -> games won (str keys for JSON)
    match_over: bool
    match_winner: Seat | None

    # Current game
    phase: int
    trump: Suit
    dealer: Seat
    leader: Seat
    to_play: Seat
    your_hand: list[str]  # only YOUR cards
    opponent_card_count: int  # count only — never the cards
    face_up: str | None  # visible phase-1 stock card
    stock_count: int  # face-down cards remaining
    current_trick: list[TrickCard]
    last_trick: LastTrick | None  # the trick just resolved, for replaying the outcome
    phase2_won: dict[str, int]  # seat -> phase-2 tricks won this game
    game_over: bool
    game_winner: Seat | None

    # Legal moves for the receiving seat, for client affordance (server stays
    # authoritative — this is a hint, not a trust boundary).
    your_legal_moves: list[str]


class ErrorMsg(BaseModel):
    type: Literal["error"] = "error"
    code: str
    message: str


class OpponentConnectionMsg(BaseModel):
    type: Literal["opponent_connection"] = "opponent_connection"
    connected: bool


class RoomFullMsg(BaseModel):
    type: Literal["room_full"] = "room_full"


class MatchOverMsg(BaseModel):
    type: Literal["match_over"] = "match_over"
    winner: Seat
    games_won: dict[str, int]


class RoomAbandonedMsg(BaseModel):
    type: Literal["room_abandoned"] = "room_abandoned"
    reason: str


# ------------------------------------------------------------------ view builder


def build_player_view(
    match: MatchState,
    seat: Seat,
    names: dict[Seat, str],
    connected: dict[Seat, bool],
) -> PlayerView:
    """Construct the redacted view for ``seat`` from authoritative match state."""
    from .rules import legal_moves  # local import avoids a cycle at module load

    g: GameState = match.game
    opp = 1 - seat
    game_over = is_game_over(g)
    winner = None
    if game_over:
        winner = 0 if g.phase2_won[0] > g.phase2_won[1] else 1

    # Legal moves only matter when it is this seat's turn and the game is live.
    legal: list[str] = []
    if not game_over and g.to_play == seat:
        legal = [c.code() for c in legal_moves(g, seat)]

    return PlayerView(
        you=seat,
        players=[
            PlayerSummary(seat=s, name=names.get(s, f"Player {s + 1}"),
                          connected=connected.get(s, False))
            for s in (0, 1)
        ],
        best_of=match.best_of,
        games_won={str(s): match.games_won[s] for s in (0, 1)},
        match_over=match.match_over,
        match_winner=match.match_winner,
        phase=g.phase,
        trump=g.trump,
        dealer=g.dealer,
        leader=g.leader,
        to_play=g.to_play,
        your_hand=[c.code() for c in g.hands[seat]],
        opponent_card_count=len(g.hands[opp]),
        face_up=g.face_up.code() if g.face_up else None,
        stock_count=len(g.stock),
        current_trick=[TrickCard(seat=s, card=c.code()) for s, c in g.current_trick],
        last_trick=(
            LastTrick(
                cards=[TrickCard(seat=s, card=c.code()) for s, c in g.last_trick],
                winner=g.last_trick_winner,
            )
            if g.last_trick and g.last_trick_winner is not None
            else None
        ),
        phase2_won={str(s): g.phase2_won[s] for s in (0, 1)},
        game_over=game_over,
        game_winner=winner,
        your_legal_moves=legal,
    )
