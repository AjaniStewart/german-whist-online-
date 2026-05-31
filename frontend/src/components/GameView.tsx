import { useEffect, useRef, useState } from "react";
import { GameSocket } from "../net";
import type { LobbyView, PlayerView, ServerMessage, SessionInfo } from "../types";
import { useAnimatedGameState } from "../hooks/useAnimatedGameState";
import { GameBoard } from "./GameBoard";
import { Lobby } from "./Lobby";

type ConnStatus = "connecting" | "open" | "closed";

export function GameView({ session }: { session: SessionInfo }) {
  const [view, setView] = useState<PlayerView | null>(null);
  const [lobby, setLobby] = useState<LobbyView | null>(null);
  const [status, setStatus] = useState<ConnStatus>("connecting");
  const [opponentConnected, setOpponentConnected] = useState(true);
  const [toast, setToast] = useState<string | null>(null);
  const [abandoned, setAbandoned] = useState<string | null>(null);
  const sockRef = useRef<GameSocket | null>(null);
  const toastTimer = useRef<number | null>(null);

  const { displayView, registerSlot, setOverlay, requestSnap } =
    useAnimatedGameState(view);
  const requestSnapRef = useRef(requestSnap);
  requestSnapRef.current = requestSnap;

  useEffect(() => {
    const handle = (msg: ServerMessage) => {
      switch (msg.type) {
        case "snapshot":
          setLobby(null);
          setView(msg);
          // Reconcile opponent-connected from authoritative player list.
          setOpponentConnected(
            msg.players.find((p) => p.seat !== msg.you)?.connected ?? false,
          );
          break;
        case "lobby":
          setView(null);
          setLobby(msg);
          setOpponentConnected(
            msg.players.find((p) => p.seat !== msg.you)?.connected ?? false,
          );
          break;
        case "opponent_connection":
          setOpponentConnected(msg.connected);
          break;
        case "error":
          // The server re-sends authoritative state after a rejected play; snap to it
          // rather than animating a phantom transition.
          requestSnapRef.current();
          flashToast(msg.message);
          break;
        case "room_abandoned":
          setAbandoned(msg.reason);
          break;
        case "room_full":
          setAbandoned("This room is full.");
          break;
      }
    };

    function flashToast(text: string) {
      setToast(text);
      if (toastTimer.current) window.clearTimeout(toastTimer.current);
      toastTimer.current = window.setTimeout(() => setToast(null), 3500);
    }

    // A (re)connect triggers a fresh request_snapshot; apply it without animating.
    const handleStatus = (s: ConnStatus) => {
      if (s !== "open") requestSnapRef.current();
      setStatus(s);
    };

    const sock = new GameSocket(session.code, session.token, handle, handleStatus);
    sockRef.current = sock;
    sock.connect();
    return () => sock.close();
  }, [session.code, session.token]);

  if (abandoned) {
    return (
      <div className="card-panel">
        <h1>Match ended</h1>
        <p className="muted">{abandoned}</p>
      </div>
    );
  }

  const reconnecting = status !== "open" ? "Reconnecting…" : null;

  if (lobby) {
    // In the lobby the opponent may simply not have joined yet — that's "waiting to
    // join", shown by the Lobby UI, not a disconnect. Only surface reconnect issues.
    return (
      <>
        {reconnecting && <div className="status-banner">{reconnecting}</div>}
        <Lobby
          lobby={lobby}
          shareUrl={`${window.location.origin}/r/${session.code}`}
          onReady={() => sockRef.current?.send({ type: "ready" })}
        />
      </>
    );
  }

  if (!displayView) {
    return <div className="card-panel">Connecting to room {session.code}…</div>;
  }

  // Once a game is underway both seats exist, so a missing opponent is a real drop.
  const banner =
    reconnecting ??
    (!opponentConnected ? "Opponent disconnected — waiting for them to return…" : null);

  return (
    <GameBoard
      view={displayView}
      banner={banner}
      toast={toast}
      onPlay={(card) => sockRef.current?.send({ type: "play_card", card })}
      onNextGame={() => sockRef.current?.send({ type: "next_game" })}
      registerSlot={registerSlot}
      setOverlay={setOverlay}
    />
  );
}
