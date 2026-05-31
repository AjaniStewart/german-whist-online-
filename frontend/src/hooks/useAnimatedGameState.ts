import { useCallback, useEffect, useRef, useState } from "react";
import type { PlayerView, Seat, TrickCard } from "../types";
import { flyAll, flyCard, nextFrame, sleep } from "../anim/flip";

// Server snapshots skip the moments we want to animate: a completed 2-card trick is
// resolved atomically, so the client jumps straight from "one card on the table" to
// "trick cleared, hands redrawn". This hook keeps a `displayView` that lags the
// authoritative `serverView` and reconstructs the missing frames — landing the played
// card, holding both cards on the table, sweeping them to the winner, then dealing from
// the stock — driving FLIP flights for each. It always settles to the latest snapshot,
// so the server stays the source of truth.

const HOLD_MS = 450;

function ltSig(v: PlayerView | null): string | null {
  if (!v || !v.last_trick) return null;
  const c = v.last_trick.cards.map((t) => `${t.seat}:${t.card}`).join(",");
  return `${c}|${v.last_trick.winner}`;
}

function sameCard(a: TrickCard, b: TrickCard): boolean {
  return a.seat === b.seat && a.card === b.card;
}

type Kind = "snap" | "play" | "resolve";

function classify(prev: PlayerView | null, next: PlayerView, consumed: string | null): Kind {
  if (!prev) return "snap";
  const newGame =
    prev.dealer !== next.dealer || (prev.game_over && !next.game_over);
  if (newGame) return "snap";
  if (next.last_trick && ltSig(next) !== consumed) return "resolve";
  if (next.current_trick.length > prev.current_trick.length) return "play";
  return "snap";
}

export interface AnimatedGameState {
  displayView: PlayerView | null;
  registerSlot: (key: string, el: HTMLElement | null) => void;
  setOverlay: (el: HTMLElement | null) => void;
  /** Tell the hook to apply the next snapshot instantly (reconnect / rejected play). */
  requestSnap: () => void;
}

export function useAnimatedGameState(serverView: PlayerView | null): AnimatedGameState {
  const [displayView, setDisplay] = useState<PlayerView | null>(null);
  const displayRef = useRef<PlayerView | null>(null);
  const latestRef = useRef<PlayerView | null>(null);
  const runningRef = useRef(false);
  const epochRef = useRef(0);
  const consumedRef = useRef<string | null>(null);
  const snapNextRef = useRef(false);
  const slots = useRef<Record<string, HTMLElement | null>>({});
  const overlayRef = useRef<HTMLElement | null>(null);

  const applyDisplay = useCallback((v: PlayerView) => {
    displayRef.current = v;
    setDisplay(v);
  }, []);

  const registerSlot = useCallback((key: string, el: HTMLElement | null) => {
    if (el) slots.current[key] = el;
    else delete slots.current[key];
  }, []);

  const setOverlay = useCallback((el: HTMLElement | null) => {
    overlayRef.current = el;
  }, []);

  const requestSnap = useCallback(() => {
    snapNextRef.current = true;
  }, []);

  useEffect(() => {
    if (!serverView) return;
    latestRef.current = serverView;

    if (snapNextRef.current || !displayRef.current) {
      snapNextRef.current = false;
      epochRef.current += 1; // cancel any in-flight sequence
      overlayRef.current?.replaceChildren();
      consumedRef.current = ltSig(serverView);
      runningRef.current = false;
      applyDisplay(serverView);
      return;
    }

    if (!runningRef.current) {
      runningRef.current = true;
      void runSequencer();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [serverView]);

  // ----- geometry helpers -----
  const el = (key: string) => slots.current[key] ?? null;
  const rect = (key: string) => el(key)?.getBoundingClientRect() ?? null;
  // A card-sized anchor centered over a container (the opponent's hand has only small
  // backs, so we can't use one as a full-size flight origin).
  const anchor = (containerKey: string, size: DOMRect | null): DOMRect | null => {
    const c = rect(containerKey);
    if (!c || !size) return null;
    return new DOMRect(
      c.left + c.width / 2 - size.width / 2,
      c.top,
      size.width,
      size.height,
    );
  };

  // ----- the sequencer -----
  async function runSequencer() {
    const myEpoch = epochRef.current;
    while (epochRef.current === myEpoch) {
      const prev = displayRef.current;
      const next = latestRef.current;
      if (!next || prev === next) break;
      const kind = classify(prev, next, consumedRef.current);
      try {
        if (kind === "resolve") await animateResolve(prev!, next, myEpoch);
        else if (kind === "play") await animatePlay(prev!, next, myEpoch);
        else applyDisplay(next);
      } catch {
        applyDisplay(next);
      }
      if (epochRef.current !== myEpoch) return; // superseded by a snap
      consumedRef.current = ltSig(displayRef.current);
    }
    runningRef.current = false;
  }

  async function animatePlay(prev: PlayerView, next: PlayerView, epoch: number) {
    const added = next.current_trick.find(
      (t) => !prev.current_trick.some((p) => sameCard(p, t)),
    );
    if (!added) {
      applyDisplay(next);
      return;
    }
    const mine = added.seat === next.you;
    // My card lives in the hand until `next` removes it — capture its rect first.
    const mySrc = mine ? rect(`hand:${added.card}`) : null;

    applyDisplay(next);
    await nextFrame(2);
    if (epoch !== epochRef.current) return;

    const destKey = mine ? "you-trick" : "opp-trick";
    const destEl = el(destKey);
    const destRect = rect(destKey);
    const srcRect = mine ? mySrc : anchor("opp-hand", destRect);
    const overlay = overlayRef.current;
    if (srcRect && destEl && destRect && overlay) {
      await flyCard({
        cloneFrom: destEl,
        from: srcRect,
        to: destRect,
        hideTarget: destEl,
        overlay,
      });
    }
  }

  async function animateResolve(prev: PlayerView, next: PlayerView, epoch: number) {
    const lt = next.last_trick!;
    const cards = lt.cards;
    const winner: Seat = lt.winner;
    const completer = cards[cards.length - 1]; // follower played last
    const overlay = overlayRef.current;

    // Frame S1: both cards on the table, pre-draw hands.
    const landing = cards.filter(
      (c) => !prev.current_trick.some((p) => sameCard(p, c)),
    );
    // Capture my hand-card rects before `s1` removes them; opponent anchors come later.
    const landSrc = landing.map((c) => ({
      mine: c.seat === next.you,
      destKey: c.seat === next.you ? "you-trick" : "opp-trick",
      mySrc: c.seat === next.you ? rect(`hand:${c.card}`) : null,
    }));

    const s1: PlayerView = {
      ...prev,
      current_trick: cards.map((c) => ({ seat: c.seat, card: c.card })),
      your_hand:
        completer.seat === next.you
          ? prev.your_hand.filter((c) => c !== completer.card)
          : prev.your_hand,
      opponent_card_count:
        completer.seat === next.you
          ? prev.opponent_card_count
          : Math.max(0, prev.opponent_card_count - 1),
      last_trick: null,
      game_over: false,
    };
    applyDisplay(s1);
    await nextFrame(2);
    if (epoch !== epochRef.current) return;

    // Land the just-played card(s) onto the table.
    if (overlay) {
      const flights = landSrc
        .map((l) => {
          const destEl = el(l.destKey);
          const destRect = rect(l.destKey);
          const from = l.mine ? l.mySrc : anchor("opp-hand", destRect);
          if (!destEl || !destRect || !from) return null;
          return {
            cloneFrom: destEl,
            from,
            to: destRect,
            hideTarget: destEl,
            overlay,
          };
        })
        .filter((f): f is NonNullable<typeof f> => f !== null);
      if (flights.length) await flyAll(flights);
    }

    // Hold so players can read the trick, then pulse the winner.
    if (epoch !== epochRef.current) return;
    const winKey = winner === next.you ? "you-trick" : "opp-trick";
    el(winKey)?.classList.add("trick-won");
    await sleep(HOLD_MS);
    if (epoch !== epochRef.current) return;

    // Sweep both cards to the winner. Capture rects/elements before clearing them.
    const sweepFrom = ["opp-trick", "you-trick"]
      .map((k) => ({ node: el(k), r: rect(k) }))
      .filter((s) => s.node && s.r);
    const winnerHandRect = rect(winner === next.you ? "my-hand" : "opp-hand");

    applyDisplay({ ...s1, current_trick: [] });
    await nextFrame(2);
    if (epoch !== epochRef.current) return;

    if (overlay && winnerHandRect) {
      await flyAll(
        sweepFrom.map((s) => ({
          cloneFrom: s.node!,
          from: s.r!,
          to: winnerHandRect,
          overlay,
          scaleTo: 0.6,
          fadeTo: 0.15,
          durationMs: 260,
        })),
      );
    }
    if (epoch !== epochRef.current) return;

    // Phase-1 deal: winner takes the face-up card, loser draws a face-down card.
    if (prev.phase === 1) {
      const loser: Seat = winner === 0 ? 1 : 0;
      const stockRect = rect("stock-faceup");
      const stockEl = el("stock-faceup");
      const pileEl = el("stock-pile");
      const pileRect = rect("stock-pile");
      const winHand = rect(winner === next.you ? "my-hand" : "opp-hand");
      const loseHand = rect(loser === next.you ? "my-hand" : "opp-hand");
      const flights = [];
      if (prev.face_up && stockEl && stockRect && winHand) {
        flights.push({
          cloneFrom: stockEl,
          from: stockRect,
          to: winHand,
          overlay: overlay!,
        });
      }
      if (prev.stock_count > 0 && pileEl && pileRect && loseHand) {
        flights.push({
          cloneFrom: pileEl,
          from: pileRect,
          to: loseHand,
          overlay: overlay!,
        });
      }
      if (overlay && flights.length) await flyAll(flights);
      if (epoch !== epochRef.current) return;
    }

    applyDisplay(next);
  }

  return { displayView, registerSlot, setOverlay, requestSnap };
}
