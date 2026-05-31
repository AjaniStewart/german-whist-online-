import { useEffect, useRef, useState } from "react";
import type { PlayerView, Suit } from "../types";
import { CardView } from "./CardView";

const SUIT_SYMBOL: Record<Suit, string> = { C: "♣", D: "♦", H: "♥", S: "♠" };
const SUIT_NAME: Record<Suit, string> = {
  C: "Clubs",
  D: "Diamonds",
  H: "Hearts",
  S: "Spades",
};

/** Register a board slot element so the animation hook can measure / clone it. */
export type RegisterSlot = (key: string, el: HTMLElement | null) => void;

export function GameBoard({
  view,
  banner,
  toast,
  onPlay,
  onNextGame,
  registerSlot,
  setOverlay,
}: {
  view: PlayerView;
  banner: string | null;
  toast: string | null;
  onPlay: (card: string) => void;
  onNextGame: () => void;
  registerSlot: RegisterSlot;
  setOverlay: (el: HTMLElement | null) => void;
}) {
  const opp = view.players.find((p) => p.seat !== view.you);
  const me = view.players.find((p) => p.seat === view.you);
  const myTurn = view.to_play === view.you && !view.game_over;
  const legal = new Set(view.your_legal_moves);

  const myTrickCard = view.current_trick.find((t) => t.seat === view.you)?.card;
  const oppTrickCard = view.current_trick.find((t) => t.seat !== view.you)?.card;

  // ---- CSS-driven extras (decoupled from the FLIP flights) ----
  const [dealing, setDealing] = useState(false);
  const [flipFaceUp, setFlipFaceUp] = useState(false);
  const [pulseTricks, setPulseTricks] = useState(false);
  const prevDealer = useRef<number | null>(null);
  const prevGameOver = useRef(false);
  const prevFaceUp = useRef<string | null>(null);
  const prevTricks = useRef<string>("");

  // Fresh deal: first render, dealer changed, or a new game began.
  useEffect(() => {
    const isNewDeal =
      prevDealer.current === null ||
      prevDealer.current !== view.dealer ||
      (prevGameOver.current && !view.game_over);
    prevDealer.current = view.dealer;
    prevGameOver.current = view.game_over;
    if (isNewDeal) {
      setDealing(true);
      const t = setTimeout(() => setDealing(false), 13 * 35 + 360);
      return () => clearTimeout(t);
    }
  }, [view.dealer, view.game_over]);

  // Trump / face-up flip when a new face-up card appears.
  useEffect(() => {
    if (view.face_up && view.face_up !== prevFaceUp.current) {
      setFlipFaceUp(true);
      const t = setTimeout(() => setFlipFaceUp(false), 320);
      prevFaceUp.current = view.face_up;
      return () => clearTimeout(t);
    }
    prevFaceUp.current = view.face_up;
  }, [view.face_up]);

  // Pulse the trick tally when it changes (a phase-2 trick was won).
  useEffect(() => {
    const sig = `${view.phase2_won[String(view.you)]}-${view.phase2_won[String(1 - view.you)]}`;
    if (prevTricks.current && prevTricks.current !== sig) {
      setPulseTricks(true);
      const t = setTimeout(() => setPulseTricks(false), 460);
      prevTricks.current = sig;
      return () => clearTimeout(t);
    }
    prevTricks.current = sig;
  }, [view.phase2_won, view.you]);

  return (
    <div className="board">
      {banner && <div className="status-banner">{banner}</div>}

      {/* Top bar: match + game info */}
      <div className="scorebar">
        <div className="score-cell">
          <span className="score-label">Match (best of {view.best_of})</span>
          <span className="score-value">
            {me?.name} {view.games_won[String(view.you)]} – {view.games_won[String(1 - view.you)]} {opp?.name}
          </span>
        </div>
        <div className="score-cell">
          <span className="score-label">Phase</span>
          <span className="score-value">
            {view.phase === 1 ? "1 · building" : "2 · scoring"}
          </span>
        </div>
        <div className="score-cell">
          <span className="score-label">Trump</span>
          <span className={`score-value trump-${view.trump}`}>
            {SUIT_SYMBOL[view.trump]} {SUIT_NAME[view.trump]}
          </span>
        </div>
        <div className="score-cell">
          <span className="score-label">Tricks this game</span>
          <span className={`score-value ${pulseTricks ? "pulse" : ""}`}>
            {view.phase2_won[String(view.you)]} – {view.phase2_won[String(1 - view.you)]}
          </span>
        </div>
      </div>

      {/* Opponent */}
      <div className="opponent-row">
        <span className="player-tag">
          {opp?.name ?? "Opponent"}{" "}
          {opp && !opp.connected && <em className="muted">(disconnected)</em>}
        </span>
        <div className="opp-hand" ref={(el) => registerSlot("opp-hand", el)}>
          {Array.from({ length: view.opponent_card_count }).map((_, i) => (
            <CardView key={i} faceDown size="small" />
          ))}
        </div>
      </div>

      {/* Center: stock (phase 1) + current trick */}
      <div className="center-row">
        {view.phase === 1 && (
          <div className="stock-area">
            <span className="area-label">Stock ({view.stock_count + (view.face_up ? 1 : 0)})</span>
            <div className="stock-cards">
              <CardView
                ref={(el) => registerSlot("stock-faceup", el)}
                code={view.face_up ?? undefined}
                faceDown={!view.face_up}
                className={flipFaceUp ? "flip-in" : ""}
              />
              {view.stock_count > 0 && (
                <div className="stock-pile" ref={(el) => registerSlot("stock-pile", el)} />
              )}
            </div>
            <span className="muted small">winner takes the face-up card</span>
          </div>
        )}

        <div className="trick-area">
          <span className="area-label">Trick</span>
          <div className="trick-slots">
            <div className="trick-slot">
              <CardView
                ref={(el) => registerSlot("opp-trick", el)}
                code={oppTrickCard}
                faceDown={!oppTrickCard}
              />
              <span className="slot-label">{opp?.name}</span>
            </div>
            <div className="trick-slot">
              <CardView
                ref={(el) => registerSlot("you-trick", el)}
                code={myTrickCard}
                faceDown={!myTrickCard}
              />
              <span className="slot-label">You</span>
            </div>
          </div>
        </div>
      </div>

      {/* Turn indicator / game-over controls */}
      <div className="turn-row">
        {view.game_over ? (
          <GameOver view={view} onNextGame={onNextGame} />
        ) : (
          <span className={`turn-pill ${myTurn ? "your-turn" : ""}`}>
            {myTurn ? "Your turn" : `Waiting for ${opp?.name ?? "opponent"}…`}
          </span>
        )}
      </div>

      {/* Your hand */}
      <div className="hand-row">
        <span className="area-label">Your hand</span>
        <div className="hand" ref={(el) => registerSlot("my-hand", el)}>
          {view.your_hand.map((c, i) => {
            const isLegal = myTurn && legal.has(c);
            return (
              <CardView
                key={c}
                ref={(el) => registerSlot(`hand:${c}`, el)}
                code={c}
                highlight={isLegal}
                disabled={!isLegal}
                onClick={isLegal ? () => onPlay(c) : undefined}
                className={dealing ? "deal-in" : ""}
                style={dealing ? { animationDelay: `${i * 35}ms` } : undefined}
              />
            );
          })}
        </div>
      </div>

      {/* Overlay layer for in-flight card clones. */}
      <div className="anim-layer" ref={setOverlay} />

      {toast && <div className="toast">{toast}</div>}
    </div>
  );
}

function GameOver({
  view,
  onNextGame,
}: {
  view: PlayerView;
  onNextGame: () => void;
}) {
  const iWonGame = view.game_winner === view.you;
  if (view.match_over) {
    const iWonMatch = view.match_winner === view.you;
    return (
      <div className="gameover">
        <strong className={iWonMatch ? "win" : "lose"}>
          {iWonMatch ? "🏆 You win the match!" : "Match lost."}
        </strong>
        <span className="muted">
          Final: {view.games_won[String(view.you)]} – {view.games_won[String(1 - view.you)]}
        </span>
      </div>
    );
  }
  return (
    <div className="gameover">
      <strong className={iWonGame ? "win" : "lose"}>
        {iWonGame ? "You won this game" : "You lost this game"} (
        {view.phase2_won[String(view.you)]}–{view.phase2_won[String(1 - view.you)]})
      </strong>
      <button className="primary" onClick={onNextGame}>
        Next game →
      </button>
    </div>
  );
}
