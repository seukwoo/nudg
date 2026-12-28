// Cue sounds on Android (1.20): a SoundPool that plays a file's cues with the same mixing as
// the web and SwiftUI adapters. Each sound has its own level and shortest gap, at most
// `voices` play at once (the oldest is stopped), and `volume` is one output level applied to
// sounds already playing.
//
//   val sounds = rememberNudgSounds { load("land", R.raw.land, volume = 0.4, gap = 0.04) }
//   val nudg = rememberNudg(program, onCue = sounds::play)
package dev.nudg.compose

import android.content.Context
import android.media.AudioAttributes
import android.media.SoundPool
import android.os.SystemClock
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.platform.LocalContext
import dev.nudg.FiredCue
import dev.nudg.SoundMix
import dev.nudg.SoundMixing
import kotlin.math.pow

class NudgSounds(context: Context, voices: Int = 8) {
    private class Stream(val id: Int, val level: Double)

    private val app = context.applicationContext
    private val pool = SoundPool.Builder()
        .setMaxStreams(voices.coerceAtLeast(1))
        .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_GAME).setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build())
        .build()
    private val mix = SoundMix<Stream>(voices.coerceAtLeast(1))
    private val ids = HashMap<String, Int>()
    private val mixing = HashMap<String, SoundMixing>()
    private val ready = HashSet<Int>()

    init {
        pool.setOnLoadCompleteListener { _, id, status -> if (status == 0) ready.add(id) }
    }

    /** The app's mute: false plays no sounds. */
    var sound = true

    /** The one output level, 0–1, applied at once to sounds already playing, so 0 silences them too. */
    var volume: Double = 1.0
        set(value) {
            field = if (value.isFinite()) value.coerceIn(0.0, 1.0) else 1.0
            for (s in mix.active) pool.setVolume(s.id, (s.level * field).toFloat(), (s.level * field).toFloat())
        }

    /** Loads a sound from a raw resource, with its own level (multiplied by each cue's intensity) and shortest gap in seconds. */
    fun load(name: String, resId: Int, volume: Double = 1.0, gap: Double = 0.0) {
        ids[name] = pool.load(app, resId, 1)
        mixing[name] = SoundMixing(volume, gap)
    }

    /** Loads a sound from a file path. */
    fun load(name: String, path: String, volume: Double = 1.0, gap: Double = 0.0) {
        ids[name] = pool.load(path, 1)
        mixing[name] = SoundMixing(volume, gap)
    }

    /** Plays a cue's sound: pass it as `rememberNudg(…, onCue = sounds::play)`. A sound still loading plays nothing. */
    fun play(cue: FiredCue) {
        val name = cue.sound ?: return
        val id = ids[name] ?: return
        if (!sound || id !in ready) return
        val level = mix.admit(name, cue.intensity, mixing[name] ?: SoundMixing(), SystemClock.uptimeMillis() / 1000.0) ?: return
        // A pitch in semitones, as a speed change; SoundPool plays at half to double speed.
        val rate = 2.0.pow(cue.pitch / 12).coerceIn(0.5, 2.0).toFloat()
        val out = (level * volume).toFloat()
        val stream = pool.play(id, out, out, 1, 0, rate)
        if (stream == 0) return
        for (old in mix.started(Stream(stream, level))) pool.stop(old.id)
    }

    /** Frees the sounds; the object plays nothing afterwards. */
    fun release() = pool.release()
}

/** A [NudgSounds] for this composition, loaded by [load] once and released when it leaves. */
@Composable
fun rememberNudgSounds(voices: Int = 8, load: NudgSounds.() -> Unit): NudgSounds {
    val context = LocalContext.current
    val sounds = remember(context, voices) { NudgSounds(context, voices).apply(load) }
    DisposableEffect(sounds) { onDispose { sounds.release() } }
    return sounds
}
