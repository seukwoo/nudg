// SwiftUI adapter. A model owns the runtime; views read its values every frame through
// TimelineView, so nothing but the animated views redraws while things move.
//
//   @StateObject var toggle = NudgModel(try! Program.decode(data))
//   Capsule().nudg(toggle, "track").overlay(Circle().nudg(toggle, "knob"))
//     .onTapGesture { toggle.send("track.tap") }

#if canImport(SwiftUI)
import AVFoundation
import Combine
import Foundation
import Nudg
import SwiftUI

/** One playing sound: the player and the level it was asked for, before the output level. */
final class NudgVoice {
  let player: AVAudioPlayer
  let level: Double
  init(_ player: AVAudioPlayer, level: Double) {
    self.player = player
    self.level = level
  }
}

/**
 * Where every model's sounds play (1.20). `volume` is the one output level, 0–1, applied at
 * once to sounds already playing, so 0 silences them too: `NudgSoundOutput.volume = 0.5`.
 */
@MainActor
public enum NudgSoundOutput {
  static let mix = SoundMix<NudgVoice>()
  public static var volume: Double = 1 {
    didSet {
      if !volume.isFinite { volume = 1; return }
      if volume < 0 || volume > 1 { volume = min(1, max(0, volume)); return }
      for v in mix.active { v.player.volume = Float(v.level * volume) }
    }
  }

  static func play(_ url: URL, intensity: Double, pitch: Double, mixing: SoundMixing, voices: Int?) {
    guard let level = mix.admit(url.absoluteString, intensity: intensity, mixing: mixing, at: ProcessInfo.processInfo.systemUptime),
      let player = try? AVAudioPlayer(contentsOf: url)
    else { return }
    player.enableRate = true
    player.rate = Float(pow(2, pitch / 12))
    player.volume = Float(level * volume)
    mix.ended { !$0.player.isPlaying }
    mix.voices = voices
    for old in mix.started(NudgVoice(player, level: level)) {
      // A short fade, so the cut doesn't click.
      old.player.setVolume(0, fadeDuration: 0.015)
      DispatchQueue.main.asyncAfter(deadline: .now() + 0.03) { old.player.stop() }
    }
    player.play()
  }
}

@MainActor
public final class NudgModel: ObservableObject {
  public let runtime: Runtime
  /** Active states; updates when an event or timer changes them. */
  @Published public private(set) var state: [String]
  /** False once the component has exited (see `exit`); render nothing then. True again if it is shown again. */
  @Published public private(set) var present = true
  /** True while the way out plays (see `exit`): a dim behind a leaving sheet can let taps through. */
  @Published public private(set) var leaving = false
  private let start: Date
  private let clock: () -> Date
  private var lastTime = 0.0
  private let lifecycle: Lifecycle
  // Views read values while SwiftUI updates them; what they report is published afterwards.
  private var inFrame = false
  /** Sound names to files for the file's cues (1.3): ["pop": Bundle.main.url(forResource: "pop", withExtension: "caf")!]. */
  public var sounds: [String: URL] = [:]
  /** A sound's own level and shortest gap between starts (1.20): ["land": SoundMixing(volume: 0.4, gap: 0.04)]. The level multiplies
   *  each cue's intensity; a cue sooner than the gap after the last start plays nothing. Sounds not listed play at their cue's intensity. */
  public var soundMixing: [String: SoundMixing] = [:]
  /** At most this many sounds at once, across models (1.20): a new one cuts the oldest, with a short fade. Nil (the default) is no limit. */
  public var voices: Int?
  /** The app's mute: false plays no sounds. */
  public var sound = true
  /** False plays no haptics. */
  public var haptics = true
  /** A cue came due (1.3), after its haptic and sound were played: for custom names or your own audio. */
  public var onCue: ((FiredCue) -> Void)?
  /** What NudgCompare mirrors into the other version: every event and input sample sent here. */
  var onSend: ((String) -> Void)?
  var onInput: ((String, Double) -> Void)?

  /**
   * `exit` names the states that mean the component is gone ("hidden"): `present` turns false
   * and `onExit` is called once the exit motion has settled. `onSettle` is called with the
   * active states each time every value has come to rest after something moved or the
   * state changed, as in every other adapter. `colors` are the colors the file names (1.8)
   * as the app's theme has them, shown from the first frame; when the theme changes, pass
   * the new ones to `color(_:_:)`.
   */
  public init(_ program: Program, state: [String] = [], reducedMotion: Bool? = nil, colors: [String: Color] = [:], exit: [String] = [], onSettle: (([String]) -> Void)? = nil, onExit: (() -> Void)? = nil, clock: @escaping () -> Date = Date.init) {
    #if os(iOS)
    let reduce = reducedMotion ?? UIAccessibility.isReduceMotionEnabled
    #else
    let reduce = reducedMotion ?? false
    #endif
    self.runtime = try! Runtime(program, state: state, reducedMotion: reduce)
    for (name, color) in colors { if let c = srgb(color) { try? runtime.color(name, red: c.0, green: c.1, blue: c.2, alpha: c.3, at: 0, snap: true) } }
    self.clock = clock
    self.start = clock()
    self.state = runtime.state()
    self.lifecycle = Lifecycle(runtime, exit: exit)
    lifecycle.onState = { [unowned self] s in publish { self.state = s; self.leaving = self.lifecycle.leaving } }
    lifecycle.onSettle = onSettle.map { callback in { [unowned self] s in publish { callback(s) } } }
    lifecycle.onExit = { [unowned self] in
      publish {
        self.present = false
        self.leaving = false
        onExit?()
      }
    }
    #if os(iOS)
    // Without an explicit setting, Reduce Motion is followed as it changes.
    if reducedMotion == nil {
      reduceMotionObserver = NotificationCenter.default.addObserver(forName: UIAccessibility.reduceMotionStatusDidChangeNotification, object: nil, queue: .main) { [weak self] _ in
        self?.setReducedMotion(UIAccessibility.isReduceMotionEnabled)
      }
    }
    #endif
  }

  private var reduceMotionObserver: NSObjectProtocol?
  deinit {
    if let observer = reduceMotionObserver { NotificationCenter.default.removeObserver(observer) }
  }

  /** The reduced-motion setting changed: loops and motions from now on follow it (see `Runtime.setReducedMotion`). */
  public func setReducedMotion(_ on: Bool) {
    try? runtime.setReducedMotion(on, at: time(at: clock()))
    changed()
    objectWillChange.send()
  }

  private func publish(_ change: @escaping () -> Void) {
    if inFrame { DispatchQueue.main.async(execute: change) } else { change() }
  }

  /** Plays the cues that came due: on iOS the matching feedback generator, and the sound from `sounds`. */
  private func cues() {
    let due = runtime.takeCues()
    guard !due.isEmpty else { return }
    publish {
      for cue in due {
        if self.haptics, let name = cue.haptic, cue.intensity > 0 { playHaptic(name, cue.intensity) }
        if self.sound, let name = cue.sound, let url = self.sounds[name] {
          NudgSoundOutput.play(url, intensity: cue.intensity, pitch: cue.pitch, mixing: self.soundMixing[name] ?? SoundMixing(), voices: self.voices)
        }
        self.onCue?(cue)
      }
    }
  }

  private func changed() {
    cues()
    lifecycle.changed()
    if lifecycle.present && !present { present = true }
  }

  /** The player's time in seconds. Never goes backwards, whatever the views ask. */
  public func time(at date: Date) -> Double {
    lastTime = max(lastTime, date.timeIntervalSince(start))
    return lastTime
  }

  /** Sends an event now, e.g. "track.tap" or "host.show". */
  @discardableResult
  public func send(_ event: String) -> Bool {
    let handled = (try? runtime.send(event, at: time(at: clock()))) ?? false
    changed()
    objectWillChange.send()
    onSend?(event)
    return handled
  }

  /** A layout report or an input sample, now. */
  @discardableResult
  public func input(_ name: String, _ value: Double) -> Bool {
    let used = (try? runtime.input(name, value, at: time(at: clock()))) ?? false
    changed()
    objectWillChange.send()
    onInput?(name, value)
    return used
  }

  /**
   * Supplies a color the file names (1.8), now: each property showing it moves there with its
   * own motion. Call it when the theme changes, e.g. from `.onChange(of: colorScheme)`.
   * False for a name the file doesn't declare.
   */
  @discardableResult
  public func color(_ name: String, _ color: Color) -> Bool {
    guard let c = srgb(color) else { return false }
    let used = (try? runtime.color(name, red: c.0, green: c.1, blue: c.2, alpha: c.3, at: time(at: clock()))) ?? false
    changed()
    objectWillChange.send()
    return used
  }

  public func values(at date: Date) -> [String: Value] {
    let t = time(at: date)
    let v = (try? runtime.sample(t)) ?? [:]
    inFrame = true
    cues()
    lifecycle.frame(t) // a timer may have fired; settle and exit are reported from here
    if lifecycle.present && !present { publish { self.present = true } }
    inFrame = false
    return v
  }

  public func settled(at date: Date) -> Bool { (try? runtime.settled(time(at: date))) ?? true }

  /** True while a state loops a property (format 0.10), so views keep redrawing after motion settles. */
  public var looping: Bool { runtime.looping() }

  /** The model's own clock: the real time in an app, a fixed one in tests and previews. */
  public var now: Date { clock() }
}

/**
 An emitter's pieces (1.4), each drawn by `piece` and moved from the center of this view. Place it
 where the pieces start, for example as an overlay on the button that celebrates.

     Button("Save") { ... }.overlay(NudgEmitter(model, "confetti") { piece in
       Rectangle().fill(piece.index % 2 == 0 ? .pink : .yellow).frame(width: 8, height: 4)
     })
 */
public struct NudgEmitter<Content: View>: View {
  @ObservedObject var model: NudgModel
  let name: String
  let piece: (Piece) -> Content

  public init(_ model: NudgModel, _ name: String, @ViewBuilder piece: @escaping (Piece) -> Content) {
    self.model = model
    self.name = name
    self.piece = piece
  }

  public var body: some View {
    TimelineView(.animation(minimumInterval: nil, paused: model.settled(at: model.now) && !model.looping)) { _ in
      let _ = model.values(at: model.now)
      ZStack {
        ForEach(model.runtime.pieces(name), id: \.key) { p in
          piece(p)
            .scaleEffect(CGFloat(p.scale))
            .rotationEffect(.degrees(p.rotation))
            .offset(x: CGFloat(p.x), y: CGFloat(p.y))
            .opacity(p.opacity)
        }
      }
      .allowsHitTesting(false)
      .accessibilityHidden(true)
    }
  }
}

private extension Piece {
  var key: String { "\(wave):\(index)" }
}

/** A nudg haptic intent (1.3) as UIKit's feedback; elsewhere there is nothing to play. */
@MainActor
private func playHaptic(_ name: String, _ intensity: Double) {
  #if os(iOS)
  switch name {
  case "tick", "select", "align", "edge": UISelectionFeedbackGenerator().selectionChanged()
  case "success": UINotificationFeedbackGenerator().notificationOccurred(.success)
  case "warning": UINotificationFeedbackGenerator().notificationOccurred(.warning)
  case "error": UINotificationFeedbackGenerator().notificationOccurred(.error)
  default:
    let style: UIImpactFeedbackGenerator.FeedbackStyle = ["medium": .medium, "heavy": .heavy, "soft": .soft, "rigid": .rigid][name] ?? .light
    UIImpactFeedbackGenerator(style: style).impactOccurred(intensity: CGFloat(intensity))
  }
  #endif
}

/** Applies a target's values to a view: offset, rotation, scale, opacity, size, background color, shadow and blur (1.3), a shadow's spread and an inner shadow (1.6). */
public struct NudgTarget: ViewModifier {
  @ObservedObject var model: NudgModel
  let name: String

  public func body(content: Content) -> some View {
    // The timeline only says when to redraw; the time comes from the model's clock.
    TimelineView(.animation(minimumInterval: nil, paused: model.settled(at: model.now) && !model.looping)) { _ in
      let v = model.values(at: model.now)
      let n = { (p: String, d: Double) in v["\(name).\(p)"]?.number ?? d }
      let scale = n("scale", 1)
      let shadowed = ["shadowX", "shadowY", "shadowBlur", "shadowColor", "shadowSpread"].contains { v["\(name).\($0)"] != nil }
      let spread = n("shadowSpread", 0)
      let shadowColor = shadowed ? (v["\(name).shadowColor"]?.color.map { Color(nudgHex: $0) } ?? Color.black.opacity(0.25)) : Color.clear
      let inner = ["innerX", "innerY", "innerBlur", "innerColor", "innerSpread"].contains { v["\(name).\($0)"] != nil }
      content
        .frame(width: v["\(name).width"]?.number.map { CGFloat($0) }, height: v["\(name).height"]?.number.map { CGFloat($0) })
        .background(v["\(name).color"]?.color.map { Color(nudgHex: $0) } ?? Color.clear)
        // An inner shadow (1.6), as CSS draws inset: the box outside a rectangle inset by the
        // spread, offset and blurred, kept inside the view.
        .overlay {
          if inner {
            let blur = CGFloat(max(0, n("innerBlur", 0)))
            Rectangle()
              .strokeBorder(v["\(name).innerColor"]?.color.map { Color(nudgHex: $0) } ?? Color.black.opacity(0.25), lineWidth: max(0, CGFloat(n("innerSpread", 0))) + blur)
              .padding(-blur)
              .offset(x: CGFloat(n("innerX", 0)), y: CGFloat(n("innerY", 0)))
              .blur(radius: blur / 2)
              .clipped()
              .allowsHitTesting(false)
          }
        }
        // A shadow with a spread (1.6) is drawn as CSS draws it: the box grown by the spread,
        // blurred and offset, behind the view. SwiftUI's own shadow has no spread.
        .background {
          if shadowed && spread != 0 {
            Rectangle()
              .fill(shadowColor)
              .padding(-CGFloat(spread))
              .blur(radius: CGFloat(max(0, n("shadowBlur", 0))) / 2)
              .offset(x: CGFloat(n("shadowX", 0)), y: CGFloat(n("shadowY", 0)))
              .allowsHitTesting(false)
          }
        }
        // A CSS blur radius is twice SwiftUI's shadow radius.
        .shadow(color: shadowed && spread == 0 ? shadowColor : .clear,
                radius: CGFloat(max(0, n("shadowBlur", 0)) / 2), x: CGFloat(n("shadowX", 0)), y: CGFloat(n("shadowY", 0)))
        .blur(radius: CGFloat(max(0, n("blur", 0))))
        .scaleEffect(x: CGFloat(scale * n("scaleX", 1)), y: CGFloat(scale * n("scaleY", 1)))
        .rotationEffect(.degrees(n("rotation", 0)))
        .offset(x: CGFloat(n("x", 0)), y: CGFloat(n("y", 0)))
        .opacity(n("opacity", 1))
    }
  }
}

/**
 * Press and drag for a target, by the same rules as the web: down, up and tap; for
 * targets the file drags, dragstart, drag.x / drag.y and dragend, with a 4-point slop.
 * For targets the file pinches (format 0.18), the system's magnify and rotate gestures
 * end the press and report pinchstart, pinch.scale, pinch.rotation and pinchend; SwiftUI
 * doesn't report the fingers' centre, so pinch.x and pinch.y stay 0. When the file handles
 * the target's tap, VoiceOver and other assistive technologies can activate it: activation
 * is a tap, as a click is on the web.
 */
public struct NudgPress: ViewModifier {
  @ObservedObject var model: NudgModel
  let name: String
  @SwiftUI.State private var tracker: PointerTracker?
  @SwiftUI.State private var pinching = false

  public func body(content: Content) -> some View {
    let tap = "\(name).tap"
    if model.runtime.program.handledEvents.contains(tap) {
      gestures(content).accessibilityAction { model.send(tap) }
    } else {
      gestures(content)
    }
  }

  @ViewBuilder private func gestures(_ content: Content) -> some View {
    let drag = DragGesture(minimumDistance: 0)
      .onChanged { g in
        guard !pinching else { return }
        if tracker == nil {
          let t = PointerTracker(target: name, draggable: model.runtime.program.draggableTargets.contains(name), send: { model.send($0) }, input: { model.input($0, $1) })
          t.down(0, 0)
          tracker = t
        }
        tracker?.move(Double(g.translation.width), Double(g.translation.height))
      }
      .onEnded { _ in
        tracker?.up()
        tracker = nil
      }
    if model.runtime.program.pinchableTargets.contains(name) {
      content.gesture(drag).simultaneousGesture(
        MagnifyGesture().simultaneously(with: RotateGesture())
          .onChanged { value in
            if !pinching {
              // The second finger ends the press: no tap, no drag (as PointerTracker does).
              tracker?.cancel()
              tracker = nil
              pinching = true
              model.send("\(name).pinchstart")
            }
            model.input("\(name).pinch.scale", Double(value.first?.magnification ?? 1))
            model.input("\(name).pinch.rotation", value.second?.rotation.degrees ?? 0)
          }
          .onEnded { _ in
            pinching = false
            model.send("\(name).pinchend")
          }
      )
    } else {
      content.gesture(drag)
    }
  }
}

/**
 * Keys while the view has focus: `target.key.<name>` for the keys the file listens for.
 * When the file steps the target with arrow keys, VoiceOver's adjust gestures send them too:
 * increment is arrowright (or arrowup), decrement arrowleft (or arrowdown), as a slider's
 * keys are on the web. The value and label stay the host's.
 */
public struct NudgKeys: ViewModifier {
  @ObservedObject var model: NudgModel
  let name: String

  public func body(content: Content) -> some View {
    let handled = model.runtime.program.handledEvents
    let first = { (keys: [String]) in keys.map { "\(name).key.\($0)" }.first(where: handled.contains) }
    let (increment, decrement) = (first(["arrowright", "arrowup"]), first(["arrowleft", "arrowdown"]))
    if increment != nil || decrement != nil {
      keys(content).accessibilityAdjustableAction { direction in
        switch direction {
        case .increment: if let increment { model.send(increment) }
        case .decrement: if let decrement { model.send(decrement) }
        @unknown default: break
        }
      }
    } else {
      keys(content)
    }
  }

  private func keys(_ content: Content) -> some View {
    content.focusable().onKeyPress { press in
      let key: String
      switch press.key {
      case .leftArrow: key = "arrowleft"
      case .rightArrow: key = "arrowright"
      case .upArrow: key = "arrowup"
      case .downArrow: key = "arrowdown"
      case .escape: key = "escape"
      case .return: key = "enter"
      case .space: key = "space"
      case .tab: key = "tab"
      case .home: key = "home"
      case .end: key = "end"
      case .pageUp: key = "pageup"
      case .pageDown: key = "pagedown"
      case .delete: key = "backspace"
      case .deleteForward: key = "delete"
      default: key = nudgKeyName(press.characters)
      }
      let event = "\(name).key.\(key)"
      guard model.runtime.program.handledEvents.contains(event) else { return .ignored }
      model.send(event)
      return .handled
    }
  }
}

/** Reports the view's frame for `measure` (format 0.4), in the given coordinate space. */
public struct NudgLayout: ViewModifier {
  @ObservedObject var model: NudgModel
  let name: String
  let space: CoordinateSpace

  public func body(content: Content) -> some View {
    content.background(GeometryReader { geo in
      let f = geo.frame(in: space)
      Color.clear
        .onAppear { report(f) }
        .onChange(of: f) { report($0) }
    })
  }

  private func report(_ f: CGRect) {
    for (m, v) in [("x", f.minX), ("y", f.minY), ("width", f.width), ("height", f.height)] { model.input("\(name).layout.\(m)", Double(v)) }
  }
}

public extension View {
  func nudg(_ model: NudgModel, _ name: String) -> some View { modifier(NudgTarget(model: model, name: name)) }
  func nudgPress(_ model: NudgModel, _ name: String) -> some View { modifier(NudgPress(model: model, name: name)) }
  func nudgKeys(_ model: NudgModel, _ name: String) -> some View { modifier(NudgKeys(model: model, name: name)) }
  func nudgLayout(_ model: NudgModel, _ name: String, in space: CoordinateSpace = .global) -> some View { modifier(NudgLayout(model: model, name: name, space: space)) }
}

public extension Color {
  /** "#4ADE80" or "#4ADE80CC". */
  init(nudgHex hex: String) {
    let h = Array(hex.dropFirst())
    let byte = { (i: Int) in Double(Int(String(h[i...i + 1]), radix: 16) ?? 0) / 255 }
    self.init(.sRGB, red: byte(0), green: byte(2), blue: byte(4), opacity: h.count >= 8 ? byte(6) : 1)
  }
}
/** A SwiftUI color as sRGB components, resolved for the current appearance (light or dark). */
private func srgb(_ color: Color) -> (Double, Double, Double, Double)? {
  #if canImport(UIKit)
  var r: CGFloat = 0, g: CGFloat = 0, b: CGFloat = 0, a: CGFloat = 0
  guard UIColor(color).resolvedColor(with: UITraitCollection.current).getRed(&r, green: &g, blue: &b, alpha: &a) else { return nil }
  return (Double(r), Double(g), Double(b), Double(a))
  #elseif canImport(AppKit)
  guard let c = NSColor(color).usingColorSpace(.sRGB) else { return nil }
  return (Double(c.redComponent), Double(c.greenComponent), Double(c.blueComponent), Double(c.alphaComponent))
  #else
  return nil
  #endif
}
#endif
