# Changelog

## 1.21.0

`nudg to-css` writes loops. Files and APIs from 1.20 work as before.

- **Loops as CSS animations.** A state's `loop` becomes an `infinite` animation on its rule, with keyframes sampled from nudg's runtime over one cycle, a keyframe's own ease as its timing function, and the loop's delay. A blink, a pulse or typing dots run on a page without JavaScript.
- **Reduced motion** stops them, except a loop that only fades (format 1.1 and later), as the runtime does.
- **Checked.** The proof plays two cycles of each loop against the runtime. Browsers stop an animation without a transition from where it was (measured in Chrome), so a state left partway through a cycle jumps; the report lists it. A spinner that hands its speed on as it stops is still refused.

## 1.20.0

SwiftUI and Compose mix cue sounds the way the web does since 1.19. Files and APIs from 1.19 work as before.

- **SwiftUI.** `model.soundMixing = ["land": SoundMixing(volume: 0.4, gap: 0.04)]` gives a sound its own level and shortest gap, `model.voices = 8` caps the sounds playing at once across models (the oldest is cut with a short fade), and `NudgSoundOutput.volume` is the one output level, applied to sounds already playing.
- **Compose.** `NudgSounds` plays a file's cues: `val sounds = rememberNudgSounds(voices = 8) { load("land", R.raw.land, volume = 0.4, gap = 0.04) }`, then `rememberNudg(program, onCue = sounds::play)`; `sounds.volume` is the output level and `sounds.sound = false` mutes. It is a SoundPool, so pitch plays at half to double speed and a cut voice stops without a fade.
- The mixing rules are one small piece of each runtime (`SoundMix`), unit-tested in CI on Swift and Kotlin.

## 1.19.0

Web cue sounds can be mixed: a level and a gap per sound, a cap on how many play at once, and one output level. Files and APIs from 1.18 work as before.

- **A sound's own level and gap.** `sounds: { land: { url: "/sfx/land.mp3", volume: 0.4, gap: 0.04 } }`. The level multiplies each cue's intensity; a cue sooner than `gap` seconds after the last start plays nothing, so a ball hopping on a hard surface doesn't stack copies. A plain URL works as before.
- **`voices`.** At most this many sounds at once, across players; a new one cuts the oldest with a short fade.
- **`setSoundVolume(v)`.** The one output every sound goes through, applied at once to sounds already playing, so `0` silences them too. Exported from `@nudg/core/dom`, `/pixi` and `/react`.
- **Sound-only files.** A file with `"targets": []` and a cue per event, its intensity read from an app input, plays an app's impact sounds; documented in the guide.
- These options are the web adapters' for now; SwiftUI and Compose follow (#206).

## 1.18.0

A state that reads an app input starts at its value, and web cue sounds keep their loudness on iPhone. Files and APIs from 1.17 work as before.

- **Inputs at the start.** `inputs` when a player starts (`play`, `playDoc`, `createPlayer`, React and React Native `useNudg`, `initialValues`, Swift `Runtime(…, inputs:)`, Kotlin `Runtime(…, inputs = …)`) are read at time 0, so a state that reads one starts there at rest. A result bar the app already knows starts at its share instead of growing from 0. Server rendering with the same `inputs` matches the first frame. Covered by the conformance cases `start-inputs` and `start-inputs-later` on every runtime.
- **Cue sounds through Web Audio.** The DOM and Pixi adapters decode each sound once when the player starts and play every cue through a gain at its intensity, with pitch as its rate. iOS ignores an audio element's volume, so a soft bounce now sounds soft there, and rapid cues start without lag. Audio starts on the first touch; where the browser has an audio session still on `"auto"`, it becomes `"ambient"`, so effects follow the silent switch and mix with music. An audio element stays the fallback (#201).
- **`to-css` wraps a selector list.** A target bound to `a, b` is written as `:is(a, b)`, so a state's selector applies to both.

## 1.17.0

`nudg audit` can guard an app's motion in CI, and `playEach` plays a hover. Files and APIs from 1.16 work as before.

- **`nudg audit --strict`.** It exits 1 while anything is outside nudg (with `--json`, `ok` is false), so new motion written around nudg fails the build instead of lowering a number nobody reads. PlaySnack went from 89% to 81% in ten days, with 40 places nudg already covers.
- **`nudg-audit-waiting <issue>`.** When nudg can't do something yet, report it, build it your own way meanwhile, and mark the line with the issue (`#123`, `owner/repo#123` or its URL). It still counts as outside nudg and the report lists it as waiting, but `--strict` lets it pass. A marker without an issue doesn't count.
- **`playEach` binds on a mouse's first hover.** In press mode, a file that handles `hoverstart` or `hoverend` is now bound when a mouse or pen first moves over the element, before its own `pointerenter`. One file plays the hover and the press, with no `:hover` CSS beside it. Touch, and files without a hover, still wait for a press (#196).

## 1.16.0

A Pixi adapter: game screens drawn on a canvas move with the same files as the app around them. Files and APIs from 1.15 work as before.

- **A Pixi adapter: `@nudg/core/pixi`.** `playPixi` binds a file's targets to Pixi v8 display objects and drives them from `app.ticker`. Position and rotation add to the object's own, scale and opacity multiply it, and a layout pass that moves the object becomes the new base, so nudg never fights the host's layout. Pixi's pointer events become nudg's taps, drags, pinches and hovers by the same rules as the DOM. Reduced motion, `exit`, `onSettle`, cues and colors work as in the DOM adapter. Pixi is not a dependency. Checked in Chrome with Pixi 8.23: a press about the pivot, a toggle's tap, its drag, and its mapped color as a tint. Asked for by PlaySnack, whose game screens draw in Pixi (#126).

## 1.15.0

A number that counts, drawn by the web adapter, and a sharper `nudg audit`. Files and APIs from 1.14 work as before.

- **A number that counts, drawn by the web adapter.** An element bound to a target with `data-nudg-text="<name>"` shows `target.custom.<name>` as its text on every frame: a whole number in the element's language's format (`1,234`). A score counting up, or a place rolling down to 3rd, is a custom property moved like any value, with its ticks as cues on the same clock, and no frame loop in the app. Found planning PlaySnack's leaderboard count-ups.
- **Fixed: `nudg audit` read comments as code.** A comment that named `navigator.vibrate`, `new Audio` or `@keyframes` was counted as motion outside nudg. Comment lines are now skipped.
- **`nudg audit` finds a style object's transition written as an expression.** `transition: reduced ? "none" : grow`, with `grow` a constant set to `"width 700ms …"`, was missed because the line said `none`. Each branch is now read, and a name is followed to the string the file sets it to. Both found auditing PlaySnack.

## 1.14.2

Haptics on the web: a cue's intensity reaches Android browsers, and sound and haptics can follow the app's switch while a player runs. Files and APIs from 1.14.1 work as before.

- **Fixed: a cue's intensity reaches Android browsers.** Where the web adapter falls back to `navigator.vibrate`, it played every intent at full length whatever its `intensity`, so a soft putt and a full swing felt the same. Since `vibrate` has no amplitude, each pulse now lasts 0.35 + 0.65 × intensity of the intent's own (at least 3 ms); pauses keep their length, and intensity 1 is unchanged. Found while designing a golf game's haptics.
- **`sound` and `haptics` can follow a live switch.** In `playDoc` and `play`, either may be a function, asked at each cue, so the app's mute or haptics setting flipped mid-play is followed without rebuilding the player. A getter on the options didn't do this through `playDoc`, which copies its options once.

## 1.14.1

A fix for emitters with drag: gravity now pulls their pieces down. Files and APIs from 1.14.0 work as before.

- **Fixed: gravity pulled emitter pieces up when they had drag.** In the closed form with drag (the default, `drag: 1`), gravity's sign was flipped, so pieces rose for ever instead of falling back. All three runtimes, the spec and the conformance cases shared it. Gravity now pulls down with drag as it does without, and pieces fall at most at `gravity / drag`. A new case (`particles-gravity`) throws a piece up and expects it to come back down. `derive.py` now checks the closed form against a step-by-step integration. Emitters with drag move differently now (they fall), and designed paths (1.9) don't change. Found while moving a real app's confetti cannons onto an emitter.

## 1.14.0

`nudg to-css` now covers what a static page needs. Values that follow the scroll become scroll-driven animations. With `--script`, the page plays the file exactly on nudg's runtime where JavaScript runs, and the CSS stays the fallback. Four new examples play sound for formats 1.7–1.9, and the examples site lets you browse by what an example shows. The DOM player loads without the compiler. Files and APIs from 1.13 work as before.

- **`nudg to-css --script`: exact where the page runs JavaScript.** Beside the CSS it writes a small ES module that plays the file on nudg's runtime, so drags, snapping, timers, kicks, loops, cues and particles come back, exactly as the file says. It follows a state the page shows with its own class or attribute (`[data-closing]` sends the file's close event). The CSS stays the fallback where the script doesn't run. Adding the script is the person's choice; without it, the tool lists what the page loses. Checked in Chrome: a side menu that closes on the page's attribute, and a carousel drag that snaps.
- **A lighter DOM player.** `playDoc` moved to its own module, and the headless player no longer re-exports `toProgram`, so a page that plays a compiled program loads the player without the compiler (170 KB of modules instead of 294 KB, before minifying). Imports from `@nudg/core`, `@nudg/core/dom` and the other entry points are unchanged.
- **Examples with sound.** Four new examples show the newest formats, each with a sound and a haptic: staggered cards whose tags pop in after them (1.7), a theme switch whose colors come from the page's CSS variables (1.8), confetti on a designed path (1.9), and the README's like button. The sounds are the project's own, synthesized by `scripts/sounds.py`. The examples site has a sound switch under the stage, off until a visitor turns it on.
- **Fixed: a component's own theme switch.** The web adapter re-read colors only when `<html>` or `<body>` changed. It now also follows a `class` or `data-theme` change inside the player's root, so a component (or a shadow root) that switches its own theme is followed. Found while building the theme example.
- **`nudg to-css` follows the scroll.** A `map` from a scroll offset (a header that shrinks, an accent that fades as a list scrolls) becomes a scroll-driven animation on the scroller's timeline, checked point by point against the runtime's map and in Chrome. Where scroll-driven animations aren't supported, the values stay as at the top.

## 1.13.0

Everything PlaySnack's migration found missing is in. An entry effect can wait (format 1.7), colors can come from the app's theme and follow it live (1.8), and confetti can follow a designed path (1.9). A page that runs no JavaScript gets plain CSS from the same file (`nudg to-css`). `nudg check` gives an agent one call that says what to fix itself and what needs the person. Files from 1.6 and earlier read as before.

- **`nudg to-css`: a nudg file as plain CSS, for pages without JavaScript.**
  - **What it writes:** a rule per state, under a class or attribute the page toggles, or `:hover`, `:active` and `:focus` when the file enters the state that way. Transitions carry each motion: a tween as `cubic-bezier()`, a spring as `linear()`. `@starting-style` plays the way in on mount, a size from the element itself becomes a `translate` percentage, and colors are `oklab()`, so the browser blends them as nudg does.
  - **Checked:** every change of state is played on nudg's runtime and on the CSS's own timing at 60 points and two sizes. A Chrome test confirms the browser plays the CSS that way. With `--out`, it writes only within the limits.
  - **What a page loses without a script** is listed, not worked around: drags, timers, kicks, loops, cues, particles, layout from another element.
  - **Where:** CLI `nudg to-css`, MCP `nudg_to_css`. `nudg audit` counts the generated CSS as on nudg, by its header.

- **Format 1.9: confetti on a designed path** ([#163](https://github.com/seukwoo/nudg/issues/163)).
  - **What's new:** an emitter may give its pieces a `path` instead of physics: frames at shares of each piece's life, with offsets, rotation, scale and opacity, each a `[low, high]` range drawn from the seed, and an ease per leg. A `delay` range lets each piece wait its own time.
  - **What it's for:** a celebration planned beat by beat (rise to a peak at 40%, fall past the start) used to need one Web Animation per piece in the app. Now it is one emitter in the file, placed the same on every platform, and testable.
  - **Conformance:** TypeScript, Swift and Kotlin share `emitter-path` and `validation-1.9`. A compiled program that uses it is format 15.

- **Format 1.8: colors the app names** ([#162](https://github.com/seukwoo/nudg/issues/162)).
  - **What's new:** a file names colors under `host.colors`, each with a default, and uses `{ "color": "hover" }` in `values` or `set` where it would write a hex.
  - **What it's for:** a themed app's tints, which change with light and dark and while the app runs. When the theme changes, each property showing a color moves to the new one with its own motion.
  - **Where the colors come from:**
    - the web reads each from the CSS variable `--<name>`, at bind and when the theme changes, in any CSS color form;
    - React Native, SwiftUI and Compose take the app's colors (`colors:`) and follow them as they change;
    - every adapter can also be handed a color: `color("hover", value)`.
  - **Audit:** a transition on a background from a CSS variable now points to `host.colors`.
  - **Conformance:** TypeScript, Swift and Kotlin share `host-colors`, `host-colors-start` and `validation-1.8`. A compiled program that uses it is format 14.

- **`nudg check`: everything about an app's motion in one call, and only what needs the person.**
  - **What it checks:** it validates every nudg file, checks each against the platforms' guidelines, and audits the source.
  - **Two lists:** what the AI fixes without asking (validation errors, guideline misses with one right answer, glue nudg replaces), and what needs the person (a long or slow transition, a short timeout, a gap nudg can't fill).
  - **The headline:** its first line is all a person reads, and it says "Nothing needs you" when that's so.
  - **Where:** CLI `nudg check` (exits 1 for CI), MCP `nudg_check`, the guide and the agent skill.
- **`"keep"` (format 1.7):** a file lists the critique codes a person decided to keep, with a note. `check` and `critique` count them as kept and don't raise them again.

- **Format 1.7: an entry effect can wait** ([#161](https://github.com/seukwoo/nudg/issues/161)).
  - **What's new:** an entry kick or entry keyframes may have a `delay`, in seconds or read from an app input (`{ "input": "host.index", "times": 0.05 }`).
  - **What it's for:** a tag that pops in just after its card rises, each card with its own index, needs no timer per item.
  - **While it waits,** the property does what the transition set it doing. Leaving the state before the delay ends drops the effect.
  - **Conformance:** TypeScript, Swift and Kotlin share `entry-delay`, `entry-delay-leave` and `validation-1.7`. A compiled program that uses it is format 13.

- **Docs:**
  - The README shows cues, emitters and shadows in one example, and how to move an existing app (`audit`, then `from-css`).
  - A case study tells how PlaySnack went from 49% to 89% of its motion on nudg.
  - npm keywords now cover haptics, sound effects, particles and CSS animation migration.

- **Fixed: `from-css` read `--animation` times the wrong way round** ([#160](https://github.com/seukwoo/nudg/issues/160)). When the source's `animation` line had one time and the option had two, the option's first time became the delay. Each line is now read on its own, as CSS reads it: the first time is the duration and the second the delay. What the option says replaces what the source said. The report now starts with the timing it read, because the proof uses the same timing and can't catch a misread.

## 1.12.0

Almost every CSS animation now moves onto nudg by command. `nudg from-css` reads transform lists in any order, takes values only the app knows (`--set`), and proves each file against CSS's own blending. Format 1.6 adds what the remaining keyframes drew: a shadow's spread and an inner shadow. On PlaySnack, 41 of 42 keyframes convert; the last is a 1.6 px skew nudg doesn't draw. Files from 1.5 and earlier read as before.

- **Format 1.6: a shadow's spread and an inner shadow.** A ring that spreads and fades, a focus outline and a pressed-in look are now in the file, not a separate ring element.
  - **Properties:** `shadowSpread` grows the drop shadow. `innerX`, `innerY`, `innerBlur`, `innerSpread` and `innerColor` draw an inner shadow beside it (CSS's `inset`), each moving on its own.
  - **Drawing:**
    - the web writes them into one `box-shadow`;
    - Compose uses `dropShadow` spread and `innerShadow`;
    - SwiftUI draws the spread from the box grown by it, and the inner shadow inside the view;
    - React Native skips both with a warning, because Animated can't drive its `boxShadow`.
  - **Conformance:** `shadow-spread-inner` and `validation-1.6`, in all three runtimes.
  - **Fixed:** Compose drew the 1.3 shadow outside the graphics layer, so it didn't move, turn or scale with the view. It does now.
- **`from-css` reads them:** one outer shadow with its spread, and one inset shadow. A color fading to `transparent` keeps its hue, as CSS's premultiplied blend does, and the proof compares colors as they show over white and black. On PlaySnack, every `@keyframes` but `snkTrophyDrop` (a 1.6 px skew) converts.

- **`nudg from-css` converts transform lists in any order.**
  - **Any order:** a list is composed as CSS does and read back in nudg's order (translate, rotate, scale), so `rotate(2deg) translateX(-4px)` becomes the turned translate.
  - **The proof:** between frames it now follows CSS's own blending, function by function (or as matrices when the lists don't match), and accepts the file only within the limits.
  - **A skew** (a rotate after a non-uniform scale) is measured as how far a corner leans, rather than refused outright.
  - **Other fixes:**
    - `scale(0)` frames, which pop something in from a point, convert;
    - `--animation` now covers a `${...}` duration in the source;
    - an infinite animation whose cycle ends away from where it starts (`rotate(1turn)`) no longer fails.
  - **Values only the app knows:** `--set "V.accent=#ff6a00"` (MCP `values`) puts them in where the source interpolates `${...}`, and `color-mix(in srgb, …)` is computed as CSS mixes it.
  - **On PlaySnack:** 37 of 42 keyframes convert as they are, and 39 when `--set` gives the two values the app supplies (a duration and an accent color). The other three can't be converted: a 1.6 px skew (`snkTrophyDrop`), a shadow spread (`snkPopRing`) and an inset shadow (`snkPopFade`).

## 1.11.0

CSS animations move onto nudg by command. `nudg from-css` turns a CSS `@keyframes` block into a nudg file and proves it moves the same, and format 1.5 gives entry keyframes what CSS keyframes say: values measured from the element's size, and an ease per frame. On PlaySnack, 37 of 42 keyframes convert as they are. Files from 1.4 and earlier read as before. A compiled program that uses the new keyframes is format 12.

- **`nudg from-css`: CSS keyframes in, a checked nudg file out.**
  - **What it reads:** one `@keyframes` block (from a `.css` file or a CSS-in-JS string) and the `animation` line that plays it.
  - **What it writes:** a nudg file, entry keyframes for a one-off and a loop for `infinite`.
  - **The proof:** it samples the CSS and nudg at 60 points, at two sizes, and writes the file only within 0.5 px, 0.5° and 0.01. Otherwise it says what it can't convert exactly and why.
  - **A spring for an overshoot:** when the keyframes overshoot, it offers a fitted spring beside the exact conversion, says how far the spring strays from the CSS, and asks. The CLI asks in a terminal; the MCP tool `nudg_from_css` returns both, and the agent asks the person.
  - **Audit:** `nudg audit` now points every convertible `@keyframes` at the exact command.
- **Format 1.5: keyframes that say what CSS says.** It brings entry keyframes up to what CSS `@keyframes` express, so a converted animation moves exactly as it did:
  - **Measured values.** A frame may be measured from layout (`{ "measure": "menu.width", "times": -1 }` is `translateX(-100%)`). It is read as the frame plays, so a resize during the sequence moves it.
  - **An ease per frame.** A frame's own `ease` times the leg after it, in entry keyframes and in loops: a bounce rises with `out` and falls with `in`.
  - TypeScript, Swift and Kotlin share the new conformance cases `keyframes-measured`, `keyframes-measured-unreported`, `keyframes-ease` and `validation-1.5`.
  - A compiled program that uses either is format 12.
- **`nudg audit` leaves out code that moves nothing.** A frame loop counts only when something near it moves on screen (a style, a transform, a scroll, a setter of a moving value), so a frame clock, a re-render throttle or a measurement run isn't reported. Neither is a style set on an element the code just created (a hidden copy box), or `new Audio(...)` for a song or preview the person plays. On PlaySnack this took 10 of 58 findings out: they weren't motion.

## 1.10.0

Particles. Format 1.4 lets a file send confetti out of a button, sparkles around a badge or rain from the top of a screen. Every piece flies on a seeded path that TypeScript, Swift and Kotlin compute the same way, so a burst looks the same on every platform and can be compared and tested. It completes the feedback the 1.3 design set out: motion, sound, touch and particles from one file, on one clock. Files from 1.3 and earlier read as before. A compiled program with emitters is format 11.

- **Format 1.4: particles.** An emitter sends out many short-lived pieces from one place: confetti from a button, sparkles around a badge, rain from the top of a screen ([#118](https://github.com/seukwoo/nudg/issues/118)).
  - **In the file:** `"emitters": { "confetti": { "from": "button", "count": 24, ... } }`, and `"emit": "confetti"` on a transition or a state. A transition may now only cue and emit.
  - **Paths:** each piece flies a closed-form path (launch angle and speed, drag, gravity, spin, a fade at the end of its life). Its numbers come from a fixed 32-bit hash of the seed, the wave and its index, so TypeScript, Swift and Kotlin place every piece in the same place. They share the new conformance cases `particles`, `particles-reduced` and `validation-1.4`.
  - **Lifecycle:** while pieces fly, the runtime isn't settled, so `onSettle` comes after the last one. Under reduced motion nothing is emitted.
  - **Drawing:**
    - the web adapter clones the host's `data-nudg-piece` templates in the emitter's element, and removes them when their life ends;
    - SwiftUI and Compose have `NudgEmitter`;
    - React Native has `pieces()` and `pieceStyle()`.
  - **Format:** schema 1.4; a compiled program with emitters is format 11. New validator codes: `emitter-not-target` and `unknown-emitter`.
  - **`nudg audit`** now points confetti keyframes and confetti libraries to emitters.
- **The agent guide has its "Platform motion" heading back.** 1.9.0's cue section replaced it by mistake.

## 1.9.0

Feedback beyond motion. Format 1.3 lets a file say when to play a sound or a haptic, and the runtime fires it on the same frame as the motion. Every platform plays it its own way: Web Haptics or `vibrate`, UIKit's feedback generators, Android's haptic constants, or the haptics React Native apps already use. Shadows and blur move with their own springs. For anything nudg doesn't draw, a declared custom property keeps the timing in nudg and leaves the drawing to the app. CSS that would fight a file's motion is turned off on the elements nudg moves. Files from 1.2 and earlier read as before. A compiled program that uses cues is format 10; every other program keeps the format older runtimes read.

- **Cues: sound and haptics on the motion's own clock (format 1.3).**
  - A file names moments: `"cue": { "haptic": "success", "sound": "pop" }`, on a transition, on entering a state, or on a beat of entry keyframes or a loop.
  - A cue can carry intensity, pitch (in semitones), a delay (including one read from an input, so a stagger ticks with its items), a repeat and a throttle. Intensity and pitch can read an input.
  - The runtime reports cues at exact times through `takeCues()`. Cues on a state stop when it is left. Under reduced motion their delays go, and skipped beats leave one cue at the moment.
  - Every adapter plays them:
    - web: Web Haptics where a browser has it, otherwise `vibrate` on Android browsers, and sounds from a `sounds` map;
    - iOS: UIKit's feedback generators, and AVAudioPlayer for `model.sounds`;
    - Android: `performHapticFeedback`;
    - React Native: a `haptics` function you pass, such as `expoHaptics(Haptics)`.

    `onCue` hands each cue to the host for custom names and audio engines.
  - TypeScript, Swift and Kotlin share four new conformance cases: `cues`, `cue-beats`, `cue-beats-reduced` and `cue-throttle-delay`.
  - A compiled program that uses cues is format 10.
  - New validator codes: `unknown-haptic` and `invalid-cue`.
  - `nudg audit` flags sounds and haptics played by hand.
- **Format 1.3: shadow, blur, and custom properties.**
  - `shadowX`, `shadowY`, `shadowBlur` and `shadowColor` are plain properties with their own motion, so a lifted card's shadow deepens with the same spring that raises it. `blur` blurs a view.
  - Adapters draw them as `box-shadow` and `filter` on the web, `.shadow` and `.blur` in SwiftUI, and `Modifier.dropShadow` and `Modifier.blur` in Compose. On React Native, `shadowRadius`, `shadowColor` and `elevation` are drawn; shadow offsets and blur, which React Native can't animate, are skipped with a warning.
  - For what no nudg property draws, `target.custom.<name>` is a number nudg moves and the host draws. It is declared under `host.custom`, and on the web it is also the CSS variable `--nudg-<name>`. React Native has `value("card.custom.glow")`.
  - Guardrails: a custom name that nudg draws already (`shadow`, `filter`, `opacity`) is an error naming the built-in, and `nudg audit` lists the custom properties an app uses.
  - TypeScript, Swift and Kotlin share the new conformance cases `shadow-blur-custom` and `validation-1.3`.
  - Schema 1.3. New validator codes: `undeclared-custom` and `custom-is-built-in`.
- **CSS no longer fights a file's motion.** A page's CSS transition or keyframe animation on a property a nudg file writes eased or overwrote every frame. PlaySnack's buttons had `transition: transform .06s` under the nudg press, so the spring arrived late. The DOM adapter now turns those off on the bound element, keeps the rest (a color transition, `transition: all` minus what nudg moves), restores them when the player lets go, and warns once per class so the stylesheet can be cleaned up.

## 1.8.0

How much of an app is on nudg, as a number, and less code to get it to 100%. `nudg audit` finds motion outside nudg and names what replaces each piece. PlaySnack measures 49%, and 38 of its 40 findings can be replaced today. `leaving` and `playEach` replace the last two pieces of glue PlaySnack wrote: the sheet closer and the document-wide press listener. The format stays 1.2; the API only gains.

- **`nudg audit`: is an app's motion on nudg?** `nudg audit src` (MCP `nudg_audit`) finds motion that lives outside nudg:
  - CSS keyframes, and transitions of moving properties;
  - Web Animations and other motion libraries;
  - transforms written by hand;
  - frame loops;
  - timers and listeners around players.

  Each finding names what in nudg replaces it. It starts with the share of motion on nudg, and marks gaps nudg can't cover yet (a keyframe animation of `box-shadow`) to report instead of working around. The skill has agents run it after wiring nudg in. Our examples: 100% for the messenger, one CSS fade left in the video player. PlaySnack: 49%, with 38 of 40 findings replaceable today.
- **`playEach`: one file on every element that matches.** `playEach(presets.press(), "button")` gives every button the same press. An element gets its player when a finger lands, in time for that touch, or as it appears (`when: "mount"`). Removed elements are let go, and disabled controls and `[data-nudg-off]` are skipped. A function of the element picks a variant. PlaySnack kept an 81-line document listener for this.
- **`leaving`: the way out, as a flag.** Every adapter has it next to `present` (`player.leaving()`, `leaving` in the React and React Native hooks, `model.leaving` in SwiftUI, `state.leaving` in Compose), from the runtimes' shared lifecycle. It is true from the moment the machine enters an exit state from elsewhere until `onExit`, so a dim behind a leaving sheet lets taps through without the host tracking it. PlaySnack kept a 78-line closer for this; everything else in it was already `exit`, `onExit` and `present`.

## 1.7.0

Less code around nudg. PlaySnack drives every interaction with nudg, but kept 731 lines of its own motion code and CSS keyframes on seven screens. Part of that was missing from nudg; part of it was already there, and the agent never found it. This release fixes both: one-shots let go by themselves, entrances are one hook, a hidden tab still ends its motion, and the guide and skill now cover the app side. The format stays 1.2; the API only gains.

- **One-shots without glue.** `playDoc(file, el, { start, release })` sends `start` as soon as the elements are bound and lets go by itself at the first rest (or at the exit): the player is destroyed and the elements get their own styles back. `player.done` resolves then. React's `useNudgOnce(file, { replay })` plays a way in on mount and again when `replay` changes. New presets: `pop`, `drop` and `shake`. A trophy that drops in, a countdown number that pops and a field that shakes are each one line, with reduced motion and the tools included, where PlaySnack had CSS keyframes and its own release helper.
- **Agents wire nudg without glue.** PlaySnack's agent-written motion code kept timers, wrappers and CSS keyframes for things the adapters already did (unmounting after the way out, knowing when motion is over, nudgTransition), because the guide and skill taught the file and not the host side. The guide has a new section, "Wire it without glue", mapping what an app needs to the adapter call that does it; the skill and the MCP instructions point to it.
- **A hidden tab still reaches the end.** The DOM adapter moved only on animation frames, which a background tab never draws, so `onSettle` and `onExit` never came there: a sheet closed in another tab never unmounted, and hosts kept fallback timers for it. Each frame is now backed by a timer, so the motion lands at its end and the callbacks come. Found in PlaySnack's motion code ([devlog](docs/devlog.md#2026-11-10-what-playsnack-wrote-around-nudg)).

## 1.6.0

What a whole app needed. PlaySnack applied nudg across its screens and filed seven issues in a day; all seven are fixed here. Players on one element now compose, a staggered list keeps its rhythm in the file with format 1.2's delay from an input, and reduced motion follows the system as it changes, on every platform. Format 1.2 only adds; 1.1 files and compiled programs that don't use the new delay read as before.

- **Format 1.2: a delay read from an input.** A list whose items rise one after another keeps its rhythm in the file and its order in the app: `"delay": { "input": "host.index", "times": 0.06, "max": 0.5 }`, with each item's player given `host.index`. The delay is `input × times + plus`, from 0 up to `max`, read when the transition fires. Before, this took a generated document per item and a timer per nested element ([#124](https://github.com/seukwoo/nudg/issues/124)). TypeScript, Swift and Kotlin share the new conformance cases `delay-input`, `delay-input-max` and `validation-1.2`. Compiled programs are format 9 only when they use it, so runtimes from before 1.2 still read every other program. Schema 1.2; examples, motion libraries and presets declare 1.2.
- **Players on one element compose.** A shared press file on a card that also rises in used to lose one of the two motions, because each DOM player wrote the whole `transform` ([#122](https://github.com/seukwoo/nudg/issues/122)). Now they compose, as stacked modifiers already do on SwiftUI and Compose: transforms follow in bind order and opacities multiply. A size or color that two players write is reported once, and the last one bound keeps it. The element's own transform (inline, or from a stylesheet) stays outermost, so a badge centred with `translate(-50%, -50%)` or a rotated sticker presses in place instead of losing its placement ([#125](https://github.com/seukwoo/nudg/issues/125)). React Native gets `compose(...styles)` for the same thing. Also, `playDoc` on an element another player already marked with the same target name now binds it.
- **Reduced motion can change while a player runs.** Every runtime has `setReducedMotion(on, t)`: turning it on stops the loops it doesn't allow (they return to rest with the short tween, without a jump), turning it off starts the active states' loops, and motions from then on follow the setting. Every adapter now follows the system setting as it changes (DOM, React, React Native, SwiftUI, Compose), and a changed `reducedMotion` option applies to the running player instead of re-creating it, so a React Native player no longer jumps back to its first state when the setting is read. New conformance case `reduced-motion-live`. Reported from real use ([#121](https://github.com/seukwoo/nudg/issues/121)).
- **`destroy()` puts back the element's own inline styles.** The DOM adapter left its last `transform`, `opacity` and sizes on elements it let go of, so a host binding lazily couldn't tell them from its own, and an element with no player kept a transform (and the stacking context that comes with it). Unbinding now restores the inline values the element had before it was bound ([#121](https://github.com/seukwoo/nudg/issues/121)).
- **A sheet opened on mount shows its entrance.** The DOM adapter measured an element bound after the player started (every React ref) one frame later, so an event sent right after mounting (a bottom sheet opened in `useEffect`) moved toward an end computed from a size of 0, and the sheet appeared in place. An element is now measured as it is bound, and the measured values are applied before the first paint. The native adapters still measure after their first layout ([open question](docs/design.md#open-questions)). Reported from real use ([#120](https://github.com/seukwoo/nudg/issues/120)).
- **`playDoc` presses a button that holds another player's part.** `playDoc(doc, element)` bound the element to the file's first target only when nothing inside it carried `data-nudg`, so a settings row holding a switch's knob bound nothing and never moved. Now parts that name none of the file's targets don't count. Reported from real use ([#119](https://github.com/seukwoo/nudg/issues/119)).
- **compare measures sizes on the page it shows.** With `url` (the running app) or `html`, the sizes a file measures and `layout` doesn't give are measured on that page, as the DOM adapter would, so a sheet's verdict uses its real height instead of 0. The result says what was measured and in what window. `measureLayout` and `Measured` are exported from `@nudg/core/node`.
- **An example app: a messenger.** [examples/apps/messenger](examples/apps/messenger) puts the components together the way an app does: a chat list whose rows swipe to archive and close up, a stack transition into a chat, messages that rise in, swipe to reply and hold to react, a typing bubble, a composer whose microphone turns into send, and a jump-to-latest button. Voice and round video messages: hold to record, slide left to cancel, slide up to lock and tap to send, tap to switch between voice and video; a waveform that fills as a voice message plays, and a round video that grows and fills a ring around itself. It asks for the microphone and camera on the first press, records with them where the browser allows, and where it doesn't says why and records along a stand-in. Its README walks through how the code drives a file in three steps. Every motion is a nudg file, seven of them new and five reused unchanged from the examples; the app code holds no motion values. It's on the demo site.
- **A natural size follows its content.** A target measured by `naturalHeight` or `naturalWidth` (an accordion panel, a list row) wasn't measured again when its content grew, since nudg sizes its box; the DOM adapter now watches the children as well. It also measured overflow from children nudg was still moving, so a row whose content was rising into place stayed that much too tall; the transforms the player writes inside the element are now left out, as the spec says.
- **A drag taps nothing, in any player.** Releasing a drag swallowed the browser's click only for the player that dragged, so a target of another player nested inside it (a round video in a message you swipe to reply) still tapped. The DOM adapter now drops that click for every player.
- **A list of swipeable rows scrolls on touch screens.** The DOM adapter set `touch-action: none` on every target a file drags, so a finger on a row that swipes sideways couldn't scroll its list. A target the file drags along one axis now leaves the other to the page (`pan-y` for a sideways swipe). `dragAxes(program)` says which axis each dragged target uses, for other hosts. React Native, SwiftUI and Compose still take every touch on a dragged target; they follow next.

## 1.5.1

React Native keeps up with its own Animated, and agents show a change in fewer turns. Both came from measuring: a release build on an idle machine, and transcripts of agents editing the same bottom sheet. The format stays 1.1; the API only gains.

- **React Native keeps up with its own Animated.** The hook set every property on every frame, and React Native updates a view on each set, so a spinner (rotation, opacity, scale) cost three view updates a frame where React Native's JS-driven Animated costs one. Values that haven't changed are now skipped: in a release build with 60 spinners, nudg went from 13 to 25.5 JS frames a second, against Animated's 26.2.
- **Fewer turns for an agent to show a change.** Measured on the same four bottom-sheet edits, Claude with the skill went from 14.2 turns and $0.36 a change (1.4) to 11.0 and $0.25, all passing. The MCP instructions no longer tell the agent to validate after every edit (compare does it) or to read the whole guide before a small change; the skill says how an app's event reaches a file (`host.events` and `send`), and to pass the sizes a file measures.
- **compare says when a missing measurement can hide the change.** A file that measures a size (a sheet's height) and is compared without `layout` rests at 0 in both versions, so the change looked like none; compare and `nudg compare` now say which sizes to pass, first when the versions look identical.
- **A graph Chrome can't draw no longer fails the call.** `nudg_compare` and `nudg_plot` keep their verdict and numbers and say the picture is missing (headless Chrome can time out on a busy machine), and the error is Chrome's last line, not its display warnings.

## 1.5.0

What measuring agents at work changed, easier finding, and screen readers that adjust sliders on native. Claude edited the same bottom sheet built with nudg and with Motion: both came out correct, so correctness isn't the difference; showing the person what changed is, and nudg's loop now does it in one call after an edit. The format stays 1.1; the API only gains.

- **One call after an edit.** `nudg compare` (and MCP `nudg_compare`) also lists the critique findings the change brings, so an agent no longer needs separate validate and critique calls before showing the person; the skill and the MCP instructions say so. Found by measuring agents at work: the skill's loop took about twice the turns of a plain edit.
- **A misspelled event says so.** When the app sends an event the file can never act on (`send("close")` for a file that handles `host.close`), the DOM and React players and the React Native hook warn once in the console and name the file's host events; before, nothing happened and nothing was said.
- Starters from `nudg recipe --source` link their schema (`"$schema"`), and `nudg upgrade` keeps that link on the file's new version.
- **Screen readers adjust sliders and steppers on native.** When a file steps a target with arrow keys, SwiftUI's `nudgKeys` makes it adjustable (VoiceOver's swipe up and down), Compose's `nudgKeys` adds Increase and Decrease actions for TalkBack, and React Native's `gesture` adds `increment` and `decrement`; each sends the arrow key a slider takes on the web. Checked on an iOS simulator and an Android emulator, failing without the change.
- The Compose demo app draws below the status bar on Android 16 and has a slider.
- Easier to find: the package names its platforms and MCP in its keywords and declares `mcpName` for the MCP registry (`server.json`, kept in step with the package version by a test), and the demo site serves `llms.txt` and the current schema at `/schema.json`.

## 1.4.0

A first run that works, from an empty project, and half the web bundle. Following the README in a new Vite app found what got in the way; the fixes are below, and `@nudg/core/vite` compiles files at build time so nudg adds about 14 kB gzipped instead of 28. The format stays 1.1; the API only gains.

- **A first run that works.** From a fresh project, the README now starts from a recipe (`nudg recipe toggle --source`), and its React snippet carries the minimum styles; pasted as it was, the toggle had no size and nothing showed. `compare --before` outside git says how to go on.
- **The compare page mirrors taps,** as the playground and NudgCompare do: a tap or drag on either stage happens on both.
- **Half the web bundle: `@nudg/core/vite`.** The Vite (and Rollup) plugin compiles `.nudg.json` imports at build time, fails the build on a file with errors, and keeps the compiler out of the bundle: nudg in a React app drops from about 28 kB to 14 kB gzipped, presets included. Presets are built by a small converter held by a test to the compiler's exact output. `nudg({ compiler: true })` keeps the compiler for documents made at run time. The adapters also accept compiled programs (`nudg compile` output) directly, and the package is marked side-effect free.
- **Releases build on JitPack right away,** so the first person to add a new Kotlin version doesn't wait for the build.

## 1.3.0

NudgCompare on every native host: React Native joins SwiftUI and Compose, and SwiftUI's is checked live in a window on the iOS simulator. The format stays 1.1; the API only gains.

- **NudgCompare on React Native.** `<NudgCompare comparison={bundle}>{(nudg) => <YourView nudg={nudg} />}</NudgCompare>` from `@nudg/core/native`, with the same rules as SwiftUI's and Compose's: headline first, a loop, mirrored taps, Replay and ¼× / ⅒×. Its timeline is platform-free code in the core, unit tested. Checked through Expo Go on an Android emulator.
- **SwiftUI's NudgCompare checked live.** A test hosts it in a real window on the iOS simulator and measures both knobs every frame on real time: the bouncier one peaks ~4 pt further, both rest at the target, and the run starts over after rest plus the pause.

## 1.2.0

Judge a change on native: `nudg compare --bundle` and `NudgCompare` bring the side-by-side before and after to SwiftUI and Compose apps, on their own views. The format stays 1.1; the API only gains.

- **Judge a change on native.** `nudg compare a b --bundle x.compare.json` (MCP `bundle`) writes the comparison as data: both versions compiled, the events, the verdict. `NudgCompare` (SwiftUI and Compose) plays it on the app's own view, in a preview or a debug screen: the headline first, before and after side by side, in a loop, a tap on either side happening on both, Replay and ¼× / ⅒× slow motion. Checked on an iOS simulator and an Android emulator, down to where each knob is drawn. New API: `compareBundle`, `Comparison` (Swift, Kotlin), `NudgCompare`.
- **The API snapshot sees Kotlin members after a multi-line class header.** `Program.decode` and `PointerTracker`'s methods were public in 1.0 but missing from `api/kotlin.txt`; nothing about them changed.

## 1.1.0

Accessibility on every platform. Screen readers can activate native targets as they could on the web, Compose follows the system's "Remove animations", and format 1.1 keeps opacity loops under reduced motion so loading indicators keep signalling. Nothing breaks: 1.0 files keep 1.0's rules, and the public API only gains `systemReducedMotion()` on Compose.

- **Format 1.1: reduced motion keeps fades.** Under reduced motion a loop on `opacity` keeps playing, so a pulsing loading indicator keeps saying "still working"; loops that move, scale or turn still stop. Files opt in by declaring 1.1 (`nudg upgrade`); a 1.0 file keeps 1.0's rule. TypeScript, Swift and Kotlin share conformance; compiled programs stay format 8. Schema 1.1; the examples, motion libraries and presets declare 1.1.
- **Screen readers activate native targets.** When a file handles a target's tap, SwiftUI's and Compose's `nudgPress` and React Native's `bind().gesture` add the platform's activation action, so VoiceOver and TalkBack can trigger it; on the web a click was already a tap. The role and label stay the host's. Checked with an accessibility activation on an iOS simulator and an Android emulator.
- **Compose follows "Remove animations".** `rememberNudg`'s `reducedMotion` now defaults to the system setting (`systemReducedMotion()`) instead of false, as every other adapter does.

## 1.0.0

The stable release. Format 1.0 freezes 0.18's semantics, and the public surface is pinned by tests on every platform: validator codes, the conformance suite, the schema, compiled programs, and the APIs of `@nudg/core`, the CLI, the MCP tools, the Swift package and the Kotlin modules. The native runtimes are checked on an iOS simulator and an Android emulator.

**Compatibility.** Within 1.x, files and APIs only gain: a 1.0 file means the same thing to every 1.x runtime, a code or API is never renamed, removed or given a new meaning, and new format features arrive as 1.x versions that a file opts into. Anything that would break waits for 2.0. Every 0.x file keeps working; `nudg upgrade` raises one to 1.0.

- **Format 1.0.** The stable format: 0.18's semantics under `"nudg": "1.0"`. Every 0.x file keeps working; `nudg upgrade <file...>` raises a file to 1.0 once it validates, keeping the rest of its text, and `--check` fails CI on older files. Schema 1.0. The examples, motion libraries and presets declare 1.0; the speed dial gained Escape to close, which the critique asks of overlays from 0.3 on.
- **Native, checked on devices.** The Swift package gained an XCTest suite (the conformance suite, a SwiftUI render checked pixel by pixel, the lifecycle) that runs on the Mac and, through `swift/test-ios.sh`, on an iOS simulator in CI. The Compose demo has instrumented tests that drive a tap, a drag and a two-finger pinch on an Android emulator. React Native's touch handling moved to a tested module.
- **Compose stops drawing when nothing moves.** The adapter requested a frame every vsync forever, which kept the app busy (and Compose tests from ever going idle). Frames now run only while something moves or a timer or long press is pending; time stands still while idle, so a motion started after a pause doesn't skip ahead.
- **One spec for 1.0.** [The format spec](docs/spec.md) is rewritten from eighteen "Additions in 0.x" sections into one document by topic (files, values, machines, events, inputs, motion, rest, compiled programs), with what each version added in an appendix.
- **A frozen surface.** [`docs/errors.md`](docs/errors.md) lists every validator, warning and critique code with what it means, and a test keeps it in step with the source. `api/` records the public API of every package entry point, the CLI, the MCP tools and the Swift and Kotlin modules; a test fails on any change until `npm run api` records it on purpose.
- **The 1.0 plan.** The roadmap's 1.0 stage covers the format, the frozen surface (error codes, conformance, schema, compiled programs, public APIs on every platform), one consolidated spec, native checks on an iOS simulator and an Android emulator, and a compatibility policy: within 1.x everything only gains.

## 0.14.0

Every recipe has a starter. Targets read from app inputs (format 0.17) give the animated list its drag-to-reorder and any gauge or counter a spring to the app's value; pinches with two pointers (0.18) give the image viewer its zoom. The recipe catalog has no gaps left.

- **Format 0.18: pinch.** `pinchstart` / `pinchend` and the inputs `pinch.scale`, `pinch.rotation`, `pinch.x`, `pinch.y` from two pointers, and `"multiply": true` in a follow so a zoom scales by the pinch's ratio. The shared pointer tracker (TypeScript, Swift, Kotlin) implements the two-pointer rules and is checked the same way in each; the DOM, React Native and Compose adapters track pointers, SwiftUI reports the system's magnify and rotate gestures. The image viewer has a starter, checked with two real touches in Chrome. Every recipe in the catalog now has a starter. Schema 0.18.
- **Format 0.17: targets from inputs.** A `set` target may read an input, `{ "input": "host.level", "times": 180, "plus": -90 }`; each new sample retargets with the property's motion instead of jumping like `map`. TypeScript, Swift and Kotlin share conformance; compiled programs are format 7. Schema 0.17.
- **Animated list.** Insert, delete and drag-to-reorder with one player per row and the order in the host (`examples/list-host.js`); the dropped row springs to the slot the host passes and the order is committed without a jump. Checked in Chrome. The collection-coordination gap is gone.

## 0.13.0

Gestures and motion from input: long press and double tap, events when an input crosses a value or a scroll changes direction, and glide for flings without a snap point. Formats 0.14 to 0.16; hide-on-scroll, the free-scrolling carousel and a double-tap like have starters, and only two gaps remain in the catalog (animated list, pinch zoom).

- **Format 0.16: glide.** A state's `glide` lets a released value carry on with its velocity and slow down by itself, travelling velocity × `momentum`, the same projection `nearest` uses. At a range end (numbers or measured) it settles with the property's own spring. It rests when what's left of the travel is under 0.001. TypeScript, Swift and Kotlin share conformance; compiled programs are format 6. The free-scrolling carousel has a starter, checked with a real fling in Chrome; the decay gap is gone. Schema 0.16.
- **Format 0.15: events from inputs.** A crossing is an event key such as `host.volume>0.6` or `list.scroll.y<24`: it fires when an input sample crosses into the condition, once until it leaves. `target.scrolldown` / `scrollup` (and `scrollright` / `scrollleft`) report a scroll's direction, turning only after 8 units back from the furthest point. Inputs only, so every runtime agrees; TypeScript, Swift and Kotlin share conformance. Hide-on-scroll has a starter and the scroll-direction gap is gone. Schema 0.15.
- **Format 0.14: long press and double tap.** The runtime derives `target.longpress` (held 0.5 s; its tap is swallowed) and `target.doubletap` (a second tap within 0.3 s) from the down, up and tap every adapter already sends, only for targets the file uses them on. Deterministic and shared by TypeScript, Swift and Kotlin through conformance; a pending long press keeps the runtime from settling. The DOM adapter suppresses the context menu and touch callout on long-pressable targets. A double-tap-like example joins the reaction recipe. Schema 0.14.

## 0.12.0

Recipe coverage for common app patterns. Every UI word in the catalog now has a standard answer, and most have a validated starter: formats 0.10 to 0.13 add loops, measured map values, motion delays and a declared host, which give starters to spinners, skeletons, typing indicators, screen transitions, menus and speed dials. The catalog grew from 22 to 44 recipes and the site to 44 examples.

- **Recipes for what nudg can't do yet.** Menu, speed dial, animated list, spinner, skeleton, typing indicator, hide-on-scroll, stack navigation, full-screen modal, shared element, drawer, image viewer and free-scrolling carousel are in the catalog with `"starter": null` and the gaps the host fills. Gap capabilities are a fixed list, and `nudg recipe --gaps` counts them. Catalog version 2: `starter` may be null.
- **Nine new recipes with starters:** text field (floating label, focus line, error), checkbox, radio group, filter chips, star rating, badge count, page indicator, stepper and expanding search bar, each with an example on the site. A new "Fields & forms" category holds the field, search bar and stepper.
- **Format 0.10: loops.** A state's `loop` adds a periodic offset to a number while the state is active: `to` for a turn or a sweep, `keyframes` for a pulse, `delay` to stagger the same loop across dots, `wrap` so a spinner stops by the shortest turn. Values may be measured. Leaving hands the shown value and velocity to the next motion, reduced motion runs no loops, and a looping property counts as at rest for `onSettle`; `runtime.looping()` keeps adapters drawing. TypeScript, Swift and Kotlin share conformance; compiled programs are format 3. Schema 0.10.
- **Format 0.11: measured map values.** A numeric value in a map's `to` may be a measure object, resolved in the mapped property's coordinates; until layout arrives the map holds its compiled base. TypeScript, Swift and Kotlin share conformance; compiled programs are format 4. Schema 0.11.
- **Screen transitions:** stack navigation (push, pop, back swipe with parallax), full-screen modal (the presenter shrinks back), shared element (a card between two measured boxes) and a push drawer now have starters and examples. Each is one player whose targets are roles; the host binds the screens and unmounts on exit. The "screen composition" gap is gone from the catalog.
- **Format 0.12: motion delay.** A motion in `animate` (top level or a transition's) may have `delay`; until it ends the property keeps doing what it was doing, a retarget drops a pending motion, a pending motion keeps the runtime from settling, and reduced motion ignores delays. Sequence and stagger are growing delays on a transition. TypeScript, Swift and Kotlin share conformance; compiled programs are format 5. Schema 0.12.
- **Format 0.13: the `host` declaration.** An optional block lists the app events and inputs (with their range) a file uses. With it, an undeclared `host.*` name is an error with the nearest declared name as a hint, unused declarations and maps outside a declared range are warnings, and `nudg generate` lists exactly the declared names. No behavior changes; there is deliberately no store or variables. Name hints now count two swapped letters as one edit. Schema 0.13.
- **Menu and speed dial** have starters (items and actions one after another, reversed on close), and the accordion fades its content in after the panel makes room. The `sequence` and `stagger` gaps are gone from the catalog.
- **Spinner, skeleton and typing indicator** recipes now have starters and examples, and pull-to-refresh turns its spinner with a loop instead of host CSS.

## 0.11.0

Completes the host-integration stage: server-rendered pages start on the right frame, and everything an AI tool can rely on is documented as one editing contract. Releases are now published from GitHub.

- **The editing contract for AI tools.** The schema, validator codes, agent guide, recipes, skill and generated host names are documented together as the one contract for anything that writes nudg files.
- **Releases publish from GitHub.** A published GitHub release puts the same version on npm through trusted publishing, with provenance.

- **Server rendering without a flash.** The first frame (starting states, known app inputs, measured values at their base) is now a pure function. React's `useNudg` returns `style(name)` for the markup, `@nudg/core/dom` exports `initialStyles(program, { state, inputs })` and `cssText(style)` for any server, and `initialValues` is exported from the core. React and React Native take an `inputs` option for app values known before mount. The DOM adapter and the server share one CSS conversion, and a Chrome test checks that server markup hydrates without a mismatch or a jump.

## 0.10.0

The first host-integration release: the host's names are type-checked, React can feed app values directly, and every platform says the same thing when motion is over. Measured layout now reaches drag bounds and derived feedback. TypeScript, Swift and Kotlin share format 0.9 and the new rest rule.

- **Format 0.9: measured follow and map endpoints.** `follow.range` and `map.from` accept the existing `{ "measure", "times", "plus" }` object, so responsive drag bounds and derived feedback share the same layout values as resting states. Unmeasured follows stay unconstrained and maps hold their base until the first complete report; relayout updates endpoints without restarting the gesture. TypeScript, Swift and Kotlin share conformance; bottom sheet and swipe row remove their duplicated layout constants. Schema 0.9.
- **`onSettle`: one "motion is over" notification everywhere.** Every adapter (headless and DOM players, React, React Native, SwiftUI, Compose) calls `onSettle(states)` once each time every value has come to rest after something moved or the state changed. Pending timers don't delay it; an interrupted motion reports only the rest after the interruption; followed and input-mapped values never report. `nudgTransition` now calls the library's `onEntered` when the entrance has actually settled, not on the next frame. SwiftUI's `NudgModel` and Compose's `rememberNudg` gain `exit`, `onExit` and `present`.
- **Rest is specified.** The spring-energy threshold that decides when motion is over is now part of the spec, and runtimes expose `resting(t)` (nothing moves) beside `settled(t)` (nothing moves and no unpaused timer is pending). The new conformance case `rest.json` checks both in TypeScript, Swift and Kotlin.
- **`nudg generate`: type-safe host names.** Writes `x.nudg.ts` beside `x.nudg.json`, a types-only interface of the file's targets, handled events, continuous inputs and state paths, imports included. `useNudg<XContract>(x)` on React and React Native, `play` / `playDoc` and `createPlayer` take it as a type argument, so a misspelled name fails to compile; without one, strings work as before. `--check` fails in CI when a module is missing or stale. Also as the `nudg_generate` MCP tool; `contract` and `contractModule` are exported.
- **`input` on the React and React Native hooks.** `useNudg(...).input("host.level", 0.5)` supplies format 0.5 app inputs without dropping to the DOM or headless player. The latest values carry over when the program changes or the player restarts, and values given before mount apply when the player starts. Names the file doesn't read return false.
- **Compiled program format 2.** Measured endpoints survive `nudg compile`; current TypeScript, Swift and Kotlin decoders continue to accept format 1 programs.

## 0.9.0

Measured layout arithmetic, pausable state timers and authored entry keyframes deepen the motion language without expanding nudg into a component library. TypeScript, Swift and Kotlin share the same format 0.8 behavior.

- **Format 0.6: arithmetic on layout measurements.** Measured sizes and aligned positions accept optional `times` and `plus` fields, evaluated as `measurement * times + plus`. TypeScript, Swift and Kotlin share the same conformance case and compiled-program representation. Bottom-sheet snap states and swipe-row resting width now derive from host layout; the segmented indicator measures each segment directly. Schema 0.6.
- **Format 0.7: pausable timers.** An `after:` transition can declare independent `{ "on", "off" }` pause reasons. The first active reason freezes the remaining duration and the final one resumes it; state re-entry resets everything, and a due timer still wins a same-time event tie. TypeScript, Swift and Kotlin share conformance and compiled-program behavior. Toast reading time now pauses for hover, focus and app suspension; video-control auto-hide pauses for hover, focus, scrubbing and suspension. Schema 0.7.
- **Format 0.8: transient entry keyframes.** A state's `enter` can list normalized intermediate `{ "at", "value" }` points between the implicit current value and state target. Re-entry restarts continuously, interruption hands velocity to the next spring, unrelated parallel transitions leave the sequence alone, and relayout updates its final target. Reduced motion skips the transient sequence. TypeScript, Swift and Kotlin share conformance; the validation-feedback recipe and shake example now use authored multi-beat motion. Schema 0.8.
- **Stronger media examples.** Project-site-safe media URLs keep artwork, audio and video available after deployment. The video-call recipe can join with unavailable devices, retry camera permission in place, preserve mute while switching cameras and reset tracks cleanly between calls.
- **Parallel-region critique coverage.** `nudg critique` now measures transitions inside parallel state machines instead of returning a misleading zero-transition clean report.

## 0.8.0

Semantic recipes, continuous app and scroll inputs, native drag and keyboard parity, direct Swift Package and JitPack installation, and complete voice, camera, video-call, music-player and video-player examples. The same interaction contracts now reach Web, React Native, SwiftUI and Jetpack Compose.

- **Semantic recipes for natural-language UI.** A versioned catalog maps human terms and aliases such as `toggle`, `sheet`, `video chat` and `audio player` to expected parts, states, events, inputs, host responsibilities, motion, known format gaps and a validated starter. Every shipped example belongs to one recipe. `nudg recipe [name] [--json|--source]` and the new `nudg_recipe` MCP tool expose the same contracts; the package ships the catalog, schema and starter files. Runtime syntax remains component-neutral.
- **Format 0.5: continuous app and scroll inputs.** `map` and `follow` can read finite values supplied as `host.<name>` and `target.scroll.x/y`; inputs start at 0 and only names referenced by the program are accepted. The DOM adapter reports referenced scroll offsets automatically. The compiled form distinguishes property and input sources, and the TypeScript, Swift and Kotlin runtimes pass the same conformance case. New microphone-level and shrinking-app-bar examples; schema 0.5.
- **Cross-platform support is visible in the examples site.** The browse view names the Web, React Native, SwiftUI and Jetpack Compose hosts and their shared conformance status. Every example detail now includes React Native, SwiftUI and Compose integration snippets beside the existing nudg, HTML and React tabs. The microphone example also supplies its live app input inside the demo, with stream cleanup on reset and navigation.
- **The microphone demo is now a voice-chat example.** It includes participant and room context, connection and permission states, elapsed time, an accessible live input meter, real track mute/unmute, leave and rejoin behavior, and complete stream, animation-frame, timer and audio-context cleanup. `host.volume` still drives the portable speaking feedback while device and call lifecycle stay in the host.
- **Camera patterns separate capability from intent.** A shared browser camera controller owns permission, `MediaStream`, track toggles, front/rear switching and still capture. The new Video Call example layers independent call, camera and microphone regions over it; the Camera example adds photo/video modes, shutter and recording feedback, review and retake. Both appear in a dedicated Media category and keep device APIs in host code.
- **Music and video playback patterns.** A shared media host turns `HTMLMediaElement` lifecycle into portable `host.*` events and normalized progress, buffer and volume inputs. Both players distinguish pause from stop (stop returns to the beginning) and use a speaker control for mute. Music Player adds seek, skip, volume, speed and repeat; Video Player adds an actual video surface, buffering feedback, auto-hiding controls, Picture in Picture and fullscreen. Both include local media assets and work as standalone pages and inside the examples site.
- **Drag and keys beyond the web.** One set of pointer rules (`PointerTracker`: press, 4-unit slop, `dragstart`, travel inputs, `dragend`, no tap after a drag) in TypeScript, Swift and Kotlin. React Native: `bind(name).gesture`. SwiftUI: `.nudgPress` drags too, and `.nudgKeys`. Compose: `nudgPress` drags too, and `nudgKeys`. The Swift and Kotlin conformance runners check a drag that turns the drag toggle on; React Native and Compose were checked on the Android emulator.
- **Install outside npm.** A root `Package.swift` makes the Swift runtime and SwiftUI adapter installable by this repository's URL (Swift Package Manager); `jitpack.yml` and Maven publications make the Kotlin runtime and Compose adapter installable as `com.github.seukwoo.nudg:nudg` / `:compose` from a release tag. Both checked with separate consumer projects (by path and from the local Maven repository); the first tagged release proves the remote paths.

## 0.7.0

Format 0.4 (layout as input), a motion critique, usage sharing, bridges to component libraries, and the first runtimes beyond the web: React Native, Swift with SwiftUI, Kotlin with Jetpack Compose. The same file plays on all of them.

- **Kotlin runtime and Jetpack Compose adapter** (`kotlin/`). The runtime (plain JVM, no dependencies) reads compiled programs and passes the whole conformance suite; `Modifier.nudg`, `nudgPress`, `nudgLayout` and `rememberNudg` for Compose, reading values in graphics layer, layout and draw blocks. A demo app plays the toggle and press examples; checked on an Android emulator. CI runs the Kotlin suite.
- **Swift runtime and SwiftUI adapter** (`swift/`). The runtime reads compiled programs and passes the whole conformance suite; `NudgSwiftUI` gives `.nudg(model, "knob")`, `.nudgPress`, `.nudgLayout` and a `NudgModel` driven by `TimelineView`. CI runs the suite on macOS and renders a toggle with SwiftUI's `ImageRenderer`.
- **`nudg compile`** writes the compiled program JSON (format 1) that native runtimes read; `programToJson` / `programFromJson` in `@nudg/core`. The conformance suite runs every case through this form too, and `spec/conformance/programs/` holds the compiled cases.
- **Component libraries.** `watch: true` (DOM and React) follows the state libraries show on the element: `data-state` (Radix, shadcn/ui, Ark) and `aria-expanded/checked/selected/pressed` (Headless UI, React Aria, native) become `host.*` events. `nudgTransition(file)` from `@nudg/core/react` is a react-transition-group style transition for MUI's transition slot (and Ant Design, React Bootstrap): the library says when, nudg plays the file and keeps the element until the exit settles. New `presets.appear()` for dialogs, menus and popovers. Tested in Chrome on real MUI 9 and Radix components.
- **React Native.** `@nudg/core/native`: `useNudg` writes values to `Animated` values the views read; `bind(name)` gives `style`, `press` handlers for `Pressable`, and `onLayout` for `measure`; `send`, `state`, `present`, exits and Reduce Motion as in React. Checked on an Android emulator through Expo Go. `react-native` (and now `react`) are optional peer dependencies.
- **`createPlayer`** in `@nudg/core`: the runtime plus its frame loop, with the clock and frame scheduler supplied by the host, for any non-DOM host (React Native uses it; a canvas or game loop can too).
- **`nudg critique` / `nudg_critique`: is the motion good?** Plays every transition from rest and checks it against platform motion guidelines and accessibility rules: `slow-transition`, `late-feedback`, `invisible-change`, `bouncy-fade`, `slow-exit`, `short-timeout`, `no-escape`. Settle times are perceptual (within a pixel or 0.5%), not the runtime's rest threshold. Each finding has a JSON pointer, a fix and its source; `--strict` exits 1 on warnings. The MCP instructions and the skill tell the agent to run it after each change.
- **Format 0.4: layout as input.** `{ "measure": "tab2.x" }` / `{ "measure": "panel.naturalHeight" }` in `values` and `set`. The host reports each target's box and natural size as `target.layout.*` inputs; positions align (the translation onto the measured box), sizes are the size; the first report places, later reports move with the property's motion. The DOM adapter measures (offsets, scroll size) and re-measures on resize, font load and late binding. `--layout` / `layout` for `simulate`, `plot` and `compare`, with a note listing missing measurements. New `tabs` example; `accordion` opens to its content. Schema 0.4, conformance `layout-*` and `validation-0.4`.
- **`nudg log --share [--note "..."]`** prints exactly what it would share (counts only: rounds per change, verdicts, tool calls, versions; no file names, paths, URLs or code) and opens a prefilled GitHub issue to read and submit. **When a change reaches three rounds**, the CLI asks right then, and over MCP the compare result tells the agent to ask the person once; if they agree, the new `nudg_share` tool returns the link with their note for them to submit. Otherwise the CLI suggests sharing at most once a week; README and CONTRIBUTING ask for it.
- **A local judge log.** Every `compare`, `observe` and `validate` (CLI and MCP) appends a line to `~/.nudg/log.jsonl`; `nudg log` summarizes it, above all rounds per change (the same file compared again within 15 minutes) and rounds that showed nothing anyone could see. It never leaves the machine; `NUDG_LOG=off` turns it off, `NUDG_LOG=<file>` moves it.
- **`nudg skill`** installs a Claude Code skill (`/nudg`) that teaches the agent the say, see, judge loop, for the project or (`--user`) every project.

## 0.6.0

The judge loop in one call from a real app: compare against the running page and against git. Format stays 0.3.

- **Review fixes for the two features below** (each reproduced first): the MCP page opens once per server session instead of a new tab per call, identical versions open nothing, labels and names are readable (`file @ HEAD`, never a temp path), the result says which side is which from the labels, `open` must be `true`/`false`, pages live in a per-session folder so sessions don't overwrite each other, materialized revisions are removed after use, `before` with `a`/`b` is an error, snapshot targets come from both versions, the filmstrip harness serves a materialized revision's imports, nested imports play on the compare page, the compare page shows a compile error on its stage instead of staying blank, a down dev server is named instead of "targets not on the page", and the test suite never opens a browser. Snapshot: body-wide targets get a wrapper instead of a `<body>` that merged into the compare page, a positioned target brings its container, shadow roots become declarative templates with their styles inlined, a local page's resources resolve from the file, and notes report state-dependent rules, `<use>` references outside the element, and targets outside the chosen element. Git: a moved folder gets a real message; `--before` without a value is an error.
- **The "before" from git.** `nudg compare <file> --before HEAD` (or any revision) and `nudg_compare` with `file` + `before`, or `{ file, rev }` on either side: the old version and its imports are read from the repository, so there is no copy to make or clean up. Labels default to the revision and "now".
- **Compare from the running app.** `nudg compare --url <app> [--select css] [--open]` and `nudg_compare` with `url` / `selector` / `open`: the component is snapshotted from the page (the smallest element holding every bound target, computed styles inlined, scripts dropped), the filmstrip and the side-by-side page are made from that snapshot, and the page opens in the person's browser (MCP default; `NUDG_OPEN=false` turns it off). The report says what the snapshot couldn't carry. The DOM adapter now marks every bound element with `data-nudg`, so targets bound by ref (React) are found too. `openInBrowser` and `snapshotElement` from `@nudg/core/node`.

## 0.5.1

Fixes from a review of the judge tools (every item reproduced before it was fixed):

- **observe:** 3D transforms (`matrix3d`, from `translateZ` and the like) were read as identity, so such elements measured as never moving. Actions now go to the first target that handles them (a toggle's track), with `--on` / `on` to override; the measured element stays the first animated target. A page still moving after the file came to rest is no longer "played"; an element that leaves after its motion settled is no longer "never shown"; a target nothing of which can be measured is **unmeasured** instead of "played". The page's own exceptions are reported first. A page that navigates away during an action says so. All of the format's key names work in `key:<name>`. Exit codes: 0 played, 1 not played, 2 couldn't observe. Overshoot legs are cut at an action only when the value was at rest there.
- **compare:** `--out x.html` without `--html` is an error instead of an SVG with the wrong extension; a `</script>` inside a note no longer breaks the page; "press both" presses the first target the file lets you press; a clone without a build is told the page loads the runtime from unpkg. `nudg_compare` says that `html` needs both versions as files.
- **Chrome:** a Chrome path that can't be started rejects with a message instead of crashing the process.
- **Adapter:** a destroyed player ignores late `send`/`input` calls (a hook's timer firing after a remount).
- **Site:** the compare session keeps one timeline across edits and speed changes (a second tap no longer collapses onto the first); switching the example clears it; app timers in hooks follow the player's speed and die with the player; the last 10 s of interaction are simulated instead of dropping events after 10 s; the tools row wraps on phones; the verdict is announced to assistive tech.
- **Exports:** `comparePage`, `readWithImports`, `checkAction` from `@nudg/core/node`; `actionTarget`, `handledEvents` from `@nudg/core`.

## 0.5.0

Adapters only; the format stays 0.3.

- **Exits (presence).** The DOM adapter takes `{ exit: "hidden", onExit }` and exposes `player.present()`; `useNudg` takes the same options and returns `present`. Once the machine has entered an exit state from elsewhere and every value has come to rest, `present` turns false and `onExit` fires once: that is when to remove the element, so the exit motion is seen instead of cut off by an unmount (the case `nudg observe` reports as "never shown"). The toast example's host page uses it.
- **Live A/B in the playground.** "Compare with original" plays the example beside the edit on the same markup; interacting with either stage sends the same events to both, a speed select gives ¼× and ⅒× slow motion, and the perceptibility verdict (core `compare`, in the browser) updates after each interaction and each edit. "Compare in playground" on every example page opens it. The DOM adapter gained `onEvent` (events and inputs the adapter produced from the DOM, for mirroring or recording), `speed` (a time scale for the real-time clock, timers included) and `player.now()`; `@nudg/core` exports `compare`.

## 0.4.0

The package moves to 0.4 for two new judge tools; the format stays 0.3 (`"nudg": "0.3"`), and the v0.4 grammar (layout measurement, decay) is still ahead.

- **`nudg observe` / `nudg_observe`: host truth.** Opens the real page in headless Chrome with its scripts running, performs actions (`tap`, `down`, `up`, `hover`, `leave`, `key:<name>`), measures the element every frame (translate, scale, rotation, opacity, size, presence through shadow roots), and reports what the page showed. With a file it judges the page under the same actions at the times they happened: played, differs, never shown (unmounted mid-motion), or nothing moved. The DOM adapter is not involved: it measures any page, however the motion is made.
- **Overshoot is measured per target leg.** The simulator reports `overshoot` per property as how far the value went past wherever it was heading at the time, so a press that goes 0 → 6 → 0 without bouncing reports 0 (it used to report the whole excursion); `compare` uses it. The runtime exposes `targets()`.
- **`nudg compare --out compare.html`: a page that plays A and B side by side**, on the real markup, with the same events, looping, with live values, replay, press-both with a chosen hold, 1× / ¼× / ⅒× speed and pause. The runtime is inlined, so the file works offline. `nudg_compare` writes it next to the filmstrip whenever `html` is given and tells the person to open it. Stills can't show motion; this can.
- **Compare filmstrips show the moments that matter:** where each property differs most, each event and 80 ms after it, captioned and outlined, on top of the evenly spaced frames.
- **Plot** marks sub-pixel overshoot as `(<1px)`.
- **Guide:** feel words (묵직하게, 쫀득하게, 탱글하게, 차분하게, 경쾌하게, 날렵하게) and the exaggerate-first tuning workflow. Usage notes that an MCP session keeps its version until it reconnects.

## 0.3.1

- **`nudg compare` / `nudg_compare`:** two versions under the same events, for a person to judge. A perceptibility verdict first (imperceptible / subtle / clear, per property: max difference, overshoot, settle time), then real A/B filmstrips in rows (with the host HTML) or one graph with both curves (`plot` gained `against`). When nothing crosses perception it proposes an exaggerated version. The MCP instructions tell the AI to show it whenever it changes motion for a person.
- **Presets:** `presets.press()`, `hover()`, `toggle()`, `toast()` return ready-made documents, so the simple case is one line with no file: `useNudg(presets.press())` or `playDoc(presets.toast(), element)`. `nudg preset <name>` prints one as a file to edit. `useNudg` compiles inline documents by content, so a preset call in render doesn't recompile or reset.
- **Docs:** `simulate` and `plot` check the file; `render --html` and real-page tests check the app.

## 0.3.0

Stage 1 continued: what the component guidelines (WAI-ARIA APG, Apple HIG, Material 3) need. A 0.3 runtime still reads 0.1 and 0.2 files.

- **Format v0.3:** key events (`target.key.<name>`, lowercase `KeyboardEvent.key` names); `after:<time>` timers in a state's `when`, deterministic and restarted on re-entry; `step` and `commit` transitions that change a property's base value, with property bounds (`{ "base", "min", "max" }`) that also default a `follow`'s range.
- **Runtime:** a `reducedMotion` option (short linear tweens, no kicks); the DOM adapter follows `prefers-reduced-motion`, and `simulate`/`plot`/`render` and the MCP tools take `--reduced-motion` / `reducedMotion`. The DOM adapter sends key events for keys the file handles (and prevents their default), reflects timer-driven state changes, and exposes `player.values()`.
- **React hook:** `files` keys may be written like imports (`./x.nudg.json`); `reducedMotion` option.
- **Examples:** slider, tooltip, dialog (WAI-ARIA patterns), and the toast now hides itself with a timer. JSON Schema 0.3 (`@nudg/core/schema.json`; 0.1 and 0.2 still ship).

## 0.2.0

Stage 1: continuous interaction. A 0.2 runtime still reads 0.1 files.

- **Platform motion libraries** (shipped in the package as `@nudg/core/motion/*.nudg.json`): `motion/apple.nudg.json` (SwiftUI `smooth`, `snappy`, `bouncy`), `motion/material-expressive.nudg.json` and `motion/material-standard.nudg.json` (Material 3 spatial and effects tokens), all from published values, plus the common names `standard`, `quick`, `gentle`, `playful`, `fade` so one import line changes the feel. Examples `ios-toggle` and `material-switch` show the same machine with different imports; host markup follows the WAI-ARIA switch pattern.
- **Examples site:** browse by category, tag or search; detail pages with nudg / HTML / React source and prompts to try with an AI; a playground for any file; Reset per example; a no-cache dev server and a startup banner. Nine more examples (button press, hover card, shake, toast, segmented control, accordion, carousel, bottom sheet, pull to refresh) and `examples/index.json`.
- **DOM adapter:** `data-nudg-state` on every bound element for state-driven CSS; `composedPath()` for shadow roots; taps suppressed on every target under a pointer that dragged.
- **Format v0.2:** drag events (`dragstart`, `dragend`) and inputs (`target.drag.x` / `.y`); `follow` to track an input with `range` and `overdrag`; `nearest` transitions that settle where a throw was heading, with the finger's velocity carried into the spring; `map` for values derived from another property (numbers and OKLab colors); machine-level `when`; `hoverstart`, `hoverend`, `focus`, `blur` and app-sent `host.<name>` events; starting in states other than `initial`. Design decision 9: strings are never code.
- **Runtime:** drag velocity is computed by the runtime (least-squares over 0.1 s), so every platform agrees.
- **Tools:** `--drag`, `--input` and `--start` for `simulate`, `plot` and `render`; MCP tools take a whole drag as one item. Plot scripts wrap and summarize input samples.
- **Adapters:** DOM adapter handles drags (4 px slop, no tap after a drag, `touch-action: none` on drag targets), hover and focus, `player.input`, `player.bind` and `onState`. New React adapter: `useNudg` at `@nudg/core/react` (React 18+ as an optional peer dependency).
- **Spec:** JSON Schema 0.2 (`@nudg/core/schema.json`; 0.1 still ships), new conformance cases for drags, ties, overdrag, any-state transitions and 0.2 validation, and examples `toggle-drag` and `swipe-row`.

## 0.1.1

- The `nudg` command is installed again: npm dropped the `bin` entry from 0.1.0 because of its `./` prefix.

## 0.1.0

First release of the format and its reference implementation.

- **Format v0.1:** plain JSON files with states, parallel regions and nested states; transitions on pointer events; values with logical units and hex colors; motion as springs (four parameter forms), tweens (named curves and cubic Bézier) and kicks; named motions and imports; `note` fields and `x-` extensions.
- **Validator:** every problem has a stable code, a JSON pointer and a fix hint, with aliases for names AI tools commonly reach for.
- **Runtime:** headless and deterministic. Springs are solved in closed form, retargeting keeps velocity, and colors interpolate in OKLab.
- **Tools:** `nudg validate`, `simulate`, `plot` (motion graphs), `render` (real frames through headless Chrome) and `mcp` (the same as MCP tools, plus a format guide for agents).
- **Adapters:** DOM (`@nudg/core/dom`).
- **Spec:** JSON Schema (`@nudg/core/schema.json`) and a language-neutral conformance suite whose expected values come from an independent derivation.
