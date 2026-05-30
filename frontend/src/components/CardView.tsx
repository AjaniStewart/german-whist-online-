import type { Suit } from "../types";

const SUIT_SYMBOL: Record<Suit, string> = { C: "♣", D: "♦", H: "♥", S: "♠" };
const RED: Record<string, boolean> = { D: true, H: true };

const RANK_LABEL: Record<string, string> = {
  T: "10",
  J: "J",
  Q: "Q",
  K: "K",
  A: "A",
};

export function parseCard(code: string): { rank: string; suit: Suit } {
  const rankChar = code[0];
  const suit = code[1] as Suit;
  return { rank: RANK_LABEL[rankChar] ?? rankChar, suit };
}

export function CardView({
  code,
  onClick,
  disabled,
  highlight,
  size = "normal",
  faceDown = false,
}: {
  code?: string;
  onClick?: () => void;
  disabled?: boolean;
  highlight?: boolean;
  size?: "normal" | "small";
  faceDown?: boolean;
}) {
  if (faceDown || !code) {
    return <div className={`card card-back ${size}`} aria-hidden />;
  }
  const { rank, suit } = parseCard(code);
  const cls = [
    "card",
    size,
    RED[suit] ? "red" : "black",
    onClick ? "playable" : "",
    disabled ? "disabled" : "",
    highlight ? "legal" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <button
      type="button"
      className={cls}
      onClick={onClick}
      disabled={disabled || !onClick}
      aria-label={`${rank} of ${suit}`}
    >
      <span className="corner tl">
        {rank}
        <br />
        {SUIT_SYMBOL[suit]}
      </span>
      <span className="pip">{SUIT_SYMBOL[suit]}</span>
      <span className="corner br">
        {rank}
        <br />
        {SUIT_SYMBOL[suit]}
      </span>
    </button>
  );
}
