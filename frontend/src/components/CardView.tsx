import { forwardRef } from "react";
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

export const CardView = forwardRef<
  HTMLElement,
  {
    code?: string;
    onClick?: () => void;
    disabled?: boolean;
    highlight?: boolean;
    size?: "normal" | "small";
    faceDown?: boolean;
    /** Extra classes (e.g. animation classes) and inline style for animations. */
    className?: string;
    style?: React.CSSProperties;
  }
>(function CardView(
  {
    code,
    onClick,
    disabled,
    highlight,
    size = "normal",
    faceDown = false,
    className = "",
    style,
  },
  ref,
) {
  if (faceDown || !code) {
    return (
      <div
        ref={ref as React.Ref<HTMLDivElement>}
        className={`card card-back ${size} ${className}`.trim()}
        style={style}
        aria-hidden
      />
    );
  }
  const { rank, suit } = parseCard(code);
  const cls = [
    "card",
    size,
    RED[suit] ? "red" : "black",
    onClick ? "playable" : "",
    disabled ? "disabled" : "",
    highlight ? "legal" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <button
      ref={ref as React.Ref<HTMLButtonElement>}
      type="button"
      className={cls}
      style={style}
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
});
