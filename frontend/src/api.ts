import type { SessionInfo } from "./types";

// Per-room session persistence (name-only identity; token authenticates reconnects).
const key = (code: string) => `gw:session:${code.toUpperCase()}`;

export function saveSession(s: SessionInfo): void {
  localStorage.setItem(key(s.code), JSON.stringify(s));
}

export function loadSession(code: string): SessionInfo | null {
  const raw = localStorage.getItem(key(code));
  return raw ? (JSON.parse(raw) as SessionInfo) : null;
}

export interface RoomStatus {
  code: string;
  status: "joinable" | "full" | "in_progress";
  best_of: number;
  players: string[];
}

export async function createRoom(name: string, bestOf: number): Promise<SessionInfo> {
  const res = await fetch("/api/rooms", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, best_of: bestOf }),
  });
  if (!res.ok) throw new Error((await res.json()).error ?? "could not create room");
  const data = await res.json();
  const session: SessionInfo = {
    code: data.code,
    seat: data.seat,
    token: data.token,
    name,
    best_of: data.best_of,
  };
  saveSession(session);
  return session;
}

export async function getRoomStatus(code: string): Promise<RoomStatus | null> {
  const res = await fetch(`/api/rooms/${code.toUpperCase()}`);
  if (res.status === 404) return null;
  return (await res.json()) as RoomStatus;
}

export async function joinRoom(code: string, name: string): Promise<SessionInfo> {
  const res = await fetch(`/api/rooms/${code.toUpperCase()}/join`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
  if (res.status === 409) throw new Error("room is full");
  if (!res.ok) throw new Error((await res.json()).error ?? "could not join room");
  const data = await res.json();
  const session: SessionInfo = {
    code: data.code,
    seat: data.seat,
    token: data.token,
    name,
    best_of: data.best_of,
  };
  saveSession(session);
  return session;
}
