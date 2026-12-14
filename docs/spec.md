# The nudg format, version 1.2

The grammar and behavior of `.nudg.json` files. Behavior is pinned down by the [conformance suite](../spec/conformance/), the [JSON Schema](../spec/nudg-1.9.schema.json) describes the structure for editors, and every validator code is listed in the [error reference](errors.md). For the reasoning behind the format, see [Design](design.md).

**Stability.** Format 1.0 is stable. Within 1.x, files only gain: new fields, events, inputs and error codes may appear in a later 1.x version, but nothing a 1.0 file says changes meaning; a file opts into a 1.x version's rules by declaring it. Runtimes read every earlier version (0.1 to 1.0) unchanged; each was a superset of the one before, and `nudg upgrade` raises a file to the current version, 1.2. The [appendix](#appendix-format-history) lists what each version added.

```json
{
  "nudg": "1.2",
  "targets": ["knob", "track"],
  "values": { "knob.x": 0, "track.color": "#D1D5DB" },
  "animate": {
    "knob.x": { "spring": { "duration": 0.35, "bounce": 0.25 } },
    "track.color": { "tween": { "duration": 0.2, "ease": "out" } }
  },
  "initial": "off",
  "states": {
    "off": { "when": { "track.tap": "on" } },
    "on": {
      "set": { "knob.x": 20, "track.color": "#4ADE80" },
      "when": { "track.tap": "off" }
    }
  }
}
```

## Files

### Syntax: plain JSON

A nudg file is strict JSON with the extension `.nudg.json`. Every platform already parses it, JSON Schema describes it, and LLMs write it reliably, so there is no parser to maintain and nothing new to learn. A friendlier syntax can be added later as sugar that compiles to the same model, but JSON stays the source of truth.

A file may start with `"$schema": "https://unpkg.com/@nudg/core/spec/nudg-1.9.schema.json"` so editors offer completion and checks; runtimes ignore it. The schema also ships in the package as `@nudg/core/schema.json`.

JSON has no comments. Instead, any object may carry a `note` string. Runtimes ignore it. Unlike a comment, a note survives tools rewriting the file, and an AI can read it as part of the data.

### Top level

- `nudg`: the format version, a string (`"1.2"`).
- `host`: the app events and inputs the file uses ([below](#the-host-declaration)).
- `import`: motion libraries, by path.
- `targets`: the names a host binds to its views.
- `values`: every property's base value.
- `motions`: named motions.
- `animate`: each property's motion.
- A machine: `initial` + `states`, or `regions`, optionally with a machine-level `when`.

A file without a machine is a library: it has `motions` and may be imported.

### Units

- Time: a bare number is seconds; `"350ms"` is also accepted.
- Length: a bare number is a logical unit ([decision 7](design.md#design-decisions)); `"20px"`, `"20pt"` and `"20dp"` are the same logical units. Percentages are not supported.

### Colors

Colors are hex strings (`#RGB`, `#RRGGBB`, `#RRGGBBAA`) and interpolate in OKLab, which keeps midpoints from going muddy. A color can be tweened or sprung; it can't be kicked, followed, looped or glided. From 1.8 a color in `values` or `set` may also be [one the app names](#colors-the-app-names-18), such as a theme's tint.

### Unknown fields and extensions

An unknown key without a prefix is a validator error with a "did you mean" hint, so typos are caught instead of silently ignored. Keys starting with `x-` are extensions; runtimes that don't understand them ignore them.

### Named motions and imports

Platform motion is not special in nudg. Motion is defined in three layers, and the same format is used at every layer:

1. **Primitives** (in the core, defined by the spec and checked by the conformance suite): `spring`, `tween`, `kick`, entry `keyframes`, `loop` and `glide`. The core stays small.
2. **Named motions:** a file's `motions` defines motions by name, and anywhere a motion is expected, a name can be used instead. `import` brings in the named motions of other files, so a design system keeps its signature motion in one library and every component follows it. "Make the whole app snappier" is a one-line diff in that library.
3. **Schemes:** a motion library the host chooses. Apple-like and Material-like feels ship as nudg libraries written in this same format, not as runtime code, so a team's own signature motion is a peer of the platform ones.

Identical motion on every platform is the default: explicit parameters and named motions mean the same values everywhere. A scheme is an explicit input, so the same events with the same scheme still produce the same values, and the conformance suite can test each scheme.

```json
{
  "nudg": "1.2",
  "motions": {
    "snappy": { "spring": { "duration": 0.3, "bounce": 0.15 } },
    "pop": { "kick": 6, "spring": { "duration": 0.4, "bounce": 0.5 } }
  }
}
```

```json
{
  "nudg": "1.2",
  "import": ["./motion/brand.nudg.json"],
  "targets": ["heart"],
  "values": { "heart.scale": 1 },
  "animate": { "heart.scale": "snappy" },
  "initial": "idle",
  "states": {
    "idle": { "when": { "heart.tap": "liked" } },
    "liked": { "enter": { "heart.scale": "pop" }, "when": { "heart.tap": "idle" } }
  }
}
```

- `import` paths are relative to the importing file. Imports may chain; a cycle is an error. Only `motions` are imported.
- A name defined twice (locally and in an import, or in two imports) is an error that names both sources. Use a new name instead of shadowing.
- A named motion can't carry a `delay`: that belongs to one transition's choreography.

### The host declaration

The app events and inputs a file uses, in one place:

```json
"host": {
  "events": ["connect", "connected", "failed", "leave"],
  "inputs": { "volume": { "range": [0, 1], "note": "Microphone level, normalized by the host." } }
}
```

- `events` lists event names and `inputs` maps input names to `{ "range"?, "note"? }`, all without `host.`. Names follow the `host.<name>` rules.
- **When a file declares `host`, it is closed:** a `host.<name>` event in any `when` or timer `pause`, or a `host.<name>` input anywhere a file reads one, that isn't declared is an error (`undeclared-host-event`, `undeclared-host-input`), with the nearest declared name as a hint. Without `host`, any name is accepted.
- Declared names nothing uses are warnings (`unused-host-event`, `unused-host-input`). A numeric `map.from` point outside an input's declared `range` is a warning (`outside-input-range`): the app never sends that value.
- Errors: `invalid-name`, `duplicate-host-name`, and `invalid-value` for a range that isn't two increasing numbers (the input stays declared).
- It changes no behavior. Runtimes accept any finite input value; the declaration is the contract, and `nudg generate` lists exactly the declared app names.

### Kept decisions (1.7)

`"keep": ["slow-exit"]` lists critique codes a person decided to keep, with a `note` saying why ("the ceremony is long on purpose"). Runtimes ignore it. `critique` and `nudg check` report those findings as kept, not raised. Codes are `slow-transition`, `late-feedback`, `invisible-change`, `slow-exit`, `bouncy-fade`, `short-timeout` and `no-escape`; any other is `invalid-value`.

`nudg check` routes each code by this fixed table, so the same finding always reaches the same one. A rule with one right answer goes to the agent; one that can be a choice goes to the person.

| To the agent, which fixes it and checks again | To the person |
|---|---|
| validation errors; `late-feedback`, `invisible-change`, `bouncy-fade`, `no-escape`; motion outside nudg that nudg replaces | `slow-transition`, `slow-exit`, `short-timeout`; motion nudg can't cover yet (an audit gap) |

### Colors the app names (1.8)

A themed app's tints change with light and dark, and while the app runs. A file names them under `host.colors`, each with a `default`, and uses `{ "color": "<name>" }` in `values` or a state's `set` wherever it would write a hex:

```json
"host": { "colors": { "surface": { "default": "#FFFFFF" }, "hover": { "default": "#E5E7EB", "note": "row tint, from the theme" } } },
"values": { "row.color": { "color": "surface" } },
"states": { "over": { "set": { "row.color": { "color": "hover" } } } }
```

- **The default** is what shows until the app supplies the color, and in previews, `compare`, tests and server rendering. Without one: `missing-default`.
- **Supplying it.** The app gives each color as the runtime starts (`colors`), and again when its theme changes (`runtime.color(name, hex, t)`). A color given at the start is where things are, shown at once. A change later moves each property showing that color to it, with the property's own motion, keeping its velocity; a color no active state shows changes nothing until one shows it.
- **Adapters.** On the web, each color is read from the CSS custom property `--<name>` on the bound element (or the property the app maps it to), when it binds and again when the theme changes: the system's light or dark setting, or a class, style or data attribute on `<html>` or `<body>`. Any CSS color works there (`rgb()`, `hsl()`, `oklch()`, `color-mix()`). Native adapters take the app's colors (`colors:` with SwiftUI and Compose `Color`s, React Native strings) and follow them as they change.
- **Blending.** A named color resolves to OKLab channels before it blends, as a hex one does.
- **Where.** In `values` and `set`. A keyframe, loop or map value takes a hex (`invalid-value`); a named color on a numeric property is `invalid-type`; a name not declared is `undeclared-host-color`. A declared color no value uses is a warning (`unused-host-color`).

## Values

### Paths

One dotted form everywhere: `target.property` for values (`knob.x`), `target.event` for events (`track.tap`), `target.input` for inputs (`knob.drag.x`). The same string appears in `values`, `set`, `animate`, `enter`, `follow` and `when`, so it can be found and edited directly.

Properties are platform-neutral: `x`, `y`, `width`, `height` (lengths), `scale`, `scaleX`, `scaleY`, `rotation` (degrees), `opacity` (0 to 1) and `color`. Adapters translate them.

Format 1.3 adds:
- **A drop shadow:** `shadowX`, `shadowY` and `shadowBlur` (lengths) and `shadowColor` (a color with alpha). Each moves with its own motion, so a lift can deepen its shadow with the same spring that raises the card. A file that moves a shadow without `shadowColor` gets a quarter-black (`#00000040`).
- **Spread and an inner shadow (1.6):** `shadowSpread` grows the drop shadow's box (a ring that spreads is a spread on a transparent-blur shadow). An inner shadow, drawn inside the box as CSS's `inset` is, has its own set: `innerX`, `innerY`, `innerBlur`, `innerSpread` (lengths) and `innerColor`. It is a second shadow beside the drop shadow, so an element can lift and be pressed in at once, each moving on its own. Without `innerColor` it is a quarter-black too.
- **`blur`** (a length), a Gaussian blur of the view. Where a platform can't draw a property (blur below Android 12; shadow offsets and blur on React Native), the adapter warns once and skips it, and the rest of the file plays.
- **Custom properties**, `target.custom.<name>`: unitless numbers the file moves like any other (motion, delay, reduced motion, settle), and the host draws. Use them for what no nudg property draws, such as a shader's input or a platform-only effect. Each name must be listed under `host.custom` (`undeclared-custom`). A name that nudg draws already (`shadow`, `blur`, `opacity`, an alias such as `filter`) is an error whose hint names the built-in (`custom-is-built-in`). On the web, the value is also the CSS variable `--nudg-<name>` on the element. An element that carries `data-nudg-text="<name>"` also shows it as its text: rounded to a whole number, in the number format of the element's language (a count-up: a score, a place, a total).

### Base values and bounds

Every property used anywhere must have a base value in `values`. A value may be an object: `{ "base": 0, "min": 0, "max": 200 }`. `min` and `max` bound `step` and `commit`, are the default `range` of a `follow` or `glide` on that property, clamp input targets, and make a `set` outside them a validator error. `base` alone is the same as writing the number.

### Value resolution

1. Start from `values` (the base, or what `step` and `commit` made it).
2. Apply `set` from every active state; a deeper state overrides its ancestors.
3. Two parallel regions can't set, follow, loop or glide the same property (`region-conflict`).

### Derived values: `map`

In `values`, a property can be computed from another property or an input instead of having its own base value:

```json
"action.opacity": { "map": "content.x", "from": [0, -80], "to": [0, 1] }
```

- `from` lists points on the source; `to` lists the derived values at those points (numbers, or colors interpolated in OKLab). Between points it's linear; outside, it holds the end value.
- At least two points. Numeric `from` points are strictly increasing or strictly decreasing.
- The source is a numeric property with its own base value (no chains of maps), or an [input](#inputs), read at its latest sample (0 before the first).
- A mapped property follows its source at every moment, during springs, drags and loops alike (it reads the shown value), so it can't be set, animated, followed, kicked, looped or glided itself.
- `from` points and numeric `to` values may be [measured](#measured-values): a measured `from` point resolves in the source property's coordinates (an input's map may measure sizes, but not aligned `x`/`y` positions, since an input has no source view); a measured `to` value resolves in the mapped property's own coordinates. Resolved points stay paired with their values and are ordered by their numbers.
- Until every measurement is reported, and while measured points coincide, the property holds its compiled base: the value at the numeric source point nearest the source's base among points whose value is a number, else the first numeric value, else 0. The first complete report applies at once; relayout updates the map without restarting anything.

### Measured values

The core never measures; the host reports [layout](#layout-inputs), the same way it reports the pointer. `{ "measure": "target.measurement", "times"?, "plus"? }` may stand for a number in `values`, in a state's `set`, in `follow` and `glide` ranges, in `map` points and values, in loop values, and (1.5) in entry keyframe values.

- **Positions align.** `{ "measure": "tab2.x" }` on `underline.x` is `tab2.layout.x - underline.layout.x`: the translation that puts the underline's box where tab2's box is. A position measures only into the same axis (`x` into `.x`, `y` into `.y`).
- **Sizes are the size.** `{ "measure": "panel.naturalHeight" }` on `panel.height` is the panel's natural height. A size may go into any numeric property.
- **Arithmetic.** `times` (default 1) multiplies and `plus` (default 0) adds, after alignment: `{ "measure": "sheet.height", "times": 0.5, "plus": -16 }` is `height * 0.5 - 16`. Both must be finite numbers.
- **Not reported yet:** a measured base or target is the property's base value (a measured base is 0); a `follow` or `glide` applies no range; a loop's offset is 0; a map holds its base.
- **First report places, later reports move.** When a layout input is reported for the first time, the values it changes take their new targets at once, without motion: that is where things are. When it changes later (a resize, a font loading, a longer label), each value whose target changed moves there with its property's motion, keeping its velocity, as if a state had set it. Ranges and map points follow relayout without restarting a follow.
- `nearest` compares measured targets like any others. `step` from a measured base starts from its measured value; `step` and `commit` replace the measurement with a number from then on.
- `runtime.measurements()` lists every measurement a file reads; `runtime.unmeasured()` those not reported yet.

### Targets read from inputs

In `set`, a numeric property's target may be `{ "input", "times"?, "plus"? }`:

```json
"live": { "set": { "needle.rotation": { "input": "host.level", "times": 180, "plus": -90 } } }
```

- The target is the input's latest sample (0 before the first) × `times` + `plus`, clamped to the property's bounds. Any input is allowed (app, scroll, drag, pinch); with a declared `host`, an app input must be declared.
- **A new sample retargets** every active target that reads it, with each property's motion, keeping its velocity, as a relayout does for measured targets. On one sample, targets move before any event the sample derives.
- Unlike `map`, which jumps with the input, the property travels to the value with its motion: a needle that springs to a reading, a row that springs to the slot the host computed.

## Machines and states

### Structure

- **Machine:** either `initial` + `states` (one active state at a time) or `regions` (named machines that all run in parallel).
- **State:** `set` (values while active), `follow`, `glide` and `loop` (values that move by themselves while active), `enter` (transient effects played on entry), `when` (transitions), and optionally a nested machine. Machines and states share this shape at every depth, which covers composition ([decision 2](design.md#design-decisions)).
- **Transition:** `"event": "target-state"` or `"event": { "to": ..., "animate": ..., "note": ... }`. A transition targets a sibling state; entering a state enters its nested machine at its `initial`, and leaving it leaves its children.
- Transitions live under `when`, not `on`, so they never collide with a state named `on`.

### Transitions

- **Motion per transition.** A transition's `animate` overrides `animate` for the properties it lists:

  ```json
  "track.tap": { "to": "off", "animate": { "knob.x": { "spring": { "duration": 0.3, "bounce": 0 } } } }
  ```

- **From any state.** A machine can list `when` next to `states` (or inside a region). It applies when no active state in that machine handles the event, so N tabs need N entries instead of N². It can't sit next to `regions`.
- **`nearest`: settle where the throw was heading.** `"knob.dragend": { "nearest": ["off", "on"], "by": "knob.x", "momentum": 0.5 }` projects where `by` was heading: its value plus its velocity times `momentum` seconds (default 0.5; 0 means position only). It goes to the listed sibling state whose target for `by` is closest to that point; on a tie, the first listed. A quick flick crosses over even from a short distance.
- **`step` and `commit`: changing a value for good.** `"step": { "thumb.x": 10 }` adds to a property's base (negative to subtract), clamped to its bounds; the value then travels to its new target with its usual motion. `"commit": ["thumb.x"]` makes the property's current value its new base, clamped: used when leaving a `follow`, so the thumb stays under the finger. A committed value is placed, not thrown: the finger's velocity is dropped. Both apply only to numeric properties with a plain base; while a state `set`s the property, the base is hidden until that state is left. A transition may `step` or `commit` without a `to`, staying in its state.

### Timers

A transition keyed `after:<time>` fires that long after the state was entered, if the state is still active:

```json
"shown": {
  "set": { "toast.opacity": 1 },
  "when": {
    "after:3s": { "to": "hidden", "pause": [{ "on": "toast.hoverstart", "off": "toast.hoverend" }, { "on": "host.suspend", "off": "host.resume" }] },
    "toast.tap": "hidden"
  }
}
```

- `<time>` is seconds or `ms`, as elsewhere (`after:3s`, `after:300ms`, `after:0.5`).
- The timer is set when the state is entered and cleared when it is left, so re-entering (including a transition to itself) restarts it. It belongs to a state's own `when`; a machine-level `after` is an error, because "after 3 s in any state" has no single start.
- Timers are part of the deterministic clock. A timer due at time `t` fires at exactly `t`: before any event sent at `t`, in order of due time (ties in file order), and even if the host only asks for a later time, in which case the runtime catches up first. Values that the firing changes start moving at `t`.
- **Pause.** Each `{ "on", "off" }` pair is an independent pause reason. The first `on` freezes the remaining duration; the timer resumes only after every active reason receives its `off`. Repeated `on` and inactive `off` events are idempotent; leaving or re-entering the state clears all reasons and resets the full duration. Pause events may also drive ordinary transitions. A timer due at the same timestamp fires before the incoming pause event.
- An unpaused pending timer keeps the runtime from settling, so real-time hosts wake to fire it; a paused one doesn't.

### Starting state

The runtime can start in states other than `initial` (for a controlled component that mounts already on), without animating: `createRuntime(program, { state: ["on"] })`. Paths are the ones `state()` reports (`checked/on`); regions not listed start at their `initial`. Entry effects of starting states don't play; their loops run from time 0.

## Events

Events are processed one at a time, in the order sent. Each event is offered to every active region, in the order the regions appear in the file; within a machine, the innermost active state gets it first, then the machine's own `when`. `send` returns whether anything handled it.

### Pointer

- `down`, `up`, `cancel`, `tap`. The host sends each as a separate event; a click is `down`, `up`, `tap`, in that order. A release outside the target is `cancel`, and no `tap`.
- **Drag.** On a target the file drags (it handles `dragstart` or `dragend`, or follows its drag input), `dragstart` comes once the pointer has moved more than 4 logical units since `down`; `dragend` when it's released or cancelled after that. A release after a drag sends `up` (or `cancel`) and then `dragend`, and no `tap`.
- **Pinch.** On a target that handles `pinchstart` or `pinchend`, a second pointer while the first is down ends any drag (`dragend`) and starts a pinch (`pinchstart`); the second pointer sends no `down`. Lifting either pointer ends it (`pinchend`); the first pointer's release still sends `up` (or `cancel`) but no `tap`, and the remaining pointer doesn't drag. Targets that don't handle pinches ignore a second pointer.
- `PointerTracker` in each language implements these rules for hosts without the DOM, and is checked against the same sequences.

### Hover and focus

- `hoverstart` and `hoverend`: a hovering pointer (mouse or pen) enters or leaves the target. Touch doesn't hover.
- `focus` and `blur`: the target, or something inside it, gains or loses keyboard focus.

### Keys

- `target.key.<name>` fires on each key press (including auto-repeat) while the target, or something inside it, has keyboard focus. Names are the web's `KeyboardEvent.key` values, lowercased, with `space` for the space bar: `space`, `enter`, `escape`, `tab`, `backspace`, `delete`, `arrowup`, `arrowdown`, `arrowleft`, `arrowright`, `home`, `end`, `pageup`, `pagedown`, single characters (`a`, `1`, `/`), and function keys (`f1`). The namespace stays open (decision 4).
- When a transition handles a key, the adapter stops the browser's default for it (the page doesn't scroll on `space` or the arrows). Keys that no transition handles pass through.
- A `tap` still comes from activation (a click, or Space/Enter on a native button), so a button needs no key transitions of its own.

### App events

`host.<name>`: an event the app sends, for example `host.check` when a controlled toggle's `checked` prop turns true. `host` is reserved and can't be a target name. With a [host declaration](#the-host-declaration), only declared names are accepted.

### Derived gestures

The runtime derives these from the events a host already sends, only for targets whose `longpress` or `doubletap` some transition handles, so files that don't use them see no change. A host may also send them itself.

- **`target.longpress`** fires when `target.down` has been held 0.5 s without `up`, `cancel`, `dragstart` or `pinchstart`. It fires at exactly that moment, from the runtime's clock like a timer (a timer due at the same time fires first). The `target.tap` that ends a long press is not delivered: `send` returns false. A pending long press keeps the runtime from settling, like an unpaused timer.
- **`target.doubletap`** follows a `target.tap` that comes at most 0.3 s after the previous delivered `target.tap`, at the same time and right after it. The pair is then complete; a third tap starts a new one. The first tap is never delayed: a file that must not react to it gives the tap and the double tap different meanings, as platforms do.
- The DOM adapter suppresses the browser's context menu and touch callout on targets that handle `longpress`. Moving a finger without a drag doesn't cancel a long press; a scroll that takes the pointer does (`cancel`).

### Events from inputs

```json
"when": { "scroller.scroll.y<24": "shown", "host.volume>0.6": "speaking" },
"states": { "shown": { "when": { "scroller.scrolldown": "hidden" } } }
```

- **A crossing** is an event key made of an input, `>` or `<`, and a number: `host.volume>0.6`, `list.scroll.y<40`, `card.drag.x<-80`. The input is an app, scroll, drag or pinch input; properties are not allowed, since their values between frames depend on when they are sampled. The event fires when an input sample makes the condition true while the previous value made it false, and not again until a sample makes it false. Before the first sample the value is its start (0, or 1 for `pinch.scale`); `dragstart` and `pinchstart` reset their inputs' crossings to that start. There is no `>=`.
- **Scroll direction:** `target.scrolldown` and `target.scrollup` (and `scrollright`, `scrollleft` for x) fire from the target's `scroll.y` (or `scroll.x`) samples. Down means the offset grows. The runtime keeps the direction last reported and the furthest offset reached in it (0 at first); a sample 8 units or more beyond that point in the other direction reports the new direction. Wobbles under 8 units are ignored.
- On one sample: targets read from the input move first, then a direction event is delivered, then crossings, in the order of their event names.
- Using either makes the runtime require the input, so the DOM adapter reports the scroll position of the bound element.

## Inputs

Inputs are continuous values the host supplies over time with `input(name, value)`. Runtimes accept only inputs the program references, and return false for unknown names or non-finite values. Device APIs remain the host's: nudg receives numbers.

- **Drag:** `target.drag.x` and `target.drag.y` are the pointer's travel since `down`, in logical units. `dragstart` sets them to 0, so on the first sample a followed value catches up by the distance the pointer moved before the drag was recognized, and stays under the finger.
- **Pinch:** `target.pinch.scale` (the distance between the two pointers over their distance at the start), `target.pinch.rotation` (degrees the line between them has turned, in (-180, 180]) and `target.pinch.x` / `pinch.y` (how far their midpoint has moved). `pinchstart` sets them to 1, 0, 0 and 0. SwiftUI reports the system's magnify and rotate gestures, without the midpoint.
- **Scroll:** `target.scroll.x` and `target.scroll.y` are the bound scrolling view's offsets. The DOM adapter reports a referenced scroll input automatically; other hosts call `input` from their scroll system.
- **App:** `host.<name>` is a finite number the app supplies, such as `host.volume`, `host.tilt` or `host.progress`, at any rate. Before the first sample it is 0, unless the host gives it when the runtime starts (`inputs`, 1.17): then it is that value from time 0, and a state that reads it starts there at rest. Case: `start-inputs`.
- **Velocity** is computed by the runtime, never by the host, so every platform agrees: the least-squares slope of an input's samples over the 0.1 s before the moment it's needed, or 0 with fewer than two samples in that window.

### Layout inputs

For each bound target the host reports `target.layout.x`, `.y`, `.width`, `.height` (the box as laid out, without any motion nudg applies, in logical units and one coordinate space per player) and `.naturalWidth`, `.naturalHeight` (the size the content needs unconstrained: CSS's `auto`). It reports them when the player starts, and again whenever they change. They are read only through [measured values](#measured-values).

## Motion

### Motion model

- **States say where.** A state only declares target values.
- **`animate` says how.** It maps each property to the motion that carries it to its target. When the target changes mid-flight (a second tap while the knob is still moving), the value retargets from where it is. A spring also keeps its velocity, so interruption is correct by default instead of a special case.
- **`enter` adds a moment.** Some feedback is transient: a heart that pops and settles back, a field that shakes. The target doesn't change, so `enter` plays a spring *kick* or authored *keyframes* when a state is entered through a transition.
- **Some values move by themselves while a state is active:** a `follow` tracks an input, a `glide` carries a throw on, a `loop` repeats.
- A property with no motion jumps to its target.

### Primitives

- **`spring`:** platforms offer many spring APIs, but they describe one physical model (mass, stiffness, damping) in different forms. nudg has one spring primitive and accepts the common forms:
  - `duration` + `bounce` (the default form). `duration` is perceptual, in seconds. `bounce` is 0 for no overshoot, toward 1 for more bounce, and negative for overdamped; it must be below 1. With mass 1, stiffness = (2π / duration)² and damping ratio = 1 − bounce.
  - `response` + `dampingFraction`, where response = duration and dampingFraction = 1 − bounce.
  - `stiffness` + `dampingRatio`, with mass 1.
  - `stiffness` + `damping` + `mass`.

  Every form converts exactly to stiffness, damping, and mass, which is what the spec computes with. A spring uses exactly one form; mixing them is a validator error. `tension` / `friction` are rejected with a hint, because tools disagree on what they mean. Fit-to-duration springs (a fixed total time plus a damping value) are not supported, because they don't map to a single physical spring. The spec defines springs by their closed-form solution, so results are deterministic ([decision 3](design.md#design-decisions)).
- **`tween`:** `duration` and `ease`. `ease` is `linear`, `in`, `out`, `in-out`, one of the classic curve families (`in-`, `out-` or `in-out-` followed by `sine`, `quad`, `cubic`, `quart`, `quint`, `expo`, `circ` or `back`, e.g. `out-cubic`), or a cubic Bézier `[x1, y1, x2, y2]`; the default is `in-out`. Bounce and elastic aren't curves: use a spring. On retarget, a tween restarts from the current value with its full duration. A zero `duration` jumps.
- **`kick`:** adds velocity (units per second) to a numeric property without changing its target, then lets the motion's `spring` carry it back. A kick always comes with a `spring`, and only in `enter`. A positive kick on `scale` is a pop; a negative kick on `x` with a high bounce is a shake.

### Delay

A motion in `animate` (top level or a transition's) may have `delay`, a time of 0 or more, for sequence and stagger:

```json
"anchor.tap": {
  "to": "open",
  "animate": {
    "item1.opacity": { "tween": { "duration": 0.15 }, "delay": 0.05 },
    "item2.opacity": { "tween": { "duration": 0.15 }, "delay": 0.08 }
  }
}
```

- When a property's target changes and its motion has a delay, the new motion starts `delay` seconds later, from the property's position and velocity at that moment.
- **During the delay the property keeps doing what it was doing**: a spring or tween in flight continues toward its old target, a value at rest stays. A value that a commit placed, or that a loop handed off, holds still.
- **A retarget during the delay** drops the pending motion: the new one (with its own delay, if any) starts from what the property was doing before the dropped one. A retarget to the same target leaves the pending motion alone.
- A property with a pending motion is not at rest. `delay` in a named motion or on an entry kick is `delay-outside-animate`.

**From 1.2, a delay can read an app input**, for a list whose items rise one after another. The rhythm is in the file; the app gives each item's player its index:

```json
"animate": {
  "card.y": { "spring": { "duration": 0.3 }, "delay": { "input": "host.index", "times": 0.06, "plus": 0.02, "max": 0.5 } }
}
```

- The delay is `input × times + plus` seconds (`times` defaults to 1, `plus` to 0), at least 0 and at most `max` when given. It is read when the transition fires; a later change of the input doesn't move a motion already waiting.
- The input is an app input (`host.<name>`), declared under `host.inputs` when the file declares a host. Reading another input is `invalid-value`.
- Everything above holds as for a fixed delay, and reduced motion ignores it the same way. Cases: `delay-input`, `delay-input-max`, `validation-1.2`.

### Entry effects

`enter` lists effects played when the state is entered through a transition (not when a player starts in it): a spring with a `kick`, or keyframes.

```json
"enter": {
  "field.x": {
    "keyframes": [{ "at": 0.16, "value": -10 }, { "at": 0.36, "value": 9 }, { "at": 0.58, "value": -6 }],
    "duration": 0.42,
    "ease": "out-quad"
  }
}
```

- The property's exact current value is the implicit frame at `at: 0`; the active state's resolved target is the implicit frame at `at: 1`. Files list only strictly increasing intermediate points between them.
- `duration` is greater than zero. `ease` uses the tween names or cubic Bézier form, defaults to `linear`, and applies independently to each leg.
- **An ease per frame (1.5).** A frame's own `ease` times the leg that starts at it, as CSS's `animation-timing-function` inside a keyframe does; the effect's `ease` times the first leg and every frame without one. A bounce rises with `out` and falls with `in`: `[{ "at": 0.4, "value": -40, "ease": "in" }]` with `"ease": "out"`. Loop frames take `ease` the same way.
- **Measured frames (1.5).** In a numeric property a frame's value may be [measured](#measured-values): `{ "measure": "menu.width", "times": 0.05 }` is CSS's `translateX(5%)`. It resolves as the frame plays, so a relayout during the sequence moves it. A measured frame not reported yet is left out, and its neighbours join. Colors can't be measured.
- Re-entering the state samples the current value and restarts the sequence without a position jump. Leaving while it plays samples both position and velocity; the destination's ordinary spring can carry that velocity forward.
- A transition in an unrelated parallel region does not interrupt the sequence. Relayout updates its implicit final target without restarting it.
- Keyframes are inline entry effects, not named motions and not transition `animate`.
- **An entry effect can wait (1.7).** A kick or keyframes may have a `delay`, in seconds or read from an app input (`{ "input": "host.index", "times": 0.05, "plus"?, "max"? }`, as a motion's), read when the state is entered.
  - **Until the delay ends,** the property does what the transition set it doing. When the transition delays its own motion by as much, the property holds still.
  - **When the delay ends,** a kick adds its velocity there and moves with its spring to the state's target, and keyframes start from the value at that moment. Cues on keyframe beats move with them.
  - **A relayout meanwhile** moves the effect's end and the effect keeps waiting. **Leaving or re-entering the state** before the delay ends drops the effect.
  - **Reduced motion** skips entry effects as before.
  - In older formats a delay on an entry effect is `delay-outside-animate`.
  - Cases: `entry-delay`, `entry-delay-leave`, `validation-1.7`.

### Following an input

In a state's `follow`, a property tracks an input directly, with no motion:

```json
"follow": { "knob.x": { "input": "knob.drag.x", "range": [0, 20], "overdrag": 0.3 } }
```

- The value is the property's value when the state was entered, plus how far the input has moved since then. Starting from the current value means no jump, even mid-animation.
- With `"multiply": true`, the value is its value at entry × the input's ratio since entry instead: a pinch zoom, where a second pinch continues from the first. From an input at 0 there is no ratio, and the value holds.
- `range` (optional; the property's `min`/`max` by default; numbers or measured) bounds it. Past the range, the value moves `overdrag` times as far as the input (0 to 1; default 0, a hard stop), which feels like a rubber band.
- `"follow": { "knob.x": "knob.drag.x" }` is the short form, with no range.
- When the state is left, the property moves to its new target from where it is, and a spring starts with the input's velocity: the finger's speed carries into the motion.
- A followed property must be numeric and can't also be set, given an entry effect, looped or glided in that state.

### Glide

A value that keeps the velocity it had when its state was entered and slows down by itself:

```json
"free": {
  "glide": { "strip.x": { "momentum": 0.5, "range": [{ "measure": "strip.width", "times": -1, "plus": 240 }, 0] } },
  "when": { "strip.dragstart": "dragging" }
}
```

- The property starts from its value and velocity at entry (a released follow hands over the finger's speed) and moves as `x0 + v0·m·(1 − e^(−t/m))`, with velocity `v0·e^(−t/m)`, where `m` is `momentum` (seconds, default 0.5). It travels `v0·m` in all: exactly where `nearest` with the same momentum projects a throw.
- **Range** (optional; the property's `min`/`max` by default; numbers or measured) bounds it. If the glide would pass a bound, it reaches it at `t = −m·ln(1 − (bound − x0)/(v0·m))` and from then on settles at the bound with the property's motion in `animate`, starting at the speed it had (no motion: it stops there). A glide that starts outside the range settles at the nearer bound at once.
- It has no target: `targets()` reports it like a followed value. Leaving the state hands its value and velocity to the next motion; a committed property glides from rest.
- A gliding property must be numeric and can't also be set, followed, looped or given an entry effect in that state (`glide-conflict`).

### Loops

Periodic motion while a state is active, for spinners, shimmers and typing dots:

```json
"refreshing": {
  "set": { "list.y": 56 },
  "loop": { "spinner.rotation": { "to": 360, "duration": 0.8, "wrap": 360 } }
}
```

- **A loop is an offset added to a numeric property** while the state that lists it is active. The property keeps its ordinary value (base, `set`, motion, kicks, keyframes); what it shows is that value plus the offset.
- **One cycle** runs from offset 0 at normalized time 0, through optional `keyframes` (`{ "at", "value" }`, `at` strictly increasing between 0 and 1), to `to` at 1 (default 0), and repeats every `duration` seconds. `ease` applies to each leg; the default is `linear`. A cycle that ends away from 0 (a turn, a sweep) starts again at 0. `to` and keyframe values may be measured.
- **Timing.** The cycle starts when the state is entered, after `delay` seconds (default 0) during which the offset is 0. Re-entering the state, including a transition to itself, restarts it.
- **Leaving.** When the state is left (or re-entered), the property continues from what it shows, with its own velocity plus the loop's, toward its new target with the destination's motion. If the loop has `wrap` (a period, e.g. 360), the offset is first reduced to its equivalent in `(-wrap/2, wrap/2]`: `offset - wrap * ceil(offset / wrap - 0.5)`. The shown value jumps by whole periods, which a rotation doesn't show.
- `to` or `keyframes` and `duration` are required; `delay` is a time of 0 or more; `wrap` is greater than 0. A property followed or glided in the same state can't loop there.
- `runtime.looping()` is true while any loop runs; adapters keep drawing frames while it is true, even when nothing settles.

### Cues (1.3)

A cue is a named moment for sound and haptics, reported by the runtime at an exact time. The file holds names and numbers; the host maps sound names to its files, and adapters map haptic names to each platform's feedback.

```json
"when": { "host.go": { "to": "on", "cue": { "haptic": "success" } } },
"states": {
  "on": { "cue": { "sound": "pop", "intensity": 0.6, "repeat": { "count": 3, "every": 0.12 } } },
  "invalid": { "enter": { "field.x": { "keyframes": [{ "at": 0.25, "value": -10, "cue": "tick" }], "duration": 0.4 } } }
}
```

**Where cues sit.**
- On a transition: when it fires.
- On a state: when it is entered through a transition, not when a player starts in it.
- On a frame of entry keyframes: at `t + at × duration` after entry.
- On a frame of a loop: on that beat, every cycle, while the loop plays.

**The forms.**
- `"cue"` is a name, an object, or a list of them. A name alone is a sound, and also a haptic when it is one of the haptic intents: `tick`, `select`, `light`, `medium`, `heavy`, `soft`, `rigid`, `success`, `warning`, `error`, `align`, `edge`.
- An object has `sound` and/or `haptic` (`invalid-cue` without either). A haptic that is neither an intent nor a name under `host.custom` is `unknown-haptic`; a custom one reaches only the host's `onCue`.

**What a cue carries.**
- `intensity`, 0 to 1 (default 1), and `pitch`, in semitones (default 0). Either can be `{ "input", "times", "plus" }`, read when the cue is scheduled; intensity is then clamped to 0 to 1.
- `delay`, in seconds after the moment: a time, or a delay read from an input as in [Delay](#delay), read when the moment happens.
- `repeat: { "count", "every" }` fires it `count` times in all, `every` seconds apart.
- `throttle`, a time: a firing less than that after the previous firing of the same cue is dropped.

**Timing rules.**
- A cue on a state, or on a beat of its keyframes or loop, belongs to that state. Firings still to come are dropped when the state is left or entered again.
- Cues on a transition are not dropped.
- Under reduced motion, cue delays are ignored, as motion delays are. Entry keyframes are skipped, so the first cue among their beats fires at the moment of entry instead. Loop beats fire only while the loop plays (opacity loops still play, from 1.1).
- A pending cue keeps the runtime from being settled, so a host's frame loop runs until it has fired.

**Reporting.**
- `takeCues()` returns every cue that came due since the last call, earliest first, each with the time it was due, its names, and its resolved intensity and pitch.
- Cues due at the same time keep the order they were scheduled in: transition cues, then state cues, then beats. Loop beats are taken by property name.

### Particles (1.4)

An emitter sends out many short-lived pieces from one place: confetti from a button, sparkles around a badge, rain from the top of a screen.

```json
"targets": ["button", "confetti"],
"emitters": { "confetti": { "from": "button", "count": 24, "angle": [-150, -30], "speed": [500, 900], "gravity": 1600, "drag": 1.2, "life": [0.9, 1.3] } },
"when": { "host.celebrate": { "emit": "confetti", "cue": "success" } }
```

**Declaring an emitter.**
- **An emitter's name is also a target** (`emitter-not-target` otherwise): the view the host draws its pieces in.
- **`emit`** sends out a wave. It goes on a transition, or on a state, where the wave starts when the state is entered through a transition. It takes a name or a list (`unknown-emitter`).
- A transition may only cue and emit, with no `to`.

**Fields.** A range is a number or `[low, high]`; each piece draws its own value from it.
- `from`: the target the pieces start from (default: the emitter itself).
- `at`: `center`, or the middle of an edge (`top`, `bottom`, `left`, `right`).
- `area`: `[width, height]`, a box around that point that pieces start anywhere in. Rain is `"at": "top", "area": [400, 0]`.
- `count`: 1 to 200, default 20.
- `angle`: degrees, 0 to the right and −90 up (default `[-150, -30]`).
- `speed`: units per second (default `[300, 700]`).
- `gravity`: units per second squared, downward (default 1200).
- `drag`: linear, per second (default 1).
- `spin`: degrees per second (default `[-540, 540]`).
- `life`: seconds (default `[0.8, 1.2]`).
- `fade`: seconds at the end of a piece's life over which it fades (default 0.3).
- `scale` (default `[0.7, 1]`).
- `stagger`: seconds between one piece's launch and the next (default 0).
- `seed`: a whole number (default 1).

**A piece's path is closed form.** With launch velocity `(vx, vy)` from its angle and speed, drag `k` and gravity `g`, at age `a`:
- `x = x0 + vx·(1 − e^(−k·a))/k`
- `y = y0 + (vy − g/k)·(1 − e^(−k·a))/k + g·a/k`

With no drag, `x = x0 + vx·a` and `y = y0 + vy·a + g·a²/2`. Rotation is `spin · a`. Opacity is 1 until the last `fade` seconds of life, then falls linearly to 0. A piece exists from its launch (`index × stagger` after the wave) until its life ends.

**A piece's numbers are drawn from a 32-bit hash** of the seed, the wave (counting from 0 per emitter), the piece's index and a field: angle 0, speed 1, spin 2, life 3, scale 4, start x 5, start y 6. A value is `low + u·(high − low)`. The hash is fixed so that every runtime places every piece in the same place:

```
h = seed·0x9E3779B1 + wave·0x85EBCA77 + index·0xC2B2AE3D + field·0x27D4EB2F  (mod 2^32)
h ^= h >>> 15;  h = h·0x2C1B3C6D;  h ^= h >>> 12;  h = h·0x297A2D39;  h ^= h >>> 15;  u = h / 2^32
```

**Designed paths (1.9).** A celebration planned beat by beat (a peak at 40% of each piece's life, then a fall past the start) is a `path` instead of physics:

```json
"confetti": { "from": "button", "count": 24, "life": [0.9, 1.3], "delay": [0, 0.3], "spin": 0,
  "path": { "ease": "out", "frames": [
    { "at": 0.4, "x": [-60, 60], "y": [-160, -120], "rotation": [-90, 90], "ease": "in" },
    { "at": 1, "x": [-90, 90], "y": [40, 80], "rotation": [-360, 360], "opacity": 0.6 }
  ] } }
```

- **Frames.** `at` is a share of the piece's life, above 0 and up to 1, increasing. A frame may name `x` and `y` (offsets from where the piece starts), `rotation` (degrees), `scale` and `opacity` (factors). Each is a number or `[low, high]`, drawn per piece, so the arc is designed once and every piece varies within it.
- **Between frames.** Each property runs from its start (no offset, no rotation, scale and opacity 1) through the frames that name it, and holds after the last. A leg takes the `ease` of the frame it starts from; the first leg takes the path's `ease` (default `out`).
- **What still applies.** `life`, `fade`, `area`, `stagger`, `count` and `seed` as for physics. `scale` multiplies the path's scale, so pieces differ in size. A path that names no rotation turns at `spin`. `angle`, `speed`, `gravity` and `drag` are physics only (`path-with-physics`).
- **`delay`** (1.9, any emitter): seconds each piece waits after its stagger, a range drawn per piece.
- **Fields drawn from the hash:** delay 7, and frame `j`'s value of property `k` (x 0, y 1, rotation 2, scale 3, opacity 4) from `16 + 5j + k`.

**At runtime.**
- `pieces(emitter?)` lists the pieces alive at the runtime's time, with x and y relative to the start point.
- While pieces fly, the runtime is neither resting nor settled, so `onSettle` comes after the last one.
- Under reduced motion nothing is emitted. The transition's other effects, such as a cue, still happen.

### Reduced motion

Some people ask the system to reduce motion (`prefers-reduced-motion`; WCAG 2.3.3). The format says nothing about it; the runtime does, as an option: `createRuntime(program, { reducedMotion: true })`.

- Every spring and tween becomes a short linear tween (0.15 s), and delays are ignored. Kicks, entry keyframes and loops don't play.
- **From 1.1, a loop on `opacity` still plays.** It fades; nothing moves, scales or turns, which is what reduced motion is for (WCAG 2.3.3 names motion animation; the platforms' guidance replaces movement with fades). A loading indicator therefore keeps signalling progress. A file declaring 1.0 or older keeps the earlier rule, so its meaning doesn't change.
- A glide keeps going: it is the user's own throw. Settling at a bound uses the short tween.
- States, transitions, timers and followed values are unchanged, so nothing functional depends on the setting.
- **The setting can change while the runtime runs:** `runtime.setReducedMotion(on, t)`. Motions that start from `t` on follow the new setting. Turning it on stops the loops it doesn't allow; each hands off as when its state is left (the offset wrapped, the displayed value kept) and returns to its target with the short tween. Turning it off starts the active states' loops from `t`, their offsets at 0. Motions already moving finish as they are, so nothing jumps. Case: `reduced-motion-live`.
- Every adapter follows the system setting as it changes, unless the host passes the option; then a change to the option applies to the running player. `simulate`, `plot` and `render` take `--reduced-motion`.

## Rest and lifecycle

Hosts need to know when motion is over: to move focus once a dialog has opened, to tell a component library its transition has entered, to remove an element once its exit has played. These rules make that moment the same in every runtime and adapter.

**Rest.** A property is at rest at time `t` when:

- it is mapped from a continuous input, or it follows an input in an active state (it moves only when the input does);
- it is mapped from another property that is at rest;
- its last change was a tween or keyframes whose duration has elapsed, or a jump with no motion;
- it glides and what is left of its travel, `|v|·m`, is under 0.001;
- or its last change was a spring whose remaining amplitude, `sqrt((x - target)^2 + v^2 * m / k)` per channel, is below 0.001 (numbers, in logical units) or 0.0001 (colors, per OKLab channel). This is the spring's energy, which never grows, so once a property rests it stays at rest until its target changes.

A running loop's offset never counts: a looping property is at rest when its own motion is. A property with a delayed motion still to start is not at rest.

The runtime is **resting** when every property is at rest, whatever timers are pending, and **settled** when it is resting and no unpaused timer or long press is pending. Values are never snapped at rest; the thresholds only decide when motion is over.

**Lifecycle notifications.** Adapters report, by the same rules:

- **State:** the active states, after an event, a timer or a derived event changes them.
- **Settle:** the active states, once each time the runtime is resting after something moved or the state changed. An interrupted motion reports only the rest that follows the interruption. A state change that moves nothing settles at the next frame. An event nobody handles, and input samples that only move followed or mapped values, report nothing. Pending timers don't delay a settle: a toast settles once shown while its dismiss timer runs, and again once hidden. A host may send events from inside the notification.
- **Exit:** once the machine has entered a host-named exit state from another state and the runtime is settled. Mounting in an exit state is not an exit.
- **Leaving:** a flag, not a notification. It is true from the moment the machine enters a host-named exit state from another state until the exit is reported (or the machine leaves the exit state). An exit that moves nothing is reported at once, so it is never seen leaving.

**First frame.** Before anything happens, a player shows the starting states (the host's, or `initial`), with app inputs as the host gives them (0 otherwise) and measured values at their base until the first layout report. Entry effects of the starting states don't play. Every adapter starts from this frame, and a server can compute it without a clock or platform APIs, so a server-rendered page hydrates without a jump.

Settle is reported from the frame loop, never from inside the call that sent the event. While a loop runs, or a timer or long press is pending, the frame loop continues.

## Compiled programs

`nudg compile` writes a file's compiled form as JSON (`"nudgProgram": 8`, or 9 for a program with a delay read from an input): validated, imports and named motions resolved, spring forms reduced to stiffness, damping and mass, colors as OKLab channels, and every map written as an array of entries so order survives any JSON reader. Runtimes in other languages read this instead of porting the validator; the reference implementation stays the one that explains errors. `spec/conformance/programs/` holds every behavior case compiled this way, and the conformance suite is run against both forms. Program format 8 is frozen with format 1.0. Format 9 adds one thing, a delay read from an input (1.2), and a program that doesn't use it is still written as 8, so runtimes from before 1.2 keep reading it. Runtimes read every earlier program format. A program carries its file's `version`, and a runtime applies that version's rules (1.1's reduced-motion loops); a 1.0 runtime given a 1.1 program plays it by 1.0's rules, which only differ under reduced motion.

## Appendix: format history

Each version added to the one before and kept everything it had. A 1.9 runtime reads them all; `nudg upgrade` raises a file to 1.9. The conformance cases named here define each addition across TypeScript, Swift and Kotlin; compiled programs gained a format when they needed new fields.

| Format | Added | Conformance | Program |
|---|---|---|---|
| 0.1 | States, `set`, `when`, `animate`; `spring`, `tween`, `kick` in `enter`; named motions and `import`; colors in OKLab; pointer events | `toggle-*`, `spring-*`, `kick-pop`, `tween`, `nested-states`, `parallel-regions`, `validation` | 1 |
| 0.2 | Drag events and inputs, `follow`, `nearest`, `map`, machine-level `when`, hover and focus events, `host.<name>` events, starting state | `drag-*`, `any-state-transitions`, `validation-0.2` | 1 |
| 0.3 | Key events, `after:` timers, `step` and `commit`, `min` / `max`, reduced motion | `timer-*`, `step-keys`, `commit-*`, `reduced-motion`, `validation-0.3` | 1 |
| 0.4 | Layout inputs and `measure` | `layout-*`, `validation-0.4` | 1 |
| 0.5 | App and scroll inputs for `map` and `follow` | `continuous-inputs`, `validation-0.5` | 1 |
| 0.6 | `times` and `plus` on measurements | `layout-arithmetic`, `validation-0.6` | 1 |
| 0.7 | Pausable timers | `timer-pause`, `validation-0.7` | 1 |
| 0.8 | Entry keyframes | `keyframes-*`, `validation-0.8` | 1 |
| 0.9 | Measured `follow.range` and `map.from` | `measured-endpoints`, `validation-0.9` | 2 |
| 0.10 | Loops | `loop-*`, `validation-0.10` | 3 |
| 0.11 | Measured map values | `measured-map-values`, `validation-0.11` | 4 |
| 0.12 | Motion `delay` | `delay-*`, `validation-0.12` | 5 |
| 0.13 | The `host` declaration | `validation-0.13` | 5 |
| 0.14 | `longpress`, `doubletap` | `gestures`, `validation-0.14` | 5 |
| 0.15 | Input crossings, scroll direction events | `thresholds`, `validation-0.15` | 5 |
| 0.16 | `glide` | `glide`, `validation-0.16` | 6 |
| 0.17 | Targets read from inputs | `input-targets`, `validation-0.17` | 7 |
| 0.18 | Pinch events and inputs, multiplying `follow` | `pinch`, `validation-0.18` | 8 |
| 1.0 | Nothing new: 0.18, frozen and declared stable | the whole suite | 8 |
| 1.1 | Under reduced motion, opacity loops keep playing | `loop-fade`, `loop-reduced-fade`, `loop-reduced-fade-1.0` | 8 |
| 1.2 | A delay read from an app input | `delay-input`, `delay-input-max`, `validation-1.2` | 9, only when used |
| 1.3 | Shadow, blur, custom properties; cues for sound and haptics | `shadow-blur-custom`, `cue*`, `validation-1.3` | 10, only when cues are used |
| 1.4 | Particles: `emitters` and `emit` | `particles*`, `validation-1.4` | 11, only when used |
| 1.5 | Measured entry keyframes, an ease per keyframe | `keyframes-measured*`, `keyframes-ease`, `validation-1.5` | 12, only when used |
| 1.6 | `shadowSpread`, and an inner shadow: `innerX`, `innerY`, `innerBlur`, `innerSpread`, `innerColor` | `shadow-spread-inner`, `validation-1.6` | as 1.5 |
| 1.7 | A `delay` on an entry kick or entry keyframes; `keep` | `entry-delay`, `entry-delay-leave`, `validation-1.7` | 13, only when used |
| 1.8 | Colors the app names (`host.colors`, `{ "color": name }`) | `host-colors`, `host-colors-start`, `validation-1.8` | 14, only when used |
| 1.9 | An emitter `path` (designed frames, seeded ranges) and `delay` | `emitter-path`, `validation-1.9` | 15, only when used |

The `rest` case defines rest and lifecycle across all of them. Before 0.5, `map` and `follow` read only properties and drag inputs; before 0.9, ranges and map points were numbers; and so on: a feature used in a file that declares an older version is a `needs-version` error whose hint names the version that added it.
