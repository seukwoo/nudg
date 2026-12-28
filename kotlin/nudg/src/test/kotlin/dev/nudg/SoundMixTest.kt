package dev.nudg

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull
import kotlin.test.assertSame
import kotlin.test.assertTrue

/** The rules sounds share the speakers by (1.19), the same as the web and Swift adapters'. */
class SoundMixTest {
    private class Voice

    @Test
    fun levelGapAndVoiceCap() {
        val mix = SoundMix<Voice>(voices = 2)
        val land = SoundMixing(volume = 0.5, gap = 0.05)
        assertEquals(0.4, mix.admit("land", 0.8, land, now = 0.0)!!, 1e-12, "the file's level times the cue's intensity")
        assertNull(mix.admit("land", 1.0, land, now = 0.01), "a second landing within the gap plays nothing")
        assertEquals(0.5, mix.admit("land", 1.0, land, now = 0.06))
        assertEquals(1.0, mix.admit("swing", 2.0, now = 0.06), "intensity is clamped; no mixing means the cue's own")
        assertNull(mix.admit("swing", 0.0, now = 1.0), "a silent cue plays nothing")

        val a = Voice(); val b = Voice(); val c = Voice()
        assertTrue(mix.started(a).isEmpty())
        assertTrue(mix.started(b).isEmpty())
        assertSame(a, mix.started(c).single(), "a third voice over the cap of 2 cuts the oldest")
        mix.ended { it === b }
        assertEquals(1, mix.active.size)
    }
}
