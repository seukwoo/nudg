// A Pixi v8 scene for test/pixi.test.ts: a pressable button and a toggle, driven by nudg.
import { Application, Graphics } from "pixi.js";
import { playPixi } from "../../../src/pixi/index.ts";
import { toProgram } from "../../../src/core/to-program.ts";
import { presets } from "../../../src/core/presets.ts";
import toggleDrag from "../../../examples/toggle-drag.nudg.json" with { type: "json" };

declare global {
  interface Window { __ready?: boolean; __read?: () => Record<string, unknown>; __error?: string }
}

(async () => {
  try {
    const app = new Application();
    await app.init({ width: 300, height: 200, background: "#ffffff", antialias: false });
    document.body.append(app.canvas);

    // Centered on its own middle, as a host sets pivots for scaling about the center.
    const button = new Graphics().rect(0, 0, 100, 40).fill(0x3355ff);
    button.pivot.set(50, 20);
    button.position.set(150, 60);
    const track = new Graphics().rect(0, 0, 60, 30).fill(0xffffff);
    track.position.set(40, 140);
    const knob = new Graphics().circle(0, 0, 12).fill(0x222222);
    knob.position.set(55, 155);
    app.stage.addChild(button, track, knob);

    const states: string[] = [];
    const press = playPixi(toProgram(presets.press()), { bind: { button }, ticker: app.ticker, reducedMotion: false, haptics: false });
    const toggle = playPixi(toProgram(toggleDrag), { bind: { track, knob }, ticker: app.ticker, reducedMotion: false, haptics: false, onState: (s) => states.push(s.join()) });
    window.__read = () => ({ buttonScale: button.scale.x, buttonX: button.x, knobX: knob.x, trackTint: track.tint, toggle: toggle.runtime.state().join(), states, pressState: press.runtime.state().join() });
    window.__ready = true;
  } catch (e) {
    window.__error = String(e);
  }
})();
