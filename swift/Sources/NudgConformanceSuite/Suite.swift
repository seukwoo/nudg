// nudg's conformance suite (spec/conformance) against the Swift runtime, from the programs
// the reference compiler wrote (programs/<case>.program.json), plus the pointer rules.
// Shared by the NudgConformance command and the XCTest suite that runs on a simulator.

import Foundation
import Nudg

private let NUMBER_TOLERANCE = 1e-6

private func channels(_ hex: String) -> [Int] {
  let h = Array(hex.dropFirst())
  return [0, 2, 4].map { Int(String(h[$0...$0 + 1]), radix: 16)! }
}

/** Runs every case in `dir` and the pointer checks; `log` gets one line per check. */
public func runConformanceSuite(at dir: URL, log: (String) -> Void = { print($0) }) throws -> (passed: Int, failures: [String]) {
  var passed = 0
  var failures: [String] = []

  let files = try FileManager.default.contentsOfDirectory(atPath: dir.path).filter { $0.hasSuffix(".json") }.sorted()
  for file in files {
    let c = try JSONSerialization.jsonObject(with: Data(contentsOf: dir.appendingPathComponent(file))) as! [String: Any]
    guard c["doc"] != nil, let steps = c["steps"] as? [[String: Any]] else { continue }
    let name = "\(file): \(c["name"] as! String)"
    do {
      let programURL = dir.appendingPathComponent("programs").appendingPathComponent(file.replacingOccurrences(of: ".json", with: ".program.json"))
      let program = try Program.decode(Data(contentsOf: programURL))
      let rt = try Runtime(program, state: c["start"] as? [String] ?? [], reducedMotion: c["reducedMotion"] as? Bool ?? false, colors: c["colors"] as? [String: String] ?? [:], inputs: (c["inputs"] as? [String: Any] ?? [:]).compactMapValues { ($0 as? NSNumber)?.doubleValue })
      var problems: [String] = []
      for step in steps {
        let t = (step["t"] as! NSNumber).doubleValue
        if let on = step["reducedMotion"] as? Bool { try rt.setReducedMotion(on, at: t) }
        if let input = step["input"] as? String {
          if try !rt.input(input, (step["value"] as! NSNumber).doubleValue, at: t) { problems.append("input \(input) at \(t)s was refused") }
        }
        if let color = step["color"] as? String {
          if try !rt.color(color, hex: step["value"] as! String, at: t) { problems.append("color \(color) at \(t)s was refused") }
        }
        if let event = step["send"] as? String {
          let handled = try rt.send(event, at: t)
          if let expected = step["handled"] as? Bool, expected != handled { problems.append("\(event) at \(t)s handled \(handled), expected \(expected)") }
        }
        guard let expect = step["expect"] as? [String: Any] else { continue }
        let values = try rt.sample(t)
        if let state = expect["state"] as? [String], rt.state() != state { problems.append("state at \(t)s: \(rt.state()), expected \(state)") }
        for (key, expected) in expect["values"] as? [String: Any] ?? [:] {
          let actual = values[key]
          if let e = expected as? String {
            guard let a = actual?.color else { problems.append("\(key) at \(t)s: expected a color"); continue }
            if zip(channels(a), channels(e)).contains(where: { abs($0 - $1) > 1 }) { problems.append("\(key) at \(t)s: expected \(e), got \(a)") }
          } else {
            let e = (expected as! NSNumber).doubleValue
            guard let a = actual?.number else { problems.append("\(key) at \(t)s: expected a number"); continue }
            if abs(a - e) > NUMBER_TOLERANCE { problems.append("\(key) at \(t)s: expected \(e), got \(a)") }
          }
        }
        if let expected = expect["resting"] as? Bool, try rt.resting(t) != expected { problems.append("resting at \(t)s: expected \(expected)") }
        if let expected = expect["settled"] as? Bool, try rt.settled(t) != expected { problems.append("settled at \(t)s: expected \(expected)") }
        if let expected = expect["looping"] as? Bool, rt.looping() != expected { problems.append("looping at \(t)s: expected \(expected)") }
        // The pieces flying now (1.4).
        if let expected = expect["pieces"] as? [[String: Any]] {
          let got = rt.pieces()
          let num = { (v: Any?) in (v as? NSNumber)?.doubleValue ?? 0 }
          let close = { (a: Double, e: Double) in abs(a - e) <= 1e-6 * max(1, abs(e)) }
          let same = got.count == expected.count && zip(got, expected).allSatisfy { p, e in
            p.emitter == e["emitter"] as? String && p.wave == (e["wave"] as? NSNumber)?.intValue && p.index == (e["index"] as? NSNumber)?.intValue
              && close(p.x, num(e["x"])) && close(p.y, num(e["y"])) && close(p.rotation, num(e["rotation"])) && close(p.scale, num(e["scale"])) && close(p.opacity, num(e["opacity"]))
          }
          if !same { problems.append("pieces at \(t)s: got \(got.count) \(got.first.map { "\($0)" } ?? "")") }
        }
        // Every cue that came due since the last step that listed cues (1.3).
        if let expected = expect["cues"] as? [[String: Any]] {
          let got = rt.takeCues()
          let num = { (v: Any?) in (v as? NSNumber)?.doubleValue ?? 0 }
          let same = got.count == expected.count && zip(got, expected).allSatisfy { c, e in
            abs(c.t - num(e["t"])) <= 1e-6 && c.sound == e["sound"] as? String && c.haptic == e["haptic"] as? String
              && abs(c.intensity - num(e["intensity"])) <= 1e-6 && abs(c.pitch - num(e["pitch"])) <= 1e-6
          }
          if !same { problems.append("cues by \(t)s: got \(got.map { "\($0.t) \($0.sound ?? "-") \($0.haptic ?? "-") \($0.intensity) \($0.pitch)" })") }
        }
      }
      if problems.isEmpty { passed += 1; log("ok    \(name)") }
      else { failures.append(name); log("FAIL  \(name)\n      " + problems.prefix(5).joined(separator: "\n      ")) }
    } catch {
      failures.append(name)
      log("FAIL  \(name)\n      \(error)")
    }
  }

  // The pointer rules, on the drag toggle: a drag of 30 units to the right turns it on.
  do {
    let program = try Program.decode(Data(contentsOf: dir.appendingPathComponent("programs/drag-flick.program.json")))
    let rt = try Runtime(program)
    var t = 0.0
    var events: [String] = []
    let tracker = PointerTracker(target: "track", draggable: program.draggableTargets.contains("track"),
      send: { events.append($0); _ = try? rt.send($0, at: t) }, input: { _ = try? rt.input($0, $1, at: t) })
    tracker.down(100, 50)
    for i in 1...6 { t += 1.0 / 60; tracker.move(100 + Double(i) * 5, 50) }
    tracker.up()
    _ = try rt.sample(t + 2)
    let ok = rt.state() == ["on"] && events == ["track.down", "track.dragstart", "track.up", "track.dragend"]
    if ok { passed += 1; log("ok    pointer: a 30-unit drag turns the drag toggle on, with no tap") }
    else { failures.append("pointer"); log("FAIL  pointer: state \(rt.state()), events \(events)") }
  }

  // Two pointers on a pinchable target (v0.18): the drag ends, a pinch reports its inputs, and the press doesn't tap.
  do {
    var events: [String] = []
    let tracker = PointerTracker(target: "image", draggable: true, pinchable: true, send: { events.append($0) }, input: { events.append("\($0)=\(($1 * 100).rounded() / 100)") })
    tracker.down(100, 100, id: 1); tracker.move(110, 100, id: 1); tracker.down(200, 100, id: 2)
    tracker.move(110, 110, id: 1); tracker.move(110, 310, id: 2); tracker.up(id: 2); tracker.move(150, 150, id: 1); tracker.up(id: 1)
    let expected = ["image.down", "image.dragstart", "image.drag.x=10.0", "image.drag.y=0.0", "image.dragend", "image.pinchstart",
      "image.pinch.scale=1.01", "image.pinch.rotation=-6.34", "image.pinch.x=0.0", "image.pinch.y=5.0",
      "image.pinch.scale=2.22", "image.pinch.rotation=90.0", "image.pinch.x=-45.0", "image.pinch.y=110.0", "image.pinchend", "image.up"]
    if events == expected { passed += 1; log("ok    pointer: a second pointer ends the drag and pinches; the press doesn't tap") }
    else { failures.append("pinch"); log("FAIL  pinch: \(events)") }
  }

  return (passed, failures)
}
