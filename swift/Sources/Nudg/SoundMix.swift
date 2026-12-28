// How cue sounds share the speakers (1.19), the same rules as the web adapter: a sound may
// carry its own level and a shortest gap between two of its starts, and a cap on voices
// cuts the oldest when a new one starts. The adapter plays; this decides.

import Foundation

/** A sound's own level (0–1, multiplied by each cue's intensity) and the shortest time in seconds between two of its starts. */
public struct SoundMixing: Equatable {
  public var volume: Double
  public var gap: Double
  public init(volume: Double = 1, gap: Double = 0) {
    self.volume = volume
    self.gap = gap
  }
}

/** Decides whether a sound starts, at what level, and which playing voices it cuts. `Voice` is the adapter's player. */
public final class SoundMix<Voice: AnyObject> {
  /** At most this many sounds at once; nil is no limit. */
  public var voices: Int?
  private var playing: [Voice] = []
  private var lastStart: [String: Double] = [:]

  public init(voices: Int? = nil) {
    self.voices = voices
  }

  /**
   * The level a cue of `key` plays at now, or nil when it plays nothing: silent, or sooner
   * than the sound's gap after its last start. A sound that plays counts as started.
   */
  public func admit(_ key: String, intensity: Double, mixing: SoundMixing = SoundMixing(), at now: Double) -> Double? {
    let own = mixing.volume.isFinite ? min(1, max(0, mixing.volume)) : 1
    let level = min(1, max(0, intensity)) * own
    guard level > 0 else { return nil }
    if mixing.gap > 0, let last = lastStart[key], now - last < mixing.gap { return nil }
    lastStart[key] = now
    return level
  }

  /** Adds a voice that has just started, and returns the oldest ones it pushes over the cap: cut those. */
  public func started(_ voice: Voice) -> [Voice] {
    var cut: [Voice] = []
    if let limit = voices, limit >= 1 {
      while playing.count >= limit { cut.append(playing.removeFirst()) }
    }
    playing.append(voice)
    return cut
  }

  /** Forgets voices that have ended. */
  public func ended(where done: (Voice) -> Bool) {
    playing.removeAll(where: done)
  }

  /** The voices playing now, oldest first. */
  public var active: [Voice] { playing }
}
