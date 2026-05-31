"""Unit tests for the pure rules engine — the core correctness deliverable."""

from __future__ import annotations

import pytest

from german_whist.cards import Card, Suit, build_deck, card_from_code
from german_whist.rules import (
    IllegalMove,
    game_winner,
    is_game_over,
    is_legal,
    legal_moves,
    new_game,
    new_match,
    play_card,
    record_game_end,
    start_next_game,
    target_wins,
    trick_winner,
)
from german_whist.state import GameState

C, D, H, S = Suit.CLUBS, Suit.DIAMONDS, Suit.HEARTS, Suit.SPADES


def card(code: str) -> Card:
    return card_from_code(code)


def make_state(
    *,
    trump: Suit,
    hands: dict[int, list[Card]],
    led: Card | None = None,
    leader: int = 0,
    to_play: int | None = None,
    phase: int = 1,
    stock: list[Card] | None = None,
    face_up: Card | None = None,
) -> GameState:
    """Build a GameState directly for targeted legality/winner tests."""
    current_trick = []
    if led is not None:
        current_trick = [(leader, led)]
    return GameState(
        trump=trump,
        dealer=1,
        hands=hands,
        stock=stock if stock is not None else [],
        face_up=face_up,
        leader=leader,
        to_play=to_play if to_play is not None else (1 - leader if led else leader),
        phase=phase,
        current_trick=current_trick,
        phase2_won={0: 0, 1: 0},
    )


# ---------------------------------------------------------------- legal-play rule


def test_holds_led_suit_may_follow_or_trump():
    # Hearts led, trump = spades. Responder holds hearts AND spades.
    state = make_state(
        trump=S,
        hands={0: [card("AH")], 1: [card("KH"), card("2S"), card("7C")]},
        led=card("AH"),
        leader=0,
    )
    legal = set(legal_moves(state, 1))
    # May follow with the heart OR trump with the spade — but NOT discard the club.
    assert legal == {card("KH"), card("2S")}
    assert is_legal(state, 1, card("2S"))  # trump-instead-of-follow is legal
    assert is_legal(state, 1, card("KH"))  # following is legal
    assert not is_legal(state, 1, card("7C"))  # discarding while holding led is illegal


def test_void_in_led_must_trump():
    # Hearts led, trump = spades. Responder has no hearts but holds spades.
    state = make_state(
        trump=S,
        hands={0: [card("AH")], 1: [card("2S"), card("9S"), card("7C"), card("KD")]},
        led=card("AH"),
        leader=0,
    )
    legal = set(legal_moves(state, 1))
    assert legal == {card("2S"), card("9S")}  # must play a trump
    assert not is_legal(state, 1, card("7C"))
    assert not is_legal(state, 1, card("KD"))


def test_void_in_both_anything_legal():
    # Hearts led, trump = spades. Responder has neither hearts nor spades.
    hand = [card("7C"), card("KD"), card("2C")]
    state = make_state(
        trump=S,
        hands={0: [card("AH")], 1: list(hand)},
        led=card("AH"),
        leader=0,
    )
    assert set(legal_moves(state, 1)) == set(hand)


def test_discard_while_holding_led_is_rejected_by_play_card():
    state = make_state(
        trump=S,
        hands={0: [card("AH")], 1: [card("KH"), card("7C")]},
        led=card("AH"),
        leader=0,
        to_play=1,
    )
    before = state
    with pytest.raises(IllegalMove) as exc:
        play_card(state, 1, card("7C"))
    assert exc.value.code == "illegal_play"
    # State untouched after rejection.
    assert before.hands[1] == [card("KH"), card("7C")]
    assert before.current_trick == [(0, card("AH"))]


def test_trump_led_reduces_to_follow_suit():
    # Trump (spades) led — must follow spades if able; cannot play off-suit.
    state = make_state(
        trump=S,
        hands={0: [card("AS")], 1: [card("2S"), card("KH"), card("7C")]},
        led=card("AS"),
        leader=0,
    )
    assert set(legal_moves(state, 1)) == {card("2S")}


def test_leader_may_play_anything():
    state = make_state(
        trump=S,
        hands={0: [card("AH"), card("2C"), card("9S")], 1: [card("KH")]},
        led=None,
        leader=0,
        to_play=0,
    )
    assert set(legal_moves(state, 0)) == {card("AH"), card("2C"), card("9S")}


# ------------------------------------------------------------------ trick winner


def test_highest_led_suit_wins_no_trump():
    plays = [(0, card("9H")), (1, card("KH"))]
    assert trick_winner(H, S, plays) == 1


def test_trump_beats_higher_led_card():
    # Ace of hearts led, opponent trumps with the 2 of spades — trump wins.
    plays = [(0, card("AH")), (1, card("2S"))]
    assert trick_winner(H, S, plays) == 1


def test_higher_trump_wins():
    plays = [(0, card("2S")), (1, card("9S"))]
    assert trick_winner(S, S, plays) == 1


def test_off_suit_discard_cannot_win():
    # Hearts led, no trump in play; a club discard cannot beat the led heart.
    plays = [(0, card("3H")), (1, card("AC"))]
    assert trick_winner(H, S, plays) == 0


def test_leader_wins_when_responder_discards_lower_tier():
    plays = [(0, card("5D")), (1, card("KC"))]
    assert trick_winner(D, S, plays) == 0


# ------------------------------------------------- phase 1 → phase 2 transition


def ordered_deck() -> list[Card]:
    return build_deck()


def play_full_trick(state: GameState, lead: Card, follow: Card) -> GameState:
    leader = state.to_play
    state = play_card(state, leader, lead)
    state = play_card(state, 1 - leader, follow)
    return state


def test_phase1_runs_13_tricks_then_transitions_with_no_final_flip():
    state = new_game(dealer=0, deck=build_deck())
    assert state.phase == 1
    assert state.face_up is not None
    assert len(state.stock) == 25
    assert len(state.hands[0]) == 13 and len(state.hands[1]) == 13

    tricks = 0
    # Drive phase 1: each player just plays a legal card (first legal move).
    while state.phase == 1:
        leader = state.to_play
        lead = legal_moves(state, leader)[0]
        state = play_card(state, leader, lead)
        follower = state.to_play
        resp = legal_moves(state, follower)[0]
        state = play_card(state, follower, resp)
        tricks += 1
        assert tricks <= 13

    assert tricks == 13
    assert state.phase == 2
    # Stock fully exhausted, no face-up card remains, hands replenished to 13.
    assert state.stock == []
    assert state.face_up is None
    assert len(state.hands[0]) == 13 and len(state.hands[1]) == 13
    # Phase-1 tricks do not score.
    assert state.phase2_won == {0: 0, 1: 0}


def test_full_game_scores_13_phase2_tricks_and_has_a_winner():
    state = new_game(dealer=0, deck=build_deck())
    while not is_game_over(state):
        leader = state.to_play
        state = play_card(state, leader, legal_moves(state, leader)[0])
        follower = state.to_play
        state = play_card(state, follower, legal_moves(state, follower)[0])

    assert is_game_over(state)
    assert state.hands[0] == [] and state.hands[1] == []
    assert state.phase2_won[0] + state.phase2_won[1] == 13
    winner = game_winner(state)
    assert winner in (0, 1)
    assert state.phase2_won[winner] > state.phase2_won[1 - winner]


# ------------------------------------------------------- last-trick exposure

def test_last_trick_recorded_on_resolution_and_cleared_on_next_play():
    # Hearts led, trump spades. Leader's Ace beats the follower's King, so seat 0 wins.
    # Stock has cards so the phase-1 draw resolves cleanly.
    state = make_state(
        trump=S,
        hands={0: [card("AH")], 1: [card("KH")]},
        led=card("AH"),
        leader=0,
        to_play=1,
        stock=[card("2C"), card("3C")],
        face_up=card("9D"),
    )
    # Before completion the led card sits in current_trick; no resolution yet.
    assert state.last_trick == []
    assert state.last_trick_winner is None

    resolved = play_card(state, 1, card("KH"))
    assert resolved.last_trick == [(0, card("AH")), (1, card("KH"))]
    assert resolved.last_trick_winner == 0
    assert resolved.current_trick == []  # trick cleared atomically
    # Winner took the face-up card, loser drew the next stock card.
    assert card("9D") in resolved.hands[0]
    assert card("2C") in resolved.hands[1]

    # The winner now leads; an incomplete play clears the stale last_trick.
    after_lead = play_card(resolved, 0, resolved.hands[0][0])
    assert after_lead.last_trick == []
    assert after_lead.last_trick_winner is None
    assert len(after_lead.current_trick) == 1


# ----------------------------------------------------- dealer alternation / match


def test_non_dealer_leads_first_trick():
    s0 = new_game(dealer=0, deck=build_deck())
    assert s0.leader == 1 and s0.to_play == 1
    s1 = new_game(dealer=1, deck=build_deck())
    assert s1.leader == 0 and s1.to_play == 0


def test_target_wins():
    assert target_wins(1) == 1
    assert target_wins(3) == 2
    assert target_wins(5) == 3
    assert target_wins(7) == 4


def test_dealer_alternates_across_games():
    match = new_match(best_of=3, deck=build_deck(), first_dealer=0)
    assert match.dealer == 0
    assert match.game.leader == 1  # non-dealer leads

    match2 = start_next_game(match, build_deck())
    assert match2.dealer == 1
    assert match2.game.leader == 0

    match3 = start_next_game(match2, build_deck())
    assert match3.dealer == 0


def finish_game_with_winner(state: GameState) -> GameState:
    while not is_game_over(state):
        leader = state.to_play
        state = play_card(state, leader, legal_moves(state, leader)[0])
        follower = state.to_play
        state = play_card(state, follower, legal_moves(state, follower)[0])
    return state


def test_match_records_wins_and_ends_when_clinched():
    match = new_match(best_of=3, deck=build_deck(), first_dealer=0)
    seen_winners = []
    for _ in range(3):
        match.game = finish_game_with_winner(match.game)
        match = record_game_end(match)
        seen_winners.append(game_winner_of_last(match))
        if match.match_over:
            break
        match = start_next_game(match, build_deck())

    assert match.match_over
    assert match.match_winner is not None
    assert match.games_won[match.match_winner] == target_wins(3)


def game_winner_of_last(match) -> int:
    # helper: the winner that was just recorded is the one whose tally is highest so far
    return 0 if match.games_won[0] >= match.games_won[1] else 1


def test_play_out_of_turn_rejected():
    state = new_game(dealer=0, deck=build_deck())  # seat 1 leads
    with pytest.raises(IllegalMove) as exc:
        play_card(state, 0, state.hands[0][0])
    assert exc.value.code == "not_your_turn"


def test_play_card_not_in_hand_rejected():
    state = new_game(dealer=0, deck=build_deck())
    # find a card seat 1 does not hold
    missing = next(c for c in build_deck() if c not in state.hands[1])
    with pytest.raises(IllegalMove) as exc:
        play_card(state, 1, missing)
    assert exc.value.code == "not_in_hand"
