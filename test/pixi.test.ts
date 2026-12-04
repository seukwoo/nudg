// The Pixi adapter, against objects shaped like Pixi v8 Containers and a ticker whose frames
// run when the test says: values compose with the host's own, pointer events follow the
// shared rules, and destroy gives each object back its own values.

import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { findChrome } from "../src/node/chrome.ts";
import { playPixi, type PixiObject, type PixiPointerEvent } from "../src/pixi/play.ts";
import { toProgram } from "../src/core/to-program.ts";
import { presets } from "../src/core/presets.ts";

function fakeObject(init: Partial<{ x: number; y: number; rotation: number; alpha: number; scale: number; tint: number }> = {}) {
  const listeners = new Map<string, Set<(e: PixiPointerEvent) => void>>();
  const object: PixiObject & { emit(name: string, x?: number, y?: number, id?: number, pointerType?: string): void; count(): number } = {
    x: init.x ?? 0,
    y: init.y ?? 0,
    rotation: init.rotation ?? 0,
    alpha: init.alpha ?? 1,
    scale: { x: init.scale ?? 1, y: init.scale ?? 1 },
    tint: init.tint ?? 0xffffff,
    eventMode: "passive",
    on(name, fn) {
      if (!listeners.has(name)) listeners.set(name, new Set());
      listeners.get(name)!.add(fn);
    },
    off(name, fn) {
      listeners.get(name)?.delete(fn);
    },
    emit(name, x = 0, y = 0, id = 1, pointerType = "touch") {
      for (const fn of [...(listeners.get(name) ?? [])]) fn({ global: { x, y }, pointerId: id, pointerType });
    },
    count: () => [...listeners.values()].reduce((n, s) => n + s.size, 0),
  };
  return object;
}

/** A ticker whose callbacks run on `tick`, with the wall clock advanced by hand. */
function fakeTicker() {
  const fns = new Set<() => void>();
  return {
    ticker: { add: (fn: () => void) => void fns.add(fn), remove: (fn: () => void) => void fns.delete(fn) },
    pending: () => fns.size,
    tick: () => {
      for (const fn of [...fns]) fn();
    },
    async settle(limit = 3) {
      const end = Date.now() + limit * 1000;
      while (fns.size && Date.now() < end) {
        await new Promise((r) => setTimeout(r, 4));
        for (const fn of [...fns]) fn();
      }
    },
  };
}

const showDoc = {
  nudg: "1.9",
  targets: ["card"],
  values: { "card.y": 40, "card.opacity": 0, "card.scale": 0.5, "card.rotation": 0, "card.color": "#000000" },
  animate: Object.fromEntries(["y", "opacity", "scale", "rotation", "color"].map((k) => [`card.${k}`, { spring: { duration: 0.2, bounce: 0 } }])),
  initial: "hidden",
  states: {
    hidden: { when: { "host.show": "shown", "host.hide": "hidden" } },
    shown: { set: { "card.y": 0, "card.opacity": 1, "card.scale": 1, "card.rotation": 90, "card.color": "#ff8800" }, when: { "host.hide": "hidden" } },
  },
};

test("values compose with the host's own: x, y and rotation add, scale and opacity multiply, color tints", async () => {
  const t = fakeTicker();
  const card = fakeObject({ x: 10, y: 100, rotation: 0.5, alpha: 0.8, scale: 2 });
  const p = playPixi(toProgram(showDoc), { bind: { card }, ticker: t.ticker, reducedMotion: false, haptics: false });
  assert.equal(card.y, 140, "the first frame is drawn at bind");
  assert.equal(card.alpha, 0);
  assert.equal(card.scale.x, 1);
  p.send("host.show");
  await new Promise((r) => setTimeout(r, 30));
  for (const fn of [t.tick]) fn();
  assert.ok(card.y > 100.5 && card.y < 139.5, `moving, not jumping: y ${card.y}`);
  await t.settle();
  assert.equal(t.pending(), 0, "no frames requested at rest");
  assert.ok(Math.abs(card.y - 100) < 0.01, `y ${card.y}`);
  assert.equal(card.x, 10, "x is the host's");
  assert.ok(Math.abs(card.alpha - 0.8) < 0.01);
  assert.ok(Math.abs(card.scale.x - 2) < 0.01 && Math.abs(card.scale.y - 2) < 0.01);
  assert.ok(Math.abs(card.rotation - (0.5 + Math.PI / 2)) < 0.01, "degrees become radians on top of the host's rotation");
  assert.equal(card.tint, 0xff8800);
  p.destroy();
  assert.deepEqual([card.y, card.alpha, card.scale.x, card.rotation, card.tint], [100, 0.8, 2, 0.5, 0xffffff], "destroy gives the host's values back");
});

test("a layout pass that moves the object becomes the new base", async () => {
  const t = fakeTicker();
  const card = fakeObject({ y: 100 });
  const p = playPixi(toProgram(showDoc), { bind: { card }, ticker: t.ticker, reducedMotion: false, haptics: false });
  p.send("host.show");
  await t.settle();
  card.y = 300; // the host's layout moved it
  p.send("host.hide");
  await t.settle();
  assert.ok(Math.abs(card.y - 340) < 0.01, `hidden sits 40 below the new place, got ${card.y}`);
  p.destroy();
  assert.equal(card.y, 300);
});

test("pointer: a press and release taps, travel past the slop drags; listeners go on destroy", async () => {
  const t = fakeTicker();
  const track = fakeObject();
  const knob = fakeObject({ x: 5 });
  const states: string[][] = [];
  const p = playPixi(toProgram(presets.toggle()), { bind: { track, knob }, ticker: t.ticker, reducedMotion: false, haptics: false, onState: (s) => states.push(s) });
  assert.equal(track.eventMode, "static", "a target the file presses receives pointer events");
  assert.equal(knob.eventMode, "passive", "one it doesn't is left alone");
  track.emit("pointerdown", 0, 0);
  track.emit("pointerup", 0, 0);
  await t.settle();
  assert.deepEqual(p.runtime.state(), ["on"]);
  assert.ok(Math.abs(knob.x - 25) < 0.01, `knob ${knob.x}`);
  // Released outside: no tap.
  track.emit("pointerdown", 0, 0);
  track.emit("pointerupoutside", 0, 0);
  await t.settle();
  assert.deepEqual(p.runtime.state(), ["on"]);
  // A drag left: the knob follows and the release turns it off.
  track.emit("pointerdown", 20, 0);
  track.emit("globalpointermove", 10, 0);
  track.emit("globalpointermove", 0, 0);
  track.emit("pointerup", 0, 0);
  await t.settle();
  assert.deepEqual(p.runtime.state(), ["off"]);
  assert.ok(states.length >= 2);
  p.destroy();
  assert.equal(track.count(), 0);
  assert.equal(knob.x, 5);
});

test("hover comes from a mouse only; objects bound later are driven; unbind restores", async () => {
  const t = fakeTicker();
  const doc = { nudg: "1.9", targets: ["chip"], values: { "chip.scale": 1 }, initial: "rest",
    states: { rest: { when: { "chip.hoverstart": "over" } }, over: { set: { "chip.scale": 1.2 }, when: { "chip.hoverend": "rest" } } } };
  const first = fakeObject();
  const p = playPixi(toProgram(doc), { bind: { chip: first }, ticker: t.ticker, reducedMotion: false, haptics: false });
  first.emit("pointerover", 0, 0, 1, "touch");
  assert.deepEqual(p.runtime.state(), ["rest"]);
  first.emit("pointerover", 0, 0, 1, "mouse");
  const later = fakeObject({ scale: 3 });
  p.bind("chip", later);
  await t.settle();
  assert.ok(Math.abs(first.scale.x - 1.2) < 0.01);
  assert.ok(Math.abs(later.scale.x - 3.6) < 0.01, `later ${later.scale.x}`);
  p.unbind(later);
  assert.equal(later.scale.x, 3);
  p.destroy();
});

test("properties a Pixi object can't draw are named once and still reach onFrame", () => {
  const warned: string[] = [];
  const warn = console.warn;
  console.warn = (m: string) => void warned.push(m);
  try {
    const doc = { nudg: "1.9", targets: ["panel"], host: { custom: ["n"] }, values: { "panel.width": 100, "panel.custom.n": 3 }, initial: "a", states: { a: {} } };
    let seen: Record<string, unknown> = {};
    const p = playPixi(toProgram(doc), { bind: { panel: fakeObject() }, ticker: fakeTicker().ticker, onFrame: (v) => (seen = v) });
    assert.equal(warned.length, 1);
    assert.match(warned[0], /panel\.width/);
    assert.equal(seen["panel.custom.n"], 3);
    p.destroy();
  } finally {
    console.warn = warn;
  }
});

test("cues go to onCue; reduced motion jumps to the end in a few frames", async () => {
  const t = fakeTicker();
  const doc = { ...showDoc, states: { ...showDoc.states, hidden: { when: { "host.show": { to: "shown", cue: { haptic: "light" } } } } } };
  const cues: string[] = [];
  const card = fakeObject();
  const p = playPixi(toProgram(doc), { bind: { card }, ticker: t.ticker, reducedMotion: true, onCue: (c) => cues.push(c.haptic ?? "") });
  const start = Date.now();
  p.send("host.show");
  await t.settle();
  assert.ok(Date.now() - start < 190, "a 0.15 s tween, not the 0.2 s spring with its tail");
  assert.deepEqual(cues, ["light"]);
  assert.ok(Math.abs(card.alpha - 1) < 0.01);
  p.destroy();
});

const chrome = findChrome();

test("in real Pixi 8, in Chrome: a press scales the button about its pivot, a click on the track switches the toggle and a drag carries the knob", { skip: chrome ? false : "no Chrome found" }, async () => {
  const root = fileURLToPath(new URL("..", import.meta.url));
  execFileSync(`${root}node_modules/.bin/esbuild`, ["test/fixtures/pixi/app.ts", "--bundle", "--format=iife", "--outfile=test/fixtures/pixi/app.bundle.js", "--log-level=error"], { cwd: root });
  const { launchBrowser, waitFor } = await import("../src/node/cdp.ts");
  const { serveIfLocal } = await import("../src/node/observe.ts");
  const { url, close } = await serveIfLocal("test/fixtures/pixi/index.html");
  const browser = await launchBrowser(chrome!);
  const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
  const mouse = (type: string, x: number, y: number) => browser.send("Input.dispatchMouseEvent", { type, x, y, button: "left", buttons: type === "mouseReleased" ? 0 : 1, clickCount: 1, pointerType: "mouse" });
  const read = async () => (await browser.evaluate("JSON.stringify(window.__read())")) as string;
  try {
    await browser.send("Page.navigate", { url });
    await waitFor(() => browser.evaluate("window.__ready ? 'ready' : window.__error ? 'error' : ''"), 15_000);
    assert.equal(await browser.evaluate("window.__error ?? ''"), "");
    await mouse("mouseMoved", 150, 60);
    await mouse("mousePressed", 150, 60);
    await wait(300);
    const down = JSON.parse(await read());
    await mouse("mouseReleased", 150, 60);
    await wait(700);
    const up = JSON.parse(await read());
    assert.equal(down.pressState, "down");
    assert.ok(Math.abs(down.buttonScale - 0.96) < 0.005, `pressed ${down.buttonScale}`);
    assert.equal(down.buttonX, 150, "the host's position is untouched");
    assert.ok(Math.abs(up.buttonScale - 1) < 0.005, `released ${up.buttonScale}`);

    await mouse("mouseMoved", 70, 155);
    await mouse("mousePressed", 70, 155);
    await mouse("mouseReleased", 70, 155);
    await wait(700);
    const on = JSON.parse(await read());
    assert.equal(on.toggle, "on");
    assert.ok(Math.abs(on.knobX - 75) < 0.05, `knob at 55 + 20, got ${on.knobX}`);
    assert.equal(on.trackTint, 0x4ade80, "the mapped color tints the track");

    // A drag back to the left, through Pixi's globalpointermove: the knob follows and the release turns it off.
    await mouse("mouseMoved", 90, 155);
    await mouse("mousePressed", 90, 155);
    for (const x of [84, 76, 68, 60]) await mouse("mouseMoved", x, 155);
    await wait(50);
    const dragging = JSON.parse(await read());
    await mouse("mouseReleased", 60, 155);
    await wait(700);
    const off = JSON.parse(await read());
    assert.ok(dragging.knobX < 74, `the knob follows the drag, got ${dragging.knobX}`);
    assert.equal(off.toggle, "off");
    assert.ok(Math.abs(off.knobX - 55) < 0.05, `back at the host's 55, got ${off.knobX}`);
  } finally {
    await browser.close();
    close();
  }
});
