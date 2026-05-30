import { useState } from "react";
import { joinRoom } from "../api";
import type { SessionInfo } from "../types";

export function Join({
  code,
  bestOf,
  onJoined,
}: {
  code: string;
  bestOf: number;
  onJoined: (s: SessionInfo) => void;
}) {
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onJoin() {
    if (!name.trim()) {
      setError("Enter a display name first.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      onJoined(await joinRoom(code, name.trim()));
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <div className="card-panel">
      <h1>Join room {code}</h1>
      <p className="muted">Best of {bestOf}. Enter a name to take the second seat.</p>
      <label className="field">
        <span>Your name</span>
        <input
          value={name}
          maxLength={24}
          placeholder="e.g. Sam"
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && onJoin()}
        />
      </label>
      {error && <div className="error-banner">{error}</div>}
      <button className="primary" disabled={busy} onClick={onJoin}>
        {busy ? "Joining…" : "Join game"}
      </button>
    </div>
  );
}
