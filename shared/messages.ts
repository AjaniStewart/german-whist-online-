// Wire contract — hand-maintained mirror of backend `german_whist/messages.py`.
// Keep in sync with the Pydantic models (see shared/README.md). Small surface; manual
// mirroring is intentional per the project plan.

export type Suit = "C" | "D" | "H" | "S";
export type Seat = 0 | 1;

// ----- client -> server -----
export type ClientMessage =
  | { type: "play_card"; card: string }
  | { type: "request_snapshot" }
  | { type: "ready" }
  | { type: "next_game" };

// ----- server -> client -----
export interface PlayerSummary {
  seat: Seat;
  name: string;
  connected: boolean;
}

export interface TrickCard {
  seat: Seat;
  card: string;
}

export interface LastTrick {
  cards: TrickCard[]; // exactly 2, leader first
  winner: Seat;
}

export interface PlayerView {
  type: "snapshot";
  you: Seat;
  players: PlayerSummary[];

  best_of: number;
  games_won: Record<string, number>;
  match_over: boolean;
  match_winner: Seat | null;

  phase: number;
  trump: Suit;
  dealer: Seat;
  leader: Seat;
  to_play: Seat;
  your_hand: string[];
  opponent_card_count: number;
  face_up: string | null;
  stock_count: number;
  current_trick: TrickCard[];
  last_trick: LastTrick | null;
  phase2_won: Record<string, number>;
  game_over: boolean;
  game_winner: Seat | null;
  your_legal_moves: string[];
}

export interface LobbyView {
  type: "lobby";
  code: string;
  you: Seat;
  best_of: number;
  players: PlayerSummary[];
  ready: Record<string, boolean>;
  both_seated: boolean;
}

export interface ErrorMsg {
  type: "error";
  code: string;
  message: string;
}

export interface OpponentConnectionMsg {
  type: "opponent_connection";
  connected: boolean;
}

export interface RoomFullMsg {
  type: "room_full";
}

export interface RoomAbandonedMsg {
  type: "room_abandoned";
  reason: string;
}

export type ServerMessage =
  | PlayerView
  | LobbyView
  | ErrorMsg
  | OpponentConnectionMsg
  | RoomFullMsg
  | RoomAbandonedMsg;
