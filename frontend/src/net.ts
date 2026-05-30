import type { ClientMessage, ServerMessage } from "./types";

type MsgHandler = (msg: ServerMessage) => void;
type StatusHandler = (status: "connecting" | "open" | "closed") => void;

/**
 * Long-lived game socket with automatic reconnect. On every (re)connection it asks
 * the server for a fresh snapshot, which is also the desync-recovery path.
 */
export class GameSocket {
  private ws: WebSocket | null = null;
  private closedByUs = false;
  private retry = 0;
  private reconnectTimer: number | null = null;

  constructor(
    private readonly code: string,
    private readonly token: string,
    private readonly onMessage: MsgHandler,
    private readonly onStatus: StatusHandler,
  ) {}

  private url(): string {
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    return `${proto}://${window.location.host}/ws/${this.code}?token=${encodeURIComponent(
      this.token,
    )}`;
  }

  connect(): void {
    this.closedByUs = false;
    this.onStatus("connecting");
    const ws = new WebSocket(this.url());
    this.ws = ws;

    ws.onopen = () => {
      this.retry = 0;
      this.onStatus("open");
      this.send({ type: "request_snapshot" }); // recover full state on (re)connect
    };
    ws.onmessage = (ev) => {
      try {
        this.onMessage(JSON.parse(ev.data) as ServerMessage);
      } catch {
        /* ignore malformed frames */
      }
    };
    ws.onclose = () => {
      this.onStatus("closed");
      if (!this.closedByUs) this.scheduleReconnect();
    };
    ws.onerror = () => ws.close();
  }

  private scheduleReconnect(): void {
    const delay = Math.min(1000 * 2 ** this.retry, 8000);
    this.retry += 1;
    this.reconnectTimer = window.setTimeout(() => this.connect(), delay);
  }

  send(msg: ClientMessage): void {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(msg));
    }
  }

  close(): void {
    this.closedByUs = true;
    if (this.reconnectTimer) window.clearTimeout(this.reconnectTimer);
    this.ws?.close();
  }
}
