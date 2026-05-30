import { useState } from "react";
import { createRoom } from "../api";
import { navigate } from "../App";

const BEST_OF_OPTIONS = [1, 3, 5, 7];

export function Home() {
  const [name, setName] = useState("");
  const [bestOf, setBestOf] = useState(3);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onCreate() {
    if (!name.trim()) {
      setError("Enter a display name first.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const session = await createRoom(name.trim(), bestOf);
      navigate(`/r/${session.code}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <div className="card-panel">
      <h1>Play German Whist</h1>
      <p className="muted">
        Create a room, send the link to a friend, and play. Two players, best-of-N.
      </p>

      <label className="field">
        <span>Your name</span>
        <input
          value={name}
          maxLength={24}
          placeholder="e.g. Alex"
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && onCreate()}
        />
      </label>

      <label className="field">
        <span>Match length</span>
        <div className="bestof-row">
          {BEST_OF_OPTIONS.map((n) => (
            <button
              key={n}
              className={`chip ${bestOf === n ? "chip-active" : ""}`}
              onClick={() => setBestOf(n)}
              type="button"
            >
              Best of {n}
            </button>
          ))}
        </div>
      </label>

      {error && <div className="error-banner">{error}</div>}

      <button className="primary" disabled={busy} onClick={onCreate}>
        {busy ? "Creating…" : "Create room"}
      </button>
    </div>
  );
}
