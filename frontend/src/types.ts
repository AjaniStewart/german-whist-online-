// Re-export the shared wire contract so app code imports from one place.
export type {
  Suit,
  Seat,
  ClientMessage,
  ServerMessage,
  PlayerView,
  LobbyView,
  PlayerSummary,
  TrickCard,
  LastTrick,
  ErrorMsg,
  OpponentConnectionMsg,
  RoomFullMsg,
  RoomAbandonedMsg,
} from "@shared/messages";

export interface SessionInfo {
  code: string;
  seat: 0 | 1;
  token: string;
  name: string;
  best_of: number;
}
