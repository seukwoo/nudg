// Runs a compiled Program, the same way the TypeScript reference does. Time is always
// passed in, never read from a clock: the same events at the same times give the same
// states and values on every platform. The conformance suite checks that.

import Foundation

public enum Value: Equatable {
  case number(Double)
  case color(String)
  public var number: Double? { if case let .number(v) = self { return v }; return nil }
  public var color: String? { if case let .color(v) = self { return v }; return nil }
}

public enum RuntimeError: Error { case timeWentBackwards(Double, Double), badStatePath(String) }

/** What a waiting entry effect becomes when its delay ends (1.7). */
private enum Waiting {
  case kick(Motion, kick: Double, owner: State)
  case keyframes(key: String, frames: [Keyframe], duration: Double, ease: Ease, owner: State)
  var owner: State {
    switch self {
    case let .kick(_, _, owner), let .keyframes(_, _, _, _, owner): return owner
    }
  }
}

private indirect enum Segment {
  case motion(t0: Double, from: [Double], v0: [Double], to: [Double], motion: Motion?)
  /** A motion that starts at `t0` (v0.12); until then the property does what `prev` does. */
  case delayed(t0: Double, prev: Segment, to: [Double], motion: Motion)
  /** An entry effect waiting for its delay (1.7): until `t0` the property does what `prev` does. */
  case waiting(t0: Double, prev: Segment, to: [Double], entry: Waiting)
  case keyframes(key: String, t0: Double, from: [Double], to: [Double], frames: [Keyframe], duration: Double, ease: Ease, owner: State)
  case follow(key: String, t0: Double, anchor: Double, input0: Double, follow: Follow, owner: State)
  /** A property slowing down from `v0` (v0.16), and settling at a range bound if it reaches one. */
  case glide(key: String, t0: Double, x0: Double, v0: Double, glide: Glide, owner: State)
  var isKeyframes: Bool { if case .keyframes = self { return true }; return false }
  var isWaiting: Bool { if case .waiting = self { return true }; return false }
  var to: [Double]? {
    switch self {
    case let .motion(_, _, _, to, _), let .keyframes(_, _, _, to, _, _, _, _), let .delayed(_, _, to, _), let .waiting(_, _, to, _): return to
    case .follow, .glide: return nil
    }
  }
}

private final class Pending {
  var due: Double
  let order: Int, machine: Machine, state: State, transition: Transition, pause: [TimerPause]
  var blockers: Set<Int> = []
  var pausedAt: Double?
  init(due: Double, order: Int, machine: Machine, state: State, transition: Transition, pause: [TimerPause]) {
    self.due = due; self.order = order; self.machine = machine; self.state = state; self.transition = transition; self.pause = pause
  }
}

/** A loop running since its state was entered at `t0`. */
/** One flying piece of an emitter (1.4): where the host draws it, relative to the emitter's starting point. */
public struct Piece: Equatable {
  public let emitter: String
  /** Which emit it came from, counting from 0 per emitter. */
  public let wave: Int
  public let index: Int
  public let x: Double
  public let y: Double
  /** Degrees. */
  public let rotation: Double
  public let scale: Double
  public let opacity: Double
}

/** A number in [0, 1) from a seed, a wave, a piece's index and a field: the same 32-bit hash as every runtime. */
public func pieceRandom(_ seed: Int, _ wave: Int, _ index: Int, _ field: Int) -> Double {
  var h = UInt32(truncatingIfNeeded: seed) &* 0x9E37_79B1 &+ UInt32(truncatingIfNeeded: wave) &* 0x85EB_CA77
    &+ UInt32(truncatingIfNeeded: index) &* 0xC2B2_AE3D &+ UInt32(truncatingIfNeeded: field) &* 0x27D4_EB2F
  h ^= h >> 15
  h = h &* 0x2C1B_3C6D
  h ^= h >> 12
  h = h &* 0x297A_2D39
  h ^= h >> 15
  return Double(h) / 4_294_967_296
}

/** Piece `index` of a wave, `age` seconds after its launch, or nil before launch and after its life. */
public func pieceAt(_ name: String, _ e: Emitter, _ wave: Int, _ index: Int, _ age: Double) -> Piece? {
  let u = { (field: Int) in pieceRandom(e.seed, wave, index, field) }
  let pick = { (r: (Double, Double), field: Int) in r.0 + u(field) * (r.1 - r.0) }
  // Each piece's own wait (1.9), after its stagger.
  let age = e.delay.map { age - pick($0, 7) } ?? age
  let life = pick(e.life, 3)
  if age < 0 || age > life { return nil }
  if let path = e.path {
    // A designed path (1.9): each property runs through the frames that name it, then holds.
    let s = age / life
    let start = [0.0, 0, 0, 1, 1]
    func value(_ k: Int) -> Double? {
      var at = 0.0, from = start[k], ease = path.ease, named = false
      for (j, f) in path.frames.enumerated() {
        guard let range = f.values[k] else { continue }
        named = true
        let to = pick(range, 16 + j * 5 + k)
        if s <= f.at { return from + (to - from) * easeAt(ease, (s - at) / (f.at - at)) }
        (at, from, ease) = (f.at, to, f.ease ?? path.ease)
      }
      return named ? from : nil
    }
    let fade = e.fade > 0 && age > life - e.fade ? max(0, (life - age) / e.fade) : 1
    return Piece(emitter: name, wave: wave, index: index,
      x: (u(5) - 0.5) * e.area.0 + (value(0) ?? 0), y: (u(6) - 0.5) * e.area.1 + (value(1) ?? 0),
      rotation: value(2) ?? pick(e.spin, 2) * age, scale: pick(e.scale, 4) * (value(3) ?? 1), opacity: (value(4) ?? 1) * fade)
  }
  let angle = pick(e.angle, 0) * .pi / 180
  let speed = pick(e.speed, 1)
  let vx = speed * cos(angle), vy = speed * sin(angle)
  let x0 = (u(5) - 0.5) * e.area.0, y0 = (u(6) - 0.5) * e.area.1
  let k = e.drag, g = e.gravity
  var x: Double, y: Double
  if k > 1e-9 {
    let decay = (1 - exp(-k * age)) / k
    x = x0 + vx * decay
    y = y0 + (vy - g / k) * decay + (g / k) * age
  } else {
    x = x0 + vx * age
    y = y0 + vy * age + 0.5 * g * age * age
  }
  let opacity = e.fade > 0 && age > life - e.fade ? max(0, (life - age) / e.fade) : 1
  return Piece(emitter: name, wave: wave, index: index, x: x, y: y, rotation: pick(e.spin, 2) * age, scale: pick(e.scale, 4), opacity: opacity)
}

/** A cue that came due (1.3): when, and what to play. */
public struct FiredCue: Equatable {
  public let t: Double
  public let sound: String?
  public let haptic: String?
  /** 0 to 1. */
  public let intensity: Double
  /** Semitones. */
  public let pitch: Double
}

private struct ScheduledCue {
  let t: Double
  let seq: Int
  let cue: Cue
  let owner: State?
  let intensity: Double
  let pitch: Double
}

private struct ActiveLoop {
  let loop: Loop
  let owner: State
  let t0: Double
}

private let REST_NUMBER = 1e-3, REST_COLOR = 1e-4
/** Seconds a press is held before it is a long press, and the most between two taps of a double tap (v0.14). */
private let LONG_PRESS = 0.5, DOUBLE_TAP = 0.3
/** Logical units a scroll must travel back from its furthest point before its direction changes (v0.15). */
private let SCROLL_SLOP = 8.0

/** An event that fires when an input crosses a value (v0.15): "host.volume>0.6". */
private final class Crossing {
  let event: String, input: String, above: Bool, value: Double
  var inside: Bool
  init?(_ event: String) {
    guard let i = event.lastIndex(where: { $0 == ">" || $0 == "<" }), let value = Double(event[event.index(after: i)...]) else { return nil }
    self.event = event; input = String(event[..<i]); above = event[i] == ">"; self.value = value
    inside = above ? 0 > value : 0 < value
  }
  func reset() { inside = above ? 0 > value : 0 < value }
}

/** One scrolled axis: the direction last reported and the furthest point in it. */
private final class ScrollDirection {
  let back: String, forth: String
  var dir: Bool? // true: forth (down, right)
  var ref = 0.0
  init(back: String, forth: String) { self.back = back; self.forth = forth }
}
private let VELOCITY_WINDOW = 0.1
private let REDUCED: Motion = .tween(duration: 0.15, ease: .linear)
private let LAYOUT_NAMES: Set<String> = ["x", "y", "width", "height", "naturalWidth", "naturalHeight"]

public final class Runtime {
  public let program: Program
  private var active: [ObjectIdentifier: String] = [:]
  private var segments: [String: Segment] = [:]
  /** Loops of the active states, by property (v0.10). Under reduced motion only opacity loops, from 1.1. */
  private var loops: [String: ActiveLoop] = [:]
  private var inputs: [String: [(Double, Double)]] = [:]
  private var bases: [String: [Double]] = [:]
  /** Colors the app names (1.8), as OKLab: the defaults, then what the app supplies. */
  private var colors: [String: [Double]] = [:]
  private var pending: [Pending] = []
  private var layout: [String: Double] = [:]
  private var measuredBases: [String: Measure] = [:]
  private var requiredInputs: Set<String> = []
  /** Inputs that states read as targets (v0.17): a new sample retargets, like a relayout. */
  private var targetInputs: Set<String> = []
  private var order = 0
  // Gestures derived from down, up and tap (v0.14), only for targets whose events the file handles.
  private lazy var wants = program.handledEvents
  /** When each pressed target becomes a long press, until up, cancel or dragstart. */
  private var pressDue: [String: Double] = [:]
  /** Targets whose current press was a long press: the tap that ends it is not a tap. */
  private var longPressed = Set<String>()
  private var lastTap: [String: Double] = [:]
  // Events derived from inputs (v0.15): crossings in event-name order, and scroll directions.
  private var crossings: [Crossing] = []
  private var scrolls: [String: ScrollDirection] = [:]
  private var now = 0.0
  /** Cues waiting for their time (1.3); `owner` cancels them when its state is left. */
  private var scheduled: [ScheduledCue] = []
  private var cueSeq = 0
  /** Cues that came due, until the host takes them. */
  private var due: [FiredCue] = []
  /** Loop beats have been collected up to here. */
  private var cueCursor = 0.0
  /** When each cue was last scheduled to fire, for its throttle. */
  private var lastCue: [ObjectIdentifier: Double] = [:]
  /** Waves of pieces (1.4), and how many each emitter has sent. */
  private var waves: [(name: String, wave: Int, t0: Double)] = []
  private var waveCount: [String: Int] = [:]
  private var reduced: Bool
  /** Under reduced motion no loop plays, except (from format 1.1) one that only fades: opacity moves nothing. */
  private let fades: Bool
  private func loopPlays(_ key: String) -> Bool { !reduced || (fades && key.hasSuffix(".opacity")) }

  /** `colors`: the colors the file names (1.8) as the app's theme has them, as hex, shown from the start. */
  /// `inputs`: app inputs the host knows before the first frame (1.17); a state that reads one starts at its value, at rest.
  public init(_ program: Program, state: [String] = [], reducedMotion: Bool = false, colors: [String: String] = [:], inputs startInputs: [String: Double] = [:]) throws {
    self.program = program
    self.reduced = reducedMotion
    for (name, value) in program.colors { self.colors[name] = value }
    for (name, hex) in colors where self.colors[name] != nil { if let v = hexToOklab(hex) { self.colors[name] = v } }
    let version = program.version.split(separator: ".").map { Int($0) ?? 0 }
    self.fades = (version.first ?? 0, version.count > 1 ? version[1] : 0) >= (1, 1)
    for (key, prop) in program.properties {
      if let m = prop.measure { measuredBases[key] = m }
      if prop.map == nil { bases[key] = prop.base }
      if let map = prop.map, map.sourceKind == "input" { requiredInputs.insert(map.source) }
    }
    collectFollowInputs(program.machine)
    // Delays read from app inputs (v1.2), when their transition fires.
    for (_, motion) in program.animate { if let d = motion.delayInput { requiredInputs.insert(d.input) } }
    var entered: [State] = []
    enterMachine(program.machine, &active, &entered, 0)
    for path in state { try enterPath(path) }
    // Inputs known before the first frame are samples at time 0, before anything moves.
    for (name, value) in startInputs where value.isFinite { inputs[name] = [(0, value)] }
    let targets = resolveTargets(active)
    let follows = activeFollows(active)
    for (key, prop) in program.properties where prop.map == nil {
      let to = targets[key]!
      if let f = follows[key] { segments[key] = followSegment(key, f, to[0], 0) }
      else { segments[key] = .motion(t0: 0, from: to, v0: to.map { _ in 0 }, to: to, motion: nil) }
    }
    walkActive(active) { state in for (key, loop) in state.loop where loopPlays(key) { loops[key] = ActiveLoop(loop: loop, owner: state, t0: 0) } }
    crossings = wants.sorted().compactMap(Crossing.init)
    for c in crossings { requiredInputs.insert(c.input) }
    for (axis, back, forth) in [("y", "scrollup", "scrolldown"), ("x", "scrollleft", "scrollright")] {
      for event in wants {
        let parts = event.split(separator: ".").map(String.init)
        guard parts.count == 2, parts[1] == back || parts[1] == forth else { continue }
        let input = "\(parts[0]).scroll.\(axis)"
        requiredInputs.insert(input)
        scrolls[input] = ScrollDirection(back: "\(parts[0]).\(back)", forth: "\(parts[0]).\(forth)")
      }
    }
    for name in startInputs.keys where inputs[name] != nil {
      if !requiredInputs.contains(name) { inputs[name] = nil } else if let v = inputs[name]?.last?.1 { scrolls[name]?.ref = v }
    }
  }

  // MARK: machine

  private func enterMachine(_ machine: Machine, _ act: inout [ObjectIdentifier: String], _ entered: inout [State], _ t: Double, live: Bool = true) {
    switch machine.kind {
    case let .states(initial, _, _): enterState(machine, initial, &act, &entered, t, live: live)
    case let .regions(regions): for (_, r) in regions { enterMachine(r, &act, &entered, t, live: live) }
    }
  }

  private func enterState(_ machine: Machine, _ name: String, _ act: inout [ObjectIdentifier: String], _ entered: inout [State], _ t: Double, live: Bool = true) {
    act[ObjectIdentifier(machine)] = name
    let state = machine.state(name)!
    entered.append(state)
    if live { for timer in state.timers { pending.append(Pending(due: t + timer.delay, order: order, machine: machine, state: state, transition: timer.transition, pause: timer.pause)); order += 1 } }
    if let inner = state.machine { enterMachine(inner, &act, &entered, t, live: live) }
  }

  private func exitMachine(_ machine: Machine, _ act: inout [ObjectIdentifier: String], live: Bool = true) {
    switch machine.kind {
    case let .regions(regions): for (_, r) in regions { exitMachine(r, &act, live: live) }
    case .states:
      let state = machine.state(act[ObjectIdentifier(machine)]!)!
      if let inner = state.machine { exitMachine(inner, &act, live: live) }
      if live { pending.removeAll { $0.state === state } }
      act[ObjectIdentifier(machine)] = nil
    }
  }

  private func enterPath(_ path: String) throws {
    let parts = path.split(separator: "/").map(String.init)
    var machine = program.machine
    for (i, part) in parts.enumerated() {
      if case let .regions(regions) = machine.kind {
        guard let r = regions.first(where: { $0.0 == part })?.1 else { throw RuntimeError.badStatePath(path) }
        machine = r
        continue
      }
      guard let state = machine.state(part) else { throw RuntimeError.badStatePath(path) }
      if active[ObjectIdentifier(machine)] != part {
        exitMachine(machine, &active)
        var entered: [State] = []
        enterState(machine, part, &active, &entered, 0)
      }
      if i < parts.count - 1 {
        guard let inner = state.machine else { throw RuntimeError.badStatePath(path) }
        machine = inner
      }
    }
  }

  private func walkActive(_ act: [ObjectIdentifier: String], _ visit: (State) -> Void) {
    func walk(_ m: Machine) {
      switch m.kind {
      case let .regions(regions): for (_, r) in regions { walk(r) }
      case .states:
        let state = m.state(act[ObjectIdentifier(m)]!)!
        visit(state)
        if let inner = state.machine { walk(inner) }
      }
    }
    walk(program.machine)
  }

  private func collectDelayInputs(_ transition: Transition) {
    for (_, motion) in transition.animate { if let d = motion.delayInput { requiredInputs.insert(d.input) } }
  }

  private func collectFollowInputs(_ machine: Machine) {
    switch machine.kind {
    case let .regions(regions): for (_, region) in regions { collectFollowInputs(region) }
    case let .states(_, states, when):
      for (_, transition) in when { collectDelayInputs(transition); for cue in transition.cues { collectCueInputs(cue) } }
      for state in states {
        for (_, follow) in state.follow { requiredInputs.insert(follow.input) }
        for (_, target) in state.input { requiredInputs.insert(target.input); targetInputs.insert(target.input) }
        for transition in state.when.map({ $0.1 }) + state.timers.map({ $0.transition }) { collectDelayInputs(transition) }
        // Cue amounts and delays read from inputs (1.3).
        var cues = state.cues
        for transition in state.when.map({ $0.1 }) + state.timers.map({ $0.transition }) { cues += transition.cues }
        for (_, effect) in state.enter { if case let .keyframes(frames, _, _, _, _) = effect { for f in frames { cues += f.cues } } }
        for (_, loop) in state.loop { for beat in loop.cues { cues += beat.cues } }
        for cue in cues { collectCueInputs(cue) }
        if let inner = state.machine { collectFollowInputs(inner) }
      }
    }
  }

  private func collectCueInputs(_ cue: Cue) {
    for amount in [cue.intensity, cue.pitch] { if case let .input(name, _, _)? = amount { requiredInputs.insert(name) } }
    if let d = cue.delayInput { requiredInputs.insert(d.input) }
  }

  // MARK: targets

  private func inputsOf(_ key: String, _ m: Measure) -> [String] {
    let own = String(key.split(separator: ".")[0])
    return m.of == "x" || m.of == "y" ? ["\(m.target).layout.\(m.of)", "\(own).layout.\(m.of)"] : ["\(m.target).layout.\(m.of)"]
  }

  private func measured(_ key: String, _ m: Measure) -> Double? {
    let values = inputsOf(key, m).map { layout[$0] }
    if values.contains(where: { $0 == nil }) { return nil }
    let value = m.of == "x" || m.of == "y" ? values[0]! - values[1]! : values[0]!
    return value * m.times + m.plus
  }

  private func endpoint(_ key: String, _ value: MeasuredEndpoint) -> Double? {
    switch value {
    case let .number(number): return number
    case let .measure(measure): return measured(key, measure)
    }
  }

  private func resolvedRange(_ key: String, _ range: (MeasuredEndpoint, MeasuredEndpoint)?) -> (Double, Double)? {
    guard let range, let a = endpoint(key, range.0), let b = endpoint(key, range.1), a != b else { return nil }
    return (min(a, b), max(a, b))
  }

  private func resolvedMap(_ key: String, _ map: PropertyMap) -> (from: [Double], to: [[Double]])? {
    let context = map.sourceKind == "property" ? map.source : key
    let points = map.from.map { endpoint(context, $0) }
    if points.contains(where: { $0 == nil }) { return nil }
    let values = points.map { $0! }
    guard Set(values).count == values.count else { return nil }
    // Measured values resolve in the mapped property's own coordinates (v0.11).
    var to: [[Double]] = []
    for value in map.to {
      switch value {
      case let .channels(c): to.append(c)
      case let .measure(m):
        guard let v = measured(key, m) else { return nil }
        to.append([v])
      }
    }
    return (values, to)
  }

  private func clamp(_ key: String, _ value: Double) -> Double {
    let prop = program.property(key)!
    if let lo = prop.min, value < lo { return lo }
    if let hi = prop.max, value > hi { return hi }
    return value
  }

  private func resolveTargets(_ act: [ObjectIdentifier: String]) -> [String: [Double]] {
    var out = bases
    for (key, m) in measuredBases { if let v = measured(key, m) { out[key] = [clamp(key, v)] } }
    for (key, prop) in program.properties { if let name = prop.color { out[key] = colors[name] ?? prop.base } }
    let resolvedBases = out
    walkActive(act) { state in
      for (key, value) in state.set {
        if let name = state.color[key] { out[key] = colors[name] ?? value; continue }
        if let target = state.input[key] {
          // The input's latest sample (0 before the first), scaled and offset (v0.17).
          out[key] = [clamp(key, (inputs[target.input]?.last?.1 ?? 0) * target.times + target.plus)]
          continue
        }
        guard let m = state.measure[key] else { out[key] = value; continue }
        if let v = measured(key, m) { out[key] = [clamp(key, v)] } else { out[key] = resolvedBases[key]! }
      }
    }
    return out
  }

  private func activeFollows(_ act: [ObjectIdentifier: String]) -> [String: (follow: Follow, owner: State)] {
    var out: [String: (follow: Follow, owner: State)] = [:]
    walkActive(act) { state in for (key, f) in state.follow { out[key] = (f, state) } }
    return out
  }

  private func activeGlides(_ act: [ObjectIdentifier: String]) -> [String: (glide: Glide, owner: State)] {
    var out: [String: (glide: Glide, owner: State)] = [:]
    walkActive(act) { state in for (key, g) in state.glide { out[key] = (g, state) } }
    return out
  }

  /** A glide's phase at `t`: still slowing down, or settling at a range bound with the property's motion. */
  private enum GlidePhase { case gliding(pos: Double, vel: Double), settling(t0: Double, from: Double, v0: Double, bound: Double, motion: Motion?) }

  /**
   * Where a glide is at `t`: x0 + v0·m·(1 − e^(−t/m)), so it travels v0·m in all. If that
   * would pass a range bound, it reaches the bound and settles there with the property's own
   * motion, keeping the speed it had; one that starts outside the range goes straight back.
   */
  private func glidePhase(key: String, t0: Double, x0: Double, v0: Double, glide: Glide, t: Double) -> GlidePhase {
    let m = glide.momentum
    let motion = program.animate[key].map { reduced ? REDUCED : $0 }
    if let (lo, hi) = resolvedRange(key, glide.range) {
      if x0 < lo || x0 > hi { return .settling(t0: t0, from: x0, v0: v0, bound: x0 < lo ? lo : hi, motion: motion) }
      let end = x0 + v0 * m
      if end < lo || end > hi {
        let bound = end < lo ? lo : hi
        let hit = -m * log(1 - (bound - x0) / (v0 * m))
        if t - t0 >= hit { return .settling(t0: t0 + hit, from: bound, v0: v0 * exp(-hit / m), bound: bound, motion: motion) }
      }
    }
    let e = exp(-(t - t0) / m)
    return .gliding(pos: x0 + v0 * m * (1 - e), vel: v0 * e)
  }

  private func followSegment(_ key: String, _ f: (follow: Follow, owner: State), _ anchor: Double, _ t: Double) -> Segment {
    .follow(key: key, t0: t, anchor: anchor, input0: inputAt(f.follow.input, t), follow: f.follow, owner: f.owner)
  }

  // MARK: inputs and evaluation

  /** Seconds a motion waits: its `delay`, or (v1.2) input × times + plus, from 0 up to max. */
  private func delayOf(_ motion: Motion, _ t: Double) -> Double { wait(motion.delay, motion.delayInput, t) }

  private func wait(_ delay: Double, _ input: DelayInput?, _ t: Double) -> Double {
    guard let d = input else { return delay }
    return min(d.max ?? .infinity, max(0, inputAt(d.input, t) * d.times + d.plus))
  }

  /** What a waiting entry effect is once its delay ends: from wherever `prev` is then. */
  private func started(_ t0: Double, _ prev: Segment, _ to: [Double], _ entry: Waiting) -> Segment {
    var (from, v0) = evaluate(prev, t0)
    switch entry {
    case let .kick(motion, kick, _):
      v0[0] += kick
      return .motion(t0: t0, from: from, v0: v0, to: to, motion: motion)
    case let .keyframes(key, frames, duration, ease, owner):
      return .keyframes(key: key, t0: t0, from: from, to: to, frames: frames, duration: duration, ease: ease, owner: owner)
    }
  }

  // MARK: cues (1.3)

  private func amount(_ a: CueAmount?, _ fallback: Double, _ t: Double) -> Double {
    switch a {
    case nil: return fallback
    case let .number(n)?: return n
    case let .input(name, times, plus)?: return inputAt(name, t) * times + plus
    }
  }

  private func push(_ cue: Cue, _ at: Double, _ owner: State?, _ t: Double) {
    let id = ObjectIdentifier(cue)
    if let throttle = cue.throttle, let last = lastCue[id], at - last < throttle - 1e-9 { return }
    lastCue[id] = at
    cueSeq += 1
    scheduled.append(ScheduledCue(t: at, seq: cueSeq, cue: cue, owner: owner, intensity: min(1, max(0, amount(cue.intensity, 1, t))), pitch: amount(cue.pitch, 0, t)))
  }

  /** Schedules a cue's firings for a moment at `t`. Under reduced motion its delay is ignored, as motion's is. */
  private func schedule(_ cue: Cue, _ t: Double, _ owner: State?) {
    var wait = cue.delay
    if let d = cue.delayInput { wait = min(d.max ?? .infinity, max(0, inputAt(d.input, t) * d.times + d.plus)) }
    if reduced { wait = 0 }
    for k in 0..<cue.repeatCount { push(cue, t + wait + Double(k) * cue.repeatEvery, owner, t) }
  }

  private func activeStates() -> Set<ObjectIdentifier> {
    var out = Set<ObjectIdentifier>()
    walkActive(active) { out.insert(ObjectIdentifier($0)) }
    return out
  }

  /** The cues of what happened at `t`: transitions that fired, states entered (and their entry beats), states left. */
  private func cueMoment(_ t: Double, _ fired: [Transition], _ entered: [State], _ before: Set<ObjectIdentifier>) {
    let after = activeStates()
    let reentered = Set(entered.map(ObjectIdentifier.init))
    scheduled.removeAll { c in
      guard let owner = c.owner, c.t > t else { return false }
      let id = ObjectIdentifier(owner)
      return (before.contains(id) && !after.contains(id)) || reentered.contains(id)
    }
    for transition in fired { for cue in transition.cues { schedule(cue, t, nil) } }
    // Emitters send a wave (1.4); under reduced motion, nothing flies.
    if !reduced {
      for name in fired.flatMap(\.emit) + entered.flatMap(\.emit) {
        let n = waveCount[name] ?? 0
        waveCount[name] = n + 1
        waves.append((name, n, t))
      }
    }
    for state in entered {
      for cue in state.cues { schedule(cue, t, state) }
      for (_, effect) in state.enter {
        guard case let .keyframes(frames, duration, _, delay, delayInput) = effect else { continue }
        let beats = frames.filter { !$0.cues.isEmpty }
        // Reduced motion skips the beats; their first cue still marks the moment.
        if reduced {
          for cue in beats.first?.cues ?? [] { schedule(cue, t, state) }
          continue
        }
        let w = wait(delay, delayInput, t)
        for frame in beats { for cue in frame.cues { schedule(cue, t + w + frame.at * duration, state) } }
      }
    }
    flushCues(t)
  }

  /** Moves cues due by `time` to `due`, with the loop beats since the last flush. */
  private func flushCues(_ time: Double) {
    if time > cueCursor {
      // By property name, so every runtime lists beats due at the same time in the same order.
      for (_, running) in loops.sorted(by: { $0.key < $1.key }) where !running.loop.cues.isEmpty {
        let loop = running.loop
        let start = running.t0 + loop.delay
        var k = max(0, Int(((cueCursor - start) / loop.duration).rounded(.down)))
        while start + Double(k) * loop.duration <= time {
          for beat in loop.cues {
            let at = start + (Double(k) + beat.at) * loop.duration
            if at <= cueCursor || at > time { continue }
            for cue in beat.cues { push(cue, at, running.owner, at) }
          }
          k += 1
        }
      }
      cueCursor = time
    }
    let ready = scheduled.filter { $0.t <= time + 1e-9 }.sorted { ($0.t, $0.seq) < ($1.t, $1.seq) }
    guard !ready.isEmpty else { return }
    let taken = Set(ready.map(\.seq))
    scheduled.removeAll { taken.contains($0.seq) }
    for c in ready { due.append(FiredCue(t: c.t, sound: c.cue.sound, haptic: c.cue.haptic, intensity: c.intensity, pitch: c.pitch)) }
  }

  /**
   Cues that have come due since the last call (1.3), in time order: from transitions, entered
   states, entry keyframes and loop beats. Each has the time it was due.
   */
  public func takeCues() -> [FiredCue] {
    defer { due.removeAll() }
    return due
  }

  private func inputAt(_ name: String, _ t: Double) -> Double {
    var value = 0.0
    for (ti, v) in inputs[name] ?? [] { if ti > t { break }; value = v }
    return value
  }

  private func velocityAt(_ name: String, _ t: Double) -> Double {
    let points = (inputs[name] ?? []).filter { $0.0 >= t - VELOCITY_WINDOW - 1e-9 && $0.0 <= t + 1e-9 }
    if points.count < 2 { return 0 }
    let mt = points.reduce(0) { $0 + $1.0 } / Double(points.count)
    let mv = points.reduce(0) { $0 + $1.1 } / Double(points.count)
    var num = 0.0, den = 0.0
    for (ti, v) in points { num += (ti - mt) * (v - mv); den += (ti - mt) * (ti - mt) }
    return den == 0 ? 0 : num / den
  }

  private func evaluate(_ segment: Segment, _ t: Double) -> ([Double], [Double]) {
    switch segment {
    case let .follow(key, _, anchor, input0, follow, _):
      // A multiplying follow scales by the input's ratio since entry (a pinch); otherwise it adds the change.
      // From an input at 0 there is no ratio, so it holds.
      let gain = !follow.multiply ? 1 : input0 == 0 ? 0 : anchor / input0
      let raw = follow.multiply ? (input0 == 0 ? anchor : inputAt(follow.input, t) * gain) : anchor + inputAt(follow.input, t) - input0
      var value = raw, factor = 1.0
      if let (lo, hi) = resolvedRange(key, follow.range) {
        if raw < lo { value = lo - (lo - raw) * follow.overdrag; factor = follow.overdrag }
        else if raw > hi { value = hi + (raw - hi) * follow.overdrag; factor = follow.overdrag }
      }
      return ([value], [velocityAt(follow.input, t) * factor * gain])
    case let .motion(t0, from, v0, to, motion):
      return evaluateMotion(t0: t0, from: from, v0: v0, to: to, motion: motion, t: t)
    case let .keyframes(key, t0, from, to, frames, duration, ease, _):
      return evaluateKeyframes(key: key, t0: t0, from: from, to: to, frames: frames, duration: duration, ease: ease, t: t)
    case let .delayed(t0, prev, to, motion):
      if t < t0 { return evaluate(prev, t) }
      let (from, v0) = evaluate(prev, t0)
      return evaluateMotion(t0: t0, from: from, v0: v0, to: to, motion: motion, t: t)
    case let .waiting(t0, prev, to, entry):
      return t < t0 ? evaluate(prev, t) : evaluate(started(t0, prev, to, entry), t)
    case let .glide(key, t0, x0, v0, glide, _):
      switch glidePhase(key: key, t0: t0, x0: x0, v0: v0, glide: glide, t: t) {
      case let .gliding(pos, vel): return ([pos], [vel])
      case let .settling(start, from, v, bound, motion): return evaluateMotion(t0: start, from: [from], v0: [v], to: [bound], motion: motion, t: t)
      }
    }
  }

  /** A loop's offset and its rate at `t`; 0 before its delay, and while a measured point is unknown. */
  private func loopOffset(_ key: String, _ running: ActiveLoop, _ t: Double) -> (Double, Double) {
    let loop = running.loop
    let local = t - running.t0 - loop.delay
    if local < 0 { return (0, 0) }
    var points: [(at: Double, value: Double, ease: Ease?)] = [(0, 0, nil)]
    for frame in loop.frames + [(at: 1, value: loop.to, ease: nil)] {
      guard let value = endpoint(key, frame.value) else { return (0, 0) }
      points.append((frame.at, value, frame.ease))
    }
    let u = (local - loop.duration * (local / loop.duration).rounded(.down)) / loop.duration
    for i in 1..<points.count where u <= points[i].at {
      let a = points[i - 1], b = points[i]
      let p = (u - a.at) / (b.at - a.at)
      let ease = a.ease ?? loop.ease
      return (a.value + (b.value - a.value) * easeAt(ease, p), (b.value - a.value) * easeSlope(ease, p) / ((b.at - a.at) * loop.duration))
    }
    return (points[points.count - 1].value, 0)
  }

  /** What a property shows: its motion, plus the offset of a running loop. */
  private func displayed(_ key: String, _ t: Double) -> ([Double], [Double]) {
    let (pos, vel) = evaluate(segments[key]!, t)
    guard let running = loops[key] else { return (pos, vel) }
    let (offset, rate) = loopOffset(key, running, t)
    return ([pos[0] + offset], [vel[0] + rate])
  }

  /// Entry keyframes at `t`. Measured frames (1.5) resolve now, so they follow relayout; one not
  /// reported yet is left out. Each leg takes the ease of the frame it starts from, else the effect's.
  private func evaluateKeyframes(key: String, t0: Double, from: [Double], to: [Double], frames: [Keyframe], duration: Double, ease: Ease, t: Double) -> ([Double], [Double]) {
    let u = (t - t0) / duration
    if u >= 1 { return (to, to.map { _ in 0 }) }
    var points = [Keyframe(at: 0, value: from)]
    for frame in frames {
      guard let m = frame.measure else { points.append(frame); continue }
      if let value = measured(key, m) { points.append(Keyframe(at: frame.at, value: [value], ease: frame.ease)) }
    }
    points.append(Keyframe(at: 1, value: to))
    for i in 1..<points.count where u <= points[i].at {
      let a = points[i - 1], b = points[i]
      let local = max(0, (u - a.at) / (b.at - a.at))
      let legEase = a.ease ?? ease
      let progress = easeAt(legEase, local)
      let slope = easeSlope(legEase, local) / ((b.at - a.at) * duration)
      return (zip(a.value, b.value).map { $0 + ($1 - $0) * progress }, zip(a.value, b.value).map { ($1 - $0) * slope })
    }
    return (to, to.map { _ in 0 })
  }

  private func evaluateMotion(t0: Double, from: [Double], v0: [Double], to: [Double], motion: Motion?, t: Double) -> ([Double], [Double]) {
    let dt = t - t0
    let zero = to.map { _ in 0.0 }
    guard let motion else { return (to, zero) }
    switch motion {
    case let .tween(duration, ease, _, _):
      if dt >= duration { return (to, zero) }
      let u = dt / duration
      let p = easeAt(ease, u), slope = easeSlope(ease, u) / duration
      return (zip(from, to).map { $0 + ($1 - $0) * p }, zip(from, to).map { ($1 - $0) * slope })
    case let .spring(k, c, m, _, _, _):
      var pos: [Double] = [], vel: [Double] = []
      for i in from.indices {
        let (x, v) = springAt(stiffness: k, damping: c, mass: m, x0: from[i] - to[i], v0: v0[i], t: dt)
        pos.append(to[i] + x); vel.append(v)
      }
      return (pos, vel)
    }
  }

  // MARK: transitions

  private func nearest(_ machine: Machine, _ choice: (states: [String], by: String, momentum: Double), _ t: Double) -> String {
    let (pos, vel) = displayed(choice.by, t)
    let projected = pos[0] + vel[0] * choice.momentum
    var best = choice.states[0], bestDistance = Double.infinity
    for name in choice.states {
      var hypothetical = active
      exitMachine(machine, &hypothetical, live: false)
      var entered: [State] = []
      enterState(machine, name, &hypothetical, &entered, t, live: false)
      let distance = abs(projected - resolveTargets(hypothetical)[choice.by]![0])
      if distance < bestDistance { best = name; bestDistance = distance }
    }
    return best
  }

  private func perform(_ machine: Machine, _ transition: Transition, _ t: Double, _ fired: inout [Transition], _ entered: inout [State]) {
    fired.append(transition)
    if transition.to == nil && transition.nearest == nil { return }
    let target = transition.to ?? nearest(machine, transition.nearest!, t)
    exitMachine(machine, &active)
    enterState(machine, target, &active, &entered, t)
  }

  private func handle(_ machine: Machine, _ event: String, _ t: Double, _ fired: inout [Transition], _ entered: inout [State]) -> Bool {
    switch machine.kind {
    case let .regions(regions):
      var handled = false
      for (_, r) in regions { if handle(r, event, t, &fired, &entered) { handled = true } }
      return handled
    case let .states(_, _, machineWhen):
      let state = machine.state(active[ObjectIdentifier(machine)]!)!
      if let inner = state.machine, handle(inner, event, t, &fired, &entered) { return true }
      guard let transition = state.transition(for: event) ?? machineWhen.first(where: { $0.0 == event })?.1 else { return false }
      perform(machine, transition, t, &fired, &entered)
      return true
    }
  }

  private func settle(_ t: Double, _ fired: [Transition], _ entered: [State], snap: Bool = false) {
    var committed = Set<String>()
    for transition in fired {
      for key in transition.commit ?? [] {
        bases[key] = [clamp(key, displayed(key, t).0[0])]
        measuredBases[key] = nil
        committed.insert(key)
      }
      for (key, delta) in transition.step ?? [] {
        let from = measuredBases[key].flatMap { measured(key, $0) } ?? bases[key]![0]
        bases[key] = [clamp(key, from + delta)]
        measuredBases[key] = nil
      }
    }
    var overrides: [String: Motion] = [:]
    for transition in fired { for (key, m) in transition.animate { overrides[key] = m } }
    let targets = resolveTargets(active)
    let follows = activeFollows(active)
    let glides = activeGlides(active)
    var activeStates = Set<ObjectIdentifier>()
    var activeList: [State] = []
    walkActive(active) { activeStates.insert(ObjectIdentifier($0)); activeList.append($0) }
    let isEntered = { (state: State) in entered.contains(where: { $0 === state }) }

    // A loop that ends hands off like a released drag: the motion continues from the
    // displayed value with the loop's velocity, its offset first reduced by `wrap`.
    var handoff: [String: ([Double], [Double])] = [:]
    for (key, running) in loops.sorted(by: { $0.key < $1.key }) {
      if activeStates.contains(ObjectIdentifier(running.owner)) && !isEntered(running.owner) { continue }
      let (pos, vel) = evaluate(segments[key]!, t)
      var (offset, rate) = loopOffset(key, running, t)
      // Into (-wrap/2, wrap/2]: the same rule in every runtime, whatever its rounding.
      if let wrap = running.loop.wrap { offset -= wrap * (offset / wrap - 0.5).rounded(.up) }
      handoff[key] = ([pos[0] + offset], [vel[0] + rate])
      loops[key] = nil
    }
    for state in activeList where isEntered(state) {
      for (key, loop) in state.loop where loopPlays(key) { loops[key] = ActiveLoop(loop: loop, owner: state, t0: t) }
    }

    for (key, prop) in program.properties where prop.map == nil {
      let segment = segments[key]!
      if let f = follows[key] {
        var restart = true
        if case let .follow(_, _, _, _, _, owner) = segment, owner === f.owner, !isEntered(f.owner), handoff[key] == nil { restart = false }
        if restart { segments[key] = followSegment(key, f, (handoff[key] ?? evaluate(segment, t)).0[0], t) }
        continue
      }
      if let g = glides[key] {
        // Glide on from wherever the value is, with the velocity it has.
        var restart = true
        if case let .glide(_, _, _, _, _, owner) = segment, owner === g.owner, !isEntered(g.owner), handoff[key] == nil { restart = false }
        if restart {
          let (pos, vel) = handoff[key] ?? evaluate(segment, t)
          segments[key] = .glide(key: key, t0: t, x0: pos[0], v0: committed.contains(key) ? 0 : vel[0], glide: g.glide, owner: g.owner)
        }
        continue
      }
      let to = targets[key]!
      if case let .keyframes(_, t0, from, _, frames, duration, ease, owner) = segment,
         activeStates.contains(ObjectIdentifier(owner)), !isEntered(owner), handoff[key] == nil {
        segments[key] = .keyframes(key: key, t0: t0, from: from, to: to, frames: frames, duration: duration, ease: ease, owner: owner)
        continue
      }
      // An entry effect still waiting (1.7) keeps waiting while its state stays; relayout moves its end.
      if case let .waiting(t0, prev, _, entry) = segment, activeStates.contains(ObjectIdentifier(entry.owner)), !isEntered(entry.owner), handoff[key] == nil {
        segments[key] = .waiting(t0: t0, prev: prev, to: to, entry: entry)
        continue
      }
      // (A waiting entry effect whose state was left is dropped below, even toward the same target.)
      if let current = segment.to, current == to, handoff[key] == nil, !segment.isKeyframes, !segment.isWaiting { continue }
      if snap {
        segments[key] = .motion(t0: t, from: to, v0: to.map { _ in 0 }, to: to, motion: nil)
        continue
      }
      var (pos, vel) = handoff[key] ?? evaluate(segment, t)
      if committed.contains(key) { vel = vel.map { _ in 0 } }
      let motion = overrides[key] ?? program.animate[key]
      let wait = motion.map { delayOf($0, t) } ?? 0
      if let motion, wait > 0, !reduced {
        // Until the delay ends the property keeps doing what it was doing: a pending
        // motion that hasn't started is dropped, and a value placed here holds still.
        var prev = segment
        if handoff[key] != nil || committed.contains(key) { prev = .motion(t0: t, from: pos, v0: vel.map { _ in 0 }, to: pos, motion: nil) }
        else {
          // Pending ones are dropped all the way down: a waiting entry effect may wait on a waiting motion.
          while true {
            if case let .delayed(t0, pending, _, _) = prev, t < t0 { prev = pending; continue }
            if case let .waiting(t0, pending, _, _) = prev, t < t0 { prev = pending; continue }
            break
          }
        }
        segments[key] = .delayed(t0: t + wait, prev: prev, to: to, motion: motion)
        continue
      }
      segments[key] = .motion(t0: t, from: pos, v0: vel, to: to, motion: motion.map { reduced ? REDUCED : $0 })
    }

    if reduced { return }
    for state in entered {
      for (key, effect) in state.enter {
        let segment = segments[key]!
        guard let to = segment.to else { continue }
        // A delayed entry effect (1.7) waits; the property does what the transition set it doing.
        switch effect {
        case let .keyframes(frames, duration, ease, delay, delayInput):
          let w = wait(delay, delayInput, t)
          if w > 0 { segments[key] = .waiting(t0: t + w, prev: segment, to: to, entry: .keyframes(key: key, frames: frames, duration: duration, ease: ease, owner: state)); continue }
        case let .kick(kick):
          let w = delayOf(kick, t)
          if w > 0 {
            var k = 0.0
            if case let .spring(_, _, _, kv, _, _) = kick { k = kv ?? 0 }
            segments[key] = .waiting(t0: t + w, prev: segment, to: to, entry: .kick(kick, kick: k, owner: state))
            continue
          }
        }
        let (pos, v) = evaluate(segment, t)
        switch effect {
        case let .keyframes(frames, duration, ease, _, _):
          segments[key] = .keyframes(key: key, t0: t, from: pos, to: to, frames: frames, duration: duration, ease: ease, owner: state)
        case let .kick(kick):
          var vel = v
          if case let .spring(_, _, _, k, _, _) = kick { vel[0] += k ?? 0 }
          segments[key] = .motion(t0: t, from: pos, v0: vel, to: to, motion: kick)
        }
      }
    }
  }

  /** Fires every timer and long press due by `t`, earliest first; a timer before a long press due at the same time. */
  private func fireDue(_ t: Double) {
    while true {
      var next: Pending?
      for p in pending where p.pausedAt == nil && p.due <= t + 1e-9 {
        if next == nil || p.due < next!.due || (p.due == next!.due && p.order < next!.order) { next = p }
      }
      var press: (String, Double)?
      for (target, due) in pressDue.sorted(by: { $0.key < $1.key }) where due <= t + 1e-9 {
        if press == nil || due < press!.1 { press = (target, due) }
      }
      if let press, next == nil || press.1 < next!.due {
        flushCues(press.1)
        pressDue[press.0] = nil
        longPressed.insert(press.0)
        dispatch("\(press.0).longpress", press.1)
        continue
      }
      guard let due = next else { return }
      pending.removeAll { $0 === due }
      var fired: [Transition] = [], entered: [State] = []
      // Loop beats up to the timer belong to the states before it.
      flushCues(due.due)
      let before = activeStates()
      perform(due.machine, due.transition, due.due, &fired, &entered)
      settle(due.due, fired, entered)
      cueMoment(due.due, fired, entered, before)
    }
  }

  private func controlTimers(_ event: String, _ t: Double) -> Bool {
    var handled = false
    for timer in pending {
      for (i, pair) in timer.pause.enumerated() {
        if event == pair.on {
          handled = true
          if timer.blockers.contains(i) { continue }
          if timer.blockers.isEmpty { timer.pausedAt = t }
          timer.blockers.insert(i)
        } else if event == pair.off {
          handled = true
          if timer.blockers.remove(i) == nil || !timer.blockers.isEmpty { continue }
          timer.due += t - timer.pausedAt!
          timer.pausedAt = nil
        }
      }
    }
    return handled
  }

  private func advanceTo(_ t: Double) throws {
    if !t.isFinite || t < now { throw RuntimeError.timeWentBackwards(t, now) }
    now = t
    fireDue(t)
    flushCues(t)
  }

  private func valueOf(_ key: String, _ t: Double) -> [Double] {
    let prop = program.property(key)!
    if let map = prop.map {
      guard let resolved = resolvedMap(key, map) else { return prop.base }
      let source = map.sourceKind == "input" ? inputAt(map.source, t) : displayed(map.source, t).0[0]
      return interpolate(resolved.from, resolved.to, source)
    }
    return displayed(key, t).0
  }

  // MARK: public API

  /** Sends an event at time `t` (seconds). Returns false if nothing handled it. */
  @discardableResult
  public func send(_ event: String, at t: Double) throws -> Bool {
    try advanceTo(t)
    let parts = event.split(separator: ".", maxSplits: 1).map(String.init)
    let target = parts[0], name = parts.count > 1 ? parts[1] : ""
    if name == "dragstart" {
      for axis in ["x", "y"] { inputs["\(target).drag.\(axis)"] = [(t, 0)] }
      for c in crossings where c.input.hasPrefix("\(target).drag.") { c.reset() }
    }
    if name == "pinchstart" {
      // A pinch's inputs start over: ratio 1, rotation and travel 0 (v0.18).
      for (input, start) in [("scale", 1.0), ("rotation", 0), ("x", 0), ("y", 0)] {
        inputs["\(target).pinch.\(input)"] = [(t, start)]
        for c in crossings where c.input == "\(target).pinch.\(input)" { c.inside = c.above ? start > c.value : start < c.value }
      }
    }
    if name == "down" && wants.contains("\(target).longpress") {
      pressDue[target] = t + LONG_PRESS
      longPressed.remove(target)
    }
    if name == "up" || name == "cancel" || name == "dragstart" || name == "pinchstart" { pressDue[target] = nil }
    if name == "tap" && longPressed.remove(target) != nil { return false }
    let handled = dispatch(event, t)
    if name == "tap" && wants.contains("\(target).doubletap") {
      if let previous = lastTap[target], t - previous <= DOUBLE_TAP + 1e-9 {
        lastTap[target] = nil
        return dispatch("\(target).doubletap", t) || handled
      }
      lastTap[target] = t
    }
    return handled
  }

  /** Delivers one event at `t`: pause reasons first, then the machine. False if nothing handled it. */
  @discardableResult
  private func dispatch(_ event: String, _ t: Double) -> Bool {
    var fired: [Transition] = [], entered: [State] = []
    let timerHandled = controlTimers(event, t)
    let before = activeStates()
    if !handle(program.machine, event, t, &fired, &entered) { return timerHandled }
    settle(t, fired, entered)
    cueMoment(t, fired, entered, before)
    return true
  }

  /**
   The host's reduced-motion setting changed at time `t`. Motions started from then on follow
   it, and so do loops: turning it on stops the loops it doesn't allow (they hand off as on a
   state exit and return with the reduced tween), turning it off starts the active states'
   loops from `t`. Motions already moving finish as they are.
   */
  public func setReducedMotion(_ on: Bool, at t: Double) throws {
    try advanceTo(t)
    guard on != reduced else { return }
    reduced = on
    for (key, running) in loops.sorted(by: { $0.key < $1.key }) where !loopPlays(key) {
      let segment = segments[key]!
      loops[key] = nil
      guard let to = segment.to else { continue }
      let (pos, vel) = evaluate(segment, t)
      var (offset, rate) = loopOffset(key, running, t)
      // Into (-wrap/2, wrap/2], as when a state with a loop is left.
      if let wrap = running.loop.wrap { offset -= wrap * (offset / wrap - 0.5).rounded(.up) }
      segments[key] = .motion(t0: t, from: [pos[0] + offset], v0: [vel[0] + rate], to: to, motion: REDUCED)
    }
    walkActive(active) { state in
      for (key, loop) in state.loop where loops[key] == nil && loopPlays(key) { loops[key] = ActiveLoop(loop: loop, owner: state, t0: t) }
    }
  }

  /** The colors the file names (1.8), for the host to supply. */
  public var colorNames: [String] { program.colors.map { $0.0 } }

  /**
   * The app supplies a color it names (1.8), in sRGB from 0 to 1, at time `t`: a theme change.
   * Each property showing it moves there with its own motion; `snap` places it without motion.
   * False for a name the file doesn't declare.
   */
  @discardableResult
  public func color(_ name: String, red: Double, green: Double, blue: Double, alpha: Double = 1, at t: Double, snap: Bool = false) throws -> Bool {
    try setColor(name, srgbToOklab(red, green, blue, alpha), at: t, snap: snap)
  }

  /** The same, from #RGB, #RRGGBB or #RRGGBBAA. False for a name the file doesn't declare or a value that isn't hex. */
  @discardableResult
  public func color(_ name: String, hex: String, at t: Double, snap: Bool = false) throws -> Bool {
    guard let value = hexToOklab(hex) else { return false }
    return try setColor(name, value, at: t, snap: snap)
  }

  private func setColor(_ name: String, _ value: [Double], at t: Double, snap: Bool) throws -> Bool {
    guard colors[name] != nil else { return false }
    try advanceTo(t)
    if colors[name] == value { return true }
    colors[name] = value
    settle(t, [], [], snap: snap)
    return true
  }

  /** Records a referenced continuous input or a layout report. */
  @discardableResult
  public func input(_ name: String, _ value: Double, at t: Double) throws -> Bool {
    try advanceTo(t)
    let parts = name.split(separator: ".").map(String.init)
    guard value.isFinite else { return false }
    if parts.count == 3 && program.targets.contains(parts[0]) && parts[1] == "layout" {
      guard LAYOUT_NAMES.contains(parts[2]) else { return false }
      let first = layout[name] == nil
      if layout[name] == value { return true }
      layout[name] = value
      settle(t, [], [], snap: first)
      return true
    }
    guard requiredInputs.contains(name) else { return false }
    inputs[name, default: []].append((t, value))
    // A target read from this input moves to the new value with its motion, before any
    // event the sample derives.
    if targetInputs.contains(name) { settle(t, [], []) }
    // Direction first: a scroll that has come back SCROLL_SLOP from its furthest point turns.
    if let scroll = scrolls[name] {
      if scroll.dir != true && value >= scroll.ref + SCROLL_SLOP {
        scroll.dir = true; scroll.ref = value
        dispatch(scroll.forth, t)
      } else if scroll.dir != false && value <= scroll.ref - SCROLL_SLOP {
        scroll.dir = false; scroll.ref = value
        dispatch(scroll.back, t)
      } else if scroll.dir == true { scroll.ref = max(scroll.ref, value) }
      else if scroll.dir == false { scroll.ref = min(scroll.ref, value) }
    }
    // Then crossings: each fires once on entering its side, and again only after leaving it.
    for c in crossings where c.input == name {
      let inside = c.above ? value > c.value : value < c.value
      if inside && !c.inside { dispatch(c.event, t) }
      c.inside = inside
    }
    return true
  }

  /** Values at time `t`: numbers in logical units, colors as hex. */
  public func sample(_ t: Double) throws -> [String: Value] {
    try advanceTo(t)
    var out: [String: Value] = [:]
    for (key, prop) in program.properties {
      let c = valueOf(key, t)
      out[key] = prop.kind == .color ? .color(oklabToHex(c)) : .number(c[0])
    }
    return out
  }

  /** Active leaf states as paths, e.g. ["on"] or ["checked/on", "press/up"]. */
  public func state() -> [String] {
    var out: [String] = []
    func walk(_ m: Machine, _ prefix: String) {
      switch m.kind {
      case let .regions(regions): for (name, r) in regions { walk(r, prefix.isEmpty ? name : "\(prefix)/\(name)") }
      case .states:
        let name = active[ObjectIdentifier(m)]!
        let state = m.state(name)!
        let path = prefix.isEmpty ? name : "\(prefix)/\(name)"
        if let inner = state.machine { walk(inner, path) } else { out.append(path) }
      }
    }
    walk(program.machine, "")
    return out
  }

  /** True when every property has come to rest and no unpaused timer is counting down. */
  public func settled(_ t: Double, property: String? = nil) throws -> Bool {
    try advanceTo(t)
    if property == nil && (pending.contains(where: { $0.pausedAt == nil }) || !pressDue.isEmpty || !scheduled.isEmpty || flying(t)) { return false }
    let keys = property.map { [$0] } ?? program.properties.map { $0.0 }
    return keys.allSatisfy { atRest($0, t) }
  }

  /** True when every property has come to rest, whatever timers are pending: nothing is moving. */
  public func resting(_ t: Double) throws -> Bool {
    try advanceTo(t)
    if flying(t) { return false }
    return program.properties.allSatisfy { atRest($0.0, t) }
  }

  /** The latest time the runtime has been advanced to by an event, input or sample. */
  public func time() -> Double { now }

  /** True while an active state loops a property (v0.10): values change every frame though nothing is settling. */
  public func looping() -> Bool { !loops.isEmpty }

  private func emitter(_ name: String) -> Emitter { program.emitters.first { $0.0 == name }!.1 }

  /** True while a wave has pieces still to launch or alive at `t` (1.4); drops the waves that are over. */
  private func flying(_ t: Double) -> Bool {
    waves.removeAll { w in let e = emitter(w.name); return t - w.t0 > Double(e.count - 1) * e.stagger + (e.delay?.1 ?? 0) + e.life.1 }
    return !waves.isEmpty
  }

  /** The pieces flying at the time the runtime was last advanced to (1.4), of one emitter or all. */
  public func pieces(_ name: String? = nil) -> [Piece] {
    var out: [Piece] = []
    for w in waves where name == nil || w.name == name {
      let e = emitter(w.name)
      for i in 0..<e.count { if let p = pieceAt(w.name, e, w.wave, i, now - w.t0 - Double(i) * e.stagger) { out.append(p) } }
    }
    return out
  }

  /** Whether one property has come to rest at `t`; see the spec's rest rule. */
  private func atRest(_ key: String, _ t: Double) -> Bool {
    let prop = program.property(key)!
    if prop.map?.sourceKind == "input" { return true }
    let source = prop.map?.source ?? key
    var segment = segments[source]!
    // A pending motion is a change still to come.
    if case let .delayed(t0, prev, to, motion) = segment {
      if t < t0 { return false }
      let (from, v0) = evaluate(prev, t0)
      segment = .motion(t0: t0, from: from, v0: v0, to: to, motion: motion)
    }
    if case let .waiting(t0, prev, to, entry) = segment {
      if t < t0 { return false }
      segment = started(t0, prev, to, entry)
    }
    if case let .glide(gkey, t0, x0, v0, glide, _) = segment {
      switch glidePhase(key: gkey, t0: t0, x0: x0, v0: v0, glide: glide, t: t) {
      // Still gliding: at rest once what is left of its travel is under the threshold.
      case let .gliding(_, vel): return abs(vel) * glide.momentum < REST_NUMBER
      case let .settling(start, from, v, bound, motion): segment = .motion(t0: start, from: [from], v0: [v], to: [bound], motion: motion)
      }
    }
    if case let .keyframes(_, t0, _, _, _, duration, _, _) = segment { return t - t0 >= duration }
    guard case let .motion(t0, from, v0, to, motion) = segment, let motion else { return true }
    switch motion {
    case let .tween(duration, _, _, _): return t - t0 >= duration
    case let .spring(k, _, m, _, _, _):
      let (pos, vel) = evaluateMotion(t0: t0, from: from, v0: v0, to: to, motion: motion, t: t)
      let eps = program.property(source)!.kind == .color ? REST_COLOR : REST_NUMBER
      let inertia = m / k
      return pos.indices.allSatisfy { hypot(pos[$0] - to[$0], vel[$0] * inertia.squareRoot()) < eps }
    }
  }
}
