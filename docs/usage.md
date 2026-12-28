# Using nudg

The CLI, the MCP server, the React and DOM adapters, and the platform motion libraries. Install with `npm install @nudg/core` (Node 22.4 or later), or work from a clone, where Node 23.6 or later runs the TypeScript sources directly.

## CLI

`nudg recipe`, `validate`, `simulate`, `plot`, `render`, `compare`, `observe` and `preset` are the same tools an agent gets over MCP. Every command takes `--json` for machine-readable output, and `nudg --help` lists all options. From a clone, run `node src/cli.ts` in place of `npx nudg`.

### validate

Errors carry a stable code, a JSON pointer, and a hint, so an AI can fix its own output. Here a spring has a typo:

```
$ npx nudg validate bad.nudg.json
bad.nudg.json: 2 errors
  error unknown-key at /animate/knob.x/spring/duraton
    Unknown key "duraton".
    hint: Did you mean "duration"?
  error spring-incomplete at /animate/knob.x/spring
    The spring is missing duration.
    hint: Add "duration", or use the default form: "duration" + "bounce".
```

### simulate

Sends events at given times and reports states and values, with no rendering. Tap the toggle at 0.1 s and watch the knob spring across, overshoot slightly, and settle:

```
$ npx nudg simulate examples/toggle.nudg.json --send track.tap@0.1 --every 0.1
t      state  knob.x  track.color
0.000  off    0.000   #d1d5db
0.100  on     0.000   #d1d5db
0.200  on     12.582  #82dc9f
0.300  on     19.910  #4ade80
0.400  on     20.485  #4ade80
...

summary
  knob.x       final 20.000  min 0.000  max 20.567  at rest from 0.835s
  track.color  final #4ade80  at rest from 0.301s
```

Drags are scripted too. `--drag track:14@0.1-0.25` drags on the track 14 units to the right between 0.1 s and 0.25 s, sending `down`, `dragstart`, input samples at 60 per second, `up` and `dragend`:

```sh
npx nudg simulate examples/toggle-drag.nudg.json --drag track:14@0.1-0.25
```

### plot and render

```sh
npx nudg plot examples/like.nudg.json --send heart.tap@0.1 --out like.png
npx nudg render examples/like.nudg.json --html examples/like.html --send heart.tap@0 --out frames.png
```

See [Seeing motion](#seeing-motion) below.
All three also take `--reduced-motion`: springs and tweens become 0.15 s linear tweens, while kicks and entry keyframes are skipped, so you can check what a reduced-motion user sees.

### compare

```sh
nudg compare toggle.nudg.json toggle-bouncier.nudg.json --send track.tap@0.05 --html toggle.html --out compare.png
```

Two versions under the same events, for a person to judge. It speaks first:

```
A clear change: knob.x moves up to 2.1 units differently, settles 0.23 s later, overshoot 0.6 → 1.9 units.

  knob.x: differs by up to 2.11 units at 0.21s (subtle); overshoot 0.57 → 1.90 units; at rest 0.79s → 1.01s (clear).
  track.color: identical.
```

It also checks the change against the platforms' motion guidelines, as `critique` does, and lists only the findings the change brings (a toggle slowed past a second, a fade made bouncy), so one call after an edit covers it. A file with errors isn't compared; the validator's messages come back instead.

With `--html`, the frames aren't only evenly spaced: the moments the verdict talks about are always included and captioned (where each property differs most, each event and 80 ms after it), so the side-by-side shows what the sentence says.

**Against the last commit.** The "before" is usually what git already has:

```sh
nudg compare block-press.nudg.json --before HEAD --send button.tap@0.1 --url http://localhost:5173/ --open
```

`--before <rev>` (HEAD, HEAD~1, a branch, a tag) reads the file and its imports as they were at that revision, so there is no copy to make or clean up; the labels become the revision and "now". Over MCP: `file` with `before`, or `{ file, rev }` on either side.

**From the running app.** When the component lives in an app, there is no host page to point at. Give `compare` the app instead:

```sh
nudg compare block-press.nudg.json block-press-heavier.nudg.json --send button.tap@0.1 --url http://localhost:5173/ --open
```

It snapshots the component from the page (the smallest element holding every bound target, styles inlined; `--select` picks another), writes the side-by-side page from that snapshot, and `--open` opens it. The report says what the snapshot couldn't carry (pseudo-elements, web fonts) and which targets weren't on the page. Over MCP the same is `url`, `selector` and `open`, so one tool call ends with the before/after playing in the person's browser. The page opens once per session; later comparisons rewrite the same page and the open tab shows them after a reload (`open: true` forces a new tab, `open: false` or `NUDG_OPEN=false` never opens). Two versions that behave identically open nothing.

Stills can't show motion. For the person, write a page instead:

```sh
nudg compare toggle.nudg.json toggle-bouncier.nudg.json --send track.tap@0.05 --html toggle.html --out compare.html
```

`compare.html` plays A and B side by side on the real markup, with the same events, in a loop, with the live values under each. Buttons: replay the events, **press both** (a tap on both at once on the first target the file lets you press, with a 0.3 s or 1 s hold), speed 1× / ¼× / ⅒×, pause. A tap or drag on either stage happens on both, as in the playground and the native NudgCompare. The runtime is inlined from the package's build, so the file works offline and from any folder; from a clone, run `npm run build` first, or the page loads the runtime from unpkg.

**In a SwiftUI or Compose app.** There is no page to snapshot, so the comparison travels as data and plays on the app's own view:

```sh
nudg compare Toggle.nudg.json --before HEAD --send track.tap@0.1 --bundle Resources/Toggle.compare.json
```

The bundle holds both versions compiled, the events and the verdict. `NudgCompare` plays it in a preview or a debug screen: the headline first, then before and after side by side through your own view, in a loop, a tap or drag on either side happening on both, with Replay and ¼× / ⅒× slow motion.

```swift
#Preview {
  NudgCompare(try! Comparison.decode(Data(contentsOf: Bundle.main.url(forResource: "Toggle.compare", withExtension: "json")!))) { model in
    ToggleView(model: model)   // your view, taking the player instead of creating it
  }
}
```

```kotlin
NudgCompare(Comparison.decode(assets.open("toggle.compare.json").bufferedReader().readText())) { state ->
    Toggle(state)
}
```

```tsx
import { NudgCompare } from "@nudg/core/native";

<NudgCompare comparison={require("./toggle.compare.json")}>{(nudg) => <Toggle nudg={nudg} />}</NudgCompare>
```

Over MCP the same is `bundle`. Two versions that behave identically write nothing. Checked on an iOS simulator (both sides drawn where the runtime says, and live in a window: both knobs measured every frame, the bouncier one overshooting further, both resting at the target, the loop coming round), on an Android emulator with Compose (the same, from captured pixels, plus a tap mirrored) and with React Native through Expo Go (the same from screenshots, a tap mirrored, ⅒× slowing it down). Not checked inside Xcode's preview canvas itself, which can't be driven from a script; the view it hosts is the one tested.

Each property gets a verdict: **imperceptible** (under a device pixel at 1×, or under about three frames), **subtle**, or **clear**. When nothing crosses the threshold it says so and proposes the next turn: look at an exaggerated version first, then dial it back. With `--html` the picture is real A/B filmstrips in two rows, same markup, same moments; without it, both curves on one graph (solid A, dashed B). `--labels now,bouncier` names the rows.

### audit

```sh
nudg audit src
```

```text
Motion on nudg: 49% (39 on nudg, 40 outside, in 189 files)
24 CSS keyframes, 6 CSS transition, 5 frame loop, ...
nudg covers 38 of 40; 2 need something nudg lacks (marked "gap"): report them to the nudg project rather than working around them.

LastResult.tsx
  310: CSS keyframes: @keyframes snkTrophyDrop { ... }
      → nudg from-css LastResult.tsx snkTrophyDrop (a checked nudg file that moves the same); or useNudgOnce(presets.drop())
```

Where an app's motion lives outside nudg, and what in nudg does each. It reads the source and never runs it. It finds:
- CSS keyframes, and transitions of moving properties;
- Web Animations (`element.animate`) and other motion libraries;
- transforms and opacity written by hand;
- frame loops;
- timers and document listeners around players.

A finding nudg can't replace yet (a keyframe animation of a property no nudg property moves) is marked a gap, to report instead of working around. The first line is the share of motion on nudg: nudg files, calls to the adapters, and calls to the app's own helpers around them, against the findings.

It is a heuristic. A frame loop that feeds a player's `input` isn't counted. Dependencies, builds, tests and minified files are skipped. Mark a deliberate line with a `nudg-audit-ignore` comment on it or just above it.

When nudg can't do something yet, report it as a nudg issue, build it your own way for now, and mark the line with `nudg-audit-waiting <issue>` (`#123`, `seukwoo/nudg#123` or the issue's URL) on it or just above it. It still counts as outside nudg, and the report lists it as waiting, so it moves once the issue ships.

`--strict` exits 1 while anything is outside nudg without such a marker. Run it in CI so new motion lands on nudg:

```sh
nudg audit src --strict
```

`--json` gives the findings as data (with `ok` false where `--strict` fails), and over MCP it is `nudg_audit`.

### from-css

```sh
nudg from-css src/Ceremony.tsx snkRoll --out roll.nudg.json
```

```text
@keyframes snkRoll: converted, within the limits.
  y: at most 0px from the CSS (limit 0.5px)
  scale: at most 0 from the CSS (limit 0.01)
  opacity: at most 0 from the CSS (limit 0.01)
  Play it with useNudgOnce(file) in React, or playDoc(file, element, { start: "host.show", release: "settle" }).
  · "opacity" has no 100% frame: it ends at the element's own value, taken as 1.
  A spring makes the same overshoot and carries on naturally when interrupted, but moves a little differently: y: spring {"duration":0.12,"bounce":0.3}, up to 5.81px from the CSS (16% of its travel).
Write the exact keyframes (e) or the spring (s)? [e]
```

It turns one CSS `@keyframes` block into a nudg file, so moving an app's CSS animations onto nudg is a command per animation instead of a rewrite. The source may be a `.css` file or a CSS-in-JS string.

**What it reads.**
- **The frames:**
  - `transform`, and the `translate`, `rotate` and `scale` properties. A transform list in any order is composed and read back as nudg draws it (translate, rotate, scale), so a translate after a turn becomes the turned translate. Between frames, the proof follows CSS's own function-by-function blending;
  - `opacity`, `width`, `height`, `background-color`;
  - `filter: blur()` and `box-shadow`;
  - `animation-timing-function` inside a frame.
- **The timing:** read from the `animation` line that plays the block (duration, delay, timing function, iteration count, direction, fill mode). `--animation "0.6s ease-out"` gives or overrides it.

**What it writes.** A file in the presets' shape: `hidden` (the first frame) to `shown` (the last) on `host.show`, with entry keyframes in between (format 1.5).
- A percentage translate becomes a measure of the element's own size (`translateX(-100%)` → `{ "measure": "content.width", "times": -1 }`).
- A frame's timing function becomes that frame's `ease`.
- A delay becomes a hold at the first frame.
- A whole iteration count is unrolled.
- `infinite` becomes a loop, and `alternate` a cycle out and back.

**The proof.** It compiles the file, plays it, and samples the CSS and nudg at 60 points, at two element sizes. It writes the file only within 0.5 px, 0.5° and 0.01. Past the limits it writes nothing and says why:
- a transform path that curves away from nudg's between frames (a large turn with a translate after it);
- a skew (a rotate after a non-uniform scale), measured as how far a corner leans;
- `steps()`;
- more than one outer or more than one inset shadow;
- a property no nudg property moves;
- a value only the app knows (`${...}`, `var()`), unless you give it: `--set "V.accent=#ff6a00"` puts it in where the source interpolates it (over MCP, `values`). `color-mix(in srgb, …)` is computed as CSS mixes it.

Colors are a note rather than a limit: CSS blends in sRGB and nudg in OKLab, so the colors in between differ by design.

**A spring, when the keyframes overshoot.** Keyframes that pass their end and come back (1 → 1.32 → 0.94 → 1.06 → 1) are a spring written out by hand. A spring carries on naturally when the motion is interrupted, but it moves a little differently. So the tool offers a fitted one beside the exact conversion and says how far it strays:
- in a terminal it asks;
- `--spring` or `--exact` decides in advance;
- over MCP (`nudg_from_css`) both come back, and the agent asks the person.

`--json` gives the whole result as data.

### to-css

```sh
nudg to-css menu.nudg.json --mount host.show --state "hidden=[data-closing]" --target menu=.lnb --target dim=.lnb-dim --out menu.css
```

```text
Written: 3 changes checked against nudg's runtime at 60 points and two sizes; all within 0.5 px, 0.5°, 0.01.
```

```css
.lnb {
  translate: 0px 0px;
  transition: translate 0.22s cubic-bezier(0.2, 0.9, 0.25, 1.05);
}
@starting-style {
  .lnb { translate: -100% 0px; }
}
:is([data-closing]) .lnb, .lnb:is([data-closing]) {
  translate: -100% 0px;
  transition: translate 0.16s cubic-bezier(0.42, 0, 1, 1);
}
```

The other direction from `from-css`: a nudg file as plain CSS, for a page that runs no JavaScript (a static page that shares a side menu with the app). The file stays the one source; regenerate the CSS when it changes.

**What it writes.**
- **A rule per state.** The element's own rule holds the state it rests in. Every other state is a rule under a selector that matches while it is active: `--state name=selector` names a class or attribute the page toggles, on the element or an ancestor. A state the file enters on hover, press or focus and leaves on its end becomes `:hover`, `:active` or `:focus` by itself. Otherwise the state is `[data-nudg-state~="<name>"]`, and the report says to set it.
- **Transitions** with each motion: a tween as `cubic-bezier()`, a spring as `linear()` with enough points to stay within the limits. Properties go to `translate`, `rotate` and `scale` (each moving on its own, as in nudg), `opacity`, `width`, `height`, `background-color`, `box-shadow` and `filter`. Colors are written in `oklab()`, so the browser blends them as nudg does.
- **The way in on mount.** `--mount host.show` names the event the element is shown with (an adapter's `start`): the element rests where that event leads, and `@starting-style` holds where it starts, so it plays in as it mounts (Chrome 117, Safari 17.5, Firefox 129).
- **Sizes from the element itself.** A value measured from the element's own width (x) or height (y) becomes a percentage of `translate`: `-100%`.
- **Values that follow the scroll** (a `map` from `<scroller>.scroll.y` or `.x`): a scroll-driven animation on the scroller's own timeline (`scroll-timeline`, `animation-timeline`, `animation-range` over the map's points), so a header shrinks as the list scrolls with no script. Inside `@supports`, so where scroll-driven animations aren't supported (before Chrome 115, Safari 26) the values stay as at the top.
- **Loops** (1.21): a state's `loop` becomes a CSS animation on the state's rule, `infinite`, with its delay. Its keyframes are the values the state shows over one cycle, sampled from nudg's runtime, with a keyframe's own ease as its `animation-timing-function`; loops on one CSS property (x and y on `translate`) share an animation when their timing is the same. A blink, a pulse or typing dots run on a page with no script.
- **Reduced motion:** a short linear transition, as nudg's runtime does, and loops stop, except one that only fades (format 1.1 and later).
- A header comment marks the file as generated, and `nudg audit` counts it as on nudg; editing it by hand drops the header.

**The proof.** For every change of state (and the mount), and two cycles of every loop, it plays nudg's runtime and the CSS's own timing, as the CSS declares them, at 60 points and two element sizes. With `--out`, it writes only within 0.5 px, 0.5° and 0.01. A change CSS can't follow exactly is listed with how far and when: a property that moves into a state differently depending on where it came from (CSS takes one timing per state), or a map with more than two points. A loop is checked while it runs, and its way out from the start of a cycle: browsers stop an animation without a transition from where it was, so a state left mid-cycle jumps there (reported).

**With a script (`--script menu.nudg.js`).** Where the page may run JavaScript (the person decides), the tool also writes a small ES module that plays the file on nudg's runtime, so the page moves exactly as the file says, and everything below comes back: drags, snapping to the nearest state, timers, kicks, loops, cues, particles. It imports nudg's DOM player (from jsDelivr at this version, bundled and minified, or from your own copy of `dist` with `--script-src /vendor/nudg/dist`) and the compiled file, binds the same selectors, and plays the mount event. A state the page shows with its own class or attribute is followed: when `[data-closing]` appears, the script sends the event the file closes on. The CSS stays as the fallback where the script doesn't run: each rule applies only while `<html>` lacks `data-nudg-live`, which the script sets. To keep the CSS from playing first, set it in the page's head before the stylesheet:

```html
<script>document.documentElement.setAttribute("data-nudg-live", "")</script>
<link rel="stylesheet" href="menu.css">
<script type="module" src="menu.nudg.js"></script>
```

**What the page loses without a script.** Listed, not worked around: following a drag, settling on the nearest state, timers, entry kicks and keyframes, a smooth way out of a loop left mid-cycle, cues, particles, delays read from an input, maps from inputs other than a scroll offset, and values measured from another element (the whole file is then left on nudg's runtime). Whether a static page gets a script is the person's decision.

Over MCP, `nudg_to_css` returns the report and the CSS.

### check

```sh
nudg check src
```

```text
43 nudg files, 86 transitions, 89% of the app's motion on nudg. 11 need you: motion/Ceremony-snkGo.nudg.json: hidden → shown on host.show: content.scale takes 0.78 s to settle. (and 10 more)
```

It checks everything about an app's motion in one call:
- it validates every nudg file;
- it checks each file against the platforms' guidelines (as `critique` does);
- it audits the source for motion outside nudg (as `audit` does).

Instead of one report, it returns two lists, by who acts:
- **For the AI.** What has one right answer: a file that doesn't validate, press feedback that comes late, a change nobody can see, a fade that bounces, a dialog Escape can't close, and glue nudg replaces. An agent fixes these without asking and runs `check` again.
- **For the person.** What can be a choice: a transition that takes long, a slow exit, an auto-dismiss too short to read, and motion nudg can't do yet. Each item is one line, to ask about.

The first line is the only thing a person needs to read. When nothing needs them, it says so, and an agent may say nothing about motion at all.

When the person keeps a choice ("the ceremony is long on purpose"), add its code to the file's `"keep"` with a note (format 1.7). `check` and `critique` then count it as kept and don't ask again. The [spec](spec.md#kept-decisions-17) lists which codes go where; the table is fixed, so an agent can't route around the person.

It exits 1 on a validation error or anything for the person, so CI can run it. `--json` gives both lists as data, and over MCP it is `nudg_check`. It doesn't open the running app; `observe` still does that, one page at a time.

### critique

```sh
nudg critique toast.nudg.json
```

Valid isn't the same as good. `critique` plays every transition from rest and checks it against the platforms' motion guidelines and accessibility rules:

```
toast.nudg.json: 0 warnings, 0 suggestions (5 transitions checked).
```

The toast passes because its 3 s timer pauses for hover, focus and app suspension. The same timer without 0.7 `pause` pairs produces `short-timeout` with its WCAG source and a concrete fix.

| Code | When |
|---|---|
| `slow-transition` | A transition takes 0.6 s or more to settle, as far as a person can see (a warning from 1 s). |
| `late-feedback` | A press (`down`) gets less than 90% of its feedback within 0.15 s. |
| `invisible-change` | Everything a transition moves stays under a pixel or 2%. |
| `bouncy-fade` | Opacity or a color springs with overshoot, which is clipped and only delays settling. |
| `slow-exit` | Going back to the initial state takes clearly longer than leaving it (not a press's release). |
| `short-timeout` | Something shown goes away by itself in under 4 s without a pause mechanism. |
| `no-escape` | A dialog, sheet, menu or popover can be closed, but not with Escape. |

Findings are warnings or suggestions, never errors; `--strict` exits 1 on warnings, for CI. Over MCP it is `nudg_critique`, and the server tells the agent to run it after every change.

### upgrade

```sh
nudg upgrade toggle.nudg.json             # 0.1 → 1.2, the rest of the file as written
nudg upgrade src/**/*.nudg.json --check   # CI: exit 1 if a file declares an older format
```

Raises each file's `"nudg"` version to the current format, 1.2, once the file validates. Every format is a superset of the one before and nothing in the file changes. 1.0 froze 0.18; 1.1 changes one behavior, and only under reduced motion: opacity loops keep playing ([spec](spec.md#reduced-motion)); 1.2 adds a delay read from an app input ([spec](spec.md#delay)). Runtimes keep reading older files with their own rules, so upgrading is a choice, not a requirement.

### generate

```sh
nudg generate toggle.nudg.json            # writes toggle.nudg.ts beside it
nudg generate src/**/*.nudg.json --check  # CI: exit 1 if a module is missing or stale
```

Writes a types-only TypeScript module with the file's targets, handled events, continuous inputs and state paths (imports included), as one interface named after the file. When the file declares `host` (format 0.13), its app events and inputs are exactly the declared ones:

```ts
import toggle from "./toggle.nudg.json";
import type { ToggleContract } from "./toggle.nudg.ts";

const { bind, send, input } = useNudg<ToggleContract>(toggle);
send("host.chek"); // type error: not an event the file handles
```

The React, React Native, DOM (`play`, `playDoc`) and headless (`createPlayer`) APIs take the contract as a type argument; without one, any string is accepted as before. `--check` writes nothing; it fails when a module is missing or differs from what would be generated, so run it in CI and commit the module. Reformatting the JSON doesn't make a module stale; changing a name does. `--out <file.ts>` names the output for a single file. The MCP tool `nudg_generate` returns the same text.

### observe

The file says what should happen. `observe` says what the real page showed:

```sh
nudg observe http://localhost:5173/ --file block-press.nudg.json --do tap@0.1
nudg observe examples/button-press.html --select '[data-nudg="button"]' --do down@0.1 --do up@0.5
```

It opens the page in headless Chrome with its scripts running (a local `.html` is served from the working directory), performs the actions as a finger or a key would (`down`, `up`, `tap`, `hover`, `leave`, `key:escape`, ...), measures the element every frame (translate, scale, rotation, opacity, size, and whether it is still in the page), and reports:

```
The element left the page at 0.18s, mid-motion: what the file plays after that is never shown.

#btn on unmount.html, after down at 0.10s, up at 0.18s:
  scale: 0.974 … 1.000; final 0.974; still moving at the end
  the element left the page at 0.18s
```

With `--file` it judges the page against the file under the same actions, at the times they actually happened: **played** as the file says, **differs** (a CSS transition on the same property, a re-render that resets the element, a stale build), **never shown** (the element unmounted mid-motion; one that leaves after the motion settled is fine), **nothing moved** (the element isn't bound, or the actions don't reach it), or **unmeasured** (nothing of the target could be measured; colors can't be yet). The actions become the file's events on the first target that handles them (a toggle's track, not its knob); `--on <target>` overrides that, `--send` overrides the events. `--select` defaults to `[data-nudg="<the file's first animated target>"]`; `--settle` and `--warmup` set how long to measure after the last action and how long to let the page start; `--viewport 390x844` sets the window. Exit codes: 0 the page played the file, 1 it didn't, 2 it couldn't be observed (no element, no Chrome, bad options). If the page threw, the report says so first.

### preset

```sh
nudg preset press > press.nudg.json
nudg preset toast --options '{"duration": 5}'
```

Prints a preset (`press`, `hover`, `toggle`, `toast`, `appear`, `pop`, `drop`, `shake`) as a nudg file. The same presets are `presets.*` in `@nudg/core` and `@nudg/core/react`, for use without a file: `useNudg(presets.press())`, `playDoc(presets.hover(), element)`.

### recipe

```sh
nudg recipe
nudg recipe "video chat"
nudg recipe sheet --json
nudg recipe toggle --source > toggle.nudg.json
nudg recipe --gaps
```

With no name, lists the semantic interaction contracts. A name or alias returns the recipe's parts, states, events, inputs, host responsibilities, motion, starter and known format gaps. `--source` prints the validated starter `.nudg.json` instead, with a `"$schema"` link to its version's schema so editors check it and an agent can look up what each field means (`nudg upgrade` moves the link along with the version). Recipes the format can't express yet have no starter: they still give the contract, and their gaps say which part the host does. `--gaps` counts those gaps across the catalog, most needed first, which is how the next motion primitive is chosen. The same lookup is available to agents as `nudg_recipe`; the package exports the raw catalog as `@nudg/core/recipes.json` and its schema as `@nudg/core/recipes.schema.json`.

### Layout without a page

`simulate`, `plot` and `compare` take what the page would measure, for files that use `measure` (0.4):

```sh
nudg simulate tabs.nudg.json --send tab2.tap@0.1 --layout underline.x=8,tab1.x=8,tab1.width=74,tab2.x=86,tab2.width=88
```

Each `target.measurement=value` is reported at time 0. Without it, measured values fall back to their base, and the output lists what's missing. `render` and `observe` measure the real page instead, and `compare --url` or `--html` measures there the sizes `--layout` doesn't give, so the verdict uses the page's real ones. Over MCP the same is `layout: { "tab2.x": 86, ... }`.
### log

```sh
nudg log            # what the judge loop looked like on this machine
nudg log --json     # the same, for an issue or a script
```

Every `compare`, `observe` and `validate`, from the CLI or the MCP server, appends one line to `~/.nudg/log.jsonl`: the tool, the files, the verdict, whether a page opened. `nudg log` summarizes it, above all **rounds per change**: how many times the same file was compared again within 15 minutes before the work moved on. One round means the person judged the change at the first look. It also counts rounds that showed nothing anyone could see. The log never leaves the machine on its own; `NUDG_LOG=off` turns it off, `NUDG_LOG=<file>` moves it, `nudg log --clear` empties it.

To help the project, `nudg log --share` prints exactly what it would share (counts only: rounds per change, verdicts, tool calls, nudg and Node versions; no file names, paths, URLs or code) and opens a prefilled GitHub issue for you to read and submit. That is how nudg learns whether the loop takes one round or five. When a change reaches three rounds, nudg asks right then (the CLI prints the command; over MCP the agent asks and `nudg_share` gives the person the link with their note): those are the changes the project most needs to hear about. `--note "..."` adds a line in your words.

### skill

```sh
nudg skill          # ./.claude/skills/nudg/SKILL.md, for this project
nudg skill --user   # ~/.claude/skills/nudg/SKILL.md, for every project
```

Installs a Claude Code skill that teaches the agent the loop: validate, compare against `HEAD` on the running app, pass the headline on, exaggerate first when nothing would be noticed, observe the real page. `--print` shows it without writing.

## MCP server

`nudg mcp` serves the same capabilities as tools over stdio, with no dependencies:

| Tool | What it does |
|---|---|
| `nudg_guide` | The format on one page, including which field to change for "bouncier", "snappier", and so on. |
| `nudg_validate` | Diagnostics with codes, JSON pointers and fix hints. Takes a `file`, or `source` to check text before writing it. |
| `nudg_simulate` | States and values over time for a list of events, with a per-property summary. |
| `nudg_plot` | A motion graph image. |
| `nudg_compare` | Two versions under the same events: a perceptibility verdict first (imperceptible / subtle / clear, per property), then real A/B filmstrips (with `html`; both versions as files) or one graph with both curves. With `html` it also writes the side-by-side page (its path is in the result; `page` chooses it) and tells the person to open it. Proposes an exaggerated version when nothing would be noticed. |
| `nudg_render` | Real frames of the component as a filmstrip image, from the host page (needs Chrome). |
| `nudg_critique` | Whether the motion is good: every transition checked against the platforms' motion guidelines and accessibility rules, each finding with a pointer, a fix and its source. |
| `nudg_generate` | The TypeScript contract module for a file's targets, events, inputs and states, as `nudg generate` writes it. |
| `nudg_share` | Prepares a counts-only usage summary and a prefilled GitHub issue link, with the person's note, for them to submit. Sends nothing by itself. |
| `nudg_observe` | Host truth: opens the running page, performs actions, measures the element every frame, and judges what the page showed against the file (played / differs / never shown / nothing moved). |

To use it from Claude Code (paths relative to the project the agent works in):

```sh
claude mcp add nudg -- npx -y @nudg/core mcp
```

Other clients take the same command: `{ "command": "npx", "args": ["-y", "@nudg/core", "mcp"] }`. From a clone, use `node /path/to/nudg/src/cli.ts mcp` instead.

The server process lives as long as the client's session, so a newly published version is picked up only when the client reconnects (restart the session, or `/mcp` reconnect in Claude Code). Until then the tools are the version that was running when the session started.

## The editing contract for AI tools

nudg has one contract for anything that writes or edits its files, an AI coding tool or a person's editor. It ships in the package; there is no second prompt format to keep in step.

| Part | Where | What it promises |
|---|---|---|
| JSON Schema | `@nudg/core/schema.json` (the latest format), `spec/nudg-<format>.schema.json` for each format | Structure and vocabulary for completion and early checks. Put `"$schema": "https://unpkg.com/@nudg/core/spec/nudg-1.0.schema.json"` in a file to get it in any JSON editor. |
| Validator | `nudg validate`, `nudg_validate`, `compile()` | The authority: every problem has a stable `code`, a JSON pointer `path` and a `hint` that says how to fix it. Codes are listed in [the error reference](errors.md), part of the spec and covered by the conformance suite, so an agent can rely on them across releases. |
| Agent guide | `@nudg/core/guide.md`, `nudg_guide` | The format on one page, and which field each feel word changes ("bouncier" is `bounce`). It is versioned with the package and describes the formats this package accepts. |
| Recipes | `@nudg/core/recipes.json`, `nudg recipe`, `nudg_recipe` | Interaction contracts for UI words (sheet, toast, video chat): parts, states, events, inputs, host duties, known gaps and a validated starter. |
| Judge loop | `nudg skill`, the MCP server's instructions | When to validate, critique, compare against `HEAD` and observe the real page, so the person judges by looking. |
| Host names | `nudg generate`, `nudg_generate` | The file's targets, events, inputs and states as TypeScript types, so host code can't drift from the file. |

A file declares its format (`"nudg": "1.2"`); a runtime reads every older format, and the validator rejects fields newer than the declared one with a hint to raise it. Use the schema for completion and the validator for truth: where they disagree, the validator is right and the schema is the bug.

## React adapter

```tsx
import { useNudg } from "@nudg/core/react";
import toggle from "./toggle-drag.nudg.json";

function Toggle({ checked }: { checked: boolean }) {
  const { bind, state, send } = useNudg(toggle);
  useEffect(() => void send(checked ? "host.check" : "host.uncheck"), [checked]);
  return (
    <button ref={bind("track")} aria-pressed={state.includes("on")}>
      <span ref={bind("knob")} />
    </button>
  );
}
```

With the contract from [`nudg generate`](#generate), `useNudg<ToggleContract>(toggle)` checks target, event, input and state names at compile time. `bind(name)` returns a stable ref callback. nudg moves and colors the elements; their size, shape and resting place are your CSS (the toggle's in [examples/toggle.html](../examples/toggle.html)), and without it a `<span>` knob is 0 × 0 and nothing shows. Values go straight to the elements' styles, so the component doesn't re-render while things move; `state` updates only when the state changes. The hook takes a JSON object (compiled once, with `files` for its imports) or a compiled program. React 18 or later is an optional peer dependency.

**App values.** `input(name, value)` supplies a continuous value the file reads with `map` or `follow` (format 0.5), such as a microphone level or playback progress. It writes styles without re-rendering, and returns false for names the file doesn't read. The latest value carries over when the program changes, and a value given before the hook's player starts (a child's layout effect, for example) applies when it does:

```tsx
function Meter({ level }: { level: number }) {
  const { bind, input } = useNudg(meter);
  useEffect(() => void input("host.level", level), [level]);
  return <div ref={bind("fill")} />;
}
```

For values that change every frame, call `input` from your own animation-frame or media callback instead of from React state, so React still doesn't re-render.

**Exits.** A file's `hidden` state can slide a toast out over 0.3 s, but if the component unmounts the moment the app dismisses it, nothing of that is ever seen (`nudg observe` reports it as "never shown"). Tell the hook which states mean gone, and render nothing only once it says so:

```tsx
function Toast({ onGone }: { onGone: () => void }) {
  const { bind, send, present } = useNudg(toast, { state: ["shown"], exit: "hidden", onExit: onGone });
  if (!present) return null;
  return <div ref={bind("toast")} onClick={() => send("host.hide")}>Saved</div>;
}
```

**Server rendering.** The adapter writes styles after mount, so server markup would show elements as CSS left them until the page hydrates: a hidden toast flashes. `style(name)` returns the target's first frame as a style object; put it in the markup and the server sends the right first paint:

```tsx
const { bind, style } = useNudg(toast, { inputs: { "host.progress": 0.6 } });
return <div ref={bind("toast")} style={{ ...myStyle, ...style("toast") }}>Saved</div>;
```

The first frame is the starting states (`state`), app inputs from `inputs` (others 0), and measured values at their `values` base, since the server can't measure; entry effects don't play on load. The client computes the same frame, so hydration matches, and then the adapter writes every frame itself. Pass `{ svg: true }` for an SVG element, whose color is a fill. Measured values move to the real layout when the page first reports it, so give them a base close to what the server expects.

**Settle.** `onSettle(state)` is called each time every value has come to rest after something moved or the state changed: the dialog has finished opening, the sheet has snapped, the toast is fully shown (its dismiss timer doesn't delay it). It is called once per rest, so a motion interrupted by another reports only the second rest, and a drag that only follows the finger reports nothing. Use it to move focus or start work once motion is over; the hook doesn't re-render for it. `nudgTransition` uses it to call the library's `onEntered`.

`present` turns false once the machine has entered an `exit` state and every value has come to rest; `onExit` fires then, once. `leaving` is true in between, while the way out plays: a dim behind a leaving sheet can let taps through with `style={{ pointerEvents: leaving ? "none" : undefined }}`. For a list of toasts, the parent removes the item in `onExit`, not when it decides to dismiss: dismissing is an event (`send("host.hide")`, or the file's own timer), removal is the consequence. Showing the component again (an event that leaves the exit state) makes `present` true again.

### Vite plugin

```ts
// vite.config.ts
import { nudg } from "@nudg/core/vite";
export default defineConfig({ plugins: [react(), nudg()] });
```

`import toggle from "./toggle.nudg.json"` then gives the compiled program instead of the document, so the validator and compiler stay out of the bundle: about 14 kB gzipped for nudg in a React app instead of 28. A file with errors fails the build (and the dev server) with the validator's messages, and editing the file or one it imports reloads it. Presets keep working: the adapters build them with a small converter, tested to give exactly what the compiler gives. A document made at run time some other way (an editor, a file fetched from a server) needs the compiler back: `nudg({ compiler: true })`. The adapters (React, DOM, React Native) also accept a compiled program from `nudg compile` directly. Rollup takes the same plugin.

## With component libraries

nudg doesn't replace your components; it gives the ones you already use their motion. Two bridges cover most libraries:

**State attributes** (shadcn/ui and Radix, Headless UI, React Aria, Ark, native controls). These libraries show their state on the element. With `watch: true`, nudg follows it: `data-state="open"` becomes `host.open`, `aria-expanded` becomes `host.expanded` / `host.collapsed`, `aria-checked` becomes `host.checked` / `host.unchecked` / `host.mixed`, `aria-selected` and `aria-pressed` likewise. The library keeps the behavior, focus and accessibility; the file does the motion.

```tsx
import * as Switch from "@radix-ui/react-switch";
const sw = useNudg(switchMotion, { watch: true });   // the file switches on host.checked / host.unchecked
<Switch.Root ref={sw.bind("track")}><Switch.Thumb ref={sw.bind("knob")} /></Switch.Root>
```

For content a library unmounts when closed (a Radix dialog), pass `forceMount`, and hide it when nudg says it's gone: `useNudg(presets.appear(), { watch: true, exit: "hidden" })` and `style={{ visibility: present ? undefined : "hidden" }}`.

**One-off motion.** `useNudgOnce(file, { replay })` returns a ref. The element plays the file's way in (`host.show`) when it mounts, plays it again when a value in `replay` changes, and lets go at rest, so it keeps its own styles. It is the nudg line for what would otherwise be a CSS keyframe animation, with reduced motion and the tools included:

```tsx
const trophy = useNudgOnce(presets.drop());
const number = useNudgOnce(presets.pop(), { replay: [count] });   // a countdown: each number pops
<img ref={trophy} src={cup} /> <b ref={number}>{count}</b>
```

**Transition slots** (MUI, and libraries on the react-transition-group contract: Ant Design, React Bootstrap). `nudgTransition(file)` is a transition component: the library tells it when to show and hide, nudg plays the file (default `presets.appear()`), and the element stays mounted until the exit has settled.

```tsx
import { nudgTransition } from "@nudg/core/react";
const dialogMotion = nudgTransition(myDialogMotion);    // once, outside render
<Dialog open={open} slots={{ transition: dialogMotion }} />   // MUI 7+; TransitionComponent= before
```

The file shows on `host.show` and hides on `host.hide` into its `hidden` state; `presets.appear()` also answers `host.open` / `host.closed`, so the same file works with both bridges. When the defaults are enough, you don't need nudg; it's for when you want to tune the feel, go beyond the catalog, or share one motion file across platforms.
## React Native adapter

The same files and the same core run in React Native: `@nudg/core/native` writes values to `Animated` values that your views' styles read, so nothing re-renders while things move.

```tsx
import { Animated, Pressable } from "react-native";
import { presets, useNudg } from "@nudg/core/native";

const toggle = presets.toggle({ colors: ["#d1d5db", "#4ade80"] });

function Toggle() {
  const { bind, state } = useNudg(toggle);
  return (
    <Pressable {...bind("track").press}>
      <Animated.View style={[styles.track, bind("track").style]}>
        <Animated.View style={[styles.knob, bind("knob").style]} />
      </Animated.View>
    </Pressable>
  );
}
```

- `bind(name)` gives a target its animated `style` (x, y, rotation and scale as a transform; opacity, width, height; color as background), `press` handlers for a `Pressable` (`down`, `up`, `tap`), and `onLayout`, which reports its box for `measure` (0.4).
- `send("host.show")`, `input("host.volume", 0.7)`, `state`, `present`, `leaving` and the `exit` / `onExit` / `onSettle` / `inputs` options work as in React; `inputs` sets the first frame's app values, and a state that reads one starts there at rest. `colors: { hover: theme.hover }` gives the colors the file names (1.8) as hex, `rgb()` or `hsl()`: the first frame shows them, and when one changes (the theme switched), each view showing it moves there with its own motion. Reduce Motion follows the system setting as it changes, unless `reducedMotion` is passed; a changed `reducedMotion` applies to the running player, which keeps its state.
- **Cues (1.3):** React Native has no haptics or audio of its own, so you supply them:
  - `haptics`: a function `(name, intensity) => void`. `expoHaptics(Haptics)` builds one from expo-haptics, which your app imports: `useNudg(file, { haptics: expoHaptics(Haptics) })`.
  - `onCue`: called with each cue, to play its sound with the audio library you use.
- **Particles (1.4):** `pieces("confetti")` lists the pieces flying now, and the hook re-renders while any fly. Draw each one in a view placed where the pieces start, with `pieceStyle(p)`: `{pieces("confetti").map((p) => <View key={`${p.wave}:${p.index}`} style={[styles.strip, pieceStyle(p)]} />)}`.
- **Shadow, blur and custom properties (1.3):** `shadowBlur` becomes `shadowRadius` (half of it, as on iOS) and Android's `elevation`, and `shadowColor` becomes `shadowColor`. React Native has no animatable style for shadow offsets or blur, so `shadowX`, `shadowY` and `blur` are skipped with a warning, and so are a spread and an inner shadow (1.6), which only `boxShadow` draws. `value("card.shadowY")` gives the Animated value behind any property, so you can draw it yourself, and so can a custom property: `value("card.custom.glow")`.
- `bind(name).gesture` (spread on any `View`) handles press and drag: `down`, `up`, `tap`, and for targets the file drags, `dragstart`, `drag.x` / `drag.y` and `dragend`, with the same 4-unit slop as the web. When the file handles the target's tap, it also carries the `activate` accessibility action, so screen readers can activate the view (a `Pressable` with `press` already can), and when it steps the target with arrow keys, `increment` and `decrement` (give the view `accessibilityRole="adjustable"`). Checked on the Android emulator with the drag toggle.
- `compose(...styles)` puts several players on one view: `style={compose({ transform: [{ rotate: "-8deg" }] }, rise.bind("card").style, press.bind("button").style)}`. Transforms apply in order (the view's own first), opacities multiply, and the last style keeps a size or color. A plain style array would let the last `transform` replace the others.
- `NudgCompare` plays a `nudg compare --bundle` side by side on your own view ([compare](#compare)).
- Not yet: keys (rare on phones), and the native driver; values are written from JavaScript each frame, which is fine for UI motion and is the next thing to move to Reanimated for heavy screens.
- Checked on an Android emulator through Expo Go: the toggle springs and recolors, and a held button scales to 0.96.

## Headless renderer bridge

For Canvas, a game loop or another view system, `createPlayer` is the renderer boundary. The host supplies a clock and frame scheduler; nudg owns deterministic state and motion and emits portable values. The renderer only applies them:

```ts
import { createPlayer, toProgram } from "@nudg/core";
import interaction from "./interaction.nudg.json";

const player = createPlayer(toProgram(interaction), {
  host: {
    now: () => performance.now() / 1000,
    frame: (run) => {
      const id = requestAnimationFrame(run);
      return () => cancelAnimationFrame(id);
    },
  },
  onFrame: (values) => renderer.apply(values),
  onState: (states) => renderer.setInteractionState(states),
});

player.send("host.show");
player.input("host.progress", 0.6);
```

This is an adapter/observer API, not a second rendering engine: DOM, Canvas or an external library may consume the values, but replacing nudg's motion math would lose conformance with other runtimes.

## Pixi adapter

`@nudg/core/pixi` drives Pixi v8 display objects (Container, Sprite, Graphics, Text) from a nudg file, so a game drawn on a canvas moves with the same files as the app around it. Pixi is not a dependency: any object with Pixi's `x`, `y`, `rotation`, `alpha`, `scale`, `tint` and `on`/`off` works.

```ts
import { playPixi } from "@nudg/core/pixi";
import { toProgram } from "@nudg/core";
import press from "./press.nudg.json";

button.pivot.set(button.width / 2, button.height / 2); // scale about the middle
const player = playPixi(toProgram(press), { bind: { button }, ticker: app.ticker, sounds: { tap: "/sfx/tap.mp3" } });
// later: player.bind("button", another); player.unbind(another); player.destroy();
```

- **Values compose with the host's layout.** `x`, `y` and `rotation` (degrees in the file, radians on the object) are added to the object's own; `scale`, `scaleX`, `scaleY` and `opacity` multiply its own; `color` sets `tint`. When the host moves an object itself (a layout pass), that becomes the new base. `unbind` and `destroy` give each object back its own values.
- **Pointer input follows the shared rules.** Pixi's federated events become `down`, `up`, `cancel` (released outside), `tap`, `dragstart` / `dragend` with `drag.x` / `drag.y`, pinches, `longpress` and `doubletap`; `hoverstart` / `hoverend` come from a mouse. A target the file presses gets `eventMode = "static"` if it had none; its hit area stays the host's.
- **Clock and frames come from the ticker** (`app.ticker`), or `requestAnimationFrame` without one. Reduced motion follows the system setting unless `reducedMotion` is given. `exit` / `onExit`, `onSettle`, `onState`, `colors`, `speed` and `start` work as in the DOM adapter, and cues play `sounds` and haptics the same way, or go to your `onCue`.
- `width`, `height`, shadows and `blur` have no direct Pixi equivalent: the adapter names them once in the console, and their values still reach `onFrame`, as do custom properties (draw a score with `onFrame`).

## Swift and SwiftUI

The Swift runtime runs the same files on Apple platforms. Add it with Swift Package Manager by this repository's URL (Xcode: File › Add Package Dependencies), from a release tag:

```swift
.package(url: "https://github.com/seukwoo/nudg", from: "1.20.0")
// targets: .product(name: "Nudg", package: "nudg"), .product(name: "NudgSwiftUI", package: "nudg")
```

It doesn't parse `.nudg.json` itself: the reference tools validate and compile it, and the app ships the result.

```sh
nudg compile toggle.nudg.json --out Toggle.program.json   # add it to the app's resources
```

```swift
import Nudg
import NudgSwiftUI

struct Toggle: View {
  @StateObject var model = NudgModel(try! Program.decode(Data(contentsOf: Bundle.main.url(forResource: "Toggle.program", withExtension: "json")!)))
  var body: some View {
    ZStack(alignment: .leading) {
      Capsule().frame(width: 52, height: 32).nudg(model, "track")
      Circle().fill(.white).frame(width: 24, height: 24).padding(4).nudg(model, "knob")
    }
    .onTapGesture { model.send("track.tap") }
  }
}
```

- `.nudg(model, "knob")` applies a target's values (offset, rotation, scale, opacity, size, background color) every frame through `TimelineView`. `.nudgPress(model, "track")` handles press and drag by the same rules as the web (`down`, `up`, `tap`; `dragstart`, `drag.x` / `drag.y`, `dragend` for targets the file drags). When the file handles the target's tap, `.nudgPress` adds its accessibility action, so VoiceOver can activate it (the role and label stay yours); when it steps the target with arrow keys, `.nudgKeys` makes it adjustable, so VoiceOver's swipe up and down send them. `.nudgKeys(model, "thumb")` sends `target.key.<name>` while focused, for the keys the file listens for. `.nudgLayout(model, "tab2")` reports the view's frame for `measure`. `NudgCompare(comparison) { model in ... }` plays a `nudg compare --bundle` side by side ([compare](#compare)).
- `model.send("host.show")`, `model.state`, and Reduce Motion from the system on iOS, followed as it changes; `model.setReducedMotion(on)` sets it. `NudgModel(program, exit: ["hidden"], onSettle: { states in ... }, onExit: { ... })` `model.present` and `model.leaving` follow the same lifecycle rules as every adapter; the shadow properties become `.shadow(color:radius:x:y:)` (radius half the blur); with a spread (1.6), the box grown by it is drawn blurred behind the view, and an inner shadow (1.6) is drawn inside it, `blur` becomes `.blur(radius:)`, and a custom property is in `model.values(at:)`. Particles (1.4) are drawn by `NudgEmitter(model, "confetti") { piece in … }`, placed where they start (an overlay on the button), each piece moved from its center. Cues (1.3) play on iOS through UIKit's feedback generators (`model.haptics = false` turns them off), sounds come from `model.sounds` (names to file URLs, played with intensity as volume and pitch as rate), mixed as on the web (1.20): `model.soundMixing = ["land": SoundMixing(volume: 0.4, gap: 0.04)]` gives a sound its own level and shortest gap, `model.voices = 8` caps the sounds playing at once across models, and `NudgSoundOutput.volume = 0.5` is the one output level, applied to sounds already playing; `model.onCue` is called with each cue; the CI check covers a settle after an interrupted toggle and an exit. Colors the file names (1.8) come from the app: `NudgModel(program, colors: ["hover": theme.hover])` shows them from the first frame, and `model.color("hover", theme.hover)` moves to a new one, for example from `.onChange(of: colorScheme)`; a dynamic `Color` is resolved for the current appearance.
- The runtime passes the whole conformance suite from `spec/conformance/programs/` (`swift run NudgConformance ../spec/conformance`), and CI also renders a toggle with SwiftUI's `ImageRenderer` and checks the knob is where the runtime says.
- Checked on an iOS simulator: `swift/test-ios.sh` runs the conformance suite, renders a SwiftUI toggle and reads its pixels before and after a tap, checks one settle per rest and the exit, and activates the toggle the way VoiceOver does; CI runs it on every change. `swift test` runs the same on the Mac.

## Kotlin and Jetpack Compose

The Kotlin runtime (plain JVM, no dependencies) reads compiled programs like the Swift one, and the Compose adapter sits on it. JitPack builds both from a release tag:

```kotlin
// settings.gradle.kts: dependencyResolutionManagement { repositories { google(); mavenCentral(); maven("https://jitpack.io") } }
implementation("com.github.seukwoo.nudg:compose:1.20.0")   // brings com.github.seukwoo.nudg:nudg
```

Compile files with `npx @nudg/core compile toggle.nudg.json --out app/src/main/assets/toggle.program.json`.

```kotlin
val toggle = rememberNudg(Program.decode(assets.open("toggle.program.json").bufferedReader().readText()))

Box(Modifier.size(52.dp, 32.dp).nudg(toggle, "track").nudgPress(toggle, "track").padding(4.dp)) {
    Box(Modifier.size(24.dp).nudg(toggle, "knob").background(Color.White, CircleShape))
}
```

- `Modifier.nudg(state, "knob")` reads values inside a graphics layer (offset in dp, rotation, scale, opacity), a layout block (width, height) and a draw block (color), so a frame redraws or relayouts what moves and never recomposes. `nudgPress` handles press and drag by the same rules as every adapter (`down`, `up` or `cancel`, `tap`; `dragstart`, `drag.x` / `drag.y` in dp, `dragend` for targets the file drags); `nudgKeys` sends `target.key.<name>` while focused; `nudgLayout` (before `nudg` in the chain) reports the untransformed box for `measure`. `NudgCompare(comparison) { state -> ... }` plays a `nudg compare --bundle` side by side ([compare](#compare)); the demo's `CompareActivity` shows it.
- `state.send("host.show")`, `state.state`, and `reducedMotion`, by default the system's "Remove animations" setting (`systemReducedMotion()`), followed as it changes; a changed value applies to the running player. When the file handles a target's tap, `nudgPress` gives it a click action, so TalkBack can activate it; when it steps the target with arrow keys, `nudgKeys` gives it Increase and Decrease actions that send them. The role and label stay yours. `rememberNudg(program, exit = listOf("hidden"), onExit = { ... }, onSettle = { states -> ... })` `state.present` and `state.leaving` follow the same lifecycle rules as every adapter. The shadow properties become `Modifier.dropShadow` (with its spread, 1.6) and an inner shadow `Modifier.innerShadow` (1.6), both moving with the view, `blur` becomes `Modifier.blur` (Android 12 and later), and a custom property is `state.number("card", "custom.glow", 0.0)`. Particles (1.4) are drawn by `NudgEmitter(state, "confetti", Modifier.matchParentSize()) { piece -> … }`, placed where they start. Cue haptics (1.3) play through the view's `performHapticFeedback`, using the closest constant the Android version has (`state.haptics = false` turns them off). Sounds reach `rememberNudg(…, onCue = { cue -> … })`. `NudgSounds` (1.20) plays them with the same mixing as the web and SwiftUI: `val sounds = rememberNudgSounds(voices = 8) { load("land", R.raw.land, volume = 0.4, gap = 0.04) }`, then `rememberNudg(program, onCue = sounds::play)`; `sounds.volume` is the one output level, applied to sounds already playing, and `sounds.sound = false` mutes. It is a SoundPool, so pitch plays at half to double speed and a cut voice stops without a fade. Colors the file names (1.8) come from the app's theme: `rememberNudg(program, colors = mapOf("hover" to MaterialTheme.colorScheme.surfaceVariant))` shows them from the first frame, and when the map changes (dark theme on), each view showing one moves there with its own motion.
- The runtime passes the whole conformance suite (`./gradlew :conformance:run`, also in CI). The `demo` app (`./gradlew :demo:installDebug`, with `sdk.dir` in `kotlin/local.properties`) plays the web examples' toggle and press; checked on an Android emulator.
- `./gradlew :demo:connectedDebugAndroidTest` drives the demo on a running emulator with real touch input: a tap turns the toggle on, a drag across turns the drag toggle on without a tap, two fingers pinch an image to 3x and the zoom stays, an accessibility click (what TalkBack sends) turns the toggle on, and "Remove animations" reads as reduced motion. Checked on Android 16. Not yet: Maven distribution.

## DOM adapter

```js
import { compileUrl, play } from "@nudg/core/dom";

const { program, diagnostics } = await compileUrl("/toggle.nudg.json");
const player = play(program, document.querySelector(".settings"));
```

- **Binding:** elements with `data-nudg="name"` under the root, plus `options.bind`. Unbound targets and undeclared names are reported (`player.unbound`, `player.unknown`) and logged.
- **Input:** `pointerdown` is `down`, `click` is `tap` (so keyboard activation of a button also taps), and a release is `up` over the element or `cancel` outside it. For targets the file drags, travel past 4 px is `dragstart`, pointer moves become `drag.x` / `drag.y` samples, the release adds `dragend`, the click that follows is no tap (for any player, so a button of another player inside a swipeable row doesn't tap either), and `touch-action` keeps the page from scrolling instead: `pan-y` for a target the file drags only sideways (it reads `drag.x` alone), so a list of swipeable rows still scrolls, `pan-x` for one dragged only up and down, and `none` otherwise. Pointer enter and leave (not touch) are `hoverstart` / `hoverend`; `focus` and `blur` map directly.
- **Keyboard (0.3):** a `keydown` on a bound element (or inside it) becomes `target.key.<name>` when the file has a transition for it; the browser default is then prevented. Keys the file doesn't listen for pass through. `reducedMotion` in the options overrides the system `prefers-reduced-motion`, which the adapter follows by default, as it changes; `player.setReducedMotion(on)` changes it on a running player (`undefined` follows the system again). `destroy()` and an unbind put back the inline styles the element had before it was bound.
- **Several players on one element compose** (a shared press file on a card that also rises in), as stacked modifiers do on SwiftUI and Compose. The element's own transform, inline or from a stylesheet, stays outermost, so a badge centred with `translate(-50%, -50%)` presses about its own centre. Each player's transform follows in the order they bound the element, and opacities multiply. A size or color that two players write can't be combined: the last one bound keeps it, and the adapter warns once. When the last player lets go, the element's own inline values come back. `player.values()` returns the values last applied, and `onFrame(values)` is called after every applied frame, for `aria-valuenow` and the like.
- **Server rendering:** `initialStyles(program, { state, inputs })` returns each target's first frame as a style object, without a DOM, and `cssText(style)` turns one into an inline `style` attribute, for any server or template: `<div data-nudg="toast" style="${cssText(styles.toast)}">`. Play the page with the same `state` and `inputs` (a `playDoc` option, 1.18), and nothing jumps: a state that reads an input starts at its value, at rest. React's `style(name)` is the same computation.
- **State in CSS:** every bound element carries `data-nudg-state` with the active states (`"checked/on press/up"`), so styles can depend on state without any code: `.spinner[data-nudg-state~="refreshing"] { animation: spin 0.8s linear infinite }`. This is how continuous decoration such as a loading spin is done today.
- **Settle:** `onSettle(state)` is called each time every value has come to rest after something moved or the state changed, once per rest; pending timers don't delay it. The rules are in [the spec](spec.md#rest-and-lifecycle), and the headless player, React, React Native, SwiftUI and Compose report it the same way.
- **Exits:** `{ exit: "hidden", onExit }` names the states that mean gone. `player.present()` turns false, and `onExit` is called once, when the machine has entered one of them from elsewhere and every value has settled: remove or hide the element then, so the exit motion is seen. Mounting in an exit state doesn't count as an exit. `player.leaving()` is true while the way out plays.
- **Cues (1.3):** the player plays each cue as it comes due.
  - Haptics: through Web Haptics (`navigator.playHaptics`) where a browser has it, otherwise a short `navigator.vibrate` pattern per intent, its pulses shortened for a cue's lower `intensity` (vibrate has no amplitude). Android browsers vibrate; desktop and iOS browsers have neither.
  - Sounds: from `sounds: { pop: "/sfx/pop.mp3" }`, at the cue's intensity as volume, with pitch as a speed change. They play through Web Audio (1.18): each file is fetched and decoded when the player starts, and every cue plays it through a gain, so intensity works on iOS too, where an audio element's volume is ignored. The first touch on the page starts audio. Where the browser has an audio session still on `"auto"` (Safari 17), it is set to `"ambient"`: effects follow the silent switch and mix with the person's music; set `navigator.audioSession.type` yourself first to choose otherwise. A file Web Audio can't fetch (cross-origin without CORS), or one still decoding, plays through an audio element instead.
  - Mixing (1.19): a sound can carry its own level and the shortest time between two of its starts, `sounds: { land: { url: "/sfx/land.mp3", volume: 0.4, gap: 0.04 } }`: the level multiplies each cue's intensity, and a cue sooner than `gap` seconds after the last start plays nothing, so a ball hopping on a hard surface doesn't stack landings. `voices: 8` plays at most eight sounds at once, across players; a new one cuts the oldest with a short fade. `setSoundVolume(0.5)` sets the one output every sound goes through, including those already playing, so `setSoundVolume(0)` silences them too. SwiftUI and Compose mix the same way (see their sections).
  - A file that only plays sounds needs no targets (`"targets": []`): an event per kind of impact, each with a cue whose intensity reads an app input, `"host.land": { "to": "idle", "cue": { "sound": "land", "intensity": { "input": "host.impact" } } }`. The app calls `player.input("host.impact", speed)` and `player.send("host.land")` at each impact.
  - A number that counts (a score, a place): a custom property (`"host": { "custom": ["n"] }`, `"score.custom.n"` moved like any value) on an element with `data-nudg-text="n"`. The adapter writes it as the element's text each frame, rounded, in the page's number format (`1,234`); render the final number yourself, and don't write that element's text while the player runs.
  - `sound: false` is the app's mute, and `haptics: false` turns haptics off. Either can be a function, asked at each cue, so a switch the person flips mid-play is followed: `haptics: () => !muted()`.
  - `onCue(cue)` is called after each cue plays, with `{ t, sound, haptic, intensity, pitch }`, for custom names or an audio engine of your own. The React hook takes the same options.
- **Particles (1.4):** an emitter's pieces are drawn in the element bound to its name. Lay it over the area (`position: absolute; inset: 0; pointer-events: none`) and put templates inside it marked `data-nudg-piece`; pieces cycle through them by index, and without templates a piece is an 8-unit square in the element's text color. Each wave starts at the `from` element's center or edge, measured in the emitter element's coordinates when the wave first draws. Pieces are removed when their life ends, and `destroy()` shows the templates again.
- **CSS that would fight:** a page's CSS transition or keyframe animation on a property the file writes (`transition: transform .1s` on a button nudg presses) would ease or overwrite every frame nudg writes. The adapter turns those off on the bound element, keeps the others (a color transition, `transition: all` minus what nudg moves), puts them back when the player lets go, and warns once per class so the stylesheet can be cleaned up.
- **Every element that matches:** `playEach(file, selector, { when, root })` plays a file on every matching element, each bound to the file's first target. With `when: "press"` (the default) an element gets its player when a pointer lands on it or it takes focus, in the capture phase, so the press shows on that very touch. When the file handles `hoverstart` or `hoverend`, a mouse or pen moving over the element binds it too, so the same player plays the hover and then the press; with `"mount"`, as it appears. Players of removed elements are let go; disabled controls and anything inside `[data-nudg-off]` are skipped. `file` may be a function of the element, to pick a variant. Other player options (`start`, `release`, `exit`) apply to each. `each.get(el)` is an element's player, `each.stop()` lets them all go: `playEach((el) => el.offsetWidth > 200 ? wide : press, "button")`.
- **One-shots:** `{ start: "host.show", release: "settle" }` sends `start` as soon as the elements are bound, and lets go at the first rest: the player is destroyed and the elements get their own styles back. `release: "exit"` lets go at the exit instead (it needs `exit`). `player.done` resolves when the player stops, released or destroyed, so a host can remove a container it made: `playDoc(presets.shake(), field, { start: "host.shake", release: "settle" })`.
- **App events and state:** `player.send("host.check")` sends an app event. In format 0.5, `player.input("host.volume", 0.7)` supplies a continuous finite number that a file can read with `map` or `follow`; inputs begin at zero and undeclared names return `false`. `{ state: ["on"] }` starts somewhere other than `initial`, and `onState` reports state changes. `player.bind(name, element)` binds an element later and returns a function that unbinds it.
- **Theme colors (1.8):** each color the file names under `host.colors` is read from the CSS custom property `--<name>` on the bound element, as the element binds and again when the theme changes (the system's light or dark setting, any attribute on `<html>` or `<body>`, or a `class` or `data-theme` attribute inside the player's root, where a component switches its own theme). `colors: { hover: "--hdr-hover" }` reads a name from another property. Any CSS color works there (`rgb()`, `hsl()`, `oklch()`, `color-mix()`). A theme kept in JavaScript supplies a color itself: `player.color("hover", theme.hover)`; from then on that name isn't read from CSS. The React hook takes the same `colors` option and returns the same `color(name, value)`.
- **Scroll (0.5):** when a file reads `list.scroll.x` or `list.scroll.y`, the adapter reports that bound element's scroll offset at bind time and on every scroll. The component needs no scroll handler of its own.
- **Layout (0.4, arithmetic in 0.6):** for a file that measures, the adapter reports each target's untransformed box (offsets) and natural size (scroll size, without the transforms the player writes inside the element) when it starts and when an element is bound later, and again from a `ResizeObserver` (for a natural size, on the element's children too, and when children are added), on window resize and when fonts load. `{ "measure": "sheet.height", "times": 0.5, "plus": -16 }` scales and offsets that result. Values move to the new place with their motion. Measuring a size that the same file animates on the same element would feed back on itself; measure the content's `naturalHeight` instead of the panel's `height`.
- **Output:** `x`, `y`, `rotation`, `scale`, `scaleX`, `scaleY` become one `transform` (translate, then rotate, then scale, around the element's `transform-origin`). `opacity`, `width` and `height` map directly. `color` is `fill` on SVG elements and `background-color` otherwise. The shadow properties become one `box-shadow`, `blur` becomes `filter: blur()`, and a custom property becomes the CSS variable `--nudg-<name>`, so `box-shadow: 0 0 calc(var(--nudg-glow) * 20px) gold` follows it with no script. nudg writes only the styles for properties the file declares.
- **Clock:** real time by default. `{ clock: "manual" }` plus `player.render(t)` draws exact moments, for tests and frame rendering. The demo exposes this as `?at=0.25&send=toggle:track.tap@0.1`. `{ speed: 0.25 }` plays everything, timers included, at quarter speed, for judging a motion by eye; `player.now()` is the player's current time.
- **Mirroring and recording:** `onEvent(item, t)` is called for every event and input sample the adapter itself produces from the DOM (not for `send` and `input` calls), so one player's interaction can be forwarded to another (the examples site's compare mode) or recorded as a session for `nudg simulate`.

## Seeing motion

Two ways to look at an interaction, for people and for multimodal models. Both check the **file**: what the values and states do over time. Whether the **app** shows it (the element exists, isn't unmounted on click, isn't covered) is for `nudg render --html` with the real markup, and for tests that drive the real page.

- **`nudg plot`** draws a motion graph: each property over time, with state bands, events, the target, overshoot and settle times. It needs nothing but the file (PNG output uses a local Chrome; SVG doesn't).
- **`nudg render`** draws real frames of the component as one filmstrip PNG. It takes the host page's markup and styles (`--html`), plays the file on a manual clock in headless Chrome, and captures each `--at` time (or `--frames` evenly spaced ones). The page's own scripts don't run. Set `NUDG_CHROME` if Chrome isn't found.

## Native feel on every platform

Platform motion ships as nudg libraries, written in the same format as everything else and taken from the platforms' own published values:

| Library | Source | Native names | Values |
|---|---|---|---|
| [`motion/apple.nudg.json`](../examples/motion/apple.nudg.json) | SwiftUI `Spring` presets (iOS 17+) | `smooth`, `snappy`, `bouncy` | duration 0.5 s; bounce 0, 0.15, 0.3 |
| [`motion/material-expressive.nudg.json`](../examples/motion/material-expressive.nudg.json) | androidx Material 3 `ExpressiveMotionTokens` | `spatial-default/fast/slow`, `effects-default/fast/slow` | spatial (ratio, stiffness) 0.8/380, 0.6/800, 0.8/200; effects 1.0 with 1600, 3800, 800 |
| [`motion/material-standard.nudg.json`](../examples/motion/material-standard.nudg.json) | androidx Material 3 `StandardMotionTokens` | same | spatial 0.9 with 700, 1400, 300; effects as above |

nudg's `duration` + `bounce` is SwiftUI's model, and `stiffness` + `dampingRatio` is Compose's, so the numbers are copied, not approximated.

Every platform library also defines the same **common names**, so a file written against them changes feel by changing one line:

| Common name | Meaning | Apple | Material Expressive |
|---|---|---|---|
| `standard` | the default spatial spring | snappy | spatial-default |
| `quick` | faster | snappy at 0.3 s | spatial-fast |
| `gentle` | slower, calmer | smooth | spatial-slow |
| `playful` | the bounciest | bouncy | spatial-fast |
| `fade` | for color and opacity; never bounces | smooth at 0.35 s | effects-default |

```json
"import": ["./motion/apple.nudg.json"],
"animate": { "knob.x": "standard", "track.color": "fade" }
```

The libraries ship in the npm package (`node_modules/@nudg/core/examples/motion/`). A nudg file's `import` is a path relative to the file, so copy the library you want next to your files, or point the import at the installed copy.

Use the common names by default. Use a native name (`snappy`, `spatial-fast`) when the point is to match a platform exactly, for example a web view that must feel like the iOS app beside it. See [`examples/ios-toggle.nudg.json`](../examples/ios-toggle.nudg.json) and [`examples/material-switch.nudg.json`](../examples/material-switch.nudg.json): the same machine, a different import.

Host markup follows the [WAI-ARIA Authoring Practices](https://www.w3.org/WAI/ARIA/apg/patterns) patterns (`role="switch"`, `aria-checked`), so the examples are the web's canonical components with platform motion.
