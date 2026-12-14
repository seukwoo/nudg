// The headless player: a runtime driven by a host's clock and frames, for non-DOM hosts.

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { createPlayer, initialValues } from "../src/core/player.ts";
import { toProgram } from "../src/core/to-program.ts";
import { presets } from "../src/core/presets.ts";

/** A fake host: time moves only when we say, frames run when we flush them. */
function fakeHost() {
  let t = 0;
  const queue: (() => void)[] = [];
  return {
    host: { now: () => t, frame: (fn: () => void) => (queue.push(fn), () => queue.splice(queue.indexOf(fn), 1)) },
    advance(dt: number) {
      t += dt;
      const run = queue.splice(0);
      for (const fn of run) fn();
    },
    pending: () => queue.length,
  };
}

test("frames run while values move and stop at rest; values reach the views through onFrame", () => {
  const h = fakeHost();
  const frames: Record<string, unknown>[] = [];
  const p = createPlayer(toProgram(presets.toggle()), { host: h.host, onFrame: (v) => frames.push(v) });
  assert.equal(frames.length, 1, "the initial values are written once");
  assert.equal(p.send("track.tap"), true);
  for (let i = 0; i < 120 && h.pending(); i++) h.advance(1 / 60);
  assert.equal(h.pending(), 0, "no frames requested once settled");
  const last = frames.at(-1)!;
  assert.ok(Math.abs((last["knob.x"] as number) - 20) < 0.01, JSON.stringify(last));
  assert.deepEqual(p.runtime.state(), ["on"]);
});

test("presence: leaving while the way out plays, onExit once it has settled; destroyed players ignore events", () => {
  const h = fakeHost();
  let exits = 0;
  const p = createPlayer(toProgram(presets.toast({ duration: 0 })), { host: h.host, exit: "hidden", onExit: () => exits++ });
  p.send("host.show");
  for (let i = 0; i < 120 && h.pending(); i++) h.advance(1 / 60);
  assert.equal(p.present(), true);
  assert.equal(p.leaving(), false);
  p.send("host.hide");
  assert.equal(p.present(), true, "still present while leaving");
  assert.equal(p.leaving(), true);
  for (let i = 0; i < 120 && h.pending(); i++) h.advance(1 / 60);
  assert.equal(p.present(), false);
  assert.equal(p.leaving(), false, "gone, not leaving");
  assert.equal(exits, 1);
  p.destroy();
  assert.equal(p.send("host.show"), false);
});

test("layout inputs reach the runtime through input()", () => {
  const h = fakeHost();
  const doc = { nudg: "0.4", targets: ["a", "line"], values: { "line.width": { measure: "a.width" } }, initial: "s", states: { s: {} } };
  const p = createPlayer(toProgram(doc), { host: h.host });
  assert.equal(p.input("a.layout.width", 88), true);
  h.advance(1 / 60);
  assert.equal(p.values()["line.width"], 88);
});

test("continuous app inputs update mapped values and reject names the file does not read", () => {
  const h = fakeHost();
  const doc = {
    nudg: "0.5",
    targets: ["ring"],
    values: { "ring.scale": { map: "host.volume", from: [0, 1], to: [1, 1.6] } },
    initial: "active",
    states: { active: {} },
  };
  const p = createPlayer(toProgram(doc), { host: h.host });
  assert.deepEqual(p.runtime.requiredInputs(), ["host.volume"]);
  assert.equal(p.values()["ring.scale"], 1);
  assert.equal(p.input("host.unknown", 0.5), false);
  assert.equal(p.input("host.volume", 0.5), true);
  h.advance(1 / 60);
  assert.equal(p.values()["ring.scale"], 1.3);
});

test("onSettle: once per rest, after the toast is shown though its timer runs, and again after it hides", () => {
  const h = fakeHost();
  const settles: { t: number; state: string[] }[] = [];
  let t = 0;
  const toast = JSON.parse(readFileSync(new URL("../examples/toast.nudg.json", import.meta.url), "utf8"));
  const p = createPlayer(toProgram(toast), { host: h.host, onSettle: (state) => settles.push({ t, state }) });
  const run = (seconds: number) => {
    for (let i = 0; i < seconds * 60; i++) {
      h.advance(1 / 60);
      t += 1 / 60;
    }
  };
  run(0.5);
  assert.equal(settles.length, 0, "nothing moved yet");
  p.send("host.show");
  run(1.5);
  assert.equal(settles.length, 1, "settled while the dismiss timer still runs");
  assert.deepEqual(settles[0].state, ["shown"]);
  assert.ok(settles[0].t > 0.8 && settles[0].t < 1.6, `settled at ${settles[0].t}`);
  run(3);
  assert.equal(settles.length, 2, "and again once hidden");
  assert.deepEqual(settles[1].state, ["hidden"]);
  assert.equal(h.pending(), 0, "no frames once idle");
});

test("onSettle: the host may send events from inside it, even as its clock moves on", () => {
  const h = fakeHost();
  let late = 0;
  const host = { now: () => h.host.now() + late, frame: h.host.frame };
  let settles = 0;
  const p = createPlayer(toProgram(presets.toggle()), {
    host,
    onSettle: () => {
      settles++;
      // The page's clock has moved past the frame's time by the time the host reacts.
      late += 0.001;
      if (settles === 1) p.send("track.tap");
    },
  });
  p.send("track.tap");
  assert.doesNotThrow(() => {
    for (let i = 0; i < 240 && h.pending(); i++) h.advance(1 / 60);
  });
  assert.equal(settles, 2, "the event sent from the first settle moved and settled again");
});

test("onSettle: an interrupted motion reports only the rest after the interruption; a drag doesn't report", () => {
  const h = fakeHost();
  const settles: string[][] = [];
  const p = createPlayer(toProgram(presets.toggle()), { host: h.host, onSettle: (s) => settles.push(s) });
  p.send("track.tap");
  h.advance(0.05);
  p.send("track.tap");
  for (let i = 0; i < 120 && h.pending(); i++) h.advance(1 / 60);
  assert.deepEqual(settles, [["off"]]);

  const drag = JSON.parse(readFileSync(new URL("../examples/toggle-drag.nudg.json", import.meta.url), "utf8"));
  const d = createPlayer(toProgram(drag), { host: h.host, onSettle: (s) => settles.push(s) });
  settles.length = 0;
  d.send("track.dragstart");
  h.advance(1 / 60);
  assert.deepEqual(settles, [["dragging"]], "entering the drag state is a change that settles at once");
  for (let x = 1; x <= 15; x++) {
    d.input("track.drag.x", x);
    h.advance(1 / 60);
  }
  assert.equal(settles.length, 1, "following the finger is not motion to report");
  d.send("track.dragend");
  for (let i = 0; i < 120 && h.pending(); i++) h.advance(1 / 60);
  assert.deepEqual(settles.at(-1), ["on"]);
  assert.equal(settles.length, 2);
});

test("onSettle: a state change with nothing to move settles on the next frame; an unhandled event doesn't", () => {
  const h = fakeHost();
  const settles: string[][] = [];
  const doc = { nudg: "0.1", targets: ["a"], values: { "a.x": 0 }, initial: "one", states: { one: { when: { "a.tap": "two" } }, two: {} } };
  const p = createPlayer(toProgram(doc), { host: h.host, onSettle: (s) => settles.push(s) });
  assert.equal(p.send("a.down"), false);
  h.advance(1 / 60);
  assert.deepEqual(settles, []);
  p.send("a.tap");
  assert.deepEqual(settles, [], "not inside send");
  h.advance(1 / 60);
  assert.deepEqual(settles, [["two"]]);
});

test("a comparison's timeline: steps when due, a shared clock that slows, a fresh run after the pause", async () => {
  const { compareTimeline, readCompareBundle, COMPARE_PAUSE } = await import("../src/core/compare-session.ts");
  const data = readCompareBundle(JSON.parse(readFileSync(new URL("../spec/conformance/programs/toggle-bouncier.compare.json", import.meta.url), "utf8")));
  assert.deepEqual(data.labels, ["now", "bouncier"]);
  assert.equal(data.a.targets.join(), "knob,track");
  let wall = 100;
  const t = compareTimeline(data, () => wall);
  wall += 0.05;
  assert.deepEqual(t.due(), { steps: [], restarted: false });
  wall += 0.06;
  assert.deepEqual(t.due().steps, [{ t: 0.1, event: "track.tap" }]);
  assert.deepEqual(t.due().steps, [], "each step once");
  t.speed = 0.25;
  const before = t.elapsed();
  wall += 0.4;
  assert.ok(Math.abs(t.elapsed() - before - 0.1) < 1e-9, "a quarter of the wall clock");
  t.speed = 1;
  wall += data.until + COMPARE_PAUSE;
  assert.equal(t.due().restarted, true);
  assert.ok(t.elapsed() < 1e-9);
  wall += 0.11;
  assert.equal(t.due().steps.length, 1, "the next run plays the steps again");
  assert.throws(() => readCompareBundle({ nudgCompare: 2 }), /comparison bundle/);
});

test("an event the file can never act on gets a message; target events and handled ones don't", async () => {
  const { handledEvents, unknownEventMessage } = await import("../src/core/observe.ts");
  const program = toProgram(JSON.parse(readFileSync("examples/toast.nudg.json", "utf8")));
  const handled = handledEvents(program);
  const message = (event: string) => unknownEventMessage(program, handled, event);
  assert.match(message("show") ?? "", /send\("show"\) does nothing.*host\.show/);
  assert.match(message("host.open") ?? "", /host\.show/);
  assert.equal(message("host.show"), undefined);
  assert.equal(message(`${program.targets[0]}.down`), undefined, "gestures are derived from target events");
});

test("colors the app names (1.8): shown from the start, moved to when the theme changes", async () => {
  const { colorToHex } = await import("../src/core/color.ts");
  assert.equal(colorToHex("#ABC"), "#abc");
  assert.equal(colorToHex("rgb(229, 231, 235)"), "#e5e7ebff");
  assert.equal(colorToHex("rgba(0 0 0 / 50%)"), "#00000080");
  assert.equal(colorToHex("hsl(240 4% 16%)"), "#27272aff");
  assert.equal(colorToHex("transparent"), "#00000000");
  assert.equal(colorToHex("var(--x)"), undefined);
  assert.equal(colorToHex("rgb(1, 2)"), undefined);

  const program = toProgram({
    nudg: "1.8",
    host: { colors: { surface: { default: "#FFFFFF" } } },
    targets: ["row"],
    values: { "row.color": { color: "surface" } },
    animate: { "row.color": { tween: { duration: 0.2, ease: "linear" } } },
    initial: "idle",
    states: { idle: {} },
  });
  const { initialValues } = await import("../src/core/player.ts");
  assert.equal(initialValues(program)["row.color"], "#ffffff");
  assert.equal(initialValues(program, { colors: { surface: "rgb(17, 24, 39)" } })["row.color"], "#111827");
  const fake = fakeHost();
  const player = createPlayer(program, { host: fake.host, colors: { surface: "#111827" } });
  assert.equal(player.values()["row.color"], "#111827", "the theme's color from the first frame");
  assert.equal(player.color("surface", "rgb(255, 255, 255)"), true);
  fake.advance(0.1);
  const mid = player.values()["row.color"] as string;
  assert.ok(mid !== "#111827" && mid !== "#ffffff", `moving: ${mid}`);
  fake.advance(0.2);
  assert.equal(player.values()["row.color"], "#ffffff");
  assert.equal(player.color("nope", "#000"), false);
  assert.equal(player.color("surface", "not a color"), false);
});

test("inputs given at the start: a bar that reads its share starts there at rest, on the server and in the player (1.17)", () => {
  const bar = toProgram({
    nudg: "1.9",
    host: { events: ["live"], inputs: { share: { range: [0, 1] } } },
    targets: ["content"],
    values: { "content.scaleX": 0 },
    animate: { "content.scaleX": { tween: { duration: 0.4 } } },
    initial: "live",
    states: { live: { set: { "content.scaleX": { input: "host.share" } } } },
  });
  assert.equal(initialValues(bar, { inputs: { "host.share": 0.6 } })["content.scaleX"], 0.6);
  let now = 5;
  const frames: number[] = [];
  const p = createPlayer(bar, { host: { now: () => now, frame: () => () => {} }, inputs: { "host.share": 0.6 }, onFrame: (v) => frames.push(v["content.scaleX"] as number) });
  now = 5.1;
  assert.equal(p.values()["content.scaleX"], 0.6);
  assert.ok(frames.every((v) => v === 0.6), `never from 0: ${frames}`);
  assert.equal(p.runtime.resting(0), true);
  p.destroy();
});
