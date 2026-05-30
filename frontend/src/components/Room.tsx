import { useEffect, useState } from "react";
import { getRoomStatus, loadSession } from "../api";
import type { SessionInfo } from "../types";
import { Join } from "./Join";
import { RoomFull } from "./RoomFull";
import { GameView } from "./GameView";

type Phase =
  | { kind: "loading" }
  | { kind: "join"; bestOf: number }
  | { kind: "full" }
  | { kind: "notfound" }
  | { kind: "play"; session: SessionInfo };

export function Room({ code }: { code: string }) {
  const [phase, setPhase] = useState<Phase>({ kind: "loading" });

  useEffect(() => {
    let cancelled = false;
    const existing = loadSession(code);
    if (existing) {
      setPhase({ kind: "play", session: existing });
      return;
    }
    (async () => {
      const status = await getRoomStatus(code);
      if (cancelled) return;
      if (!status) setPhase({ kind: "notfound" });
      else if (status.status === "joinable")
        setPhase({ kind: "join", bestOf: status.best_of });
      else setPhase({ kind: "full" }); // full or already in progress, no seat for us
    })();
    return () => {
      cancelled = true;
    };
  }, [code]);

  switch (phase.kind) {
    case "loading":
      return <div className="card-panel">Loading room…</div>;
    case "notfound":
      return (
        <div className="card-panel">
          <h1>Room not found</h1>
          <p className="muted">This room code doesn’t exist or has expired.</p>
        </div>
      );
    case "full":
      return <RoomFull />;
    case "join":
      return (
        <Join
          code={code}
          bestOf={phase.bestOf}
          onJoined={(session) => setPhase({ kind: "play", session })}
        />
      );
    case "play":
      return <GameView session={phase.session} />;
  }
}
