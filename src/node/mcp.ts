// MCP server over stdio: newline-delimited JSON-RPC 2.0. Exposes the same capabilities
// as the CLI as tools, so an agent can write, check, and look at interactions.

import { auditDir, formatAudit } from "./audit.ts";
import { checkDir, formatCheck } from "./check.ts";
import { formatFromCss, fromCss } from "../core/from-css.ts";
import { formatToCss, toCss } from "../core/to-css.ts";
import { PACKAGE_VERSION, scriptSources } from "./version.ts";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, extname, join, resolve } from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import { compile, type CompileResult } from "../core/compile.ts";
import { compare, compareBundle, compareFrameTimes } from "../core/compare.ts";
import { actionTarget, actionsToEvents, judgeHost } from "../core/observe.ts";
import { contract, contractModule } from "../core/contract.ts";
import { critique } from "../core/critique.ts";
import { plot } from "../core/plot.ts";
import { dragGesture, simulate, unmeasuredIn, type SimulateOptions, type TimedEvent } from "../core/simulate.ts";
import type { Program } from "../core/types.ts";
import { VERSION } from "../core/vocabulary.ts";
import { CHROME_HINT, findChrome, openInBrowser, svgToPng } from "./chrome.ts";
import { measureLayout, measuredNote, snapshotElement, type Measured } from "./snapshot.ts";
import { materializeRevision } from "./git.ts";
import { readLog, record, shareableSummary, shareUrl, struggle, summarize, logPath } from "./log.ts";
import { formatComparison, formatCritique, formatDiagnostic, formatObservation, formatSamples, formatStatus, formatSummary } from "./format.ts";
import { comparePage, lastRuntimeInlined, readWithImports } from "./compare-page.ts";
import { compilePath } from "./load.ts";
import { ACTIONS, checkAction, observe, type HostAction } from "./observe.ts";
import { frameTimes, renderFrames } from "./render.ts";
import { findRecipe, formatRecipe, noStarter, recipeCatalog, recipeSource } from "./recipes.ts";

const PROTOCOL_VERSIONS = ["2025-06-18", "2025-03-26", "2024-11-05"];
const GUIDE = resolve(dirname(fileURLToPath(import.meta.url)), "../../spec/guide.md");


const INSTRUCTIONS = `nudg files (*.nudg.json) describe UI interactions: states, events, and spring or tween motion.
When the person names a standard UI pattern such as a switch, sheet, video chat, or media player, call nudg_recipe first. It gives the expected parts, states, events, host responsibilities, motion and a validated starter without expanding the runtime vocabulary. Before writing a new file, or using fields the file in front of you doesn't show, call nudg_guide. After writing a new file, call nudg_validate and apply its hints until it reports no errors; after editing an existing one, nudg_compare (below) does that check.
When you change motion for a person to judge, call nudg_compare with the version before and after: it says first whether the difference is perceptible, then shows both side by side (real A/B filmstrips when the host page's HTML is given; in a SwiftUI or Compose app, bundle writes it for NudgCompare to play on the app's own views). It also checks the changed version: errors come back with the validator's hints, and guideline warnings the change brings are listed under the headline, so after an edit it replaces separate validate and critique calls. Pass its headline on to the person; if it suggests an exaggerated version, offer that. When nudg_compare says a change has taken several rounds, ask the person once whether they'd share what made it hard; if they agree, call nudg_share with their words and give them the link (they submit it; never claim it was sent). After writing a new file, call nudg_critique once and fix its warnings: it checks the motion against the platforms' guidelines (too slow, late press feedback, invisible, bouncy fades, slow exits). Use nudg_simulate for numbers, nudg_plot for one version's graph, nudg_render for one version's frames. The file says what should happen; nudg_observe says what the real page showed: after wiring a file into an app, or when the person says it doesn't look right, call it with the running page's URL and the file, and report what it found (a page that never shows the motion, an element that unmounts mid-motion, a CSS transition fighting the spring). After building or changing an app's motion, call nudg_check once: fix its forAi list yourself and call it again, then pass on only its headline and the forPerson items (nothing, when there are none). After wiring nudg into an app, call nudg_audit: it lists motion still outside nudg with what replaces it, and gaps nudg can't cover yet. Convert each CSS @keyframes it lists with nudg_from_css, which proves the file moves the same, rather than rewriting it by hand. Where a page runs no JavaScript (a static page sharing a component), keep the nudg file as the source and generate its CSS with nudg_to_css. When wiring a file into an app, use the adapter's own lifecycle and composition (the guide's "Wire it without glue"): onSettle and onExit instead of timers, exit for unmounting after the way out, no style writes or CSS animation on elements nudg moves.`;

type Json = Record<string, unknown>;
type Content = { type: "text"; text: string } | { type: "image"; data: string; mimeType: string };
interface ToolResult {
  content: Content[];
  structuredContent?: Json;
  isError?: boolean;
}

/** Thrown inside a tool to return an error result the model can act on. */
class ToolError extends Error {}

const source = {
  file: { type: "string", description: "Path to a .nudg.json file, relative to the working directory." },
  rev: { type: "string", description: "With `file`: read it as it was at this git revision (HEAD, HEAD~1, a branch) instead of from disk, imports included." },
  source: { type: "string", description: "The file's JSON text, to check before writing it. Imports resolve relative to `path`, or the working directory." },
  path: { type: "string", description: "With `source`: where the text would live, for resolving imports and labeling." },
};
const timing = {
  events: {
    type: "array",
    description:
      "What happens, in time order. Each item is an event { \"event\": \"track.tap\", \"t\": 0.1 }, an input sample { \"input\": \"track.drag.x\", \"value\": 12, \"t\": 0.2 }, or a whole drag { \"drag\": \"track\", \"t\": 0.1, \"until\": 0.3, \"dx\": 20 } (down, dragstart, 60 samples per second, up, dragend).",
    items: {
      type: "object",
      properties: {
        event: { type: "string", description: "target.event, e.g. track.tap" },
        input: { type: "string", description: "target.drag.x or target.drag.y" },
        value: { type: "number", description: "The input's value (with `input`)." },
        drag: { type: "string", description: "Target to drag (with `until` and `dx`/`dy`)." },
        until: { type: ["number", "string"], description: "When the drag is released (with `drag`)." },
        dx: { type: "number", description: "Horizontal travel of the drag, in logical units." },
        dy: { type: "number", description: "Vertical travel of the drag, in logical units." },
        t: { type: ["number", "string"], description: "Seconds, or a string like \"100ms\". For a drag, when it starts." },
      },
      required: ["t"],
    },
  },
  start: { type: "array", items: { type: "string" }, description: "Start in these states instead of initial, e.g. [\"on\"]." },
  layout: { type: "object", additionalProperties: { type: "number" }, description: "What the host would measure (0.4), reported at time 0: { \"tab2.x\": 96, \"tab2.width\": 88, \"underline.x\": 8 }. Measured values without it fall back to their base; compare with url or html measures them on that page." },
  reducedMotion: { type: "boolean", description: "Play as a reduced-motion user would see it: short linear tweens, no kicks (0.3)." },
  until: { type: ["number", "string"], description: "Last time to look at. Default: when everything has come to rest." },
  properties: { type: "array", items: { type: "string" }, description: "Properties to report, e.g. [\"knob.x\"]. Default: all." },
};

const TOOLS = [
  {
    name: "nudg_guide",
    title: "nudg format guide",
    description: "The nudg format in one page: skeleton, vocabulary, motion forms, structure rules, and which field to change for requests like \"bouncier\" or \"snappier\". Read it before writing your first nudg file.",
    inputSchema: { type: "object", properties: {} },
    annotations: { readOnlyHint: true },
  },
  {
    name: "nudg_recipe",
    title: "Resolve a semantic UI recipe",
    description: "Turn a common UI term such as toggle, FAB, sheet, voice call, video chat, or media player into a stable interaction contract: required and optional parts, states, events, continuous inputs, host responsibilities, motion, known format gaps, and a validated starter example. Omit name to list available recipes.",
    inputSchema: {
      type: "object",
      properties: {
        name: { type: "string", description: "Recipe name or human alias, e.g. switch, toggle, video chat, sheet, or audio player." },
        source: { type: "boolean", description: "Include the starter .nudg.json source. Default false." },
      },
    },
    annotations: { readOnlyHint: true },
  },
  {
    name: "nudg_validate",
    title: "Validate a nudg file",
    description: "Check a nudg file. Each problem has a stable code, a JSON pointer path, and a hint that says how to fix it. Pass `file`, or `source` to check text before writing it.",
    inputSchema: { type: "object", properties: source },
    annotations: { readOnlyHint: true },
  },
  {
    name: "nudg_simulate",
    title: "Simulate a nudg file",
    description: "Send events at given times without rendering anything, and get active states and property values over time, plus a per-property summary: min, max, final value, and when it came to rest.",
    inputSchema: {
      type: "object",
      properties: { ...source, ...timing, every: { type: ["number", "string"], description: "Seconds between samples. Default 0.05." } },
    },
    annotations: { readOnlyHint: true },
  },
  {
    name: "nudg_plot",
    title: "Plot motion",
    description: "Draw a motion graph image: each property over time with state bands, events, targets, overshoot (max/min) and settle times. Good for judging feel, e.g. comparing bounce before and after an edit.",
    inputSchema: {
      type: "object",
      properties: { ...source, ...timing, out: { type: "string", description: "Also save the graph here (.svg or .png)." } },
    },
    annotations: { readOnlyHint: false },
  },
  {
    name: "nudg_compare",
    title: "Compare two versions",
    description: "Two versions of an interaction under the same events, for a person to judge. Says first whether anyone would notice the difference (imperceptible / subtle / clear, per property, with what changed: overshoot, settle time, position), then shows both: with `html`, real A/B filmstrips in two rows; otherwise both curves on one graph. If the change is below perception it proposes looking at an exaggerated version first.",
    inputSchema: {
      type: "object",
      properties: {
        a: { type: "object", description: "The current version: { file }, { file, rev } (at a git revision) or { source, path? }. Not needed with `before`.", properties: source },
        b: { type: "object", description: "The changed version: { file }, { file, rev } or { source, path? }. Not needed with `before`.", properties: source },
        labels: { type: "array", items: { type: "string" }, minItems: 2, maxItems: 2, description: "Names for the two versions, default [\"A\", \"B\"]." },
        before: { type: "string", description: "Shorthand with `file`: compare the file at this git revision (HEAD, HEAD~1, a branch) with the file on disk; a and b are then not needed. Labels default to the revision and \"now\"." },
        file: { type: "string", description: "With `before`: the file to compare across revisions." },
        url: { type: "string", description: "The running app's URL (or a local page). The component is snapshotted from it, styles and all, so no html file is needed: real A/B filmstrips, and the side-by-side page, on the real thing. Sizes the file measures and `layout` doesn't give are measured there, so the verdict uses the real ones. Needs Chrome; a and b as files." },
        selector: { type: "string", description: "With url: which element to snapshot. Default: the smallest element holding every bound target (a toggle's track with its knob)." },
        open: { type: "boolean", description: "Open the side-by-side page in the person's browser. Default: once per session; later calls rewrite the same page and the open tab shows it after a reload. true forces a new tab, false never opens (NUDG_OPEN=false also turns it off)." },
        html: { type: "string", description: "The host page with the component's markup, when there is no running app. Gives real A/B filmstrips (needs Chrome) and writes a page the person should open: both versions playing side by side in a loop, with slow motion. Stills can't show feel; that page can. With html, a and b must both be files on disk (write the edited version first). Sizes `layout` doesn't give are measured on this page." },
        page: { type: "string", description: "Where to write that page. Default: next to `out` as .html, else in the temp folder." },
        at: { type: "array", items: { type: ["number", "string"] }, description: "Frame times for the filmstrips." },
        frames: { type: "integer", minimum: 1, maximum: 60, description: "Evenly spaced frames when `at` is not given. Default 6." },
        ...timing,
        out: { type: "string", description: "Also save the picture here (.png; .svg for the graph)." },
        bundle: { type: "string", description: "For a SwiftUI or Compose app: write the comparison (both versions compiled, the events, the verdict) to this .compare.json, for NudgCompare to play side by side on the app's own views. Put it in the app's resources or assets. Instead of html, url and out." },
      },
      required: [],
    },
    annotations: { readOnlyHint: false },
  },
  {
    name: "nudg_render",
    title: "Render frames",
    description: "Draw real frames of the component as one filmstrip image, using the host page's markup and styles (elements with data-nudg names). Needs a local Chrome.",
    inputSchema: {
      type: "object",
      properties: {
        file: source.file,
        html: { type: "string", description: "Page with the component's markup and styles. Its scripts don't run." },
        events: timing.events,
        start: timing.start,
        reducedMotion: timing.reducedMotion,
        at: { type: "array", items: { type: ["number", "string"] }, description: "Frame times. Default: evenly spaced until at rest." },
        frames: { type: "integer", minimum: 1, maximum: 60, description: "Number of evenly spaced frames when `at` is not given. Default 6." },
        until: timing.until,
        out: { type: "string", description: "Also save the PNG here." },
      },
      required: ["file", "html"],
    },
    annotations: { readOnlyHint: false },
  },
  {
    name: "nudg_critique",
    title: "Critique the motion",
    description: "Whether the motion is good, not only valid. Plays every transition from rest and checks it against the platforms' motion guidelines and accessibility rules: transitions that take too long, press feedback that arrives late, changes nobody can see, fades that bounce, exits slower than entrances, auto-dismiss too short to read, dialogs that can't be closed with Escape. Each finding has a JSON pointer, a fix and its source. Call it once after writing or changing a file, and fix the warnings before showing the person.",
    inputSchema: { type: "object", properties: { ...source } },
    annotations: { readOnlyHint: true },
  },
  {
    name: "nudg_audit",
    title: "Where motion lives outside nudg",
    description: "Scans an app's source for motion that isn't on nudg: CSS keyframes and transitions of moving properties, Web Animations, other motion libraries, styles written by hand, frame loops, and timers or document listeners around players. Each finding names what in nudg does it, or is marked a gap when nudg can't yet (report those to the nudg project; build it your own way meanwhile and mark the line `nudg-audit-waiting <issue>`, so it moves once the issue ships). Starts with the share of motion on nudg. Call it after wiring nudg into an app, and before adding motion of your own.",
    inputSchema: { type: "object", properties: { dir: { type: "string", description: "The directory to scan, default the working directory." } } },
    annotations: { readOnlyHint: true },
  },
  {
    name: "nudg_check",
    title: "Check the app's motion",
    description: "One call over a project: every nudg file validated and checked against the platforms' guidelines, and the source audited for motion outside nudg. It returns two lists. forAi: fix these yourself without asking (validation errors, guideline warnings with one right answer, glue nudg replaces), then call nudg_check again. forPerson: what needs the person's taste or decision; ask them, one line each. Pass on only the headline and the person's list; when forPerson is empty you may say nothing about motion at all. When the person keeps a choice, add its code to that file's \"keep\" with a note, so it isn't raised again. Call it after building or changing an app's motion, instead of separate validate, critique and audit calls.",
    inputSchema: { type: "object", properties: { dir: { type: "string", description: "The project directory, default the working directory." } } },
    annotations: { readOnlyHint: true },
  },
  {
    name: "nudg_from_css",
    title: "CSS keyframes to a nudg file",
    description: "Turns one CSS @keyframes (in a .css file or a CSS-in-JS string) into a nudg file, with the duration, delay, timing, iterations and direction read from the animation line that plays it, and proves it moves the same: the largest difference per property over 60 samples. Past the limits (0.5 px, 0.5°, 0.01) it returns no file and names each reason; never approximate around them by hand. Use it for every @keyframes nudg_audit reports instead of rewriting them. When the result offers a spring (keyframes that overshoot), show the person both, with how far the spring strays from the CSS, and ask which to keep; never choose the spring yourself.",
    inputSchema: {
      type: "object",
      properties: {
        path: { type: "string", description: "The source file that holds the @keyframes block." },
        css: { type: "string", description: "The source text instead of a path." },
        name: { type: "string", description: "The @keyframes name." },
        animation: { type: "string", description: "The animation line's timing, when the source has none or it holds values only the app knows, e.g. \"0.6s ease-out\"." },
        target: { type: "string", description: "The nudg target name, default content." },
        values: { type: "object", additionalProperties: { type: "string" }, description: "Values only the app knows, by the expression the source interpolates, e.g. { \"V.accent\": \"#ff6a00\", \"GO_MS\": \"900\" }. Read them from the app's code." },
      },
      required: ["name"],
    },
    annotations: { readOnlyHint: true },
  },
  {
    name: "nudg_to_css",
    title: "A nudg file as plain CSS",
    description: "For a page that runs no JavaScript (a static page that shares a component with the app): the file as plain CSS. A rule per state under a selector the page toggles (or :hover, :active and :focus when the file enters the state on hover, press or focus), transitions carrying each motion (springs as linear()), the way in on mount from @starting-style, colors in oklab(). Checked against nudg's runtime at 60 points and two sizes; differences and what the page loses without a script (drags, timers, kicks, loops, layout from another element) are listed. Don't add a script to a static page yourself: tell the person what it loses and let them decide; when they want it exact, pass script: true for a module that plays the file on nudg's runtime. Ask the person which class or attribute stands for each state when the page has one.",
    inputSchema: {
      type: "object",
      properties: {
        ...source,
        states: { type: "object", additionalProperties: { type: "string" }, description: "A selector per state that matches while it is active, e.g. { \"hidden\": \"[data-closing]\" }. Default [data-nudg-state~=\"<name>\"]." },
        targets: { type: "object", additionalProperties: { type: "string" }, description: "A selector per target, e.g. { \"menu\": \".lnb\" }. Default [data-nudg=\"<name>\"]." },
        mount: { type: "string", description: "The event the element is shown with as it mounts, e.g. host.show: its way in plays from @starting-style." },
        script: { type: "boolean", description: "Also return a script (an ES module) that plays the file on nudg's runtime, exactly, where the page runs JavaScript; the CSS stays the fallback. Only when the person decided the page may load JavaScript." },
        scriptSrc: { type: "string", description: "With script: the URL of a copy of nudg's dist folder the site serves itself, instead of jsDelivr." },
      },
    },
    annotations: { readOnlyHint: true },
  },
  {
    name: "nudg_generate",
    title: "TypeScript contract for the host",
    description: "The TypeScript module `nudg generate` writes beside a file (x.nudg.json -> x.nudg.ts): a types-only interface with the file's targets, handled events, continuous inputs and state paths, imports resolved. Hosts pass it to the adapters, e.g. useNudg<ToggleContract>(toggle), so misspelled names fail to compile. After changing a file's names, write the returned text to that path, or run `nudg generate <file>`.",
    inputSchema: { type: "object", properties: { ...source } },
    annotations: { readOnlyHint: true },
  },
  {
    name: "nudg_share",
    title: "Share usage with the nudg project",
    description: "Prepares a counts-only summary of this machine's nudg log (rounds per change, verdicts, tool calls, versions; no file names, paths, URLs or code) and a link to a prefilled GitHub issue the person can read and submit. Sends nothing by itself. Call it only when the person agreed to share, typically after nudg_compare said a change took several rounds; pass their words as `note`.",
    inputSchema: { type: "object", properties: { note: { type: "string", description: "What the person said made it hard, in their words. Optional." } } },
    annotations: { readOnlyHint: true },
  },
  {
    name: "nudg_observe",
    title: "Observe the real page",
    description: "Host truth. Opens the real page (its scripts run) in headless Chrome, performs actions on the element as a finger or a key would, measures it every frame (translate, scale, rotation, opacity, size, and whether it is still there), and says what the page actually showed. With `file`, judges the page against the file under the same actions: played as the file says, differs, never shown (the element left the page), or nothing moved. Needs a local Chrome.",
    inputSchema: {
      type: "object",
      properties: {
        url: { type: "string", description: "An http(s) URL of the running app, or a local .html path (served from the working directory)." },
        selector: { type: "string", description: "CSS selector of the element to measure; shadow roots are searched. Default, with `file`: [data-nudg=\"<the file's first target>\"]." },
        actions: {
          type: "array",
          description: `What to do, in time order: { "action": "tap", "t": 0.1 }. Actions are ${ACTIONS}. The page's own handlers run, so a click that navigates away will.`,
          items: { type: "object", properties: { action: { type: "string" }, t: { type: ["number", "string"] } }, required: ["action", "t"] },
          minItems: 1,
        },
        file: source.file,
        on: { type: "string", description: "Which of the file's targets the actions are for. Default: the first target that handles them (a toggle's track, not its knob)." },
        events: { ...timing.events, description: "The file's events to judge against. Default: the actions, as the file's events on `on`, at the times they actually happened." },
        start: timing.start,
        reducedMotion: timing.reducedMotion,
        settle: { type: ["number", "string"], description: "Seconds to keep measuring after the last action. Default 1.5." },
        warmup: { type: ["number", "string"], description: "Seconds to let the page's scripts start first. Default 0.5." },
        viewport: { type: "object", properties: { width: { type: "integer" }, height: { type: "integer" } }, description: "Window size, e.g. a phone's 390×844." },
      },
      required: ["url", "actions"],
    },
    annotations: { readOnlyHint: true },
  },
];

export function serveMcp(input: NodeJS.ReadableStream = process.stdin, output: NodeJS.WritableStream = process.stdout): Promise<void> {
  const write = (message: Json) => output.write(JSON.stringify(message) + "\n");
  const lines = createInterface({ input, crlfDelay: Infinity });
  const inflight = new Set<Promise<void>>();

  lines.on("line", (line) => {
    if (!line.trim()) return;
    let message: Json;
    try {
      message = JSON.parse(line);
    } catch {
      write({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "Parse error" } });
      return;
    }
    const task = handle(message)
      .then((response) => {
        if (response) write(response);
      })
      .finally(() => inflight.delete(task));
    inflight.add(task);
  });

  return new Promise((resolveDone) => lines.on("close", () => Promise.all(inflight).then(() => resolveDone())));
}

async function handle(message: Json): Promise<Json | undefined> {
  const { id, method, params } = message as { id?: string | number; method?: string; params?: Json };
  const isRequest = id !== undefined && id !== null;
  const reply = (result: unknown) => ({ jsonrpc: "2.0", id, result });
  const error = (code: number, text: string) => ({ jsonrpc: "2.0", id, error: { code, message: text } });

  if (typeof method !== "string") return isRequest ? error(-32600, "Invalid request") : undefined;
  if (!isRequest) return undefined; // notifications/initialized, cancellations: nothing to do

  switch (method) {
    case "initialize": {
      const requested = (params?.protocolVersion as string) ?? PROTOCOL_VERSIONS[0];
      return reply({
        protocolVersion: PROTOCOL_VERSIONS.includes(requested) ? requested : PROTOCOL_VERSIONS[0],
        capabilities: { tools: { listChanged: false } },
        serverInfo: { name: "nudg", title: "nudg", version: VERSION },
        instructions: INSTRUCTIONS,
      });
    }
    case "ping":
      return reply({});
    case "tools/list":
      return reply({ tools: TOOLS });
    case "tools/call": {
      const name = params?.name as string;
      if (!TOOLS.some((t) => t.name === name)) return error(-32602, `Unknown tool: ${name}`);
      return reply(await callTool(name, (params?.arguments as Json) ?? {}));
    }
    default:
      return error(-32601, `Method not found: ${method}`);
  }
}

async function callTool(name: string, args: Json): Promise<ToolResult> {
  const result = await runTool(name, args);
  logCall(name, args, result);
  if (name === "nudg_compare" && !result.isError) {
    // A change that keeps needing rounds is the one the project most needs to hear about.
    const file = typeof args.file === "string" ? args.file : (args.b as Json | undefined)?.file;
    const hard = typeof file === "string" ? struggle(file) : undefined;
    if (hard && result.content[0]?.type === "text") {
      result.content[0] = text(
        `${result.content[0].text}\n\nThis change has now taken ${hard.rounds} rounds (${hard.verdicts.join(", ")}). Ask the person once, briefly: would they share with the nudg project what made it hard? If yes, call nudg_share with their words as \`note\` and give them the link it returns; they submit it themselves. If no, drop it.`,
      );
    }
  }
  return result;
}

/** One line in the local judge log for the tools that make up the loop. */
function logCall(name: string, args: Json, result: ToolResult): void {
  const tool = name === "nudg_compare" ? "compare" : name === "nudg_observe" ? "observe" : name === "nudg_validate" ? "validate" : undefined;
  if (!tool) return;
  const s = (result.structuredContent ?? {}) as Json;
  const side = (v: unknown) => (v && typeof v === "object" ? ((v as Json).file as string | undefined) ?? ((v as Json).path as string | undefined) ?? "(source)" : undefined);
  const files = tool === "compare" ? (typeof args.file === "string" ? [args.file] : [side(args.a), side(args.b)].filter((f): f is string => !!f)) : [typeof args.file === "string" ? args.file : typeof args.path === "string" ? args.path : "(source)"];
  const judgement = s.judgement as Json | undefined;
  record({
    via: "mcp",
    tool,
    files,
    before: typeof args.before === "string" ? args.before : undefined,
    url: typeof args.url === "string" ? args.url : undefined,
    verdict: result.isError ? undefined : tool === "compare" ? (s.identical ? "identical" : (s.verdict as string | undefined)) : tool === "observe" ? (judgement?.verdict as string | undefined) ?? "measured" : s.ok ? "ok" : "errors",
    headline: tool === "compare" ? (s.headline as string | undefined) : tool === "observe" ? (judgement?.headline as string | undefined) : undefined,
    opened: tool === "compare" ? Boolean(s.opened) : undefined,
    error: result.isError ? result.content[0]?.type === "text" ? result.content[0].text.slice(0, 300) : "error" : undefined,
  });
}

async function runTool(name: string, args: Json): Promise<ToolResult> {
  try {
    switch (name) {
      case "nudg_guide":
        return { content: [text(readFileSync(GUIDE, "utf8"))] };
      case "nudg_recipe": {
        const name = optionalString(args.name, "name");
        if (!name) {
          const recipes = recipeCatalog().recipes;
          return {
            content: [text(recipes.map((recipe) => `${recipe.id}: ${recipe.starter ? "" : "(no starter) "}${recipe.summary}`).join("\n"))],
            structuredContent: { recipes: recipes.map(({ id, aliases, summary, starter }) => ({ id, aliases, summary, starter })) } as unknown as Json,
          };
        }
        const recipe = findRecipe(name);
        if (!recipe) throw new ToolError(`Unknown recipe "${name}". Call nudg_recipe without a name to list recipes and aliases.`);
        if (args.source !== undefined && typeof args.source !== "boolean") throw new ToolError("`source` must be a boolean.");
        const starterSource = args.source ? recipeSource(recipe) : undefined;
        const sourceNote = starterSource ? `\n\nStarter source:\n\`\`\`json\n${starterSource.trim()}\n\`\`\`` : args.source ? `\n\n${noStarter(recipe)}` : "";
        return {
          content: [text(`${formatRecipe(recipe)}${sourceNote}`)],
          structuredContent: { recipe, ...(starterSource ? { source: starterSource } : {}) } as unknown as Json,
        };
      }
      case "nudg_validate":
        return validateTool(args);
      case "nudg_simulate":
        return simulateTool(args);
      case "nudg_plot":
        return await plotTool(args);
      case "nudg_render":
        return await renderTool(args);
      case "nudg_compare":
        return await compareTool(args);
      case "nudg_observe":
        return await observeTool(args);
      case "nudg_critique": {
        const { program, label } = loadProgram(args);
        const { findings, transitions } = critique(program);
        return { content: [text(formatCritique(label, findings, transitions.length))], structuredContent: { findings, transitions: transitions.length } as unknown as Json };
      }
      case "nudg_audit": {
        const dir = optionalString(args.dir, "dir") ?? process.cwd();
        const result = auditDir(dir);
        return { content: [text(formatAudit(result))], structuredContent: result as unknown as Json };
      }
      case "nudg_check": {
        const dir = optionalString(args.dir, "dir") ?? process.cwd();
        const result = checkDir(dir);
        return { content: [text(formatCheck(result))], structuredContent: result as unknown as Json };
      }
      case "nudg_from_css": {
        const name = optionalString(args.name, "name");
        if (!name) throw new Error("name is required: the @keyframes name.");
        const path = optionalString(args.path, "path");
        const css = optionalString(args.css, "css");
        if (!path === !css) throw new Error("Pass the source as path or as css, not both.");
        const result = fromCss(css ?? readFileSync(resolve(path!), "utf8"), name, { animation: optionalString(args.animation, "animation"), target: optionalString(args.target, "target"), values: args.values && typeof args.values === "object" && !Array.isArray(args.values) ? Object.fromEntries(Object.entries(args.values).map(([k, v]) => [k, String(v)])) : undefined });
        let body = formatFromCss(name, result);
        if (result.doc) body += "\n\nThe exact conversion:\n" + JSON.stringify(result.doc, null, 2);
        if (result.spring) body += "\n\nThe spring version (offer it; the person chooses):\n" + JSON.stringify(result.spring.doc, null, 2);
        return { content: [text(body)], structuredContent: result as unknown as Json };
      }
      case "nudg_to_css": {
        const { program, label } = loadProgram(args);
        const map = (v: unknown) => (v && typeof v === "object" && !Array.isArray(v) ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, String(x)])) : undefined);
        const result = toCss(program, { states: map(args.states), targets: map(args.targets), mount: optionalString(args.mount, "mount"), file: label, script: args.script === true ? scriptSources(optionalString(args.scriptSrc, "scriptSrc")) : undefined });
        const body = formatToCss(result) + (result.css ? "\n\n" + result.css : "") + (result.script ? "\n\nThe script (save it beside the CSS as <name>.nudg.js):\n" + result.script : "");
        return { content: [text(body)], structuredContent: result as unknown as Json };
      }
      case "nudg_generate": {
        const { program, label } = loadProgram(args);
        const names = contract(program);
        return { content: [text(contractModule(names, label))], structuredContent: names as unknown as Json };
      }
      case "nudg_share": {
        const summary = summarize(readLog());
        if (summary.compare.calls + summary.observe.calls === 0) return { content: [text("Nothing to share yet: the log has no compare or observe calls" + (logPath() ? "." : " (logging is off: NUDG_LOG=off)."))] };
        const shared = shareableSummary(summary, PACKAGE_VERSION);
        const note = optionalString(args.note, "note");
        const url = shareUrl(shared, note);
        return {
          content: [text(`Give the person this link; it opens a prefilled GitHub issue they can read and submit (nothing is sent until they do):\n${url}\n\nIt contains only:\n${JSON.stringify(shared, null, 2)}${note ? `\n\nand their note: "${note}"` : ""}`)],
          structuredContent: { url, summary: shared, note: note ?? null } as unknown as Json,
        };
      }
    }
    throw new ToolError(`Unknown tool: ${name}`);
  } catch (e) {
    return { content: [text(e instanceof ToolError ? e.message : `nudg failed: ${(e as Error).message}`)], isError: true };
  }
}

function validateTool(args: Json): ToolResult {
  const { label, result } = load(args);
  const ok = !result.diagnostics.some((d) => d.severity === "error");
  const lines = [`${label}: ${formatStatus(result.diagnostics)}`, ...result.diagnostics.map(formatDiagnostic)];
  return { content: [text(lines.join("\n"))], structuredContent: { ok, diagnostics: result.diagnostics } };
}

const unmeasuredNote = (names: string[]) =>
  `Not measured, so falling back to base values: ${names.join(", ")}. Pass layout with the real sizes (from the host's CSS), e.g. { ${names.map((n) => `"${n.replace(".layout.", ".")}": …`).join(", ")} }, or the page as url or html to measure them there.`;

function simulateTool(args: Json): ToolResult {
  const { program, label } = loadProgram(args);
  const options = { ...timingOptions(args, program), every: optionalTime(args.every, "every") };
  const sim = simulate(program, options);
  const keys = options.properties ?? [...program.properties.keys()];
  const unmeasured = unmeasuredIn(program, options.events);
  const note = unmeasured.length ? `\n\n${unmeasuredNote(unmeasured)}` : "";
  const body = `${label}\n\nsummary\n${formatSummary(sim, keys)}${note}\n\n${formatSamples(sim, keys)}`;
  return { content: [text(body)], structuredContent: { summary: sim.summary, unhandled: sim.unhandled, samples: sim.samples, unmeasured } };
}

async function plotTool(args: Json): Promise<ToolResult> {
  const { program, label } = loadProgram(args);
  const options = timingOptions(args, program);
  const result = plot(program, { ...options, title: label });
  const keys = options.properties ?? [...program.properties.keys()];
  const summary = `${label}\n${formatSummary(result.simulation, keys)}`;
  const out = optionalString(args.out, "out");
  const chrome = findChrome();

  if (out && extname(out).toLowerCase() === ".svg") writeFileSync(out, result.svg + "\n");
  if (!chrome) {
    if (out && extname(out).toLowerCase() === ".png") throw new ToolError(`Saving a PNG needs a browser. ${CHROME_HINT}`);
    return {
      content: [text(`${summary}\n\n(No Chrome found, so here is the SVG source. ${CHROME_HINT})\n\n${result.svg}`)],
      structuredContent: { summary: result.simulation.summary, unhandled: result.simulation.unhandled },
    };
  }
  const png = drawPng(result.svg, result.width, result.height, chrome);
  if (png instanceof Error) {
    return { content: [text(`${summary}\n\n(${pictureFailed(png, out)})`)], structuredContent: { summary: result.simulation.summary, unhandled: result.simulation.unhandled } };
  }
  if (out && extname(out).toLowerCase() === ".png") writeFileSync(out, png);
  return {
    content: [text(summary + (out ? `\nsaved ${out}` : "")), { type: "image", data: png.toString("base64"), mimeType: "image/png" }],
    structuredContent: { summary: result.simulation.summary, unhandled: result.simulation.unhandled },
  };
}

/** A graph as PNG bytes, or the reason Chrome couldn't draw it (a busy machine can time it out). */
function drawPng(svg: string, width: number, height: number, chrome: string): Buffer | Error {
  try {
    return withTempFile("graph.png", (path) => {
      svgToPng(svg, width, height, path, chrome);
      return readFileSync(path);
    });
  } catch (e) {
    return e as Error;
  }
}

const pictureFailed = (e: Error, out: string | undefined) =>
  `No picture: ${e.message}. The numbers above are complete without it${out && extname(out).toLowerCase() === ".png" ? `, but ${out} was not written` : ""}; don't retry for the picture, pass the result on.`;

/** Pages this server already opened in the person's browser: one tab per page, not one per call. */
const openedPages = new Set<string>();
/** This server's own folder for pages and snapshots, so sessions don't overwrite each other and one tab stays valid. */
let sessionDir: string | undefined;
const sessionPath = (name: string) => join((sessionDir ??= mkdtempSync(join(tmpdir(), "nudg-session-"))), name);

async function compareTool(args: Json): Promise<ToolResult> {
  const revDirs: string[] = [];
  try {
    return await compareToolInner(args, revDirs);
  } finally {
    for (const dir of revDirs) rmSync(dir, { recursive: true, force: true });
  }
}

async function compareToolInner(args: Json, revDirs: string[]): Promise<ToolResult> {
  // `before` is the shorthand: a = the file at that revision, b = the file on disk.
  const before = optionalString(args.before, "before");
  if (before) {
    if (args.a !== undefined || args.b !== undefined) throw new ToolError("Use `file` with `before`, or `a` and `b`, not both.");
    const file = requiredString(args.file, "file (with before)");
    args = { ...args, a: { file, rev: before }, b: { file } };
  }
  if (typeof args.a !== "object" || args.a === null || typeof args.b !== "object" || args.b === null) throw new ToolError("`a` and `b` are required: { file } or { source }, or `file` with `before`.");
  // A version at a git revision becomes files in a temp folder, so every tool reads it like any other.
  const fromRev = (side: Json, name: string): Json => {
    if (typeof side.rev !== "string") return side;
    const file = requiredString(side.file, `${name}.file (with rev)`);
    const dir = mkdtempSync(join(tmpdir(), "nudg-rev-"));
    revDirs.push(dir);
    try {
      return { ...side, file: materializeRevision(file, side.rev, dir), rev: undefined, label: `${file} @ ${side.rev}` };
    } catch (e) {
      throw new ToolError((e as Error).message);
    }
  };
  const revA = typeof (args.a as Json).rev === "string" ? String((args.a as Json).rev) : undefined;
  const revB = typeof (args.b as Json).rev === "string" ? String((args.b as Json).rev) : undefined;
  args = { ...args, a: fromRev(args.a as Json, "a"), b: fromRev(args.b as Json, "b") };
  const a = loadProgram(args.a as Json);
  const b = loadProgram(args.b as Json);
  if (typeof (args.a as Json).label === "string") a.label = (args.a as Json).label as string;
  if (typeof (args.b as Json).label === "string") b.label = (args.b as Json).label as string;
  const labels = (Array.isArray(args.labels) && args.labels.length === 2 ? args.labels.map(String) : revA || revB ? [revA ?? "A", revB ?? "now"] : ["A", "B"]) as [string, string];
  const options = timingOptions(args, a.program);
  const out = optionalString(args.out, "out");
  const bundle = optionalString(args.bundle, "bundle");
  if (bundle && (args.url !== undefined || args.html !== undefined)) throw new ToolError("bundle is for SwiftUI and Compose apps; drop url and html.");
  const chrome = bundle ? undefined : findChrome();
  let html = optionalString(args.html, "html");
  const url = optionalString(args.url, "url");
  const notes: string[] = [];
  // Sizes the caller didn't pass are measured on the page the person will look at.
  const missing = () => [...new Set([...unmeasuredIn(a.program, options.events), ...unmeasuredIn(b.program, options.events)])];
  const toMeasure = url || html ? missing() : [];
  const useMeasured = (m: Measured | undefined, from: string) => {
    if (!m || !Object.keys(m.layout).length) return;
    options.events.unshift(...Object.entries(m.layout).map(([input, value]) => ({ input, value, t: 0 })));
    notes.push(measuredNote(m, from));
  };
  let snapshotPath: string | undefined;
  if (url) {
    // From the running app: snapshot the component into a temp host page, then it's the html case.
    if (!chrome) throw new ToolError(`url needs a browser to snapshot the page. ${CHROME_HINT}`);
    const snap = await snapshotElement({ url, selector: optionalString(args.selector, "selector"), targets: [...new Set([...a.program.targets, ...b.program.targets])], chrome, measure: toMeasure });
    snapshotPath = sessionPath("snapshot.html");
    writeFileSync(snapshotPath, snap.html);
    html = snapshotPath;
    notes.push(`Snapshot of ${snap.selector} from ${url}: ${snap.fidelity.elements} elements, ${snap.fidelity.declarations} style declarations inlined.`, ...snap.notes);
    useMeasured(snap.measured, url);
  } else if (html && chrome && toMeasure.length) {
    try {
      useMeasured(await measureLayout({ url: html, names: toMeasure, chrome }), html);
    } catch (e) {
      notes.push(`Couldn't measure ${html}: ${(e as Error).message}`);
    }
  }
  const comparison = compare(a.program, b.program, options);
  // A measured sheet with no layout rests at 0 in both versions, so the change can look like none.
  const unmeasured = missing();
  const verdict = !unmeasured.length ? formatComparison(comparison, labels) : comparison.identical ? `${unmeasuredNote(unmeasured)} The versions may differ once measured; call again with layout.\n\n${formatComparison(comparison, labels)}` : `${formatComparison(comparison, labels)}\n\n${unmeasuredNote(unmeasured)}`;
  const text0 = `${labels[0]}: ${a.label}  ${labels[1]}: ${b.label}\n\n${verdict}`;
  const { a: _a, b: _b, ...structured } = comparison;
  if (bundle) {
    // For a native app: the comparison as data, for NudgCompare to play on the app's own views.
    if (!bundle.toLowerCase().endsWith(".json")) throw new ToolError("bundle writes JSON: use a name like toggle.compare.json.");
    if (comparison.identical) return { content: [text(`${text0}\n\nNothing written: the two versions behave identically under these events, so there is nothing to look at.`)], structuredContent: structured as unknown as Json };
    writeFileSync(resolve(bundle), JSON.stringify(compareBundle(comparison, a.program, b.program, options, labels)) + "\n");
    return {
      content: [text(`${text0}\n\nWrote ${resolve(bundle)}. Tell the person to look at it in the app: NudgCompare (SwiftUI, or Compose) plays ${labels[0]} (before) and ${labels[1]} (the change) side by side on their own views, in a loop, with ¼× and ⅒× slow motion; a tap on either side happens on both. Say what the headline says in one sentence.`)],
      structuredContent: { ...(structured as unknown as Record<string, Json>), bundle: resolve(bundle) },
    };
  }

  if (html && comparison.identical) {
    // Nothing a person could judge; don't render, write or open anything.
    return { content: [text(`${text0}${notes.length ? `\n\n${notes.join("\n")}` : ""}\n\nNo page was opened: the two versions behave identically under these events, so there is nothing to look at.`)], structuredContent: { ...(structured as unknown as Json), notes } };
  }
  if (html) {
    if (!chrome) throw new ToolError(`Filmstrips need a browser. ${CHROME_HINT} Drop html for a graph.`);
    const fileA = typeof (args.a as Json).file === "string" ? ((args.a as Json).file as string) : undefined;
    const fileB = typeof (args.b as Json).file === "string" ? ((args.b as Json).file as string) : undefined;
    if (!fileA || !fileB) throw new ToolError(`With ${url ? "url" : "html"}, pass both versions as files (the harness loads them from disk).`);
    const at = Array.isArray(args.at) ? args.at.map((t, i) => time(t, `at[${i}]`)) : [];
    const frames = args.frames === undefined ? 6 : Number(args.frames);
    const chosen = at.length ? { times: [...at].sort((x, y) => x - y), marks: {} } : compareFrameTimes(comparison, frames);
    const { png } = await withTempFileAsync("compare.png", async (path) => {
      await renderFrames({ file: resolve(fileA), label: labels[0], variants: [{ file: resolve(fileB), label: labels[1] }], html: resolve(html), events: options.events, start: options.start, reducedMotion: options.reducedMotion, times: chosen.times, marks: chosen.marks, out: path, chrome, roots: revDirs });
      return { png: readFileSync(path) };
    });
    if (out) writeFileSync(out, png);
    // The page goes next to --out when there is one, else into the temp folder: never into the project unasked.
    const pagePath = resolve(optionalString(args.page, "page") ?? (out ? out.replace(/\.[^.]*$/, "") + ".html" : sessionPath("compare.html")));
    const untilBoth2 = Math.max(comparison.a.samples.at(-1)!.t, comparison.b.samples.at(-1)!.t);
    writeFileSync(pagePath, comparePage({ html: readFileSync(resolve(html), "utf8"), a: readWithImports(fileA), b: readWithImports(fileB), labels, events: options.events, until: untilBoth2, start: options.start, reducedMotion: options.reducedMotion, headline: comparison.headline }));
    // Open once per page per server session: the same path is rewritten on every call, and a
    // tab already open shows the new comparison after a reload. `open: true` forces another tab.
    const openArg = args.open === undefined ? undefined : args.open === true || args.open === "true" ? true : false;
    const alreadyOpen = openedPages.has(pagePath);
    const wantOpen = openArg === true || (openArg === undefined && !alreadyOpen);
    const opened = wantOpen ? openInBrowser(pagePath) : false;
    if (opened) openedPages.add(pagePath);
    const sides = `left is ${labels[0]} (before), right is ${labels[1]} (the change)`;
    const where = opened
      ? `Opened ${pagePath} in the person's browser: ${sides}, both playing in a loop with ¼× and ⅒× slow motion. Tell them to look there and judge; say what the headline says in one sentence.`
      : alreadyOpen && openArg === undefined
        ? `The page at ${pagePath} was rewritten; the tab opened earlier shows this comparison after a reload (${sides}). Tell the person to reload it, or pass open: true for a new tab.`
        : `For the person: open ${pagePath} in a browser. Both versions play side by side in a loop, with ¼× and ⅒× slow motion and live values; stills can't show feel, that page can. Tell them to open it and judge there (${sides}).`;
    const openIt = `${lastRuntimeInlined ? "" : "\n\n(The runtime isn't built here, so the page loads @nudg/core from unpkg; run npm run build for an offline page.)"}${notes.length ? `\n\n${notes.join("\n")}` : ""}\n\n${where}`;
    return { content: [text(text0 + (out ? `\nsaved ${out}` : "") + openIt), { type: "image", data: png.toString("base64"), mimeType: "image/png" }], structuredContent: { ...(structured as unknown as Json), page: pagePath, opened, reused: alreadyOpen && !opened, snapshot: snapshotPath, notes } };
  }

  const graph = plot(a.program, { ...options, against: b.program, labels, title: `${a.label} vs ${b.label}` });
  if (out && extname(out).toLowerCase() === ".svg") writeFileSync(out, graph.svg + "\n");
  if (!chrome) {
    return { content: [text(`${text0}\n\n(No Chrome found, so here is the SVG graph. ${CHROME_HINT})\n\n${graph.svg}`)], structuredContent: structured as unknown as Json };
  }
  const png = drawPng(graph.svg, graph.width, graph.height, chrome);
  // The verdict is the answer; a graph Chrome couldn't draw shouldn't take it away.
  if (png instanceof Error) return { content: [text(`${text0}\n\n(${pictureFailed(png, out)})`)], structuredContent: structured as unknown as Json };
  if (out && extname(out).toLowerCase() === ".png") writeFileSync(out, png);
  return { content: [text(text0 + (out ? `\nsaved ${out}` : "")), { type: "image", data: png.toString("base64"), mimeType: "image/png" }], structuredContent: structured as unknown as Json };
}

async function observeTool(args: Json): Promise<ToolResult> {
  const url = requiredString(args.url, "url");
  const chrome = findChrome();
  if (!chrome) throw new ToolError(`nudg_observe needs a browser. ${CHROME_HINT}`);
  const program = args.file !== undefined || args.source !== undefined ? loadProgram(args).program : undefined;
  const target = program ? [...program.properties.keys()][0]?.split(".")[0] : undefined;
  const selector = optionalString(args.selector, "selector") ?? (target ? `[data-nudg="${target}"]` : undefined);
  if (!selector) throw new ToolError("Pass `selector` (or `file`, whose first target names the element).");
  if (!Array.isArray(args.actions) || args.actions.length === 0) throw new ToolError(`\`actions\` must list at least one { action, t }. Actions are ${ACTIONS}.`);
  const actions: HostAction[] = args.actions.map((a, i) => {
    const item = (typeof a === "object" && a !== null ? a : {}) as Json;
    const action = requiredString(item.action, `actions[${i}].action`);
    const problem = checkAction(action);
    if (problem) throw new ToolError(problem);
    return { action, t: time(item.t, `actions[${i}].t`) };
  });
  const viewport = typeof args.viewport === "object" && args.viewport !== null ? (args.viewport as { width: number; height: number }) : undefined;
  const observation = await observe({ url, selector, actions, chrome, settle: optionalTime(args.settle, "settle"), warmup: optionalTime(args.warmup, "warmup"), viewport });
  let judgement;
  let fileSummary;
  if (program) {
    const options = timingOptions(args, program);
    const on = optionalString(args.on, "on");
    if (on && !program.targets.includes(on)) throw new ToolError(`on: the file has no target "${on}" (it has ${program.targets.join(", ")}).`);
    if (options.events.length === 0) options.events = actionsToEvents((action) => on ?? actionTarget(program, action), observation.series.marks);
    const last = observation.series.samples.at(-1)?.t ?? 0;
    const sim = simulate(program, { ...options, until: options.until ?? Math.max(last, options.events.at(-1)?.t ?? 0) });
    judgement = judgeHost(sim, observation.summary, { target });
    fileSummary = sim.summary;
  }
  const view = { url, selector, summary: observation.summary, marks: observation.series.marks, errors: observation.errors };
  return {
    content: [text(formatObservation(view, judgement))],
    structuredContent: { ok: true, url, selector, marks: observation.series.marks, summary: observation.summary, errors: observation.errors, judgement: judgement as unknown as Json, file: fileSummary as unknown as Json } as Json,
  };
}

async function renderTool(args: Json): Promise<ToolResult> {
  const file = requiredString(args.file, "file");
  const html = requiredString(args.html, "html");
  const { program, label } = loadProgram({ file });
  const chrome = findChrome();
  if (!chrome) throw new ToolError(`nudg_render needs a browser. ${CHROME_HINT} nudg_plot works without one.`);
  const options = timingOptions(args, program);
  const at = Array.isArray(args.at) ? args.at.map((t, i) => time(t, `at[${i}]`)) : [];
  const frames = args.frames === undefined ? 6 : Number(args.frames);
  if (!Number.isInteger(frames) || frames < 1 || frames > 60) throw new ToolError("`frames` must be a whole number from 1 to 60.");
  const times = at.length ? [...at].sort((a, b) => a - b) : frameTimes(program, options, frames);
  const out = optionalString(args.out, "out");

  const { result, png } = await withTempFileAsync("frames.png", async (path) => {
    const result = await renderFrames({ file: resolve(file), html: resolve(html), events: options.events, start: options.start, reducedMotion: options.reducedMotion, times, out: path, chrome });
    return { result, png: readFileSync(path) };
  });
  if (out) writeFileSync(out, png);
  const lines = [label, ...result.frames.map((f) => `  ${f.t.toFixed(3)}s  ${f.state.join("  ")}`)];
  if (result.unbound.length) lines.push(`no element for: ${result.unbound.join(", ")} (add data-nudg="${result.unbound[0]}" to the page)`);
  if (result.unknown.length) lines.push(`not targets in the file: ${result.unknown.join(", ")}`);
  if (out) lines.push(`saved ${out}`);
  return {
    content: [text(lines.join("\n")), { type: "image", data: png.toString("base64"), mimeType: "image/png" }],
    structuredContent: { frames: result.frames, unbound: result.unbound, unknown: result.unknown },
  };
}

function load(args: Json): { label: string; result: CompileResult } {
  if (typeof args.source === "string") {
    const path = resolve(typeof args.path === "string" ? args.path : "inline.nudg.json");
    return { label: typeof args.path === "string" ? args.path : "(source)", result: compile({ path, text: args.source }, readOptional) };
  }
  const file = requiredString(args.file, "file");
  if (readOptional(resolve(file)) === undefined) throw new ToolError(`File not found: ${file} (working directory: ${process.cwd()}).`);
  return { label: file, result: compilePath(resolve(file)) };
}

function loadProgram(args: Json): { label: string; program: Program } {
  const { label, result } = load(args);
  if (!result.program) {
    throw new ToolError([`${label} has errors, so it can't run yet. Fix these, then try again:`, ...result.diagnostics.map(formatDiagnostic)].join("\n"));
  }
  return { label, program: result.program };
}

function timingOptions(args: Json, program: Program): SimulateOptions {
  const raw = args.events ?? [];
  if (!Array.isArray(raw)) throw new ToolError("`events` must be an array of { event, t }.");
  const events: TimedEvent[] = raw.flatMap((e, i): TimedEvent[] => {
    const item = (typeof e === "object" && e !== null ? e : {}) as Json;
    const t = () => time(item.t, `events[${i}].t`);
    if (typeof item.event === "string") return [{ event: item.event, t: t() }];
    if (typeof item.input === "string") {
      if (typeof item.value !== "number") throw new ToolError(`events[${i}] needs a numeric "value" with "input".`);
      return [{ input: item.input, value: item.value, t: t() }];
    }
    if (typeof item.drag === "string") {
      const from = t();
      const to = time(item.until, `events[${i}].until`);
      if (!(to > from)) throw new ToolError(`events[${i}]: "until" must be after "t".`);
      const dx = typeof item.dx === "number" ? item.dx : 0;
      const dy = typeof item.dy === "number" ? item.dy : 0;
      return dragGesture(item.drag, from, to, dx, dy);
    }
    throw new ToolError(`events[${i}] must have "event", "input" or "drag", e.g. { "event": "track.tap", "t": 0.1 }.`);
  });
  let start: string[] | undefined;
  if (args.start !== undefined) {
    if (!Array.isArray(args.start) || args.start.some((p) => typeof p !== "string")) throw new ToolError("`start` must be an array of state paths.");
    start = args.start as string[];
  }
  let properties: string[] | undefined;
  if (args.properties !== undefined) {
    if (!Array.isArray(args.properties) || args.properties.some((p) => typeof p !== "string")) throw new ToolError("`properties` must be an array of names.");
    properties = args.properties as string[];
    const unknown = properties.filter((p) => !program.properties.has(p));
    if (unknown.length) throw new ToolError(`Unknown properties: ${unknown.join(", ")}. This file has ${[...program.properties.keys()].join(", ")}.`);
  }
  const reducedMotion = args.reducedMotion === undefined ? undefined : Boolean(args.reducedMotion);
  if (args.layout !== undefined) {
    if (typeof args.layout !== "object" || args.layout === null || Array.isArray(args.layout)) throw new ToolError("`layout` must map target.measurement to a number, e.g. { \"tab2.x\": 96 }.");
    const layout: TimedEvent[] = [];
    for (const [key, value] of Object.entries(args.layout as Json)) {
      const m = /^([^.]+)\.([A-Za-z]+)$/.exec(key);
      if (!m || typeof value !== "number") throw new ToolError(`layout: "${key}" must be target.measurement with a number, e.g. "tab2.x": 96.`);
      layout.push({ input: `${m[1]}.layout.${m[2]}`, value, t: 0 });
    }
    events.unshift(...layout);
  }
  return { events, start, reducedMotion, until: optionalTime(args.until, "until"), properties };
}

function time(raw: unknown, what: string): number {
  if (typeof raw === "number" && Number.isFinite(raw) && raw >= 0) return raw;
  const m = typeof raw === "string" ? /^(\d+\.?\d*|\.\d+)(ms|s)?$/.exec(raw) : null;
  if (!m) throw new ToolError(`${what} must be seconds (0.1) or a string like "100ms".`);
  return m[2] === "ms" ? Number(m[1]) / 1000 : Number(m[1]);
}

function optionalTime(raw: unknown, what: string): number | undefined {
  return raw === undefined ? undefined : time(raw, what);
}

function requiredString(raw: unknown, what: string): string {
  if (typeof raw !== "string" || !raw) throw new ToolError(`\`${what}\` is required.`);
  return raw;
}

function optionalString(raw: unknown, what: string): string | undefined {
  if (raw === undefined) return undefined;
  return requiredString(raw, what);
}

function text(value: string): Content {
  return { type: "text", text: value };
}

function readOptional(path: string): string | undefined {
  try {
    return readFileSync(path, "utf8");
  } catch {
    return undefined;
  }
}

function withTempFile<T>(name: string, fn: (path: string) => T): T {
  const dir = mkdtempSync(join(tmpdir(), "nudg-mcp-"));
  try {
    return fn(join(dir, name));
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

async function withTempFileAsync<T>(name: string, fn: (path: string) => Promise<T>): Promise<T> {
  const dir = mkdtempSync(join(tmpdir(), "nudg-mcp-"));
  try {
    return await fn(join(dir, name));
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}
