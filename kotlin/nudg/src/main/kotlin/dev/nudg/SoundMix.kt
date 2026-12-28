// How cue sounds share the speakers (1.20), the same rules as the web and Swift adapters: a
// sound may carry its own level and a shortest gap between two of its starts, and a cap on
// voices cuts the oldest when a new one starts. The adapter plays; this decides.
package dev.nudg

/** A sound's own level (0–1, multiplied by each cue's intensity) and the shortest time in seconds between two of its starts. */
data class SoundMixing(val volume: Double = 1.0, val gap: Double = 0.0)

/** Decides whether a sound starts, at what level, and which playing voices it cuts. [V] is the adapter's player or stream. */
class SoundMix<V>(
    /** At most this many sounds at once; null is no limit. */
    var voices: Int? = null,
) {
    private val playing = ArrayDeque<V>()
    private val lastStart = HashMap<String, Double>()

    /**
     * The level a cue of [key] plays at now, or null when it plays nothing: silent, or sooner
     * than the sound's gap after its last start. A sound that plays counts as started.
     */
    fun admit(key: String, intensity: Double, mixing: SoundMixing = SoundMixing(), now: Double): Double? {
        val own = if (mixing.volume.isFinite()) mixing.volume.coerceIn(0.0, 1.0) else 1.0
        val level = intensity.coerceIn(0.0, 1.0) * own
        if (!(level > 0)) return null
        val last = lastStart[key]
        if (mixing.gap > 0 && last != null && now - last < mixing.gap) return null
        lastStart[key] = now
        return level
    }

    /** Adds a voice that has just started, and returns the oldest ones it pushes over the cap: cut those. */
    fun started(voice: V): List<V> {
        val cut = mutableListOf<V>()
        val limit = voices
        if (limit != null && limit >= 1) while (playing.size >= limit) cut.add(playing.removeFirst())
        playing.addLast(voice)
        return cut
    }

    /** Forgets voices that have ended. */
    fun ended(done: (V) -> Boolean) {
        playing.removeAll(done)
    }

    /** The voices playing now, oldest first. */
    val active: List<V> get() = playing.toList()
}
