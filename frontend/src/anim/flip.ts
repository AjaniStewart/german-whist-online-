// Hand-rolled FLIP helpers. A "flight" clones an existing card DOM node, parks the
// clone in a fixed overlay at a start rect, then transitions its transform to a
// destination rect — so cards appear to travel between containers (hand -> trick,
// stock -> hand) without disturbing the keyed React lists they live in.
//
// All flights are no-ops under prefers-reduced-motion: the helper resolves immediately
// and simply reveals the (optionally hidden) destination element.

export function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-reduced-motion: reduce)").matches === true
  );
}

/** Resolve after the browser has painted `count` frames (default 1). */
export function nextFrame(count = 1): Promise<void> {
  return new Promise((resolve) => {
    const tick = (n: number) =>
      n <= 0 ? resolve() : requestAnimationFrame(() => tick(n - 1));
    requestAnimationFrame(() => tick(count - 1));
  });
}

export function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export interface FlyOptions {
  /** Element whose markup is cloned for the flying card. */
  cloneFrom: HTMLElement;
  from: DOMRect;
  to: DOMRect;
  /** Overlay (.anim-layer) the clone is appended to. */
  overlay: HTMLElement;
  /** Hidden for the duration of the flight, then revealed (the "landing" card). */
  hideTarget?: HTMLElement | null;
  /** Final scale (e.g. shrink while sweeping to the winner). Default 1. */
  scaleTo?: number;
  /** Final opacity (e.g. fade while sweeping away). Default 1. */
  fadeTo?: number;
  durationMs?: number;
  /** Interactive/affordance classes stripped from the clone. */
  stripClasses?: string[];
}

const DEFAULT_STRIP = ["playable", "legal", "disabled"];

/**
 * Fly a clone of `cloneFrom` from `from` to `to`. Resolves when the clone lands
 * (transitionend or a timeout backstop), having removed the clone and revealed
 * `hideTarget`.
 */
export function flyCard(opts: FlyOptions): Promise<void> {
  const {
    cloneFrom,
    from,
    to,
    overlay,
    hideTarget,
    scaleTo = 1,
    fadeTo = 1,
    durationMs = 220,
    stripClasses = DEFAULT_STRIP,
  } = opts;

  if (prefersReducedMotion()) {
    if (hideTarget) hideTarget.style.visibility = "";
    return Promise.resolve();
  }

  const clone = cloneFrom.cloneNode(true) as HTMLElement;
  clone.removeAttribute("id");
  clone.classList.add("flying");
  stripClasses.forEach((c) => clone.classList.remove(c));
  clone.style.left = `${from.left}px`;
  clone.style.top = `${from.top}px`;
  clone.style.width = `${from.width}px`;
  clone.style.height = `${from.height}px`;
  clone.style.transform = "translate(0, 0) scale(1)";
  clone.style.opacity = "1";
  clone.style.transitionDuration = `${durationMs}ms`;

  if (hideTarget) hideTarget.style.visibility = "hidden";
  overlay.appendChild(clone);

  // Force layout so the starting transform is committed before we change it.
  void clone.getBoundingClientRect();

  const dx = to.left - from.left;
  const dy = to.top - from.top;

  return new Promise<void>((resolve) => {
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      clone.remove();
      if (hideTarget) hideTarget.style.visibility = "";
      resolve();
    };
    clone.addEventListener("transitionend", finish, { once: true });
    // Backstop in case transitionend doesn't fire (e.g. clone removed early).
    setTimeout(finish, durationMs + 80);

    requestAnimationFrame(() => {
      clone.style.transform = `translate(${dx}px, ${dy}px) scale(${scaleTo})`;
      clone.style.opacity = `${fadeTo}`;
    });
  });
}

/** Run several flights concurrently, resolving when all have landed. */
export function flyAll(flights: FlyOptions[]): Promise<void[]> {
  return Promise.all(flights.map(flyCard));
}
