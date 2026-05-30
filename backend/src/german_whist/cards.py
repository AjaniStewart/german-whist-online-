"""Card primitives for German Whist.

Pure module: no I/O, no networking. A standard 52-card deck with ace-high ranks.
Shuffling deliberately lives elsewhere (the room layer) so the rules engine can be
fed a deterministic, pre-built deck in tests.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Suit(str, Enum):
    CLUBS = "C"
    DIAMONDS = "D"
    HEARTS = "H"
    SPADES = "S"


# Ace is high (14). Ranks run 2..14.
RANKS: tuple[int, ...] = tuple(range(2, 15))
MIN_RANK = 2
MAX_RANK = 14

RANK_NAMES: dict[int, str] = {
    11: "J",
    12: "Q",
    13: "K",
    14: "A",
}


@dataclass(frozen=True, order=True)
class Card:
    """A playing card. Frozen + hashable so cards work in sets and as dict keys.

    Ordering is (suit, rank) for stable sorting; trick comparisons never rely on
    dataclass ordering — they go through the rules engine which accounts for trump.
    """

    suit: Suit
    rank: int

    def __post_init__(self) -> None:
        if self.rank not in RANKS:
            raise ValueError(f"invalid rank: {self.rank!r}")

    @property
    def rank_name(self) -> str:
        return RANK_NAMES.get(self.rank, str(self.rank))

    def code(self) -> str:
        """Compact wire form, e.g. 'AS', 'TD', '2C'."""
        r = self.rank_name if self.rank > 9 or self.rank == 14 else str(self.rank)
        if self.rank == 10:
            r = "T"
        return f"{r}{self.suit.value}"

    def __str__(self) -> str:  # pragma: no cover - cosmetic
        return self.code()


_RANK_FROM_CHAR: dict[str, int] = {
    "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8, "9": 9,
    "T": 10, "J": 11, "Q": 12, "K": 13, "A": 14,
}


def card_from_code(code: str) -> Card:
    """Parse a compact code like 'AS' or 'TD' back into a Card."""
    if len(code) != 2:
        raise ValueError(f"invalid card code: {code!r}")
    rank_char, suit_char = code[0].upper(), code[1].upper()
    if rank_char not in _RANK_FROM_CHAR:
        raise ValueError(f"invalid rank in code: {code!r}")
    return Card(Suit(suit_char), _RANK_FROM_CHAR[rank_char])


def build_deck() -> list[Card]:
    """Return a fresh, ordered 52-card deck (unshuffled)."""
    return [Card(suit, rank) for suit in Suit for rank in RANKS]
