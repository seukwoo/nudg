// nudg audit: motion outside nudg, what in nudg does it, and gaps nudg can't cover yet.

import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { test } from "node:test";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { audit, formatAudit, unexplained } from "../src/node/audit.ts";

test("audit finds motion outside nudg and names what does it", () => {
  const a = audit([
    { path: "styles.css", text: ".btn { transition: transform .1s ease; }\n.link { transition: color .2s; }\n@keyframes popIn { from { opacity: 0; transform: scale(.8) } to { opacity: 1 } }\n@keyframes spin { to { transform: rotate(360deg) } }\n@keyframes glow {\n  from { box-shadow: 0 0 0 0 red }\n  to { box-shadow: 0 0 8px red }\n}\n@keyframes nope { 50% { transform: translateX(-8px) } }\n@keyframes sweep { to { clip-path: inset(0 0 0 0) } }\n@keyframes ring { from { box-shadow: 0 0 0 0 red } to { box-shadow: 0 0 0 12px transparent } }" },
    { path: "app.tsx", text: 'import { motion } from "framer-motion";\nel.animate([{ opacity: 0 }, { opacity: 1 }], 200);\nel.style.transform = `scale(${s})`;\nel.style.transform = "";\n<div style={{ transition: `opacity ${ms}ms ease` }} />' },
  ]);
  const kinds = a.findings.map((f) => `${f.file}:${f.line} ${f.kind}${f.gap ? " gap" : ""}`);
  assert.deepEqual(kinds, [
    "styles.css:1 css-transition",
    "styles.css:3 css-keyframes",
    "styles.css:4 css-keyframes",
    "styles.css:5 css-keyframes",
    "styles.css:9 css-keyframes",
    "styles.css:10 css-keyframes gap",
    "styles.css:11 css-keyframes",
    "app.tsx:1 motion-library",
    "app.tsx:2 web-animation",
    "app.tsx:3 style-write",
    "app.tsx:5 css-transition",
  ]);
  const use = (line: number, file = "styles.css") => a.findings.find((f) => f.file === file && f.line === line)!.use;
  assert.match(use(3), /useNudgOnce\(presets\.pop/);
  assert.match(use(4), /loop in a state/);
  assert.match(use(5), /shadowBlur/);
  assert.match(use(9), /presets\.shake/);
  assert.match(use(10), /clip-path, which no nudg property moves yet; a custom property/);
  assert.match(use(11), /shadowSpread/);
  assert.equal(a.onNudg, 0);
  assert.equal(a.coverage, 0);
});

test("audit counts nudg uses, the app's own helpers around nudg, and leaves out what is marked or built", () => {
  const a = audit([
    { path: "press.nudg.json", text: '{ "host": { "custom": ["glow"] } }' },
    { path: "motion/sheet.ts", text: 'import { useNudg } from "@nudg/core/react";\nexport function useSheet() { return useNudg(sheet); }\nexport const shake = (el) => playDoc(doc, el);' },
    { path: "Sheet.tsx", text: "const s = useSheet();\nshake(field);\nshake(other);" },
    { path: "glue.ts", text: 'import { playDoc } from "@nudg/core/dom";\nsetTimeout(() => p.destroy(), 900);\nsetTimeout(() => setCount(1), 900);\nrequestAnimationFrame(() => setOffset(drag()));\n// nudg-audit-ignore: a clock\nrequestAnimationFrame(clock);' },
    { path: "meter.ts", text: 'const tick = () => {\n  p.input("host.level", level());\n  requestAnimationFrame(tick);\n};' },
    { path: "bundle.js", text: "x".repeat(4000) + "@keyframes a{}" },
  ]);
  // 1 file, useNudg + playDoc in the helper file, useSheet + shake twice, playDoc import line isn't a call.
  assert.equal(a.onNudg, 1 + 2 + 3);
  assert.deepEqual(a.findings.map((f) => `${f.line} ${f.kind}`), ["2 timer-glue", "4 frame-loop"]);
  assert.equal(a.coverage, 75);
  assert.deepEqual(a.custom, ["glow"]);
  assert.match(formatAudit(a), /^Motion on nudg: 75% \(6 on nudg, 2 outside, in 6 files\)\nCustom properties the app draws itself: glow\./);
});

test("audit flags sound and haptics played by hand, which cues would time with the motion", () => {
  const a = audit([{ path: "sfx.ts", text: 'import { Howl } from "howler";\nnavigator.vibrate(20);\nconst a = new Audio("/pop.mp3");\nawait Haptics.impactAsync(Light);' }]);
  assert.deepEqual(a.findings.map((f) => `${f.line} ${f.kind}`), ["1 feedback", "2 feedback", "3 feedback", "4 feedback"]);
  assert.match(a.findings[0].use, /a cue in the file/);
});

test("audit leaves out code that moves nothing: frame clocks, set-up styles, media playback", () => {
  const a = audit([
    { path: "governor.ts", text: "const step = (ts) => {\n  requestAnimationFrame(step);\n  const s = gov.frame(ts);\n  if (s) apply(s.level);\n};\nrequestAnimationFrame(step);" },
    { path: "log.tsx", text: "if (!raf) raf = requestAnimationFrame(() => { raf = 0; setVersion((v) => v + 1); });" },
    { path: "copy.ts", text: 'const ta = document.createElement("textarea");\nta.value = text;\nta.style.position = "fixed";\nta.style.opacity = "0";' },
    { path: "songs.tsx", text: "const preview = (song) => {\n  const next = new Audio(song.previewUrl);\n};" },
    { path: "toast.tsx", text: "const id = requestAnimationFrame(() => setOn(true));\n<div style={{ opacity: on ? 1 : 0 }} />" },
  ]);
  assert.deepEqual(a.findings.map((f) => `${f.file}:${f.line} ${f.kind}`), ["toast.tsx:1 frame-loop"]);
});

test("the messenger example has all its motion on nudg", () => {
  const out = execFileSync(process.execPath, ["src/cli.ts", "audit", "examples/apps/messenger"], { encoding: "utf8" });
  assert.match(out, /^Motion on nudg: 100% \(\d+ on nudg, 0 outside/);
});

test("audit points theme tints in a transition to colors the app names (1.8)", () => {
  const themed = audit([{ path: "Row.css", text: ".row { background: var(--row-bg); transition: all 0.2s; }\n.row:hover { background: var(--row-hover); }" }]);
  assert.match(themed.findings[0].use, /host\.colors/);
  const plain = audit([{ path: "Row.css", text: ".row { background: #fff; transition: all 0.2s; }" }]);
  assert.doesNotMatch(plain.findings[0].use, /host\.colors/);
});

test("audit reads code, not comments: a note that names navigator.vibrate or a keyframe plays nothing", () => {
  const a = audit([{ path: "haptics.ts", text: '// the adapter plays it: else navigator.vibrate (Android)\n/* no @keyframes pop { } here */\n * new Audio("/x.mp3") in a doc comment\nnavigator.vibrate(20);' }]);
  assert.deepEqual(a.findings.map((f) => `${f.line} ${f.kind}`), ["4 feedback"]);
});

test("audit finds a style object's transition whose value is an expression or a named constant", () => {
  const text = [
    'const grow = "width 700ms cubic-bezier(0.34, 1.56, 0.64, 1)";',
    "const tint = \"background-color 200ms\";",
    'const bar = { width: 0, transition: reduced ? "none" : grow };',
    "const chip = { transition: tint };",
    'const fade = { transition: on ? "opacity 120ms ease" : undefined };',
    'const off = { transition: "none" };',
  ].join("\n");
  const a = audit([{ path: "Widget.tsx", text }]);
  assert.deepEqual(a.findings.map((f) => `${f.line} ${f.kind}`), ["3 css-transition", "5 css-transition"]);
});

test("a line waiting on a nudg issue still counts outside nudg, and --strict passes only when every finding waits", () => {
  const a = audit([{ path: "a.css", text: "/* nudg-audit-waiting seukwoo/nudg#200 */\n@keyframes wipe { to { clip-path: inset(0) } }\n.b { transition: transform .1s; } /* nudg-audit-waiting */\n.c { transition: opacity .1s; } /* nudg-audit-waiting https://github.com/seukwoo/nudg/issues/7 */" }]);
  assert.deepEqual(a.findings.map((f) => `${f.line} ${f.waiting ?? "-"}`), ["2 seukwoo/nudg#200", "3 -", "4 https://github.com/seukwoo/nudg/issues/7"]);
  assert.equal(a.coverage, 0);
  assert.deepEqual(unexplained(a).map((f) => f.line), [3]);
  assert.match(formatAudit(a), /2 of 3 wait on a nudg issue/);
  assert.match(formatAudit(a), /\(waiting on seukwoo\/nudg#200\)/);

  const dir = mkdtempSync(join(tmpdir(), "nudg-audit-"));
  writeFileSync(join(dir, "a.css"), ".b { transition: transform .1s; }\n");
  const run = (...flags: string[]) => {
    try {
      execFileSync(process.execPath, ["src/cli.ts", "audit", dir, ...flags], { encoding: "utf8", stdio: "pipe" });
      return 0;
    } catch (e) {
      return (e as { status: number }).status;
    }
  };
  assert.equal(run(), 0);
  assert.equal(run("--strict"), 1);
  writeFileSync(join(dir, "a.css"), ".b { transition: transform .1s; } /* nudg-audit-waiting #9 */\n");
  assert.equal(run("--strict"), 0);
});
