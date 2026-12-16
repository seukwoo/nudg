// Pixi adapter: binds targets to Pixi display objects (v8 Containers, Sprites, Graphics,
// Text), drives them from the Pixi ticker, and turns Pixi's federated pointer events into
// nudg events with the same rules as the DOM. All motion math stays in the core; Pixi is
// not imported, so anything shaped like a Container works.
//
// nudg composes with the host's layout instead of replacing it: x, y and rotation are
// added to the object's own values, scale and opacity multiply them. When the host moves
// an object itself (a layout pass), that becomes the new base.

import { handledEvents } from "../core/observe.ts";
import { createPlayer, type HeadlessOptions, type HeadlessPlayer } from "../core/player.ts";
import { PointerTracker, draggableTargets, pinchableTargets } from "../core/pointer.ts";
import type { FiredCue, Value } from "../core/runtime.ts";
import type { NudgContract, Program } from "../core/types.ts";
import { playFeedback, prepareFeedback, type FeedbackOptions } from "../dom/feedback.ts";
import { propertiesByTarget } from "../dom/style.ts";

/** A federated pointer event, as Pixi passes it to listeners. */
export interface PixiPointerEvent {
  global: { x: number; y: number };
  pointerId: number;
  pointerType?: string;
}

/** What the adapter needs of a display object: a Pixi Container has all of it. */
export interface PixiObject {
  x: number;
  y: number;
  rotation: number;
  alpha: number;
  scale: { x: number; y: number };
  tint?: unknown;
  eventMode?: string;
  on(event: string, fn: (e: PixiPointerEvent) => void): unknown;
  off(event: string, fn: (e: PixiPointerEvent) => void): unknown;
}

/** What the adapter needs of a ticker: `app.ticker` has it. */
export interface PixiTicker {
  add(fn: () => void): unknown;
  remove(fn: () => void): unknown;
}

export interface PixiPlayOptions<C extends NudgContract = NudgContract> extends FeedbackOptions, Omit<HeadlessOptions<C>, "host" | "onCue" | "reducedMotion"> {
  /** Display objects by target name. More can be bound later with `bind`. */
  bind?: Partial<Record<C["targets"], PixiObject | PixiObject[]>>;
  /** The ticker that draws the scene, usually `app.ticker`. Default: requestAnimationFrame. */
  ticker?: PixiTicker;
  /** Reduced motion. Default: the system's prefers-reduced-motion setting, followed as it changes. */
  reducedMotion?: boolean;
  /** A cue came due (1.3). Default: plays `sounds` and haptics as the DOM adapter does. */
  onCue?: (cue: FiredCue) => void;
  /** An event to send once the objects are bound: `start: "host.show"` plays a way in. */
  start?: C["events"];
}

export interface PixiPlayer<C extends NudgContract = NudgContract> extends HeadlessPlayer<C> {
  /** Binds another object to a target (one created after the player). */
  bind(target: C["targets"], object: PixiObject): void;
  /** Stops driving an object and gives it back its own values. */
  unbind(object: PixiObject): void;
}

/** Properties a Pixi object has no direct equivalent for: the file still plays, they reach `onFrame` only. */
const UNSUPPORTED = new Set(["width", "height", "blur", "shadowX", "shadowY", "shadowBlur", "shadowColor", "shadowSpread", "innerX", "innerY", "innerBlur", "innerSpread", "innerColor"]);
const POINTER_EVENTS = new Set(["down", "up", "cancel", "tap", "dragstart", "dragend", "longpress", "doubletap", "pinchstart", "pinchend"]);
const HOVER_EVENTS = new Set(["hoverstart", "hoverend"]);

/** One composed value: the host's base and what nudg last wrote over it. */
interface Slot {
  base: number;
  wrote: number;
}
interface Bound {
  target: string;
  slots: Map<string, Slot>;
  tint: unknown;
  tinted: boolean;
  off: () => void;
}

export function playPixi<C extends NudgContract = NudgContract>(program: Program, options: PixiPlayOptions<C> = {}): PixiPlayer<C> {
  const byTarget = propertiesByTarget(program);
  for (const [target, props] of byTarget) {
    const skipped = props.filter((p) => UNSUPPORTED.has(p));
    if (skipped.length) console.warn(`nudg/pixi: ${target}.${skipped.join(`, ${target}.`)} can't be drawn on a Pixi object; they reach onFrame only.`);
  }
  const handled = handledEvents(program);
  const pressable = new Set<string>();
  const hoverable = new Set<string>();
  for (const e of handled) {
    const dot = e.indexOf(".");
    if (POINTER_EVENTS.has(e.slice(dot + 1))) pressable.add(e.slice(0, dot));
    if (HOVER_EVENTS.has(e.slice(dot + 1))) hoverable.add(e.slice(0, dot));
  }
  const draggable = draggableTargets(program);
  const pinchable = pinchableTargets(program);

  const bound = new Map<PixiObject, Bound>();
  let values: Record<string, Value> = {};
  let player: HeadlessPlayer<C> | undefined;
  const sink = { send: (e: string) => void player?.send(e), input: (n: string, v: number) => void player?.input(n, v) };

  const apply = (object: PixiObject, b: Bound) => {
    const props = byTarget.get(b.target);
    if (!props) return;
    const v = (prop: string, fallback: number) => (props.includes(prop) ? (values[`${b.target}.${prop}`] as number) : fallback);
    const put = (key: string, current: number, combine: (base: number) => number) => {
      let slot = b.slots.get(key);
      if (!slot) b.slots.set(key, (slot = { base: current, wrote: NaN }));
      else if (current !== slot.wrote) slot.base = current;
      slot.wrote = combine(slot.base);
      return slot.wrote;
    };
    if (props.includes("x")) object.x = put("x", object.x, (base) => base + v("x", 0));
    if (props.includes("y")) object.y = put("y", object.y, (base) => base + v("y", 0));
    if (props.includes("rotation")) object.rotation = put("rotation", object.rotation, (base) => base + (v("rotation", 0) * Math.PI) / 180);
    if (props.includes("scale") || props.includes("scaleX") || props.includes("scaleY")) {
      const s = v("scale", 1);
      object.scale.x = put("scaleX", object.scale.x, (base) => base * s * v("scaleX", 1));
      object.scale.y = put("scaleY", object.scale.y, (base) => base * s * v("scaleY", 1));
    }
    if (props.includes("opacity")) object.alpha = put("alpha", object.alpha, (base) => base * v("opacity", 1));
    if (props.includes("color")) {
      const hex = values[`${b.target}.color`];
      if (typeof hex === "string" && /^#[0-9a-f]{6}/i.test(hex)) {
        if (!b.tinted) (b.tint = object.tint), (b.tinted = true);
        object.tint = parseInt(hex.slice(1, 7), 16);
      }
    }
  };

  const restore = (object: PixiObject, b: Bound) => {
    b.off();
    for (const [key, slot] of b.slots) {
      if (key === "scaleX") object.scale.x = slot.base;
      else if (key === "scaleY") object.scale.y = slot.base;
      else if (key === "alpha") object.alpha = slot.base;
      else (object as unknown as Record<string, number>)[key] = slot.base;
    }
    if (b.tinted) object.tint = b.tint;
  };

  const listen = (target: string, object: PixiObject): (() => void) => {
    const handlers: [string, (e: PixiPointerEvent) => void][] = [];
    if (pressable.has(target) || draggable.has(target) || pinchable.has(target)) {
      const tracker = new PointerTracker(target, draggable.has(target), sink, pinchable.has(target));
      handlers.push(
        ["pointerdown", (e) => tracker.down(e.global.x, e.global.y, e.pointerId)],
        ["globalpointermove", (e) => tracker.move(e.global.x, e.global.y, e.pointerId)],
        ["pointerup", (e) => tracker.up(true, e.pointerId)],
        ["pointerupoutside", (e) => tracker.up(false, e.pointerId)],
      );
    }
    if (hoverable.has(target)) {
      handlers.push(
        ["pointerover", (e) => void (e.pointerType === "mouse" && sink.send(`${target}.hoverstart`))],
        ["pointerout", (e) => void (e.pointerType === "mouse" && sink.send(`${target}.hoverend`))],
      );
    }
    if (handlers.length && (object.eventMode === undefined || object.eventMode === "none" || object.eventMode === "passive" || object.eventMode === "auto")) object.eventMode = "static";
    for (const [name, fn] of handlers) object.on(name, fn);
    return () => {
      for (const [name, fn] of handlers) object.off(name, fn);
    };
  };

  const bindOne = (target: string, object: PixiObject) => {
    if (bound.has(object)) return;
    const b: Bound = { target, slots: new Map(), tint: undefined, tinted: false, off: () => {} };
    b.off = listen(target, object);
    bound.set(object, b);
    if (player) apply(object, b);
  };
  for (const [target, objects] of Object.entries(options.bind ?? {}) as [string, PixiObject | PixiObject[] | undefined][]) {
    for (const object of ([] as (PixiObject | undefined)[]).concat(objects)) if (object) bindOne(target, object);
  }

  const system = typeof matchMedia === "function" ? matchMedia("(prefers-reduced-motion: reduce)") : undefined;
  const followSystem = options.reducedMotion === undefined;
  const onSystemChange = () => {
    if (followSystem) player?.setReducedMotion(system!.matches);
  };
  system?.addEventListener?.("change", onSystemChange);

  const ticker = options.ticker;
  const clock = typeof performance !== "undefined" ? () => performance.now() / 1000 : () => Date.now() / 1000;
  const host = {
    now: clock,
    frame(fn: () => void) {
      if (ticker) {
        const once = () => {
          ticker.remove(once);
          fn();
        };
        ticker.add(once);
        return () => void ticker.remove(once);
      }
      const id = requestAnimationFrame(() => fn());
      return () => cancelAnimationFrame(id);
    },
  };

  const { bind: _bind, ticker: _ticker, start, onCue, sounds: _s, sound: _so, voices: _v, haptics: _h, reducedMotion, ...rest } = options;
  if (!onCue) prepareFeedback(options);
  player = createPlayer<C>(program, {
    ...rest,
    host,
    reducedMotion: reducedMotion ?? system?.matches === true,
    onFrame: (next) => {
      values = next;
      for (const [object, b] of bound) apply(object, b);
      options.onFrame?.(next);
    },
    onCue: onCue ?? ((cue) => playFeedback(cue, options)),
  });
  const headless = player;
  if (start) headless.send(start);

  return {
    ...headless,
    runtime: headless.runtime,
    bind(target, object) {
      bindOne(target, object);
    },
    unbind(object) {
      const b = bound.get(object);
      if (!b) return;
      bound.delete(object);
      restore(object, b);
    },
    destroy() {
      system?.removeEventListener?.("change", onSystemChange);
      for (const [object, b] of bound) restore(object, b);
      bound.clear();
      headless.destroy();
    },
  };
}
