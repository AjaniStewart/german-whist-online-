export function RoomFull() {
  return (
    <div className="card-panel">
      <h1>Room is full</h1>
      <p className="muted">
        This game already has two players. German Whist is strictly two-player, so there’s
        no room for a third. Ask the host to start a new room if you’d like to play.
      </p>
    </div>
  );
}
