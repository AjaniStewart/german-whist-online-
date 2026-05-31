"""Pure German Whist rules engine.

No FastAPI, no networking, no I/O. Everything here is unit-testable in isolation.
State-advancing functions are copy-on-write: they deep-copy their input, mutate the
copy, and return it. Illegal moves raise ``IllegalMove`` *before* any mutation.
"""

from __future__ import annotations

import copy
import math

from .cards import Card, Suit
from .state import GameState, MatchState, Seat, other_seat

HAND_SIZE = 13


class IllegalMove(Exception):
    """Raised when a seat attempts a move the rules forbid. Carries a stable code."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


# --------------------------------------------------------------------------- deal


def new_game(dealer: Seat, deck: list[Card]) -> GameState:
    """Start a fresh game from a pre-built 52-card ``deck`` (already shuffled by caller).

    Deals 13 cards to each seat, flips the next card to fix the trump suit, and leaves
    the remaining 25 as the face-down stock. The **non-dealer leads** the first trick.
    """
    if len(deck) != 52:
        raise ValueError(f"deck must have 52 cards, got {len(deck)}")
    if dealer not in (0, 1):
        raise ValueError(f"dealer must be 0 or 1, got {dealer}")

    hands = {
        0: sorted(deck[0:13]),
        1: sorted(deck[13:26]),
    }
    face_up = deck[26]
    stock = list(deck[27:52])  # 25 face-down cards
    leader = other_seat(dealer)  # non-dealer leads first

    return GameState(
        trump=face_up.suit,
        dealer=dealer,
        hands=hands,
        stock=stock,
        face_up=face_up,
        leader=leader,
        to_play=leader,
        phase=1,
        current_trick=[],
        phase2_won={0: 0, 1: 0},
    )


# ---------------------------------------------------------------------- legality


def legal_moves(state: GameState, seat: Seat) -> list[Card]:
    """Return the cards ``seat`` may legally play right now.

    House rule: responding to a led card, a player may play the led suit **or any
    trump**, regardless of holdings. They may only play an off-suit non-trump when they
    hold *neither* the led suit nor any trump. Leading (empty trick) → anything goes.
    """
    hand = state.hands[seat]
    if not state.current_trick:
        return list(hand)

    led_suit = state.current_trick[0][1].suit
    trump = state.trump

    led_cards = [c for c in hand if c.suit == led_suit]
    trump_cards = [c for c in hand if c.suit == trump]

    if led_cards:
        # May follow suit OR trump. (When led suit IS trump, both sets coincide.)
        allowed = {*led_cards, *trump_cards}
        return [c for c in hand if c in allowed]
    if trump_cards:
        # Void in led suit but holding trump → must trump.
        return trump_cards
    # Void in both → free discard, anything is legal.
    return list(hand)


def is_legal(state: GameState, seat: Seat, card: Card) -> bool:
    return card in legal_moves(state, seat)


# ------------------------------------------------------------------- trick winner


def trick_winner(
    led_suit: Suit, trump: Suit, plays: list[tuple[Seat, Card]]
) -> Seat:
    """Determine which seat wins a completed two-card trick.

    Highest trump wins; absent any trump, the highest card of the led suit wins. An
    off-suit non-trump card cannot win.
    """

    def strength(card: Card) -> tuple[int, int]:
        # (tier, rank): trump tier 2, led-suit tier 1, anything else tier 0.
        if card.suit == trump:
            return (2, card.rank)
        if card.suit == led_suit:
            return (1, card.rank)
        return (0, card.rank)

    winner_seat, _ = max(plays, key=lambda sc: strength(sc[1]))
    return winner_seat


# --------------------------------------------------------------------- play card


def play_card(state: GameState, seat: Seat, card: Card) -> GameState:
    """Apply ``seat`` playing ``card``. Returns a new state; never mutates the input.

    Raises ``IllegalMove`` (before any mutation) if it is not the seat's turn, the seat
    does not hold the card, or the card is not a legal response.
    """
    if state.phase not in (1, 2):
        raise IllegalMove("game_over", "the game is already over")
    if seat != state.to_play:
        raise IllegalMove("not_your_turn", "it is not your turn")
    if card not in state.hands[seat]:
        raise IllegalMove("not_in_hand", "you do not hold that card")
    if not is_legal(state, seat, card):
        raise IllegalMove(
            "illegal_play",
            "you must follow the led suit or play a trump",
        )

    s = copy.deepcopy(state)
    s.hands[seat].remove(card)
    s.current_trick.append((seat, card))

    if len(s.current_trick) < 2:
        # No resolution this play — don't let a stale completed trick linger.
        s.last_trick = []
        s.last_trick_winner = None
        s.to_play = other_seat(seat)
        return s

    # Trick complete — resolve.
    led_suit = s.current_trick[0][1].suit
    winner = trick_winner(led_suit, s.trump, s.current_trick)
    loser = other_seat(winner)
    # Record the resolved trick (public info) before clearing, so clients can replay it.
    s.last_trick = list(s.current_trick)
    s.last_trick_winner = winner

    if s.phase == 1:
        # Winner takes the face-up card; loser takes the next face-down card; flip next.
        if s.face_up is not None:
            s.hands[winner].append(s.face_up)
        if s.stock:
            s.hands[loser].append(s.stock.pop(0))
        s.face_up = s.stock.pop(0) if s.stock else None
        s.hands[winner].sort()
        s.hands[loser].sort()
        # Phase 1 ends the moment the stock (and the face-up card) is exhausted.
        if s.face_up is None and not s.stock:
            s.phase = 2
    else:
        s.phase2_won[winner] += 1

    s.current_trick = []
    s.leader = winner
    s.to_play = winner
    return s


# --------------------------------------------------------------- game/match status


def is_game_over(state: GameState) -> bool:
    """A game is over once all 13 phase-2 tricks are played (both hands empty)."""
    return state.phase == 2 and not state.hands[0] and not state.hands[1]


def game_winner(state: GameState) -> Seat:
    """Seat that won more phase-2 tricks. Ties are impossible (13 is odd)."""
    if not is_game_over(state):
        raise ValueError("game is not over")
    return 0 if state.phase2_won[0] > state.phase2_won[1] else 1


def target_wins(best_of: int) -> int:
    """Games needed to clinch a best-of-N match: ceil(N/2)."""
    return math.ceil(best_of / 2)


def new_match(best_of: int, deck: list[Card], first_dealer: Seat = 0) -> MatchState:
    """Begin a best-of-N match. The room creator (seat 0) deals the first game."""
    if best_of < 1:
        raise ValueError("best_of must be >= 1")
    return MatchState(
        best_of=best_of,
        dealer=first_dealer,
        game=new_game(first_dealer, deck),
        games_won={0: 0, 1: 0},
        match_over=False,
        match_winner=None,
    )


def record_game_end(match: MatchState) -> MatchState:
    """Tally the just-finished game into the match; mark match over if clinched.

    Returns a new match state; does not start the next game (call ``start_next_game``).
    """
    if not is_game_over(match.game):
        raise ValueError("current game is not over")

    m = copy.deepcopy(match)
    winner = game_winner(m.game)
    m.games_won[winner] += 1
    if m.games_won[winner] >= target_wins(m.best_of):
        m.match_over = True
        m.match_winner = winner
    return m


def start_next_game(match: MatchState, deck: list[Card]) -> MatchState:
    """Deal the next game with the dealer **alternated**. Errors if the match is over."""
    if match.match_over:
        raise ValueError("match is over")

    m = copy.deepcopy(match)
    m.dealer = other_seat(m.dealer)  # alternate dealer each game
    m.game = new_game(m.dealer, deck)
    return m
