import { test } from "node:test";
import assert from "node:assert/strict";
import { vibration } from "../src/dom/feedback.ts";
import { findChrome } from "../src/node/chrome.ts";

test("vibrate follows a cue's intensity: shorter pulses for a weaker cue, the intent's own at 1", () => {
  assert.deepEqual(vibration("success", 1), [10, 50, 14]);
  assert.equal(vibration("rigid", 1), 10);
  // a putt (0.3) against a full swing (1): the pulse is about half as long; the pauses keep their length
  assert.equal(vibration("heavy", 0.3), Math.round(24 * (0.35 + 0.65 * 0.3)));
  assert.ok((vibration("heavy", 0.3) as number) < (vibration("heavy", 1) as number));
  assert.deepEqual(vibration("error", 0), [8, 40, 8, 40, 8]);
  assert.equal(vibration("tick", 0), 3, "never shorter than 3 ms");
  assert.equal(vibration("medium", 2), 16, "intensity is clamped to 1");
  assert.equal(vibration("unknown", 1), undefined);
});

test("a function for sound or haptics is asked at each cue, so it follows the app's switch mid-play", async () => {
  const { playFeedback } = await import("../src/dom/feedback.ts");
  const nav = globalThis.navigator as Navigator;
  const had = nav.vibrate;
  const got: unknown[] = [];
  nav.vibrate = ((p: unknown) => (got.push(p), true)) as typeof nav.vibrate;
  try {
    let on = true;
    const options = { haptics: () => on, sound: () => false };
    const cue = { t: 0, haptic: "rigid", intensity: 1, pitch: 0 };
    playFeedback(cue, options);
    on = false;
    playFeedback(cue, options);
    assert.deepEqual(got, [10]);
  } finally {
    nav.vibrate = had;
  }
});

test("numberText: a whole number in the language's format", async () => {
  const { numberText } = await import("../src/dom/text.ts");
  assert.equal(numberText(1234.4, "en"), "1,234");
  assert.equal(numberText(1234.6, "ko"), "1,235");
  assert.equal(numberText(1234, "de"), "1.234");
  assert.equal(numberText(-0.3, "en"), "0");
  assert.equal(numberText(7, "not a language!"), "7");
});

/** A Web Audio stand-in that records what each played sound was given. */
function fakeAudio() {
  const played: { gain: number; rate: number }[] = [];
  const fetched: string[] = [];
  const listeners = new Map<string, () => void>();
  const cut: number[] = [];
  const gains: { gain: { value: number } }[] = [];
  class FakeContext {
    state = "suspended";
    destination = {};
    resume() {
      this.state = "running";
      return Promise.resolve();
    }
    addEventListener() {}
    decodeAudioData(data: ArrayBuffer) {
      return Promise.resolve({ decoded: data.byteLength });
    }
    currentTime = 0;
    createBufferSource() {
      const source = {
        buffer: null,
        playbackRate: { value: 1 },
        gain: { gain: { value: NaN } },
        connect: (g: { gain: { value: number } }) => void (source.gain = g),
        addEventListener() {},
        start: () => played.push({ gain: source.gain.gain.value, rate: source.playbackRate.value }),
        stop: () => cut.push(source.gain.gain.value),
      };
      return source;
    }
    createGain() {
      const gain = {
        gain: { value: 1, setTargetAtTime: (v: number) => void (gain.gain.value = v), setValueAtTime() {}, linearRampToValueAtTime() {} },
        connect() {},
      };
      gains.push(gain);
      return gain;
    }
  }
  const g = globalThis as Record<string, unknown>;
  const saved = { AudioContext: g.AudioContext, fetch: g.fetch, document: g.document, Audio: g.Audio };
  g.AudioContext = FakeContext;
  g.fetch = (url: string) => (fetched.push(url), Promise.resolve({ ok: !url.includes("missing"), arrayBuffer: () => Promise.resolve(new ArrayBuffer(8)) }));
  g.document = { addEventListener: (e: string, fn: () => void) => listeners.set(e, fn), removeEventListener: (e: string) => listeners.delete(e) };
  const elements: { src: string; volume: number }[] = [];
  g.Audio = class {
    volume = 1;
    playbackRate = 1;
    src: string;
    constructor(src: string) {
      this.src = src;
    }
    cloneNode() {
      const a = new (g.Audio as new (src: string) => { volume: number; src: string; play(): Promise<void> })(this.src);
      return a;
    }
    play() {
      elements.push({ src: this.src, volume: this.volume });
      return Promise.resolve();
    }
  };
  const restore = () => Object.assign(g, saved);
  return { played, fetched, listeners, elements, restore, cut, gains };
}

test("cue sounds play through Web Audio: decoded once, intensity as gain, pitch as rate; an element until then", async () => {
  const audio = fakeAudio();
  try {
    // A fresh copy of the module, so its shared context is made with the stand-in.
    const fresh = "../src/dom/feedback.ts?web-audio";
    const { playFeedback, prepareFeedback }: typeof import("../src/dom/feedback.ts") = await import(fresh);
    const options = { sounds: { bounce: "/sfx/bounce.mp3", gone: "/sfx/missing.mp3" } };
    const cue = (sound: string, intensity: number, pitch = 0) => ({ t: 0, sound, intensity, pitch });

    prepareFeedback(options);
    assert.deepEqual(audio.fetched, ["/sfx/bounce.mp3", "/sfx/missing.mp3"], "decoding starts when the player does");
    assert.ok(audio.listeners.has("pointerdown"), "the context waits for a gesture");

    // Before the first touch the context is suspended: an element plays, so nothing is lost.
    playFeedback(cue("bounce", 0.3), options);
    assert.equal(audio.played.length, 0);
    assert.deepEqual(audio.elements, [{ src: "/sfx/bounce.mp3", volume: 0.3 }]);
    await new Promise((r) => setTimeout(r, 0));
    audio.listeners.get("pointerdown")?.();
    await new Promise((r) => setTimeout(r, 0));
    assert.ok(!audio.listeners.has("pointerdown"), "unlocked once running");

    playFeedback(cue("bounce", 0.3), options);
    playFeedback(cue("bounce", 1.4, 12), options);
    playFeedback(cue("bounce", 0), options);
    assert.deepEqual(audio.played, [{ gain: 0.3, rate: 1 }, { gain: 1, rate: 2 }], "a soft bounce is quieter, a silent cue plays nothing");
    assert.equal(audio.fetched.filter((u) => u === "/sfx/bounce.mp3").length, 1, "decoded once");

    // A file Web Audio couldn't fetch still plays as an element.
    playFeedback(cue("gone", 0.5), options);
    assert.equal(audio.elements.at(-1)?.src, "/sfx/missing.mp3");
    playFeedback(cue("bounce", 1), { ...options, sound: () => false });
    assert.equal(audio.played.length, 2, "the app's mute still wins");
  } finally {
    audio.restore();
  }
});

test("in Chrome, a cue sound decodes and plays through a gain at its intensity once the page is touched", { skip: findChrome() ? false : "no Chrome found" }, async () => {
  const { launchBrowser, waitFor } = await import("../src/node/cdp.ts");
  const { serveIfLocal } = await import("../src/node/observe.ts");
  const { url, close } = await serveIfLocal("test/fixtures/host/presence.html");
  const browser = await launchBrowser(findChrome()!);
  try {
    await browser.send("Page.navigate", { url });
    await waitFor(() => browser.evaluate("document.readyState === 'complete' ? 'ready' : ''"), 15_000);
    await browser.evaluate(`(async () => {
      // A 0.1 s silent WAV, so nothing needs to be fetched from elsewhere.
      const rate = 8000, n = 800, b = new DataView(new ArrayBuffer(44 + n));
      const w = (o, s) => [...s].forEach((c, i) => b.setUint8(o + i, c.charCodeAt(0)));
      w(0, "RIFF"); b.setUint32(4, 36 + n, true); w(8, "WAVEfmt "); b.setUint32(16, 16, true); b.setUint16(20, 1, true); b.setUint16(22, 1, true);
      b.setUint32(24, rate, true); b.setUint32(28, rate, true); b.setUint16(32, 1, true); b.setUint16(34, 8, true); w(36, "data"); b.setUint32(40, n, true);
      for (let i = 0; i < n; i++) b.setUint8(44 + i, 128);
      window.__wav = URL.createObjectURL(new Blob([b.buffer], { type: "audio/wav" }));
      window.__started = [];
      const start = AudioBufferSourceNode.prototype.start;
      AudioBufferSourceNode.prototype.start = function (...a) { window.__started.push(this.playbackRate.value); return start.apply(this, a); };
      const gain = AudioContext.prototype.createGain;
      window.__gains = [];
      AudioContext.prototype.createGain = function () { const g = gain.call(this); window.__gains.push(g); return g; };
      const { prepareFeedback, playFeedback } = await import("../../../dist/dom/feedback.js");
      window.__fb = { prepareFeedback, playFeedback, options: { sounds: { putt: window.__wav } } };
      prepareFeedback(window.__fb.options);
    })()`);
    // A real click, so the page has a user gesture.
    for (const type of ["mousePressed", "mouseReleased"]) await browser.send("Input.dispatchMouseEvent", { type, x: 5, y: 5, button: "left", clickCount: 1 });
    await new Promise((r) => setTimeout(r, 300));
    const result = await browser.evaluate(`(() => {
      const { playFeedback, options } = window.__fb;
      // The first gain is the one output every sound goes through; then each cue's own.
      playFeedback({ t: 0, sound: "putt", intensity: 0.25, pitch: -12 }, options);
      return { started: window.__started, gains: window.__gains.slice(1).map((g) => g.gain.value) };
    })()`);
    assert.deepEqual(result, { started: [0.5], gains: [0.25] });
  } finally {
    await browser.close();
    await close();
  }
});

test("sounds: a file's own level, a gap between starts, a cap on voices, and one output level for all", async () => {
  const audio = fakeAudio();
  try {
    const fresh = "../src/dom/feedback.ts?mix";
    const { playFeedback, prepareFeedback, setSoundVolume }: typeof import("../src/dom/feedback.ts") = await import(fresh);
    const options = { sounds: { land: { url: "/sfx/land.mp3", volume: 0.5, gap: 0.05 }, swing: "/sfx/swing.mp3" }, voices: 2 };
    const cue = (sound: string, intensity: number) => ({ t: 0, sound, intensity, pitch: 0 });
    prepareFeedback(options);
    audio.listeners.get("pointerdown")?.();
    await new Promise((r) => setTimeout(r, 0));
    const output = audio.gains[0];

    playFeedback(cue("land", 0.8), options);
    playFeedback(cue("land", 1), options);
    assert.deepEqual(audio.played, [{ gain: 0.4, rate: 1 }], "the file's 0.5 times the cue's 0.8; the second landing within 50 ms plays nothing");
    await new Promise((r) => setTimeout(r, 60));
    playFeedback(cue("land", 1), options);
    playFeedback(cue("swing", 1), options);
    assert.equal(audio.played.length, 3);
    assert.deepEqual(audio.cut, [0.4], "a third voice over the cap of 2 cuts the oldest");

    setSoundVolume(0.25);
    assert.equal(output.gain.value, 0.25, "one output every sound goes through, already playing ones too");
    setSoundVolume(Number.NaN);
    assert.equal(output.gain.value, 1);
  } finally {
    audio.restore();
  }
});
