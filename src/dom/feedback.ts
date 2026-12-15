// What a cue (1.3) plays in a browser: a haptic where the device can, and a sound from the
// host's map. Web Haptics (navigator.playHaptics, in incubation) takes intent names; until it
// ships, Android browsers vibrate a short pattern per intent. Desktop and iOS browsers have
// neither, so haptics there are silent, which the platforms' own guidance allows.
//
// Sounds play through Web Audio: each file is decoded once, and a cue starts it through a gain
// set to its intensity, at a rate set by its pitch. iOS ignores an audio element's volume, so
// Web Audio is what makes a soft bounce quieter there; it also starts without the load lag of a
// fresh element. Where there is no Web Audio, or a file can't be fetched (a cross-origin URL
// without CORS), or it is still decoding, an audio element plays it instead.

import type { FiredCue } from "../core/runtime.ts";

export interface FeedbackOptions {
  /** Sound names to URLs: { pop: "/sfx/pop.mp3" }. A cue whose sound isn't here plays no sound. */
  sounds?: Record<string, string>;
  /** Default true. The app's mute: false plays no sounds. A function is asked at each cue, so it follows the
   *  app's switch while the player runs. */
  sound?: boolean | (() => boolean);
  /** Default true. False plays no haptics (the host's own setting). A function is asked at each cue. */
  haptics?: boolean | (() => boolean);
}

/** Web Haptics' intents, for the nudg intents that have one. */
const WEB_HAPTICS: Record<string, string> = { tick: "tick", select: "tick", light: "hint", soft: "hint", medium: "hint", heavy: "edge", rigid: "edge", align: "align", edge: "edge", success: "align", warning: "edge", error: "edge" };
/** Milliseconds for `navigator.vibrate`, per intent: short for ticks, patterns for outcomes. */
const VIBRATION: Record<string, number | number[]> = { tick: 6, select: 8, light: 10, soft: 12, medium: 16, heavy: 24, rigid: 10, align: 8, edge: 14, success: [10, 50, 14], warning: [18, 60, 18], error: [24, 40, 24, 40, 24] };

/**
 * The `navigator.vibrate` pattern for an intent at an intensity. `vibrate` has no amplitude, so a weaker cue
 * vibrates for less time: each pulse is scaled by 0.35 + 0.65 × intensity (at least 3 ms); pauses keep their length.
 * At intensity 1 the pattern is the intent's own.
 */
export function vibration(name: string, intensity: number): number | number[] | undefined {
  const pattern = VIBRATION[name];
  if (pattern === undefined) return undefined;
  const k = 0.35 + 0.65 * Math.min(1, Math.max(0, intensity));
  const pulse = (ms: number) => Math.max(3, Math.round(ms * k));
  return typeof pattern === "number" ? pulse(pattern) : pattern.map((ms, i) => (i % 2 === 0 ? pulse(ms) : ms));
}

/** Audio elements per URL, loaded once and cloned to overlap: the fallback. */
const loaded = new Map<string, HTMLAudioElement>();
/** Decoded sounds per URL. */
const buffers = new Map<string, AudioBuffer | "loading" | "failed">();
/** The shared context: undefined until a sound needs it, null where there is none. */
let context: AudioContext | null | undefined;

/** A switch: on unless false, or what its function says now. */
const on = (v: boolean | (() => boolean) | undefined) => (typeof v === "function" ? v() !== false : v !== false);
const clamp01 = (n: number) => Math.min(1, Math.max(0, n));

/**
 * The shared AudioContext, made on first use. Where the browser has an audio session (Safari 17)
 * still on "auto", it becomes "ambient": effects follow the silent switch and mix with the
 * person's music instead of stopping it. A host that set its own type keeps it.
 */
function audioContext(): AudioContext | null {
  if (context !== undefined) return context;
  const g = globalThis as typeof globalThis & { webkitAudioContext?: typeof AudioContext };
  const Context = g.AudioContext ?? g.webkitAudioContext;
  if (typeof Context !== "function") return (context = null);
  const session = (globalThis.navigator as Navigator & { audioSession?: { type: string } } | undefined)?.audioSession;
  try {
    if (session && session.type === "auto") session.type = "ambient";
  } catch {}
  try {
    context = new Context();
  } catch {
    return (context = null);
  }
  unlock(context);
  return context;
}

/**
 * A context starts suspended until the page is touched, and iOS suspends it again after an
 * interruption (a call): resume it on the next gesture each time.
 */
function unlock(ctx: AudioContext) {
  if (typeof document === "undefined") return;
  const events = ["pointerdown", "touchend", "keydown", "click"];
  let listening = false;
  const resume = () => {
    if (ctx.state === "running") return stop();
    void ctx.resume().then(() => ctx.state === "running" && stop(), () => {});
  };
  const stop = () => {
    if (!listening) return;
    listening = false;
    for (const e of events) document.removeEventListener(e, resume, true);
  };
  const start = () => {
    if (listening || ctx.state === "running") return;
    listening = true;
    for (const e of events) document.addEventListener(e, resume, { capture: true, passive: true });
  };
  ctx.addEventListener?.("statechange", start);
  start();
}

/** Starts fetching and decoding a sound, once. */
function decode(ctx: AudioContext, url: string) {
  if (buffers.has(url) || typeof fetch !== "function") return;
  buffers.set(url, "loading");
  fetch(url)
    .then((r) => (r.ok ? r.arrayBuffer() : Promise.reject(new Error(String(r.status)))))
    .then((data) => ctx.decodeAudioData(data))
    .then(
      (buffer) => void buffers.set(url, buffer),
      () => void buffers.set(url, "failed"),
    );
}

/**
 * Starts decoding the sounds a player may play, so the first cue of each is on time.
 * Adapters call it when a player starts; nothing happens while `sound` is off.
 */
export function prepareFeedback(options: FeedbackOptions): void {
  if (!options.sounds || !on(options.sound)) return;
  const ctx = audioContext();
  if (ctx) for (const url of Object.values(options.sounds)) decode(ctx, url);
}

export function playFeedback(cue: FiredCue, options: FeedbackOptions): void {
  if (cue.haptic && on(options.haptics) && cue.intensity > 0) haptic(cue.haptic, cue.intensity);
  const url = cue.sound ? options.sounds?.[cue.sound] : undefined;
  if (!url || !on(options.sound) || !(cue.intensity > 0)) return;
  // A pitch in semitones, as a speed change that doesn't keep the pitch.
  const rate = cue.pitch ? Math.pow(2, cue.pitch / 12) : 1;
  const ctx = audioContext();
  if (ctx) {
    const buffer = buffers.get(url);
    if (buffer === undefined) decode(ctx, url);
    if (ctx.state !== "running") void ctx.resume().catch(() => {});
    else if (buffer && typeof buffer === "object") {
      const source = ctx.createBufferSource();
      source.buffer = buffer;
      source.playbackRate.value = rate;
      const gain = ctx.createGain();
      gain.gain.value = clamp01(cue.intensity);
      source.connect(gain);
      gain.connect(ctx.destination);
      source.start();
      return;
    }
  }
  if (typeof Audio !== "function") return;
  let base = loaded.get(url);
  if (!base) loaded.set(url, (base = new Audio(url)));
  const audio = base.cloneNode() as HTMLAudioElement;
  try {
    audio.volume = clamp01(cue.intensity);
  } catch {}
  if (rate !== 1) {
    (audio as HTMLAudioElement & { preservesPitch?: boolean }).preservesPitch = false;
    audio.playbackRate = rate;
  }
  void audio.play().catch(() => {});
}

function haptic(name: string, intensity: number) {
  if (typeof navigator === "undefined") return;
  const nav = navigator as Navigator & { playHaptics?: (effect: string, intensity?: number) => unknown };
  const effect = WEB_HAPTICS[name];
  if (effect && typeof nav.playHaptics === "function") {
    try {
      nav.playHaptics(effect, intensity);
      return;
    } catch {}
  }
  const pattern = vibration(name, intensity);
  if (pattern !== undefined && typeof nav.vibrate === "function") nav.vibrate(pattern);
}
