// A headless player: a runtime plus the loop that drives it, for hosts that aren't the
// DOM (React Native, a canvas, a game loop). The host supplies the clock and the frame
// scheduler, so the core still never reads a platform API; values go out through
// onFrame, events and inputs come in through send and input.

import { createLifecycle } from "./lifecycle.ts";
import { createRuntime, type FiredCue, type Runtime, type Value } from "./runtime.ts";
import { colorToHex } from "./color.ts";
import type { NudgContract, Program, StateName } from "./types.ts";

export interface PlayerHost {
  /** Seconds, increasing; any origin. */
  now(): number;
  /** Calls `fn` on the next frame; returns a function that cancels it. */
  frame(fn: () => void): () => void;
}

export interface HeadlessOptions<C extends NudgContract = NudgContract> {
  host: PlayerHost;
  state?: C["states"][];
  reducedMotion?: boolean;
  /** Colors the file names (1.8), as the app's theme has them now: shown from the start. Hex, rgb() or hsl(). */
  colors?: Record<string, string>;
  /** App inputs known before the first frame (1.18), e.g. { "host.share": 0.6 }: a state that reads one starts at its value, at rest. */
  inputs?: Record<string, number>;
  /** Time scale: 0.25 plays everything at quarter speed. Default 1. */
  speed?: number;
  /** Called with the values whenever they change: apply them to the views. */
  onFrame?: (values: Record<string, Value>) => void;
  /** Called with the active states after an event or timer changes them. */
  onState?: (state: C["states"][]) => void;
  /** States that mean the component is gone; see the DOM adapter's `exit`. */
  exit?: StateName<C> | StateName<C>[];
  onExit?: () => void;
  /** Every value has come to rest after something moved or the state changed; see the DOM adapter's `onSettle`. */
  onSettle?: (state: C["states"][]) => void;
  /** A cue came due (1.3): play its sound and haptic. Called after the frame it fell in, or right after the event that fired it. */
  onCue?: (cue: FiredCue) => void;
}

export interface HeadlessPlayer<C extends NudgContract = NudgContract> {
  readonly runtime: Runtime;
  send(event: C["events"]): boolean;
  input(name: C["inputs"], value: number): boolean;
  /** Supplies a color the file names (1.8): hex, rgb() or hsl(). Each property showing it moves there with its own motion. */
  color(name: string, value: string): boolean;
  values(): Record<string, Value>;
  present(): boolean;
  /** True while the way out plays: the machine has entered an `exit` state from elsewhere and is still moving. */
  leaving(): boolean;
  /** The player's time in seconds. */
  now(): number;
  /** The host's reduced-motion setting changed: see `Runtime.setReducedMotion`. */
  setReducedMotion(on: boolean): void;
  destroy(): void;
}

export function createPlayer<C extends NudgContract = NudgContract>(program: Program, options: HeadlessOptions<C>): HeadlessPlayer<C> {
  const { host } = options;
  const speed = options.speed ?? 1;
  if (!(speed > 0)) throw new RangeError("`speed` must be greater than 0.");
  const start = host.now();
  const now = () => (host.now() - start) * speed;
  const runtime = createRuntime(program, { state: options.state, reducedMotion: options.reducedMotion, colors: hexColors(options.colors), inputs: options.inputs });
  let cancel: (() => void) | undefined;
  let destroyed = false;
  let lastValues: Record<string, Value> = runtime.sample(0);
  const life = createLifecycle(runtime, { exit: options.exit, onState: options.onState, onSettle: options.onSettle, onExit: options.onExit });
  const tick = () => {
    cancel = undefined;
    if (destroyed) return;
    const t = now();
    lastValues = runtime.sample(t);
    options.onFrame?.(lastValues);
    cues();
    if (life.frame(t)) cancel = host.frame(tick);
  };
  // Always taken, so cues nobody listens to don't pile up.
  const cues = () => {
    for (const cue of runtime.takeCues()) options.onCue?.(cue);
  };
  const changed = () => {
    if (!cancel) cancel = host.frame(tick);
    cues();
    life.changed();
  };
  options.onFrame?.(lastValues);
  // A starting state that loops moves from the first frame on.
  if (runtime.looping()) cancel = host.frame(tick);

  return {
    runtime,
    send(event) {
      if (destroyed) return false;
      const handled = runtime.send(event, now());
      changed();
      return handled;
    },
    input(name, value) {
      if (destroyed) return false;
      const used = runtime.input(name, value, now());
      changed();
      return used;
    },
    color(name, value) {
      if (destroyed) return false;
      const hex = colorToHex(value);
      if (!hex || !runtime.color(name, hex, now())) return false;
      changed();
      return true;
    },
    values: () => lastValues,
    present: () => life.present(),
    leaving: () => life.leaving(),
    now,
    setReducedMotion(on) {
      if (destroyed) return;
      runtime.setReducedMotion(on, now());
      changed();
    },
    destroy() {
      destroyed = true;
      cancel?.();
      cancel = undefined;
    },
  };
}

export interface InitialOptions {
  /** Leaf state paths to start in instead of `initial`, as the adapters' `state` option. */
  state?: string[];
  /** Continuous app inputs already known, e.g. { "host.progress": 0.6 }. Others start at 0. */
  inputs?: Record<string, number>;
  /** Colors the file names (1.8), as the app's theme has them: hex, rgb() or hsl(). Others show their defaults. */
  colors?: Record<string, string>;
}

/** Colors as the app writes them, as hex; ones that don't parse are left to their defaults. */
function hexColors(colors: Record<string, string> | undefined): Record<string, string> | undefined {
  if (!colors) return undefined;
  const out: Record<string, string> = {};
  for (const [name, value] of Object.entries(colors)) {
    const hex = colorToHex(value);
    if (hex) out[name] = hex;
  }
  return out;
}

/**
 * The values a player shows before anything happens: the starting states, app inputs as
 * given (others 0), and measured values at their base until the host reports layout.
 * Entry effects of the starting states don't play on load. A server renders these, and
 * the adapters start from the same values, so hydration doesn't jump.
 */
export function initialValues(program: Program, options: InitialOptions = {}): Record<string, Value> {
  return createRuntime(program, { state: options.state, colors: hexColors(options.colors), inputs: options.inputs }).sample(0);
}

