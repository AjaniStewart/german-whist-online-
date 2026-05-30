import type { PlayerView, Suit } from "../types";
import { CardView } from "./CardView";

const SUIT_SYMBOL: Record<Suit, string> = { C: "♣", D: "♦", H: "♥", S: "♠" };
const SUIT_NAME: Record<Suit, string> = {
  C: "Clubs",
  D: "Diamonds",
  H: "Hearts",
  S: "Spades",
};

export function GameBoard({
  view,
  banner,
  toast,
  onPlay,
  onNextGame,
}: {
  view: PlayerView;
  banner: string | null;
  toast: string | null;
  onPlay: (card: string) => void;
  onNextGame: () => void;
}) {
  const opp = view.players.find((p) => p.seat !== view.you);
  const me = view.players.find((p) => p.seat === view.you);
  const myTurn = view.to_play === view.you && !view.game_over;
  const legal = new Set(view.your_legal_moves);

  const myTrickCard = view.current_trick.find((t) => t.seat === view.you)?.card;
  const oppTrickCard = view.current_trick.find((t) => t.seat !== view.you)?.card;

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
          <span className="score-value">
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
        <div className="opp-hand">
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
              <CardView code={view.face_up ?? undefined} faceDown={!view.face_up} />
              {view.stock_count > 0 && <div className="stock-pile" />}
            </div>
            <span className="muted small">winner takes the face-up card</span>
          </div>
        )}

        <div className="trick-area">
          <span className="area-label">Trick</span>
          <div className="trick-slots">
            <div className="trick-slot">
              <CardView code={oppTrickCard} faceDown={!oppTrickCard} />
              <span className="slot-label">{opp?.name}</span>
            </div>
            <div className="trick-slot">
              <CardView code={myTrickCard} faceDown={!myTrickCard} />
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
        <div className="hand">
          {view.your_hand.map((c) => {
            const isLegal = myTurn && legal.has(c);
            return (
              <CardView
                key={c}
                code={c}
                highlight={isLegal}
                disabled={!isLegal}
                onClick={isLegal ? () => onPlay(c) : undefined}
              />
            );
          })}
        </div>
      </div>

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
