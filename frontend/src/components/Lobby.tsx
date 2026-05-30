import { useState } from "react";
import type { LobbyView } from "../types";

export function Lobby({
  lobby,
  shareUrl,
  onReady,
}: {
  lobby: LobbyView;
  shareUrl: string;
  onReady: () => void;
}) {
  const [copied, setCopied] = useState(false);
  const me = lobby.players.find((p) => p.seat === lobby.you);
  const opponent = lobby.players.find((p) => p.seat !== lobby.you);
  const iAmReady = lobby.ready[String(lobby.you)];

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(shareUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard may be blocked; the link is shown below regardless */
    }
  }

  return (
    <div className="card-panel">
      <h1>Room {lobby.code}</h1>
      <p className="muted">Best of {lobby.best_of}</p>

      {!lobby.both_seated && (
        <div className="share-box">
          <p>Share this link with your opponent:</p>
          <div className="share-row">
            <input readOnly value={shareUrl} onFocus={(e) => e.target.select()} />
            <button className="secondary" onClick={copyLink}>
              {copied ? "Copied!" : "Copy"}
            </button>
          </div>
        </div>
      )}

      <ul className="seat-list">
        <li>
          <strong>{me?.name}</strong> (you){" "}
          {iAmReady ? <span className="ready-tag">ready</span> : null}
        </li>
        <li>
          {opponent ? (
            <>
              {opponent.name}{" "}
              {lobby.ready[String(opponent.seat)] ? (
                <span className="ready-tag">ready</span>
              ) : (
                <span className="muted">not ready</span>
              )}
            </>
          ) : (
            <span className="muted">waiting for opponent…</span>
          )}
        </li>
      </ul>

      <button className="primary" disabled={!lobby.both_seated || iAmReady} onClick={onReady}>
        {iAmReady ? "Waiting for opponent…" : "Ready"}
      </button>
    </div>
  );
}
