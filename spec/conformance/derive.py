#!/usr/bin/env python3
"""Generates the conformance cases in this directory.

Expected values are computed independently of any nudg runtime: springs are
integrated numerically (RK4 with a tiny step) instead of using the closed form the
spec prescribes, so a runtime that passes agrees with physics, not with itself.

Run: python3 spec/conformance/derive.py
"""

import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DT = 1e-5

# --- motion math ------------------------------------------------------------


def spring(duration=None, bounce=0.0, stiffness=None, damping=None, mass=1.0):
    if duration is not None:
        k = (2 * math.pi / duration) ** 2
        return ("spring", k, 2 * (1 - bounce) * math.sqrt(k), 1.0)
    return ("spring", stiffness, damping, mass)


EASES = {
    "linear": None,
    "in-out": (0.42, 0, 0.58, 1),
    "out": (0, 0, 0.58, 1),
    "in": (0.42, 0, 1, 1),
}


def bezier(p1, p2, s):
    return 3 * (1 - s) ** 2 * s * p1 + 3 * (1 - s) * s * s * p2 + s ** 3


def ease_at(ease, u):
    if ease is None:
        return u
    x1, y1, x2, y2 = ease
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if bezier(x1, x2, mid) < u:
            lo = mid
        else:
            hi = mid
    return bezier(y1, y2, (lo + hi) / 2)


def tween(duration, ease="in-out"):
    return ("tween", duration, EASES[ease] if isinstance(ease, str) else tuple(ease))


# --- colors -----------------------------------------------------------------


def to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def from_linear(c):
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def hex_to_oklab(h):
    r, g, b = (to_linear(int(h[i:i + 2], 16) / 255) for i in (1, 3, 5))
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return [
        0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
        1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
        0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s,
        1.0,
    ]


def oklab_to_hex(c):
    L, a, b, _ = c
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    rgb = [
        4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s,
    ]
    return "#" + "".join("%02x" % round(min(1, max(0, from_linear(v))) * 255) for v in rgb)


# --- a property moving over time -------------------------------------------


class Prop:
    def __init__(self, value):
        self.color = isinstance(value, str)
        self.pos = hex_to_oklab(value) if self.color else [float(value)]
        self.vel = [0.0] * len(self.pos)
        self.target = list(self.pos)
        self.motion = None
        self.t = 0.0
        self.tween_from = None
        self.tween_t0 = 0.0

    def advance(self, t):
        motion = self.motion
        if motion is None:
            self.pos = list(self.target)
        elif motion[0] == "tween":
            _, duration, ease = motion
            u = 1.0 if duration == 0 else min(1.0, (t - self.tween_t0) / duration)
            p = ease_at(ease, u)
            self.pos = [f + (to - f) * p for f, to in zip(self.tween_from, self.target)]
        else:
            _, k, c, m = motion
            steps = int(round((t - self.t) / DT))
            h = (t - self.t) / steps if steps else 0
            for i in range(len(self.pos)):
                x, v, target = self.pos[i], self.vel[i], self.target[i]
                acc = lambda x, v: (-k * (x - target) - c * v) / m
                for _ in range(steps):
                    k1x, k1v = v, acc(x, v)
                    k2x, k2v = v + h / 2 * k1v, acc(x + h / 2 * k1x, v + h / 2 * k1v)
                    k3x, k3v = v + h / 2 * k2v, acc(x + h / 2 * k2x, v + h / 2 * k2v)
                    k4x, k4v = v + h * k3v, acc(x + h * k3x, v + h * k3v)
                    x += h / 6 * (k1x + 2 * k2x + 2 * k3x + k4x)
                    v += h / 6 * (k1v + 2 * k2v + 2 * k3v + k4v)
                self.pos[i], self.vel[i] = x, v
        self.t = t

    def retarget(self, value, motion, t):
        self.advance(t)
        self.target = hex_to_oklab(value) if self.color else [float(value)]
        self.motion = motion
        if motion is not None and motion[0] == "tween":
            self.tween_from, self.tween_t0 = list(self.pos), t
            self.vel = [0.0] * len(self.pos)

    def handoff(self, pos, vel, value, motion, t):
        """Leaves a follow: start from an exact position and velocity."""
        self.t = t
        self.pos, self.vel = [float(pos)], [float(vel)]
        self.target = [float(value)]
        self.motion = motion

    def kick(self, dv, motion, t):
        self.advance(t)
        self.vel[0] += dv
        self.motion = motion

    def value(self, t):
        self.advance(t)
        return oklab_to_hex(self.pos) if self.color else round(self.pos[0], 9)


# --- case helpers -----------------------------------------------------------


def write(name, case):
    with open(os.path.join(HERE, name + ".json"), "w") as f:
        json.dump(case, f, indent=2)
        f.write("\n")


def spring_json(duration, bounce):
    return {"spring": {"duration": duration, "bounce": bounce}}


TOGGLE = {
    "nudg": "0.1",
    "targets": ["knob", "track"],
    "values": {"knob.x": 0, "track.color": "#D1D5DB"},
    "animate": {
        "knob.x": spring_json(0.35, 0.25),
        "track.color": {"tween": {"duration": 0.2, "ease": "out"}},
    },
    "initial": "off",
    "states": {
        "off": {"when": {"track.tap": "on"}},
        "on": {"set": {"knob.x": 20, "track.color": "#4ADE80"}, "when": {"track.tap": "off"}},
    },
}


def toggle_cases():
    knob, track = Prop(0), Prop("#D1D5DB")
    s, tw = spring(0.35, 0.25), tween(0.2, "out")
    steps = [{"t": 0, "expect": {"state": ["off"], "values": {"knob.x": 0, "track.color": "#d1d5db"}}}]
    steps.append({"t": 0.1, "send": "track.tap"})
    knob.retarget(20, s, 0.1)
    track.retarget("#4ADE80", tw, 0.1)
    for t in (0.1, 0.15, 0.2, 0.3, 0.45, 0.7):
        steps.append({"t": t, "expect": {"state": ["on"], "values": {"knob.x": knob.value(t), "track.color": track.value(t)}}})
    write("toggle-tap", {
        "conformance": "0.1",
        "name": "Toggle: a tap springs the knob to on and tweens the color",
        "doc": TOGGLE,
        "steps": steps,
    })

    # A second tap mid-flight: the spring retargets from where it is and keeps its velocity.
    knob, track = Prop(0), Prop("#D1D5DB")
    steps = [{"t": 0.1, "send": "track.tap"}]
    knob.retarget(20, s, 0.1)
    track.retarget("#4ADE80", tw, 0.1)
    steps.append({"t": 0.18, "expect": {"values": {"knob.x": knob.value(0.18), "track.color": track.value(0.18)}}})
    steps.append({"t": 0.18, "send": "track.tap"})
    knob.retarget(0, s, 0.18)
    track.retarget("#D1D5DB", tw, 0.18)
    for t in (0.2, 0.25, 0.3, 0.4, 0.6):
        steps.append({"t": t, "expect": {"state": ["off"], "values": {"knob.x": knob.value(t), "track.color": track.value(t)}}})
    write("toggle-interrupt", {
        "conformance": "0.1",
        "name": "Toggle: a tap mid-flight retargets, keeping the spring's velocity; the tween restarts from the current color",
        "doc": TOGGLE,
        "steps": steps,
    })


def spring_form_cases():
    duration, bounce = 0.4, 0.3
    k = (2 * math.pi / duration) ** 2
    ratio = 1 - bounce
    doc = {
        "nudg": "0.1",
        "targets": ["a", "b", "c", "d", "e"],
        "values": {f"{t}.x": 0 for t in "abcde"},
        "animate": {
            "a.x": {"spring": {"duration": duration, "bounce": bounce}},
            "b.x": {"spring": {"response": "400ms", "dampingFraction": ratio}},
            "c.x": {"spring": {"stiffness": k, "dampingRatio": ratio}},
            "d.x": {"spring": {"stiffness": k, "damping": 2 * ratio * math.sqrt(k)}},
            "e.x": {"spring": {"stiffness": 2 * k, "damping": 2 * ratio * math.sqrt(2 * k * 2), "mass": 2}},
        },
        "initial": "rest",
        "states": {
            "rest": {"when": {"a.tap": "moved"}},
            "moved": {"set": {f"{t}.x": 100 for t in "abcde"}},
        },
    }
    p = Prop(0)
    p.retarget(100, spring(duration, bounce), 0)
    steps = [{"t": 0, "send": "a.tap"}]
    for t in (0.05, 0.1, 0.2, 0.3, 0.5, 0.8):
        v = p.value(t)
        steps.append({"t": t, "expect": {"values": {f"{x}.x": v for x in "abcde"}}})
    write("spring-forms", {
        "conformance": "0.1",
        "name": "Spring: every parameter form describes the same physical spring",
        "doc": doc,
        "steps": steps,
    })

    # Critically damped (bounce 0) and overdamped (negative bounce).
    doc = {
        "nudg": "0.1",
        "targets": ["crit", "over"],
        "values": {"crit.x": 0, "over.x": 0},
        "animate": {"crit.x": spring_json(0.3, 0), "over.x": spring_json(0.3, -0.5)},
        "initial": "rest",
        "states": {"rest": {"when": {"crit.tap": "moved"}}, "moved": {"set": {"crit.x": 50, "over.x": 50}}},
    }
    crit, over = Prop(0), Prop(0)
    crit.retarget(50, spring(0.3, 0), 0)
    over.retarget(50, spring(0.3, -0.5), 0)
    steps = [{"t": 0, "send": "crit.tap"}]
    for t in (0.02, 0.05, 0.1, 0.2, 0.4):
        steps.append({"t": t, "expect": {"values": {"crit.x": crit.value(t), "over.x": over.value(t)}}})
    write("spring-damping", {
        "conformance": "0.1",
        "name": "Spring: critically damped and overdamped springs never overshoot",
        "doc": doc,
        "steps": steps,
    })


def kick_cases():
    library = {
        "nudg": "0.1",
        "motions": {
            "snappy": spring_json(0.3, 0.15),
            "pop": {"kick": 6, "spring": {"duration": 0.4, "bounce": 0.5}},
        },
    }
    doc = {
        "nudg": "0.1",
        "import": ["./motion/brand.nudg.json"],
        "targets": ["heart"],
        "values": {"heart.scale": 1, "heart.y": 0},
        "animate": {"heart.scale": "snappy", "heart.y": "snappy"},
        "initial": "idle",
        "states": {
            "idle": {"when": {"heart.tap": "liked"}},
            "liked": {"set": {"heart.y": -4}, "enter": {"heart.scale": "pop"}, "when": {"heart.tap": "idle"}},
        },
    }
    scale, y = Prop(1), Prop(0)
    steps = [{"t": 0, "expect": {"state": ["idle"], "values": {"heart.scale": 1, "heart.y": 0}}}]
    steps.append({"t": 0.1, "send": "heart.tap"})
    y.retarget(-4, spring(0.3, 0.15), 0.1)
    scale.kick(6, spring(0.4, 0.5), 0.1)
    for t in (0.12, 0.15, 0.2, 0.3, 0.5, 0.9):
        steps.append({"t": t, "expect": {"state": ["liked"], "values": {"heart.scale": scale.value(t), "heart.y": y.value(t)}}})
    steps.append({"t": 1.0, "send": "heart.tap"})
    # heart.scale's target is unchanged, so its kick keeps playing.
    y.retarget(0, spring(0.3, 0.15), 1.0)
    for t in (1.05, 1.2):
        steps.append({"t": t, "expect": {"state": ["idle"], "values": {"heart.scale": scale.value(t), "heart.y": y.value(t)}}})
    write("kick-pop", {
        "conformance": "0.1",
        "name": "Kick: entering a state adds velocity without changing the target; imported named motions",
        "doc": doc,
        "files": {"motion/brand.nudg.json": library},
        "steps": steps,
    })


# --- v0.8: entry keyframes --------------------------------------------------

def keyframes_at(start, target, frames, duration, t0, t):
    """Linear entry keyframes: current value at 0, state target at 1."""
    u = (t - t0) / duration
    if u >= 1:
        return float(target), 0.0
    points = [(0.0, float(start))] + [(float(at), float(value)) for at, value in frames] + [(1.0, float(target))]
    for (a0, v0), (a1, v1) in zip(points, points[1:]):
        if u <= a1:
            p = (u - a0) / (a1 - a0)
            return v0 + (v1 - v0) * p, (v1 - v0) / ((a1 - a0) * duration)
    return float(target), 0.0


def keyframe_cases():
    frames = [(0.2, -10), (0.45, 8), (0.7, -5)]
    doc = {
        "nudg": "0.8",
        "targets": ["field"],
        "values": {"field.x": 0},
        "animate": {"field.x": spring_json(0.3, 0)},
        "initial": "idle",
        "when": {"host.invalid": "invalid", "host.valid": "idle"},
        "states": {
            "idle": {},
            "invalid": {
                "enter": {
                    "field.x": {
                        "keyframes": [{"at": at, "value": value} for at, value in frames],
                        "duration": 0.4,
                        "ease": "linear",
                    }
                },
                "when": {"host.invalid": "invalid"},
            },
        },
    }

    steps = [{"t": 0.1, "send": "host.invalid"}]
    for t in (0.12, 0.17, 0.24):
        value, _ = keyframes_at(0, 0, frames, 0.4, 0.1, t)
        steps.append({"t": t, "expect": {"state": ["invalid"], "values": {"field.x": round(value, 9)}}})

    # Re-enter while the first sequence is running: position is continuous and the
    # authored sequence restarts from that exact current value.
    restart = 0.25
    start, _ = keyframes_at(0, 0, frames, 0.4, 0.1, restart)
    steps.append({"t": restart, "send": "host.invalid"})
    for t in (0.27, 0.34):
        value, _ = keyframes_at(start, 0, frames, 0.4, restart, t)
        steps.append({"t": t, "expect": {"state": ["invalid"], "values": {"field.x": round(value, 9)}}})

    # Leaving hands the keyframe's current velocity to the ordinary spring.
    leave = 0.38
    pos, vel = keyframes_at(start, 0, frames, 0.4, restart, leave)
    steps.append({"t": leave, "send": "host.valid"})
    x = Prop(0)
    x.handoff(pos, vel, 0, spring(0.3, 0), leave)
    for t in (0.4, 0.5, 0.8):
        steps.append({"t": t, "expect": {"state": ["idle"], "values": {"field.x": x.value(t)}}})

    write("keyframes-enter", {
        "conformance": "0.8",
        "name": "Keyframes: entry starts from the current value, re-entry restarts, interruption hands velocity to the next spring",
        "doc": doc,
        "steps": steps,
    })

    write("keyframes-reduced", {
        "conformance": "0.8",
        "name": "Keyframes: reduced motion skips transient entry frames and keeps the state target",
        "doc": doc,
        "reducedMotion": True,
        "steps": [
            {"t": 0.1, "send": "host.invalid"},
            {"t": 0.2, "expect": {"state": ["invalid"], "values": {"field.x": 0}}},
            {"t": 0.6, "expect": {"state": ["invalid"], "values": {"field.x": 0}}},
        ],
    })


def validation_v08_cases():
    def doc():
        return {
            "nudg": "0.8",
            "targets": ["field"],
            "values": {"field.x": 0},
            "initial": "idle",
            "states": {
                "idle": {"when": {"host.invalid": "invalid"}},
                "invalid": {"enter": {"field.x": {"keyframes": [{"at": 0.5, "value": 8}], "duration": 0.3}}},
            },
        }

    out = []
    d = doc(); d["nudg"] = "0.7"
    out.append(("needs-version", d, [("needs-version", "/states/invalid/enter/field.x/keyframes")]))
    d = doc(); d["states"]["invalid"]["enter"]["field.x"]["keyframes"] = []
    out.append(("empty", d, [("invalid-keyframes", "/states/invalid/enter/field.x/keyframes")]))
    d = doc(); d["states"]["invalid"]["enter"]["field.x"]["keyframes"][0]["at"] = 1
    out.append(("endpoint", d, [("invalid-keyframe-time", "/states/invalid/enter/field.x/keyframes/0/at")]))
    d = doc(); d["states"]["invalid"]["enter"]["field.x"]["keyframes"] = [{"at": 0.7, "value": 8}, {"at": 0.4, "value": -4}]
    out.append(("unordered", d, [("invalid-keyframe-time", "/states/invalid/enter/field.x/keyframes/1/at")]))
    d = doc(); del d["states"]["invalid"]["enter"]["field.x"]["keyframes"][0]["value"]
    out.append(("missing-value", d, [("invalid-keyframes", "/states/invalid/enter/field.x/keyframes/0/value")]))
    d = doc(); d["states"]["invalid"]["enter"]["field.x"]["keyframes"][0]["value"] = "far"
    out.append(("bad-value", d, [("invalid-value", "/states/invalid/enter/field.x/keyframes/0/value")]))
    d = doc(); d["states"]["invalid"]["enter"]["field.x"]["duration"] = 0
    out.append(("duration", d, [("invalid-value", "/states/invalid/enter/field.x/duration")]))
    d = doc(); d["states"]["invalid"]["enter"]["field.x"]["kick"] = 20; d["states"]["invalid"]["enter"]["field.x"]["spring"] = {"duration": 0.3}
    out.append(("mixed-effect", d, [("enter-effect-conflict", "/states/invalid/enter/field.x")]))
    write("validation-0.8", {
        "conformance": "0.8",
        "name": "Validator (0.8): entry keyframes",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


# --- v0.9: measured follow/map endpoints -----------------------------------

MEASURED_ENDPOINTS = {
    "nudg": "0.9",
    "targets": ["row", "content", "action"],
    "values": {
        "content.x": 0,
        "action.opacity": {
            "map": "content.x",
            "from": [0, {"measure": "action.width", "times": -1}],
            "to": [0, 1],
        },
    },
    "initial": "closed",
    "states": {
        "closed": {"when": {"content.dragstart": "dragging"}},
        "dragging": {
            "follow": {
                "content.x": {
                    "input": "content.drag.x",
                    "range": [{"measure": "action.width", "times": -1}, 0],
                    "overdrag": 0.25,
                }
            },
            "when": {"content.dragend": "closed"},
        },
    },
}


def measured_endpoint_cases():
    steps = [
        {"t": 0, "expect": {"state": ["closed"], "values": {"content.x": 0, "action.opacity": 0}}},
        {"t": 0.1, "send": "content.dragstart"},
        {"t": 0.1, "input": "content.drag.x", "value": -120},
        # Before layout arrives, the follow is unconstrained and the map holds its base.
        {"t": 0.1, "expect": {"state": ["dragging"], "values": {"content.x": -120, "action.opacity": 0}}},
        # The first report activates both measured endpoints immediately.
        {"t": 0.2, "input": "action.layout.width", "value": 80},
        {"t": 0.2, "expect": {"values": {"content.x": -90, "action.opacity": 1}}},
        {"t": 0.3, "input": "content.drag.x", "value": -40},
        {"t": 0.3, "expect": {"values": {"content.x": -40, "action.opacity": 0.5}}},
        # Relayout changes the range and map domain without restarting the follow.
        {"t": 0.4, "input": "action.layout.width", "value": 100},
        {"t": 0.4, "expect": {"values": {"content.x": -40, "action.opacity": 0.4}}},
        {"t": 0.5, "input": "content.drag.x", "value": -140},
        {"t": 0.5, "expect": {"values": {"content.x": -110, "action.opacity": 1}}},
    ]
    write("measured-endpoints", {
        "conformance": "0.9",
        "name": "Measured endpoints: follow.range and map.from activate on first layout and track relayout",
        "doc": MEASURED_ENDPOINTS,
        "steps": steps,
    })


def validation_v09_cases():
    def doc():
        return json.loads(json.dumps(MEASURED_ENDPOINTS))

    out = []
    d = doc(); d["nudg"] = "0.8"
    out.append(("needs-version", d, [
        ("needs-version", "/values/action.opacity/from/1"),
        ("needs-version", "/states/dragging/follow/content.x/range/0"),
    ]))
    d = doc(); d["values"]["action.opacity"]["from"][1] = "wide"
    out.append(("invalid-map-endpoint", d, [("invalid-map", "/values/action.opacity/from/1")]))
    d = doc(); d["states"]["dragging"]["follow"]["content.x"]["range"][0] = {"measure": "action.y"}
    out.append(("follow-axis-mismatch", d, [("invalid-measure", "/states/dragging/follow/content.x/range/0/measure")]))
    d = doc(); d["values"]["action.opacity"]["from"][1] = {"measure": "missing.width"}
    out.append(("unknown-target", d, [("unknown-target", "/values/action.opacity/from/1/measure")]))
    d = doc(); d["values"]["action.opacity"]["map"] = "host.progress"; d["values"]["action.opacity"]["from"][1] = {"measure": "action.x"}
    out.append(("input-position", d, [("invalid-measure", "/values/action.opacity/from/1/measure")]))
    write("validation-0.9", {
        "conformance": "0.9",
        "name": "Validator (0.9): measured follow and map endpoints",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


def machine_cases():
    doc = {
        "nudg": "0.1",
        "targets": ["knob", "track"],
        "values": {"knob.x": 0, "knob.scale": 1},
        "animate": {"knob.scale": spring_json(0.2, 0)},
        "regions": {
            "checked": {
                "initial": "off",
                "states": {
                    "off": {"when": {"track.tap": "on"}},
                    "on": {
                        "set": {"knob.x": 20},
                        "when": {"track.tap": {"to": "off", "animate": {"knob.x": spring_json(0.3, 0)}}},
                    },
                },
            },
            "press": {
                "initial": "up",
                "states": {
                    "up": {"when": {"track.down": "down"}},
                    "down": {"set": {"knob.scale": 0.9}, "when": {"track.up": "up", "track.cancel": "up"}},
                },
            },
        },
    }
    x, scale = Prop(0), Prop(1)
    steps = [{"t": 0, "expect": {"state": ["checked/off", "press/up"]}}]
    steps.append({"t": 0.0, "send": "track.down"})
    scale.retarget(0.9, spring(0.2, 0), 0.0)
    steps.append({"t": 0.05, "expect": {"state": ["checked/off", "press/down"], "values": {"knob.scale": scale.value(0.05), "knob.x": 0}}})
    steps.append({"t": 0.08, "send": "track.up"})
    scale.retarget(1, spring(0.2, 0), 0.08)
    steps.append({"t": 0.08, "send": "track.tap"})
    x.retarget(20, None, 0.08)  # knob.x has no animate entry: it jumps
    steps.append({"t": 0.1, "expect": {"state": ["checked/on", "press/up"], "values": {"knob.scale": scale.value(0.1), "knob.x": 20}}})
    steps.append({"t": 0.2, "send": "track.tap"})
    x.retarget(0, spring(0.3, 0), 0.2)
    for t in (0.25, 0.35):
        steps.append({"t": t, "expect": {"state": ["checked/off", "press/up"], "values": {"knob.scale": scale.value(t), "knob.x": x.value(t)}}})
    steps.append({"t": 0.4, "send": "track.cancel", "handled": False})
    write("parallel-regions", {
        "conformance": "0.1",
        "name": "Machine: parallel regions, instant properties, per-transition animate, unhandled events",
        "doc": doc,
        "steps": steps,
    })

    doc = {
        "nudg": "0.1",
        "targets": ["panel"],
        "values": {"panel.opacity": 0, "panel.y": 0},
        "initial": "closed",
        "states": {
            "closed": {"when": {"panel.tap": "open"}},
            "open": {
                "set": {"panel.opacity": 1, "panel.y": 10},
                "enter": {"panel.y": {"kick": 50, "spring": {"duration": 0.3, "bounce": 0.3}}},
                "when": {"panel.tap": "closed"},
                "initial": "idle",
                "states": {
                    "idle": {"when": {"panel.down": "pressed"}},
                    "pressed": {"set": {"panel.y": 12}, "when": {"panel.up": "idle"}},
                },
            },
        },
    }
    y = Prop(0)
    steps = [
        {"t": 0, "expect": {"state": ["closed"], "values": {"panel.opacity": 0, "panel.y": 0}}},
        {"t": 0.1, "send": "panel.tap"},
    ]
    y.retarget(10, None, 0.1)
    y.kick(50, spring(0.3, 0.3), 0.1)
    steps.append({"t": 0.15, "expect": {"state": ["open/idle"], "values": {"panel.opacity": 1, "panel.y": y.value(0.15)}}})
    steps.append({"t": 0.2, "send": "panel.down"})
    steps.append({"t": 0.2, "expect": {"state": ["open/pressed"], "values": {"panel.y": 12}}})
    steps.append({"t": 0.3, "send": "panel.tap"})
    steps.append({"t": 0.3, "expect": {"state": ["closed"], "values": {"panel.opacity": 0, "panel.y": 0}}})
    write("nested-states", {
        "conformance": "0.1",
        "name": "Machine: nested states override their parent; a kick on an instant property; leaving exits children",
        "doc": doc,
        "steps": steps,
    })


def tween_cases():
    doc = {
        "nudg": "0.1",
        "targets": ["a", "b"],
        "values": {"a.opacity": 0, "b.x": 0},
        "animate": {
            "a.opacity": {"tween": {"duration": "200ms", "ease": "linear"}},
            "b.x": {"tween": {"duration": 0.4, "ease": [0.2, 0.8, 0.4, 1.2]}},
        },
        "initial": "hidden",
        "states": {
            "hidden": {"when": {"a.tap": "shown"}},
            "shown": {"set": {"a.opacity": 1, "b.x": 100}, "when": {"a.tap": "hidden"}},
        },
    }
    a, b = Prop(0), Prop(0)
    steps = [{"t": 0, "send": "a.tap"}]
    a.retarget(1, tween(0.2, "linear"), 0)
    b.retarget(100, tween(0.4, [0.2, 0.8, 0.4, 1.2]), 0)
    for t in (0.05, 0.1, 0.2, 0.3):
        steps.append({"t": t, "expect": {"values": {"a.opacity": a.value(t), "b.x": b.value(t)}}})
    steps.append({"t": 0.3, "send": "a.tap"})
    a.retarget(0, tween(0.2, "linear"), 0.3)
    b.retarget(0, tween(0.4, [0.2, 0.8, 0.4, 1.2]), 0.3)
    for t in (0.35, 0.5, 0.8):
        steps.append({"t": t, "expect": {"values": {"a.opacity": a.value(t), "b.x": b.value(t)}}})
    write("tween", {
        "conformance": "0.1",
        "name": "Tween: linear and cubic Bézier (with overshoot); a retarget restarts from the current value",
        "doc": doc,
        "steps": steps,
    })


def validation_cases():
    cases = [
        ("unknown-key", {"states": {"off": {"sett": {}}}}, [("unknown-key", "/states/off/sett")]),
        ("unknown-property", {"values": {"knob.translateX": 0}}, [("unknown-property", "/values/knob.translateX")]),
        ("unknown-event", {"states": {"off": {"when": {"track.click": "off"}}}}, [("unknown-event", "/states/off/when/track.click")]),
        ("unknown-state", {"states": {"off": {"when": {"track.tap": "onn"}}}}, [("unknown-state", "/states/off/when/track.tap")]),
        ("missing-base-value", {"states": {"off": {"set": {"knob.y": 3}}}}, [("missing-base-value", "/states/off/set/knob.y")]),
        ("spring-mixed-forms", {"animate": {"knob.x": {"spring": {"duration": 0.3, "dampingRatio": 0.5}}}}, [("spring-mixed-forms", "/animate/knob.x/spring")]),
        ("kick-outside-enter", {"animate": {"knob.x": {"kick": 5, "spring": {"duration": 0.3}}}}, [("kick-outside-enter", "/animate/knob.x")]),
        ("enter-without-kick", {"states": {"off": {"enter": {"knob.x": {"spring": {"duration": 0.3}}}}}}, [("enter-without-kick", "/states/off/enter/knob.x")]),
        ("unknown-motion", {"animate": {"knob.x": "snapy"}}, [("unknown-motion", "/animate/knob.x")]),
        ("unsupported-version", {"nudg": 0.1}, [("unsupported-version", "/nudg")]),
    ]
    base = {
        "nudg": "0.1",
        "targets": ["knob", "track"],
        "values": {"knob.x": 0},
        "initial": "off",
        "states": {"off": {"when": {"track.tap": "off"}}},
    }
    out = []
    for name, patch, expected in cases:
        doc = json.loads(json.dumps(base))
        for key, value in patch.items():
            if isinstance(value, dict) and isinstance(doc.get(key), dict) and key != "states":
                doc[key].update(value)
            elif key == "states":
                for state, body in value.items():
                    doc["states"][state].update(body)
            else:
                doc[key] = value
        out.append({"name": name, "doc": doc, "errors": [{"code": c, "path": p} for c, p in expected]})

    region_doc = {
        "nudg": "0.1",
        "targets": ["knob"],
        "values": {"knob.x": 0},
        "regions": {
            "a": {"initial": "s", "states": {"s": {"set": {"knob.x": 1}}}},
            "b": {"initial": "s", "states": {"s": {"set": {"knob.x": 2}}}},
        },
    }
    out.append({"name": "region-conflict", "doc": region_doc, "errors": [{"code": "region-conflict", "path": "/regions/b"}]})
    write("validation", {
        "conformance": "0.1",
        "name": "Validator: each document produces exactly these errors (code and JSON pointer)",
        "documents": out,
    })


# --- v0.2: drag, follow, nearest, map ----------------------------------------

WINDOW = 0.1


def ls_velocity(samples, t):
    """Least-squares slope of (time, value) samples in [t - 0.1, t]; 0 with fewer than two."""
    pts = [(ti, vi) for ti, vi in samples if t - WINDOW - 1e-9 <= ti <= t + 1e-9]
    if len(pts) < 2:
        return 0.0
    mt = sum(p[0] for p in pts) / len(pts)
    mv = sum(p[1] for p in pts) / len(pts)
    den = sum((p[0] - mt) ** 2 for p in pts)
    return 0.0 if den == 0 else sum((p[0] - mt) * (p[1] - mv) for p in pts) / den


def constrain(raw, lo, hi, overdrag):
    if raw < lo:
        return lo - (lo - raw) * overdrag, overdrag
    if raw > hi:
        return hi + (raw - hi) * overdrag, overdrag
    return raw, 1.0


def lerp_map(x, xs, ys):
    """Piecewise-linear map, holding the end values outside."""
    pts = sorted(zip(xs, ys))
    norm = lambda y: y.lower() if isinstance(y, str) else y
    if x <= pts[0][0]:
        return norm(pts[0][1])
    if x >= pts[-1][0]:
        return norm(pts[-1][1])
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= x <= x1:
            u = (x - x0) / (x1 - x0)
            if isinstance(y0, str):
                a, b = hex_to_oklab(y0), hex_to_oklab(y1)
                return oklab_to_hex([p + (q - p) * u for p, q in zip(a, b)])
            return y0 + (y1 - y0) * u


DRAG_TOGGLE = {
    "nudg": "0.2",
    "targets": ["knob", "track"],
    "values": {
        "knob.x": 0,
        "track.color": {"map": "knob.x", "from": [0, 20], "to": ["#D1D5DB", "#4ADE80"]},
    },
    "animate": {"knob.x": spring_json(0.35, 0.25)},
    "initial": "off",
    "states": {
        "off": {"when": {"track.tap": "on", "track.dragstart": "dragging"}},
        "on": {"set": {"knob.x": 20}, "when": {"track.tap": "off", "track.dragstart": "dragging"}},
        "dragging": {
            "follow": {"knob.x": {"input": "track.drag.x", "range": [0, 20], "overdrag": 0.3}},
            "when": {"track.dragend": {"nearest": ["off", "on"], "by": "knob.x"}},
        },
    },
}
COLOR_MAP = ([0, 20], ["#D1D5DB", "#4ADE80"])


def drag_case(name, title, samples, release, follow_range=(0, 20), overdrag=0.3):
    """Drag from `off` (knob at 0) starting at 0.1 s; `samples` are (t, drag.x)."""
    s = spring(0.35, 0.25)
    steps = [{"t": 0, "expect": {"state": ["off"], "values": {"knob.x": 0, "track.color": "#d1d5db"}}}]
    steps.append({"t": 0.1, "send": "track.dragstart"})
    history = [(0.1, 0.0)]  # dragstart resets the input to 0

    def followed(t):
        raw = 0 + max((h for h in history if h[0] <= t + 1e-12), key=lambda h: h[0])[1]
        return constrain(raw, *follow_range, overdrag)

    probes = sorted({round(t + 0.01, 6) for t, _ in samples[::2]} | {release})
    queue = sorted([(t, "input", v) for t, v in samples] + [(t, "probe", None) for t in probes if t < release])
    for t, kind, v in queue:
        if kind == "input":
            history.append((t, v))
            steps.append({"t": t, "input": "track.drag.x", "value": v})
        else:
            x, _ = followed(t)
            steps.append({"t": t, "expect": {"state": ["dragging"], "values": {"knob.x": round(x, 9), "track.color": lerp_map(x, *COLOR_MAP)}}})

    x, factor = followed(release)
    v = ls_velocity(history, release) * factor
    projected = x + v * 0.5
    target_state = "off" if abs(projected - 0) <= abs(projected - 20) else "on"
    target = 0 if target_state == "off" else 20
    steps.append({"t": release, "send": "track.dragend"})
    knob = Prop(0)
    knob.handoff(x, v, target, s, release)
    for dt in (0.0, 0.04, 0.1, 0.2, 0.4):
        t = round(release + dt, 6)
        kx = knob.value(t)
        steps.append({"t": t, "expect": {"state": [target_state], "values": {"knob.x": kx, "track.color": lerp_map(kx, *COLOR_MAP)}}})
    write(name, {"conformance": "0.2", "name": title, "doc": DRAG_TOGGLE, "steps": steps})


def drag_cases():
    # Slow, then a quick flick, released at 8: short of the midpoint (10), but heading
    # far past it. Position alone would go back off; the projection lands on. The slow
    # start sits partly outside the 0.1 s velocity window, so the window size matters.
    flick = [(round(0.1 + 0.02 * i, 6), round(5 * 0.02 * i, 6)) for i in range(1, 13)]
    flick += [(0.36, 3.2), (0.38, 5.6), (0.4, 8.0)]
    drag_case("drag-flick", "Drag: a flick released short of the midpoint projects past it and springs on with the finger's velocity", flick, 0.41)
    # Past the top of the range with overdrag, then held still: no velocity, settles on from 23.
    over = [(round(0.1 + 0.02 * i, 6), round(150 * 0.02 * i, 6)) for i in range(1, 11)]
    drag_case("drag-overdrag", "Drag: past the range the value moves at the overdrag ratio; a held release has no velocity", over, 0.5)
    # Below the range and released while still moving: the handoff velocity is scaled by overdrag too.
    below = [(round(0.1 + 0.02 * i, 6), round(-50 * 0.02 * i, 6)) for i in range(1, 11)]
    drag_case("drag-overdrag-below", "Drag: below the range, released while moving; the spring starts with the input's velocity times overdrag", below, 0.31)
    # Held exactly at the midpoint: a tie goes to the first listed state.
    tie = [(round(0.1 + 0.02 * i, 6), round(50 * 0.02 * i, 6)) for i in range(1, 11)]
    drag_case("drag-tie", "Drag: released exactly halfway with no velocity, a tie goes to the first listed state", tie, 0.5)
    # A slow drag to 8 and a pause: nearest by position alone goes back off.
    slow = [(round(0.1 + 0.02 * i, 6), round(40 * 0.02 * i, 6)) for i in range(1, 11)]
    drag_case("drag-release-slow", "Drag: released after a pause, nearest uses position only and springs back off", slow, 0.45)


def tabs_cases():
    doc = {
        "nudg": "0.2",
        "targets": ["tab1", "tab2", "tab3", "indicator"],
        "values": {
            "indicator.x": 0,
            "indicator.opacity": {"map": "indicator.x", "from": [0, 50, 100], "to": [1, 0.5, 1]},
        },
        "animate": {"indicator.x": {"tween": {"duration": 0.2, "ease": "linear"}}},
        "initial": "first",
        "when": {"tab1.tap": "first", "tab2.tap": "second", "tab3.tap": "third", "host.reset": "first"},
        "states": {
            "first": {},
            "second": {"set": {"indicator.x": 50}},
            "third": {"set": {"indicator.x": 100}, "when": {"tab3.tap": "first"}},
        },
    }
    xs, ys = [0, 50, 100], [1, 0.5, 1]
    x = Prop(100)
    steps = [{"t": 0, "expect": {"state": ["third"], "values": {"indicator.x": 100, "indicator.opacity": 1}}}]
    # Inside `third`, its own transition wins over the machine's.
    steps.append({"t": 0.1, "send": "tab3.tap"})
    x.retarget(0, tween(0.2, "linear"), 0.1)
    for t in (0.15, 0.2):
        v = x.value(t)
        steps.append({"t": t, "expect": {"state": ["first"], "values": {"indicator.x": v, "indicator.opacity": round(lerp_map(v, xs, ys), 9)}}})
    steps.append({"t": 0.2, "send": "tab2.tap"})
    x.retarget(50, tween(0.2, "linear"), 0.2)
    for t in (0.3, 0.4):
        v = x.value(t)
        steps.append({"t": t, "expect": {"state": ["second"], "values": {"indicator.x": v, "indicator.opacity": round(lerp_map(v, xs, ys), 9)}}})
    steps.append({"t": 0.5, "send": "host.reset"})
    x.retarget(0, tween(0.2, "linear"), 0.5)
    steps.append({"t": 0.6, "expect": {"state": ["first"], "values": {"indicator.x": x.value(0.6)}}})
    steps.append({"t": 0.7, "send": "tab1.hoverstart", "handled": False})
    write("any-state-transitions", {
        "conformance": "0.2",
        "name": "Machine: transitions from any state, a state's own transition first, host events, a starting state, multi-point map",
        "doc": doc,
        "start": ["third"],
        "steps": steps,
    })


def validation_v02_cases():
    def doc(version="0.2", **patch):
        d = json.loads(json.dumps(DRAG_TOGGLE))
        d["nudg"] = version
        for k, v in patch.items():
            d[k] = v
        return d

    out = []
    d = doc("0.1")
    d["values"]["track.color"] = "#D1D5DB"
    out.append(("needs-version", d, [
        ("needs-version", "/states/off/when/track.dragstart"),
        ("needs-version", "/states/on/when/track.dragstart"),
        ("needs-version", "/states/dragging/follow"),
        ("needs-version", "/states/dragging/when/track.dragend"),
    ]))
    d = doc()
    d["states"]["dragging"]["set"] = {"knob.x": 5}
    out.append(("follow-conflict", d, [("follow-conflict", "/states/dragging/follow/knob.x")]))
    d = doc()
    d["states"]["dragging"]["follow"] = {"knob.x": "track.drag.z"}
    out.append(("unknown-input", d, [("unknown-input", "/states/dragging/follow/knob.x")]))
    d = doc()
    d["states"]["dragging"]["when"]["track.dragend"] = {"nearest": ["off", "onn"], "by": "knob.x"}
    out.append(("nearest-unknown-state", d, [("unknown-state", "/states/dragging/when/track.dragend/nearest/1")]))
    d = doc()
    d["states"]["dragging"]["when"]["track.dragend"] = {"nearest": ["off", "on"], "by": "track.color"}
    out.append(("nearest-by", d, [("invalid-by", "/states/dragging/when/track.dragend/by")]))
    d = doc()
    d["targets"].append("dot")
    d["values"]["dot.opacity"] = {"map": "track.color", "from": [0, 1], "to": [0, 1]}
    out.append(("map-source", d, [("invalid-map-source", "/values/dot.opacity/map")]))
    d = doc()
    d["states"]["on"]["set"]["track.color"] = "#000000"
    out.append(("mapped-property", d, [("mapped-property", "/states/on/set/track.color")]))
    d = doc()
    d["values"]["track.color"] = {"map": "knob.x", "from": [0, 0], "to": ["#D1D5DB", "#4ADE80"]}
    out.append(("map-points", d, [("invalid-map", "/values/track.color/from")]))
    d = doc()
    d["targets"] = ["knob", "track", "host"]
    out.append(("reserved-name", d, [("reserved-name", "/targets/2")]))
    write("validation-0.2", {
        "conformance": "0.2",
        "name": "Validator (0.2): each document produces exactly these errors (code and JSON pointer)",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


# --- v0.3: timers, keyboard, step/commit, bounds, reduced motion ---------------


def timer_cases():
    doc = {
        "nudg": "0.3",
        "targets": ["toast"],
        "values": {"toast.y": 12, "toast.opacity": 0},
        "animate": {"toast.y": spring_json(0.4, 0.2), "toast.opacity": {"tween": {"duration": 0.2, "ease": "linear"}}},
        "initial": "hidden",
        "when": {"host.show": "shown", "host.hide": "hidden"},
        "states": {
            "hidden": {},
            "shown": {"set": {"toast.y": 0, "toast.opacity": 1}, "when": {"after:500ms": "hidden", "toast.tap": "hidden"}},
        },
    }
    # Shown at 0.1, so the timer fires at exactly 0.6 even though the host only looks at 0.65.
    y, op = Prop(12), Prop(0)
    steps = [{"t": 0.1, "send": "host.show"}]
    y.retarget(0, spring(0.4, 0.2), 0.1)
    op.retarget(1, tween(0.2, "linear"), 0.1)
    steps.append({"t": 0.55, "expect": {"state": ["shown"], "values": {"toast.y": y.value(0.55), "toast.opacity": op.value(0.55)}}})
    y.retarget(12, spring(0.4, 0.2), 0.6)
    op.retarget(0, tween(0.2, "linear"), 0.6)
    for t in (0.65, 0.8, 1.2):
        steps.append({"t": t, "expect": {"state": ["hidden"], "values": {"toast.y": y.value(t), "toast.opacity": op.value(t)}}})
    write("timer-fires", {
        "conformance": "0.3",
        "name": "Timer: after:500ms fires at exactly 0.6 s, even when the host only asks for a later time; values move from the due time",
        "doc": doc,
        "steps": steps,
    })

    # Re-entering the state (shown -> shown) restarts the timer: 0.1 + 0.3 -> fires at 0.8, not 0.6.
    y, op = Prop(12), Prop(0)
    steps = [{"t": 0.1, "send": "host.show"}]
    y.retarget(0, spring(0.4, 0.2), 0.1)
    op.retarget(1, tween(0.2, "linear"), 0.1)
    steps.append({"t": 0.3, "send": "host.show"})
    steps.append({"t": 0.7, "expect": {"state": ["shown"], "values": {"toast.y": y.value(0.7), "toast.opacity": op.value(0.7)}}})
    y.retarget(12, spring(0.4, 0.2), 0.8)
    op.retarget(0, tween(0.2, "linear"), 0.8)
    steps.append({"t": 0.9, "expect": {"state": ["hidden"], "values": {"toast.y": y.value(0.9), "toast.opacity": op.value(0.9)}}})
    write("timer-restart", {
        "conformance": "0.3",
        "name": "Timer: a transition to the same state restarts it",
        "doc": doc,
        "steps": steps,
    })

    # Leaving the state cancels the timer; a timer and an event due at the same time: the timer first.
    y, op = Prop(12), Prop(0)
    steps = [{"t": 0.1, "send": "host.show"}, {"t": 0.3, "send": "toast.tap"}]
    y.retarget(0, spring(0.4, 0.2), 0.1)
    op.retarget(1, tween(0.2, "linear"), 0.1)
    y.retarget(12, spring(0.4, 0.2), 0.3)
    op.retarget(0, tween(0.2, "linear"), 0.3)
    steps.append({"t": 0.7, "expect": {"state": ["hidden"], "values": {"toast.y": y.value(0.7)}}})
    steps.append({"t": 1.0, "send": "host.show"})
    y.retarget(0, spring(0.4, 0.2), 1.0)
    op.retarget(1, tween(0.2, "linear"), 1.0)
    # At 1.5 the timer (due 1.5) hides it, then host.show at 1.5 shows it again from where it is.
    y.retarget(12, spring(0.4, 0.2), 1.5)
    op.retarget(0, tween(0.2, "linear"), 1.5)
    y.retarget(0, spring(0.4, 0.2), 1.5)
    op.retarget(1, tween(0.2, "linear"), 1.5)
    steps.append({"t": 1.5, "send": "host.show"})
    steps.append({"t": 1.6, "expect": {"state": ["shown"], "values": {"toast.y": y.value(1.6), "toast.opacity": op.value(1.6)}}})
    steps.append({"t": 2.1, "expect": {"state": ["hidden"]}})
    write("timer-cancel-and-order", {
        "conformance": "0.3",
        "name": "Timer: leaving the state cancels it; a timer due when an event arrives fires first, then the event",
        "doc": doc,
        "steps": steps,
    })


SLIDER = {
    "nudg": "0.3",
    "targets": ["thumb"],
    "values": {"thumb.x": {"base": 0, "min": 0, "max": 100}},
    "animate": {"thumb.x": spring_json(0.3, 0)},
    "initial": "idle",
    "states": {
        "idle": {
            "when": {
                "thumb.key.arrowright": {"step": {"thumb.x": 10}},
                "thumb.key.arrowleft": {"step": {"thumb.x": -10}},
                "thumb.key.end": {"step": {"thumb.x": 1000}},
                "thumb.dragstart": "dragging",
            }
        },
        "dragging": {
            "follow": {"thumb.x": "thumb.drag.x"},
            "when": {"thumb.dragend": {"to": "idle", "commit": ["thumb.x"]}},
        },
    },
}


def step_commit_cases():
    s = spring(0.3, 0)
    # Keys step the base; a held key (repeats) keeps stepping; end clamps to max; left from max steps down.
    x = Prop(0)
    steps = [{"t": 0.1, "send": "thumb.key.arrowright"}]
    x.retarget(10, s, 0.1)
    steps.append({"t": 0.2, "expect": {"state": ["idle"], "values": {"thumb.x": x.value(0.2)}}})
    steps.append({"t": 0.2, "send": "thumb.key.arrowright"})
    x.retarget(20, s, 0.2)
    steps.append({"t": 0.25, "send": "thumb.key.arrowright"})
    x.retarget(30, s, 0.25)
    steps.append({"t": 0.4, "expect": {"values": {"thumb.x": x.value(0.4)}}})
    steps.append({"t": 1.0, "send": "thumb.key.end"})
    x.retarget(100, s, 1.0)
    steps.append({"t": 1.3, "expect": {"values": {"thumb.x": x.value(1.3)}}})
    steps.append({"t": 2.0, "send": "thumb.key.arrowleft"})
    x.retarget(90, s, 2.0)
    steps.append({"t": 2.2, "expect": {"values": {"thumb.x": x.value(2.2)}}})
    steps.append({"t": 2.2, "send": "thumb.key.space", "handled": False})
    write("step-keys", {
        "conformance": "0.3",
        "name": "step: keys add to the base value, clamped to max; unhandled keys are reported",
        "doc": SLIDER,
        "steps": steps,
    })

    # Drag to 37 (follow bounded by min/max), release: commit keeps it there, at rest, with no motion.
    x = Prop(0)
    steps = [{"t": 0.1, "send": "thumb.dragstart"}]
    history = [(0.1, 0.0)]
    for i in range(1, 6):
        t = round(0.1 + 0.05 * i, 6)
        v = round(37 * i / 5, 6)
        history.append((t, v))
        steps.append({"t": t, "input": "thumb.drag.x", "value": v})
    steps.append({"t": 0.4, "expect": {"state": ["dragging"], "values": {"thumb.x": 37.0}}})
    # Past max: clamped by the property's bounds (the follow's default range, hard stop).
    steps.append({"t": 0.5, "input": "thumb.drag.x", "value": 130})
    steps.append({"t": 0.5, "expect": {"values": {"thumb.x": 100.0}}})
    steps.append({"t": 0.6, "input": "thumb.drag.x", "value": 37})
    steps.append({"t": 0.8, "send": "thumb.dragend"})
    for t in (0.8, 0.9, 1.5):
        steps.append({"t": t, "expect": {"state": ["idle"], "values": {"thumb.x": 37.0}}})
    # Then a key steps from the committed base.
    steps.append({"t": 1.5, "send": "thumb.key.arrowright"})
    x.handoff(37.0, 0.0, 47, s, 1.5)
    steps.append({"t": 1.6, "expect": {"values": {"thumb.x": x.value(1.6)}}})
    write("commit-drag", {
        "conformance": "0.3",
        "name": "commit: a released drag keeps its value as the new base, with no motion; bounds limit the follow",
        "doc": SLIDER,
        "steps": steps,
    })


def commit_moving_case():
    # Released while still moving: the value stays put (no velocity carried over), even past the bounds.
    steps = [{"t": 0.1, "send": "thumb.dragstart"}]
    for i in range(1, 6):
        steps.append({"t": round(0.1 + 0.04 * i, 6), "input": "thumb.drag.x", "value": round(6 * i, 6)})
    steps.append({"t": 0.3, "send": "thumb.dragend"})
    for t in (0.3, 0.35, 0.5, 1.0):
        steps.append({"t": t, "expect": {"state": ["idle"], "values": {"thumb.x": 30.0}}})
    write("commit-moving", {
        "conformance": "0.3",
        "name": "commit: a value released while moving stays exactly where it was, with no velocity carried over",
        "doc": SLIDER,
        "steps": steps,
    })


def reduced_motion_cases():
    # With reducedMotion, springs and tweens become 0.15 s linear tweens and kicks are ignored.
    doc = {
        "nudg": "0.3",
        "targets": ["knob", "heart"],
        "values": {"knob.x": 0, "heart.scale": 1},
        "animate": {"knob.x": spring_json(0.35, 0.25)},
        "initial": "off",
        "states": {
            "off": {"when": {"knob.tap": "on"}},
            "on": {"set": {"knob.x": 20}, "enter": {"heart.scale": {"kick": 6, "spring": {"duration": 0.4, "bounce": 0.5}}}, "when": {"knob.tap": "off"}},
        },
    }
    steps = [{"t": 0.1, "send": "knob.tap"}]
    for t, v in ((0.1, 0.0), (0.175, 10.0), (0.25, 20.0), (0.5, 20.0)):
        steps.append({"t": t, "expect": {"state": ["on"], "values": {"knob.x": v, "heart.scale": 1.0}}})
    write("reduced-motion", {
        "conformance": "0.3",
        "name": "Reduced motion: every motion is a 0.15 s linear tween and kicks do nothing",
        "doc": doc,
        "reducedMotion": True,
        "steps": steps,
    })


def validation_v03_cases():
    def doc(**patch):
        d = json.loads(json.dumps(SLIDER))
        for k, v in patch.items():
            d[k] = v
        return d

    out = []
    d = doc()
    d["nudg"] = "0.2"
    out.append(("needs-version", d, [
        ("needs-version", "/values/thumb.x"),
        ("needs-version", "/states/idle/when/thumb.key.arrowright"),
        ("needs-version", "/states/idle/when/thumb.key.arrowright/step"),
        ("needs-version", "/states/idle/when/thumb.key.arrowleft"),
        ("needs-version", "/states/idle/when/thumb.key.arrowleft/step"),
        ("needs-version", "/states/idle/when/thumb.key.end"),
        ("needs-version", "/states/idle/when/thumb.key.end/step"),
        ("needs-version", "/states/dragging/when/thumb.dragend/commit"),
    ]))
    d = doc()
    d["when"] = {"after:1s": "idle"}
    out.append(("after-on-machine", d, [("after-on-machine", "/when/after:1s")]))
    d = doc()
    d["states"]["idle"]["when"]["after:soon"] = "dragging"
    out.append(("invalid-after", d, [("invalid-after", "/states/idle/when/after:soon")]))
    d = doc()
    d["states"]["idle"]["when"]["thumb.key.arrowright"] = {"step": {"thumb.y": 10}}
    out.append(("step-unknown-property", d, [("missing-base-value", "/states/idle/when/thumb.key.arrowright/step/thumb.y")]))
    d = doc()
    d["targets"].append("track")
    d["values"]["track.color"] = "#000000"
    d["states"]["idle"]["when"]["thumb.key.arrowright"] = {"step": {"track.color": 1}}
    out.append(("step-on-color", d, [("invalid-step", "/states/idle/when/thumb.key.arrowright/step/track.color")]))
    d = doc()
    d["states"]["dragging"]["when"]["thumb.dragend"] = {"to": "idle", "commit": ["thumb.z"]}
    out.append(("commit-unknown", d, [("unknown-property", "/states/dragging/when/thumb.dragend/commit/0")]))
    d = doc()
    d["states"]["idle"]["set"] = {"thumb.x": 150}
    out.append(("out-of-range", d, [("out-of-range", "/states/idle/set/thumb.x")]))
    d = doc()
    d["values"]["thumb.x"] = {"base": 50, "min": 100, "max": 0}
    out.append(("invalid-bounds", d, [("invalid-bounds", "/values/thumb.x")]))
    d = doc()
    d["values"]["thumb.x"] = {"min": 0, "max": 100}
    out.append(("missing-base", d, [("missing-base", "/values/thumb.x")]))
    d = doc()
    d["states"]["idle"]["when"]["thumb.key.Shift+A"] = "dragging"
    out.append(("invalid-key-name", d, [("invalid-event", "/states/idle/when/thumb.key.Shift+A")]))
    write("validation-0.3", {
        "conformance": "0.3",
        "name": "Validator (0.3): each document produces exactly these errors (code and JSON pointer)",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


# --- v0.4: layout as input -----------------------------------------------------


MEASURED_TABS = {
    "nudg": "0.4",
    "targets": ["seg1", "seg2", "seg3", "indicator"],
    "values": {"indicator.x": 0, "indicator.width": {"measure": "seg1.width"}},
    "animate": {
        "indicator.x": spring_json(0.3, 0.1),
        "indicator.width": spring_json(0.3, 0.1),
    },
    "initial": "first",
    "when": {"seg1.tap": "first", "seg2.tap": "second", "seg3.tap": "third"},
    "states": {
        "first": {"set": {"indicator.x": {"measure": "seg1.x"}}},
        "second": {"set": {"indicator.x": {"measure": "seg2.x"}, "indicator.width": {"measure": "seg2.width"}}},
        "third": {"set": {"indicator.x": {"measure": "seg3.x"}, "indicator.width": {"measure": "seg3.width"}}},
    },
}


def layout_cases():
    s = spring(0.3, 0.1)
    # The host's report: the indicator's own box starts at 10; segments of different widths.
    layout = [("indicator.layout.x", 10), ("seg1.layout.x", 10), ("seg1.layout.width", 60), ("seg2.layout.x", 70), ("seg2.layout.width", 90), ("seg3.layout.x", 160), ("seg3.layout.width", 50)]
    x, w = Prop(0), Prop(0)
    steps = [{"t": 0, "expect": {"state": ["first"], "values": {"indicator.x": 0, "indicator.width": 0}}}]
    # Before any report a measured value is its base; the first report places values without motion.
    for name, v in layout:
        steps.append({"t": 0, "input": name, "value": v})
    x.retarget(0, None, 0)  # seg1.x - indicator.x = 0
    w.retarget(60, None, 0)
    steps.append({"t": 0, "expect": {"values": {"indicator.x": x.value(0), "indicator.width": w.value(0)}}})
    # A tap: position aligns (seg2.x - indicator.x), size is the size.
    steps.append({"t": 0.1, "send": "seg2.tap"})
    x.retarget(60, s, 0.1)
    w.retarget(90, s, 0.1)
    for t in (0.15, 0.2, 0.3):
        steps.append({"t": t, "expect": {"state": ["second"], "values": {"indicator.x": x.value(t), "indicator.width": w.value(t)}}})
    # A relayout while moving (a font loaded): seg2 grows and shifts; the values retarget, keeping velocity.
    steps.append({"t": 0.3, "input": "seg2.layout.x", "value": 74})
    x.retarget(64, s, 0.3)
    steps.append({"t": 0.3, "input": "seg2.layout.width", "value": 96})
    w.retarget(96, s, 0.3)
    for t in (0.35, 0.45, 0.7):
        steps.append({"t": t, "expect": {"state": ["second"], "values": {"indicator.x": x.value(t), "indicator.width": w.value(t)}}})
    # A relayout of a segment the active state doesn't measure moves nothing.
    steps.append({"t": 0.7, "input": "seg3.layout.x", "value": 170})
    steps.append({"t": 0.8, "expect": {"values": {"indicator.x": x.value(0.8), "indicator.width": w.value(0.8)}}})
    write("layout-tabs", {
        "conformance": "0.4",
        "name": "Layout: measured positions align, measured sizes size, the first report places, a relayout retargets with velocity",
        "doc": MEASURED_TABS,
        "steps": steps,
    })

    # Not yet measured: a measured set falls back to the property's base value (5 here, not 0).
    unmeasured_doc = json.loads(json.dumps(MEASURED_TABS))
    unmeasured_doc["values"]["indicator.x"] = 5
    steps = [{"t": 0.1, "send": "seg3.tap"}]
    steps.append({"t": 0.2, "expect": {"state": ["third"], "values": {"indicator.x": 5, "indicator.width": 0}}})
    # The first report of seg3 now places the indicator, no motion.
    for name, v in (("indicator.layout.x", 10), ("seg3.layout.x", 160)):
        steps.append({"t": 0.3, "input": name, "value": v})
    steps.append({"t": 0.3, "expect": {"values": {"indicator.x": 150}}})
    write("layout-unmeasured", {
        "conformance": "0.4",
        "name": "Layout: before the host reports, a measured value is its base; the first report places it",
        "doc": unmeasured_doc,
        "steps": steps,
    })

    # An accordion that opens to its natural height, and follows the content when it grows.
    doc = {
        "nudg": "0.4",
        "targets": ["header", "content"],
        "values": {"content.height": 0},
        "animate": {"content.height": spring_json(0.4, 0)},
        "initial": "closed",
        "states": {
            "closed": {"when": {"header.tap": "open"}},
            "open": {"set": {"content.height": {"measure": "content.naturalHeight"}}, "when": {"header.tap": "closed"}},
        },
    }
    s = spring(0.4, 0)
    h = Prop(0)
    steps = [{"t": 0, "input": "content.layout.naturalHeight", "value": 120}]
    steps.append({"t": 0, "expect": {"state": ["closed"], "values": {"content.height": 0}}})
    steps.append({"t": 0.1, "send": "header.tap"})
    h.retarget(120, s, 0.1)
    for t in (0.2, 0.35):
        steps.append({"t": t, "expect": {"state": ["open"], "values": {"content.height": h.value(t)}}})
    steps.append({"t": 0.35, "input": "content.layout.naturalHeight", "value": 150})
    h.retarget(150, s, 0.35)
    for t in (0.45, 0.8):
        steps.append({"t": t, "expect": {"state": ["open"], "values": {"content.height": h.value(t)}}})
    steps.append({"t": 0.8, "send": "header.tap"})
    h.retarget(0, s, 0.8)
    steps.append({"t": 1.0, "expect": {"state": ["closed"], "values": {"content.height": h.value(1.0)}}})
    write("layout-accordion", {
        "conformance": "0.4",
        "name": "Layout: a natural height to open to, followed when the content grows",
        "doc": doc,
        "steps": steps,
    })


def validation_v04_cases():
    def doc():
        return json.loads(json.dumps(MEASURED_TABS))

    out = []
    d = doc()
    d["nudg"] = "0.3"
    out.append(("needs-version", d, [
        ("needs-version", "/values/indicator.width"),
        ("needs-version", "/states/first/set/indicator.x"),
        ("needs-version", "/states/second/set/indicator.x"),
        ("needs-version", "/states/second/set/indicator.width"),
        ("needs-version", "/states/third/set/indicator.x"),
        ("needs-version", "/states/third/set/indicator.width"),
    ]))
    d = doc()
    d["states"]["second"]["set"]["indicator.x"] = {"measure": "seg2.left"}
    out.append(("unknown-measurement", d, [("invalid-measure", "/states/second/set/indicator.x/measure")]))
    d = doc()
    d["states"]["second"]["set"]["indicator.x"] = {"measure": "tab9.x"}
    out.append(("unknown-target", d, [("unknown-target", "/states/second/set/indicator.x/measure")]))
    d = doc()
    d["states"]["second"]["set"]["indicator.width"] = {"measure": "seg2.x"}
    out.append(("position-into-size", d, [("invalid-measure", "/states/second/set/indicator.width/measure")]))
    d = doc()
    d["states"]["second"]["set"]["indicator.x"] = {"measure": "seg2.y"}
    out.append(("axis-mismatch", d, [("invalid-measure", "/states/second/set/indicator.x/measure")]))
    d = doc()
    d["targets"].append("track")
    d["values"]["track.color"] = {"measure": "seg1.width"}
    out.append(("measure-color", d, [("invalid-measure", "/values/track.color")]))
    d = doc()
    d["states"]["second"]["set"]["indicator.x"] = {"measure": "seg2.x", "plus": 4}
    out.append(("arithmetic-needs-version", d, [("needs-version", "/states/second/set/indicator.x/plus")]))
    write("validation-0.4", {
        "conformance": "0.4",
        "name": "Validator (0.4): each document produces exactly these errors (code and JSON pointer)",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


# --- v0.5: continuous app and scroll inputs ----------------------------------

CONTINUOUS_INPUTS = {
    "nudg": "0.5",
    "targets": ["ring", "card", "scroller", "header"],
    "values": {
        "ring.scale": {"map": "host.volume", "from": [0, 1], "to": [1, 1.6]},
        "card.rotation": 0,
        "header.height": {"map": "scroller.scroll.y", "from": [0, 100], "to": [64, 40]},
    },
    "initial": "active",
    "states": {
        "active": {
            "follow": {"card.rotation": {"input": "host.tilt", "range": [-8, 8]}},
        },
    },
}


def continuous_input_cases():
    steps = [
        {"t": 0, "expect": {"state": ["active"], "values": {"ring.scale": 1, "card.rotation": 0, "header.height": 64}}},
        {"t": 0.1, "input": "host.volume", "value": 0.5},
        {"t": 0.1, "expect": {"values": {"ring.scale": 1.3}}},
        {"t": 0.2, "input": "scroller.scroll.y", "value": 25},
        {"t": 0.2, "expect": {"values": {"header.height": 58}}},
        {"t": 0.3, "input": "host.tilt", "value": 5},
        {"t": 0.3, "expect": {"values": {"card.rotation": 5}}},
        {"t": 0.4, "input": "host.tilt", "value": 10},
        {"t": 0.4, "expect": {"values": {"card.rotation": 8}}},
    ]
    write("continuous-inputs", {
        "conformance": "0.5",
        "name": "Continuous inputs: map app and scroll values; follow an app value with bounds",
        "doc": CONTINUOUS_INPUTS,
        "steps": steps,
    })


def validation_v05_cases():
    def doc():
        return json.loads(json.dumps(CONTINUOUS_INPUTS))

    out = []
    d = doc()
    d["nudg"] = "0.4"
    out.append(("needs-version", d, [
        ("needs-version", "/values/ring.scale/map"),
        ("needs-version", "/values/header.height/map"),
        ("needs-version", "/states/active/follow/card.rotation/input"),
    ]))
    d = doc()
    d["values"]["ring.scale"]["map"] = "host.audio.level"
    out.append(("invalid-host-input", d, [("unknown-input", "/values/ring.scale/map")]))
    d = doc()
    d["values"]["header.height"]["map"] = "scroller.scroll.z"
    out.append(("invalid-scroll-axis", d, [("unknown-input", "/values/header.height/map")]))
    d = doc()
    d["values"]["header.height"]["map"] = "missing.scroll.y"
    out.append(("unknown-scroll-target", d, [("unknown-target", "/values/header.height/map")]))
    write("validation-0.5", {
        "conformance": "0.5",
        "name": "Validator (0.5): continuous app and scroll inputs",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


# --- v0.6: arithmetic on layout measurements -------------------------------

MEASURE_ARITHMETIC = {
    "nudg": "0.6",
    "targets": ["sheet", "indicator", "seg2"],
    "values": {
        "sheet.y": {"measure": "sheet.height", "times": 1, "plus": 12},
        "indicator.x": 0,
    },
    "animate": {
        "sheet.y": spring_json(0.3, 0.1),
        "indicator.x": spring_json(0.3, 0.1),
    },
    "initial": "closed",
    "states": {
        "closed": {"when": {"sheet.tap": "half"}},
        "half": {
            "set": {
                "sheet.y": {"measure": "sheet.height", "times": 0.5, "plus": -8},
                "indicator.x": {"measure": "seg2.x", "times": 0.5, "plus": 4},
            },
        },
    },
}


def layout_arithmetic_cases():
    steps = [
        {"t": 0, "expect": {"state": ["closed"], "values": {"sheet.y": 0, "indicator.x": 0}}},
        {"t": 0, "input": "sheet.layout.height", "value": 200},
        {"t": 0, "expect": {"values": {"sheet.y": 212}}},
        {"t": 0, "input": "indicator.layout.x", "value": 20},
        {"t": 0, "input": "seg2.layout.x", "value": 140},
        {"t": 0.1, "send": "sheet.tap"},
        {"t": 0.1, "expect": {"state": ["half"]}},
    ]
    sheet, indicator = Prop(212), Prop(0)
    motion = spring(0.3, 0.1)
    sheet.retarget(92, motion, 0.1)  # 200 * 0.5 - 8
    indicator.retarget(64, motion, 0.1)  # (140 - 20) * 0.5 + 4
    for t in (0.15, 0.25, 0.5):
        steps.append({"t": t, "expect": {"values": {"sheet.y": sheet.value(t), "indicator.x": indicator.value(t)}}})
    steps.append({"t": 0.5, "input": "sheet.layout.height", "value": 240})
    sheet.retarget(112, motion, 0.5)
    for t in (0.6, 0.9):
        steps.append({"t": t, "expect": {"values": {"sheet.y": sheet.value(t), "indicator.x": indicator.value(t)}}})
    write("layout-arithmetic", {
        "conformance": "0.6",
        "name": "Layout arithmetic: measured sizes and aligned positions are scaled and offset, including on relayout",
        "doc": MEASURE_ARITHMETIC,
        "steps": steps,
    })


def validation_v06_cases():
    def doc():
        return json.loads(json.dumps(MEASURE_ARITHMETIC))

    out = []
    d = doc()
    d["nudg"] = "0.5"
    out.append(("needs-version", d, [
        ("needs-version", "/values/sheet.y/times"),
        ("needs-version", "/values/sheet.y/plus"),
        ("needs-version", "/states/half/set/sheet.y/times"),
        ("needs-version", "/states/half/set/sheet.y/plus"),
        ("needs-version", "/states/half/set/indicator.x/times"),
        ("needs-version", "/states/half/set/indicator.x/plus"),
    ]))
    d = doc()
    d["states"]["half"]["set"]["sheet.y"]["times"] = "half"
    out.append(("times-not-number", d, [("invalid-measure-arithmetic", "/states/half/set/sheet.y/times")]))
    d = doc()
    d["states"]["half"]["set"]["sheet.y"]["plus"] = None
    out.append(("plus-not-number", d, [("invalid-measure-arithmetic", "/states/half/set/sheet.y/plus")]))
    write("validation-0.6", {
        "conformance": "0.6",
        "name": "Validator (0.6): layout measurement arithmetic",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


# --- v0.7: pausable timers --------------------------------------------------

PAUSABLE_TIMER = {
    "nudg": "0.7",
    "targets": ["toast"],
    "values": {"toast.opacity": 0},
    "initial": "hidden",
    "when": {"host.show": "shown"},
    "states": {
        "hidden": {},
        "shown": {
            "set": {"toast.opacity": 1},
            "when": {
                "after:1s": {
                    "to": "hidden",
                    "pause": [
                        {"on": "toast.hoverstart", "off": "toast.hoverend"},
                        {"on": "toast.focus", "off": "toast.blur"},
                        {"on": "host.suspend", "off": "host.resume"},
                    ],
                },
            },
        },
    },
}


def pausable_timer_cases():
    steps = [
        {"t": 0, "send": "host.show"},
        {"t": 0.4, "send": "toast.hoverstart"},
        {"t": 0.8, "send": "toast.focus"},
        {"t": 1.0, "send": "toast.hoverend"},
        {"t": 2.0, "expect": {"state": ["shown"], "values": {"toast.opacity": 1}}},
        {"t": 2.2, "send": "toast.blur"},
        {"t": 2.79, "expect": {"state": ["shown"]}},
        {"t": 2.8, "expect": {"state": ["hidden"], "values": {"toast.opacity": 0}}},
        # Re-entering the state resets both remaining time and pause blockers.
        {"t": 3.0, "send": "host.show"},
        {"t": 3.2, "send": "host.suspend"},
        {"t": 3.5, "send": "host.show"},
        {"t": 4.49, "expect": {"state": ["shown"]}},
        {"t": 4.5, "expect": {"state": ["hidden"]}},
        # A timer due at the same instant fires before the incoming pause event.
        {"t": 5.0, "send": "host.show"},
        {"t": 6.0, "send": "toast.hoverstart", "handled": False},
        {"t": 6.0, "expect": {"state": ["hidden"]}},
    ]
    write("timer-pause", {
        "conformance": "0.7",
        "name": "Timer pause: overlapping reasons preserve remaining time; re-entry resets; a due timer wins a tie",
        "doc": PAUSABLE_TIMER,
        "steps": steps,
    })


def validation_v07_cases():
    def doc():
        return json.loads(json.dumps(PAUSABLE_TIMER))

    out = []
    d = doc()
    d["nudg"] = "0.6"
    out.append(("needs-version", d, [("needs-version", "/states/shown/when/after:1s/pause")]))
    d = doc()
    d["states"]["shown"]["when"]["after:1s"]["pause"] = "hover"
    out.append(("pause-not-array", d, [("invalid-timer-pause", "/states/shown/when/after:1s/pause")]))
    d = doc()
    del d["states"]["shown"]["when"]["after:1s"]["pause"][0]["off"]
    out.append(("missing-off", d, [("invalid-timer-pause", "/states/shown/when/after:1s/pause/0/off")]))
    d = doc()
    d["states"]["shown"]["when"]["after:1s"]["pause"][0]["on"] = "toast.over"
    out.append(("invalid-event", d, [("unknown-event", "/states/shown/when/after:1s/pause/0/on")]))
    d = doc()
    d["states"]["shown"]["when"]["after:1s"]["pause"][0]["off"] = "toast.hoverstart"
    out.append(("same-events", d, [("invalid-timer-pause", "/states/shown/when/after:1s/pause/0/off")]))
    d = doc()
    d["states"]["shown"]["when"]["toast.tap"] = {"to": "hidden", "pause": [{"on": "toast.hoverstart", "off": "toast.hoverend"}]}
    out.append(("pause-on-event-transition", d, [("unknown-key", "/states/shown/when/toast.tap/pause")]))
    write("validation-0.7", {
        "conformance": "0.7",
        "name": "Validator (0.7): pausable timers",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


# --- rest: when nothing moves (lifecycle) -----------------------------------

REST_NUMBER = 1e-3


# --- v0.10: loops while a state is active -----------------------------------


def loop_offset(points, duration, delay, t0, t, ease=None):
    """A loop's offset: 0 at the start of each cycle, through the points, to the last at 1."""
    local = t - t0 - delay
    if local < 0:
        return 0.0, 0.0
    u = (local - duration * math.floor(local / duration)) / duration
    pts = [(0.0, 0.0)] + [(float(a), float(v)) for a, v in points]
    for (a0, v0), (a1, v1) in zip(pts, pts[1:]):
        if u <= a1:
            p = (u - a0) / (a1 - a0)
            h = 1e-7
            slope = (ease_at(ease, min(1, p + h)) - ease_at(ease, max(0, p - h))) / (min(1, p + h) - max(0, p - h))
            return v0 + (v1 - v0) * ease_at(ease, p), (v1 - v0) * slope / ((a1 - a0) * duration)
    return pts[-1][1], 0.0


def wrapped(offset, period):
    """The equivalent offset in (-period/2, period/2]."""
    return offset - period * math.ceil(offset / period - 0.5)


SPINNER = {
    "nudg": "0.10",
    "targets": ["spinner"],
    "values": {"spinner.rotation": 0, "spinner.opacity": 0},
    "animate": {"spinner.rotation": spring_json(0.3, 0), "spinner.opacity": {"tween": {"duration": 0.2, "ease": "linear"}}},
    "initial": "idle",
    "states": {
        "idle": {"when": {"host.start": "busy"}},
        "busy": {
            "set": {"spinner.opacity": 1},
            "loop": {"spinner.rotation": {"to": 360, "duration": 1, "wrap": 360}},
            "when": {"host.done": "idle"},
        },
    },
}

TYPING = {
    "nudg": "0.10",
    "targets": ["dot", "halo"],
    "values": {
        "dot.y": 0,
        "halo.opacity": {"map": "dot.y", "from": [0, -6], "to": [0, 1]},
    },
    "animate": {"dot.y": spring_json(0.25, 0)},
    "initial": "idle",
    "states": {
        "idle": {"when": {"host.typing": "typing"}},
        "typing": {
            "loop": {"dot.y": {"keyframes": [{"at": 0.25, "value": -6}, {"at": 0.5, "value": 0}], "duration": 1.2, "delay": 0.2}},
            "when": {"host.typing": "typing", "host.sent": "sent"},
        },
        "sent": {"set": {"dot.y": -10}},
    },
}

SHIMMER = {
    "nudg": "0.10",
    "targets": ["track", "highlight"],
    "values": {"highlight.x": 0},
    "initial": "loading",
    "states": {
        "loading": {
            "loop": {"highlight.x": {"to": {"measure": "track.width"}, "duration": 1, "ease": "in-out"}},
            "when": {"host.loaded": "loaded"},
        },
        "loaded": {},
    },
}


def loop_cases():
    turn = [(1.0, 360)]
    steps = [
        {"t": 0, "expect": {"state": ["idle"], "values": {"spinner.rotation": 0}, "looping": False, "resting": True}},
        {"t": 0.1, "send": "host.start"},
        # The offset starts at 0 on entry and turns at a constant rate; the property's own
        # motion is at rest, so the runtime rests once the opacity tween is done.
        {"t": 0.1, "expect": {"state": ["busy"], "values": {"spinner.rotation": 0}, "looping": True}},
        {"t": 0.35, "expect": {"values": {"spinner.rotation": 90}, "resting": True, "looping": True}},
        {"t": 1.25, "expect": {"values": {"spinner.rotation": round(loop_offset(turn, 1, 0, 0.1, 1.25)[0], 9)}}},
    ]
    leave = 1.65
    offset, rate = loop_offset(turn, 1, 0, 0.1, leave)
    steps.append({"t": leave, "send": "host.done"})
    # Leaving: 198 degrees wraps to -162 and keeps turning forward into the spring.
    r = Prop(0)
    r.handoff(wrapped(offset, 360), rate, 0, spring(0.3, 0), leave)
    for t in (1.7, 1.8, 2.2):
        steps.append({"t": t, "expect": {"state": ["idle"], "values": {"spinner.rotation": r.value(t)}, "looping": False}})
    steps[-3]["expect"]["resting"] = False
    write("loop-spinner", {
        "conformance": "0.10",
        "name": "Loop: a sawtooth offset from 0 on entry; at rest while looping; leaving wraps the offset and hands its velocity to the spring",
        "doc": SPINNER,
        "steps": steps,
    })

    write("loop-reduced", {
        "conformance": "0.10",
        "name": "Loop: reduced motion holds the offset at 0 and nothing loops",
        "doc": SPINNER,
        "reducedMotion": True,
        "steps": [
            {"t": 0.1, "send": "host.start"},
            {"t": 0.5, "expect": {"state": ["busy"], "values": {"spinner.rotation": 0}, "looping": False}},
        ],
    })

    pulse = [(0.25, -6), (0.5, 0), (1.0, 0)]
    enter = 0.1

    def typing_at(t, t0=enter):
        return round(loop_offset(pulse, 1.2, 0.2, t0, t)[0], 9)

    steps = [
        {"t": enter, "send": "host.typing"},
        # Before the delay the offset holds at 0; then the cycle runs from its start.
        {"t": 0.2, "expect": {"state": ["typing"], "values": {"dot.y": 0, "halo.opacity": 0}, "looping": True}},
        {"t": 0.35, "expect": {"values": {"dot.y": typing_at(0.35)}}},
        {"t": 0.6, "expect": {"values": {"dot.y": -6, "halo.opacity": 1}}},
        {"t": 0.75, "expect": {"values": {"dot.y": -3, "halo.opacity": 0.5}}},
        {"t": 1.65, "expect": {"values": {"dot.y": typing_at(1.65)}}},
    ]
    # Re-entering folds the running offset into the motion and starts the loop again from 0.
    again = 1.7
    offset, rate = loop_offset(pulse, 1.2, 0.2, enter, again)
    steps.append({"t": again, "send": "host.typing"})
    y = Prop(0)
    y.handoff(offset, rate, 0, spring(0.25, 0), again)
    for t in (1.75, 1.85, 2.0):
        steps.append({"t": t, "expect": {"values": {"dot.y": round(y.value(t) + loop_offset(pulse, 1.2, 0.2, again, t)[0], 9)}}})
    # Leaving for a state that sets a new target: the displayed value and velocity carry over.
    sent = 2.1
    y.advance(sent)
    offset, rate = loop_offset(pulse, 1.2, 0.2, again, sent)
    steps.append({"t": sent, "send": "host.sent"})
    z = Prop(0)
    z.handoff(y.pos[0] + offset, y.vel[0] + rate, -10, spring(0.25, 0), sent)
    for t in (2.15, 2.3, 2.6):
        steps.append({"t": t, "expect": {"state": ["sent"], "values": {"dot.y": z.value(t)}, "looping": False}})
    write("loop-keyframes", {
        "conformance": "0.10",
        "name": "Loop: keyframes with a delay, a map reading the looping value, re-entry restarts from 0, leaving hands off to a new target",
        "doc": TYPING,
        "steps": steps,
    })

    sweep = lambda width, t: round(loop_offset([(1.0, width)], 1, 0, 0, t, EASES["in-out"])[0], 9)
    write("loop-measured", {
        "conformance": "0.10",
        "name": "Loop: a starting state loops from time 0; a measured end holds the offset at 0 until layout, then follows relayout",
        "doc": SHIMMER,
        "steps": [
            {"t": 0, "expect": {"state": ["loading"], "values": {"highlight.x": 0}, "looping": True, "resting": True}},
            {"t": 0.1, "expect": {"values": {"highlight.x": 0}}},
            {"t": 0.2, "input": "track.layout.width", "value": 200},
            {"t": 0.3, "expect": {"values": {"highlight.x": sweep(200, 0.3)}}},
            {"t": 0.5, "input": "track.layout.width", "value": 100},
            {"t": 0.55, "expect": {"values": {"highlight.x": sweep(100, 0.55)}}},
            {"t": 1.3, "expect": {"values": {"highlight.x": sweep(100, 1.3)}}},
            {"t": 1.4, "send": "host.loaded"},
            {"t": 1.4, "expect": {"state": ["loaded"], "looping": False}},
        ],
    })


# --- v1.1: reduced motion keeps fading loops ---------------------------------

BLINK = {
    "nudg": "1.1",
    "targets": ["dot", "spinner"],
    "values": {"dot.opacity": 1, "spinner.rotation": 0},
    "initial": "busy",
    "states": {
        "busy": {
            "loop": {
                "dot.opacity": {"keyframes": [{"at": 0.5, "value": -0.75}], "duration": 0.9},
                "spinner.rotation": {"to": 360, "duration": 1, "wrap": 360},
            },
            "when": {"host.done": "idle"},
        },
        "idle": {},
    },
}


def reduced_loop_cases():
    blink = [(0.5, -0.75), (1.0, 0)]
    at = lambda t: round(1 + loop_offset(blink, 0.9, 0, 0, t)[0], 9)
    write("loop-reduced-fade", {
        "conformance": "1.1",
        "name": "Loop: from 1.1, reduced motion keeps an opacity loop (it fades, nothing moves) and stops the rest",
        "doc": BLINK,
        "reducedMotion": True,
        "steps": [
            {"t": 0, "expect": {"state": ["busy"], "values": {"dot.opacity": 1, "spinner.rotation": 0}, "looping": True}},
            {"t": 0.225, "expect": {"values": {"dot.opacity": at(0.225), "spinner.rotation": 0}}},
            {"t": 0.45, "expect": {"values": {"dot.opacity": 0.25, "spinner.rotation": 0}, "looping": True}},
            {"t": 1.2, "expect": {"values": {"dot.opacity": at(1.2), "spinner.rotation": 0}}},
            {"t": 1.3, "send": "host.done"},
            # Leaving fades back with the reduced tween, as any reduced motion does.
            {"t": 1.5, "expect": {"state": ["idle"], "values": {"dot.opacity": 1, "spinner.rotation": 0}, "looping": False, "resting": True}},
        ],
    })
    v10 = json.loads(json.dumps(BLINK))
    v10["nudg"] = "1.0"
    write("loop-reduced-fade-1.0", {
        "conformance": "1.0",
        "name": "Loop: a 1.0 file keeps 1.0's rule, reduced motion runs no loops at all",
        "doc": v10,
        "reducedMotion": True,
        "steps": [
            {"t": 0.45, "expect": {"state": ["busy"], "values": {"dot.opacity": 1, "spinner.rotation": 0}, "looping": False}},
        ],
    })
    # The host's setting changes while the player runs (runtime 1.6): turning reduced motion
    # on stops the loops it doesn't allow, which hand off like a state exit and return with the
    # reduced tween; turning it off starts the active states' loops from that moment. The
    # opacity loop, allowed either way, runs on untouched.
    on, off = 0.5, 1.0
    turned = wrapped(loop_offset([(1.0, 360)], 1, 0, 0, on)[0], 360)
    back = lambda t: round(turned + (0 - turned) * min(1, (t - on) / 0.15), 9)
    write("reduced-motion-live", {
        "conformance": "1.1",
        "name": "Reduced motion that changes while running: on stops the loops it forbids (they return with the reduced tween), off starts them from that moment",
        "doc": BLINK,
        "steps": [
            {"t": 0.45, "expect": {"values": {"dot.opacity": 0.25, "spinner.rotation": 162}, "looping": True}},
            {"t": on, "reducedMotion": True},
            {"t": 0.575, "expect": {"values": {"dot.opacity": at(0.575), "spinner.rotation": back(0.575)}, "looping": True}},
            {"t": 0.7, "expect": {"values": {"dot.opacity": at(0.7), "spinner.rotation": 0}}},
            {"t": off, "reducedMotion": False},
            {"t": 1.0, "expect": {"values": {"spinner.rotation": 0}}},
            {"t": 1.25, "expect": {"values": {"dot.opacity": at(1.25), "spinner.rotation": 90}, "looping": True}},
        ],
    })
    # Without reduced motion both loop, in either version.
    write("loop-fade", {
        "conformance": "1.1",
        "name": "Loop: without reduced motion an opacity loop and a turn both play",
        "doc": BLINK,
        "steps": [
            {"t": 0.45, "expect": {"values": {"dot.opacity": 0.25, "spinner.rotation": 162}, "looping": True}},
        ],
    })


def validation_v10_cases():
    def doc():
        return json.loads(json.dumps(SPINNER))

    loop = "/states/busy/loop/spinner.rotation"
    out = []
    d = doc(); d["nudg"] = "0.9"
    out.append(("needs-version", d, [("needs-version", "/states/busy/loop")]))
    d = doc(); del d["states"]["busy"]["loop"]["spinner.rotation"]["to"]
    out.append(("no-motion", d, [("invalid-loop", loop)]))
    d = doc(); del d["states"]["busy"]["loop"]["spinner.rotation"]["duration"]
    out.append(("missing-duration", d, [("missing-duration", loop)]))
    d = doc(); d["states"]["busy"]["loop"]["spinner.rotation"]["duration"] = 0
    out.append(("duration", d, [("invalid-value", loop + "/duration")]))
    d = doc(); d["states"]["busy"]["loop"]["spinner.rotation"]["delay"] = -1
    out.append(("delay", d, [("invalid-value", loop + "/delay")]))
    d = doc(); d["states"]["busy"]["loop"]["spinner.rotation"]["wrap"] = 0
    out.append(("wrap", d, [("invalid-value", loop + "/wrap")]))
    d = doc(); d["states"]["busy"]["loop"]["spinner.rotation"]["keyframes"] = [{"at": 1, "value": 10}]
    out.append(("keyframe-time", d, [("invalid-keyframe-time", loop + "/keyframes/0/at")]))
    d = doc(); d["values"]["spinner.color"] = "#000000"; d["states"]["busy"]["loop"]["spinner.color"] = {"to": 1, "duration": 1}
    out.append(("color", d, [("loop-not-numeric", "/states/busy/loop/spinner.color")]))
    d = doc(); d["states"]["busy"]["follow"] = {"spinner.rotation": "host.angle"}
    out.append(("follow-conflict", d, [("loop-conflict", loop)]))
    d = doc(); d["values"]["spinner.scale"] = {"map": "spinner.rotation", "from": [0, 360], "to": [1, 2]}; d["states"]["busy"]["loop"]["spinner.scale"] = {"to": 1, "duration": 1}
    out.append(("mapped", d, [("mapped-property", "/states/busy/loop/spinner.scale")]))
    d = {
        "nudg": "0.10",
        "targets": ["dot"],
        "values": {"dot.y": 0},
        "regions": {
            "a": {"initial": "on", "states": {"on": {"loop": {"dot.y": {"to": 4, "duration": 1}}}}},
            "b": {"initial": "on", "states": {"on": {"loop": {"dot.y": {"to": -4, "duration": 1}}}}},
        },
    }
    out.append(("region-conflict", d, [("region-conflict", "/regions/b")]))
    write("validation-0.10", {
        "conformance": "0.10",
        "name": "Validator (0.10): loops",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


# --- v0.11: measured map values --------------------------------------------

STACK = {
    "nudg": "0.11",
    "targets": ["screen", "previous"],
    "values": {
        "screen.x": {"measure": "screen.width"},
        "previous.x": {
            "map": "screen.x",
            "from": [0, {"measure": "screen.width"}],
            "to": [{"measure": "screen.width", "times": -0.3}, 0],
        },
    },
    "animate": {"screen.x": spring_json(0.35, 0)},
    "initial": "pushed",
    "states": {
        "pushed": {"set": {"screen.x": 0}, "when": {"screen.dragstart": "dragging"}},
        "popped": {},
        "dragging": {
            "follow": {"screen.x": {"input": "screen.drag.x", "range": [0, {"measure": "screen.width"}]}},
            "when": {"screen.dragend": {"nearest": ["pushed", "popped"], "by": "screen.x"}},
        },
    },
}


def measured_map_value_cases():
    x = Prop(150)
    x.handoff(150, 0, 200, spring(0.35, 0), 0.4)
    parallax = lambda sx: round(-60 + 60 * sx / 200, 9)
    steps = [
        # Before layout the map holds its compiled base: the first numeric value, 0.
        {"t": 0, "expect": {"state": ["pushed"], "values": {"screen.x": 0, "previous.x": 0}}},
        {"t": 0.1, "input": "screen.layout.width", "value": 300},
        {"t": 0.1, "expect": {"values": {"screen.x": 0, "previous.x": -90}}},
        {"t": 0.2, "send": "screen.dragstart"},
        {"t": 0.25, "input": "screen.drag.x", "value": 150},
        {"t": 0.25, "expect": {"state": ["dragging"], "values": {"screen.x": 150, "previous.x": -45}}},
        # Relayout moves the measured value without restarting the drag.
        {"t": 0.3, "input": "screen.layout.width", "value": 200},
        {"t": 0.3, "expect": {"values": {"screen.x": 150, "previous.x": -15}}},
        {"t": 0.4, "send": "screen.dragend"},
    ]
    for t in (0.5, 0.7, 1.5):
        sx = x.value(t)
        steps.append({"t": t, "expect": {"state": ["popped"], "values": {"screen.x": sx, "previous.x": parallax(sx)}}})
    write("measured-map-values", {
        "conformance": "0.11",
        "name": "Measured map values: to resolves in the mapped property's coordinates, holds the compiled base until layout, and tracks relayout",
        "doc": STACK,
        "steps": steps,
    })


def validation_v11_cases():
    def doc():
        return json.loads(json.dumps(STACK))

    out = []
    d = doc(); d["nudg"] = "0.10"
    out.append(("needs-version", d, [("needs-version", "/values/previous.x/to/0")]))
    d = doc(); d["values"]["previous.x"]["to"][0] = {"measure": "missing.width"}
    out.append(("unknown-target", d, [("unknown-target", "/values/previous.x/to/0/measure")]))
    d = doc(); d["values"]["previous.color"] = {"map": "screen.x", "from": [0, 100], "to": [{"measure": "screen.width"}, "#000000"]}
    out.append(("color", d, [("invalid-measure", "/values/previous.color/to/0")]))
    write("validation-0.11", {
        "conformance": "0.11",
        "name": "Validator (0.11): measured map values",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


# --- v0.12: motion delay ----------------------------------------------------

DISCLOSURE = {
    "nudg": "0.12",
    "targets": ["header", "chevron", "panel"],
    "values": {"chevron.rotation": 0, "panel.height": 0},
    "animate": {
        "chevron.rotation": {"tween": {"duration": 0.2, "ease": "linear"}},
        "panel.height": {**spring_json(0.3, 0), "delay": 0.1},
    },
    "initial": "closed",
    "states": {
        "closed": {"when": {"header.tap": "open"}},
        "open": {
            "set": {"chevron.rotation": 180, "panel.height": 100},
            "when": {
                "header.tap": {
                    "to": "closed",
                    "animate": {"chevron.rotation": {"tween": {"duration": 0.2, "ease": "linear"}, "delay": 0.15}},
                }
            },
        },
    },
}


def delay_cases():
    panel = Prop(0)
    panel.retarget(100, spring(0.3, 0), 0.2)
    steps = [
        {"t": 0.1, "send": "header.tap"},
        # The chevron starts at once; the panel waits 0.1 s, holding what it was doing.
        {"t": 0.15, "expect": {"state": ["open"], "values": {"chevron.rotation": 45, "panel.height": 0}}},
        {"t": 0.2, "expect": {"values": {"chevron.rotation": 90, "panel.height": 0}}},
        {"t": 0.3, "expect": {"values": {"chevron.rotation": 180, "panel.height": panel.value(0.3)}}},
        # Closing: the transition delays the chevron instead; the panel keeps its own delay.
        {"t": 0.5, "send": "header.tap"},
        {"t": 0.52, "expect": {"state": ["closed"], "values": {"chevron.rotation": 180, "panel.height": panel.value(0.52)}}},
        # Reopening inside both delays drops the pending motions: the chevron is already
        # where it should be, and the panel waits again, still on its way to 100.
        {"t": 0.55, "send": "header.tap"},
    ]
    steps.append({"t": 0.6, "expect": {"state": ["open"], "values": {"chevron.rotation": 180, "panel.height": panel.value(0.6)}}})
    panel.retarget(100, spring(0.3, 0), 0.65)
    for t in (0.7, 1.2):
        steps.append({"t": t, "expect": {"state": ["open"], "values": {"chevron.rotation": 180, "panel.height": panel.value(t)}}})
    write("delay-sequence", {
        "conformance": "0.12",
        "name": "Delay: a motion starts after its delay, the property holding what it was doing; a transition's animate can delay it; a retarget during a delay drops the pending motion",
        "doc": DISCLOSURE,
        "steps": steps,
    })

    write("delay-rest", {
        "conformance": "0.12",
        "name": "Delay: a pending motion keeps the runtime awake; reduced motion starts at once",
        "doc": DISCLOSURE,
        "steps": [
            {"t": 0.1, "send": "header.tap"},
            {"t": 0.35, "expect": {"values": {"chevron.rotation": 180}}},
            {"t": 0.5, "send": "header.tap"},
            # The chevron and panel are both waiting: nothing moves, yet nothing has rested.
            {"t": 0.6, "expect": {"state": ["closed"], "resting": False, "settled": False}},
            {"t": 3, "expect": {"values": {"chevron.rotation": 0, "panel.height": 0}, "resting": True}},
        ],
    })
    write("delay-reduced", {
        "conformance": "0.12",
        "name": "Delay: reduced motion ignores delays",
        "doc": DISCLOSURE,
        "reducedMotion": True,
        "steps": [
            {"t": 0.1, "send": "header.tap"},
            {"t": 0.175, "expect": {"values": {"chevron.rotation": 90, "panel.height": 50}}},
        ],
    })


def validation_v12_cases():
    def doc():
        return json.loads(json.dumps(DISCLOSURE))

    out = []
    d = doc(); d["nudg"] = "0.11"
    out.append(("needs-version", d, [
        ("needs-version", "/animate/panel.height/delay"),
        ("needs-version", "/states/open/when/header.tap/animate/chevron.rotation/delay"),
    ]))
    d = doc(); d["animate"]["panel.height"]["delay"] = -0.1
    out.append(("negative", d, [("invalid-value", "/animate/panel.height/delay")]))
    d = doc(); d["motions"] = {"late": {**spring_json(0.3, 0), "delay": 0.1}}
    out.append(("named", d, [("delay-outside-animate", "/motions/late/delay")]))
    d = doc(); d["states"]["open"]["enter"] = {"chevron.rotation": {"kick": 100, **spring_json(0.3, 0.5), "delay": 0.1}}
    out.append(("enter", d, [("delay-outside-animate", "/states/open/enter/chevron.rotation/delay")]))
    write("validation-0.12", {
        "conformance": "0.12",
        "name": "Validator (0.12): motion delay",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


# --- v0.13: the host declaration --------------------------------------------


def validation_v13_cases():
    def doc():
        return {
            "nudg": "0.13",
            "host": {"events": ["show", "hide"], "inputs": {"level": {"range": [0, 1]}}},
            "targets": ["toast"],
            "values": {"toast.opacity": 0, "toast.scale": {"map": "host.level", "from": [0, 1], "to": [1, 1.2]}},
            "initial": "hidden",
            "states": {
                "hidden": {"when": {"host.show": "shown"}},
                "shown": {"set": {"toast.opacity": 1}, "when": {"host.hide": "hidden"}},
            },
        }

    out = []
    out.append(("declared", doc(), []))
    d = doc(); d["nudg"] = "0.12"
    out.append(("needs-version", d, [("needs-version", "/host")]))
    d = doc(); d["states"]["shown"]["when"] = {"host.hdie": "hidden"}
    out.append(("undeclared-event", d, [("undeclared-host-event", "/states/shown/when/host.hdie")]))
    d = doc(); d["values"]["toast.scale"]["map"] = "host.levle"
    out.append(("undeclared-input", d, [("undeclared-host-input", "/values/toast.scale/map")]))
    d = doc(); d["host"]["events"] = ["show", "show", "hide"]
    out.append(("duplicate", d, [("duplicate-host-name", "/host/events/1")]))
    d = doc(); d["host"]["events"] = ["show", "hide", "2fast"]
    out.append(("bad-name", d, [("invalid-name", "/host/events/2")]))
    d = doc(); d["host"]["inputs"]["level"]["range"] = [1, 0]
    out.append(("range", d, [("invalid-value", "/host/inputs/level/range")]))
    write("validation-0.13", {
        "conformance": "0.13",
        "name": "Validator (0.13): with a host declaration, only declared app events and inputs are accepted",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


# --- v0.14: derived gestures ------------------------------------------------

GESTURES = {
    "nudg": "0.14",
    "targets": ["photo"],
    "values": {"photo.scale": 1},
    "initial": "idle",
    "states": {
        "idle": {"when": {"photo.tap": "selected", "photo.longpress": "menu", "photo.doubletap": "zoomed"}},
        "selected": {"set": {"photo.scale": 0.95}, "when": {"photo.tap": "idle", "photo.longpress": "menu", "photo.doubletap": "zoomed"}},
        "menu": {"when": {"photo.tap": "idle"}},
        "zoomed": {"set": {"photo.scale": 2}, "when": {"photo.doubletap": "idle"}},
    },
}


def gesture_cases():
    def press(t, hold, steps, tap=True):
        steps.append({"t": t, "send": "photo.down"})
        steps.append({"t": round(t + hold, 6), "send": "photo.up"})
        if tap:
            steps.append({"t": round(t + hold, 6), "send": "photo.tap"})

    steps = []
    # A short press is a tap.
    press(0.1, 0.1, steps)
    steps.append({"t": 0.2, "expect": {"state": ["selected"]}})
    # A press held 0.5 s is a long press at exactly that moment; the tap that ends it is
    # swallowed, and a pending long press keeps the runtime from settling.
    steps.append({"t": 1.0, "send": "photo.down"})
    steps.append({"t": 1.3, "expect": {"state": ["selected"], "settled": False}})
    steps.append({"t": 1.499, "expect": {"state": ["selected"]}})
    steps.append({"t": 1.5, "expect": {"state": ["menu"]}})
    steps.append({"t": 1.8, "send": "photo.up"})
    steps.append({"t": 1.8, "send": "photo.tap", "handled": False})
    steps.append({"t": 1.8, "expect": {"state": ["menu"], "settled": True}})
    # Releasing or dragging before 0.5 s cancels it.
    press(2.0, 0.1, steps)
    steps.append({"t": 2.1, "expect": {"state": ["idle"]}})
    steps.append({"t": 3.0, "send": "photo.down"})
    steps.append({"t": 3.2, "send": "photo.cancel"})
    steps.append({"t": 3.8, "expect": {"state": ["idle"]}})
    # Two taps 0.3 s apart: the first is a tap, the second a tap and then a double tap.
    press(4.0, 0.05, steps)
    steps.append({"t": 4.05, "expect": {"state": ["selected"]}})
    steps.append({"t": 4.3, "send": "photo.down"})
    steps.append({"t": 4.35, "send": "photo.up"})
    steps.append({"t": 4.35, "send": "photo.tap", "handled": True})
    steps.append({"t": 4.35, "expect": {"state": ["zoomed"]}})
    # A third tap starts a new pair; taps further apart are single taps.
    press(5.0, 0.05, steps)
    press(5.5, 0.05, steps)
    steps.append({"t": 5.6, "expect": {"state": ["zoomed"]}})
    press(5.7, 0.05, steps)
    steps.append({"t": 5.8, "expect": {"state": ["idle"]}})
    write("gestures", {
        "conformance": "0.14",
        "name": "Gestures: a press held 0.5 s is a long press and swallows its tap; a second tap within 0.3 s is followed by a double tap",
        "doc": GESTURES,
        "steps": steps,
    })


def validation_v14_cases():
    d = json.loads(json.dumps(GESTURES)); d["nudg"] = "0.13"
    out = [("needs-version", d, [
        ("needs-version", "/states/idle/when/photo.longpress"),
        ("needs-version", "/states/idle/when/photo.doubletap"),
        ("needs-version", "/states/selected/when/photo.longpress"),
        ("needs-version", "/states/selected/when/photo.doubletap"),
        ("needs-version", "/states/zoomed/when/photo.doubletap"),
    ])]
    d = json.loads(json.dumps(GESTURES)); d["states"]["idle"]["when"] = {"photo.dblclick": "zoomed"}
    out.append(("alias", d, [("unknown-event", "/states/idle/when/photo.dblclick")]))
    write("validation-0.14", {
        "conformance": "0.14",
        "name": "Validator (0.14): derived gesture events",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


# --- v0.15: events derived from inputs ---------------------------------------

THRESHOLDS = {
    "nudg": "0.15",
    "targets": ["scroller", "bar", "dot"],
    "values": {"bar.y": 0, "dot.scale": 1},
    "regions": {
        "bar": {
            "initial": "shown",
            "when": {"scroller.scroll.y<40": "shown"},
            "states": {
                "shown": {"when": {"scroller.scrolldown": "hidden"}},
                "hidden": {"set": {"bar.y": -56}, "when": {"scroller.scrollup": "shown"}},
            },
        },
        "voice": {
            "initial": "quiet",
            "states": {
                "quiet": {"when": {"host.volume>0.6": "speaking"}},
                "speaking": {"set": {"dot.scale": 1.3}, "when": {"host.volume<0.3": "quiet", "host.volume>0.6": "loud"}},
                "loud": {"when": {"host.volume<0.3": "quiet"}},
            },
        },
    },
}


def threshold_cases():
    def scroll(t, y, state=None):
        out = [{"t": t, "input": "scroller.scroll.y", "value": y}]
        if state:
            out.append({"t": t, "expect": {"state": [f"bar/{state[0]}", f"voice/{state[1]}"]}})
        return out

    def volume(t, v, state):
        return [{"t": t, "input": "host.volume", "value": v}, {"t": t, "expect": {"state": [f"bar/{state[0]}", f"voice/{state[1]}"]}}]

    steps = []
    # Under 8 units nothing turns; at 60 the scroll is going down. Inputs start at 0, so a
    # value already below 40 hasn't crossed into it.
    steps += scroll(0.1, 5, ("shown", "quiet"))
    steps += scroll(0.2, 60, ("hidden", "quiet"))
    # Back 5 from the furthest point is not a turn; back 15 is.
    steps += scroll(0.3, 55, ("hidden", "quiet"))
    steps += scroll(0.4, 45, ("shown", "quiet"))
    steps += scroll(0.5, 120, ("hidden", "quiet"))
    # Going up past 40: the direction event first, then the crossing.
    steps += scroll(0.6, 20, ("shown", "quiet"))
    # A crossing fires once on entering its side, and again only after leaving it.
    steps += volume(1.0, 0.7, ("shown", "speaking"))
    steps += volume(1.1, 0.9, ("shown", "speaking"))
    steps += volume(1.2, 0.5, ("shown", "speaking"))
    steps += volume(1.3, 0.65, ("shown", "loud"))
    steps += volume(1.4, 0.2, ("shown", "quiet"))
    write("thresholds", {
        "conformance": "0.15",
        "name": "Thresholds: scroll direction turns after 8 units back from the furthest point; an input crossing fires on entering its side, once until it leaves",
        "doc": THRESHOLDS,
        "steps": steps,
    })


def validation_v15_cases():
    def doc():
        return json.loads(json.dumps(THRESHOLDS))

    out = []
    d = doc(); d["nudg"] = "0.14"
    out.append(("needs-version", d, [
        ("needs-version", "/regions/bar/when/scroller.scroll.y<40"),
        ("needs-version", "/regions/bar/states/shown/when/scroller.scrolldown"),
        ("needs-version", "/regions/bar/states/hidden/when/scroller.scrollup"),
        ("needs-version", "/regions/voice/states/quiet/when/host.volume>0.6"),
        ("needs-version", "/regions/voice/states/speaking/when/host.volume<0.3"),
        ("needs-version", "/regions/voice/states/speaking/when/host.volume>0.6"),
        ("needs-version", "/regions/voice/states/loud/when/host.volume<0.3"),
    ]))
    d = doc(); d["regions"]["voice"]["states"]["quiet"]["when"] = {"host.volume>=0.6": "speaking"}
    out.append(("operator", d, [("invalid-event", "/regions/voice/states/quiet/when/host.volume>=0.6")]))
    d = doc(); d["regions"]["voice"]["states"]["quiet"]["when"] = {"dot.scale>1": "speaking"}
    out.append(("not-an-input", d, [("unknown-input", "/regions/voice/states/quiet/when/dot.scale>1")]))
    write("validation-0.15", {
        "conformance": "0.15",
        "name": "Validator (0.15): crossing and scroll direction events",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


# --- v0.16: glide --------------------------------------------------------------

STRIP = {
    "nudg": "0.16",
    "targets": ["strip"],
    "values": {"strip.x": 0},
    "animate": {"strip.x": spring_json(0.4, 0)},
    "initial": "free",
    "states": {
        "free": {"glide": {"strip.x": {"momentum": 0.4, "range": [-300, 0]}}, "when": {"strip.dragstart": "dragging"}},
        "dragging": {
            "follow": {"strip.x": {"input": "strip.drag.x", "range": [-300, 0], "overdrag": 0.3}},
            "when": {"strip.dragend": "free"},
        },
    },
}


def glide_at(x0, v0, m, t0, t):
    """Position and velocity of a glide before it reaches a bound."""
    e = math.exp(-(t - t0) / m)
    return x0 + v0 * m * (1 - e), v0 * e


def glide_hit(x0, v0, m, bound):
    return -m * math.log(1 - (bound - x0) / (v0 * m))


def glide_cases():
    m = 0.4
    steps = [{"t": 0, "expect": {"state": ["free"], "values": {"strip.x": 0}, "resting": True}}]
    # A fling: released at -50 moving left fast enough to pass -300.
    samples = [(0.1, 0), (0.12, -20), (0.15, -50)]
    steps.append({"t": 0.1, "send": "strip.dragstart"})
    for t, v in samples[1:]:
        steps.append({"t": t, "input": "strip.drag.x", "value": v})
    steps.append({"t": 0.15, "send": "strip.dragend"})
    v0 = ls_velocity(samples, 0.15)
    hit = glide_hit(-50, v0, m, -300)
    for t in (0.2, 0.3):
        assert t - 0.15 < hit
        steps.append({"t": t, "expect": {"state": ["free"], "values": {"strip.x": round(glide_at(-50, v0, m, 0.15, t)[0], 9)}}})
    x = Prop(-300)
    x.handoff(-300, glide_at(-50, v0, m, 0.15, 0.15 + hit)[1], -300, spring(0.4, 0), 0.15 + hit)
    for t in (0.6, 0.8, 1.4):
        steps.append({"t": t, "expect": {"values": {"strip.x": x.value(t)}}})
    # A gentle push stays inside the range and comes to rest by itself.
    samples = [(2.0, 0), (2.05, 5), (2.1, 10)]
    steps.append({"t": 2.0, "send": "strip.dragstart"})
    for t, v in samples[1:]:
        steps.append({"t": t, "input": "strip.drag.x", "value": v})
    steps.append({"t": 2.1, "send": "strip.dragend"})
    v1 = ls_velocity(samples, 2.1)
    x1 = -300 + 10
    for t in (2.2, 2.5):
        steps.append({"t": t, "expect": {"values": {"strip.x": round(glide_at(x1, v1, m, 2.1, t)[0], 9)}, "resting": False}})
    # At rest once what is left of the travel is under 0.001: |v| m e^(-t/m) < 0.001.
    rest = 2.1 + m * math.log(abs(v1) * m / 0.001)
    steps.append({"t": round(rest - 0.01, 6), "expect": {"resting": False}})
    steps.append({"t": round(rest + 0.01, 6), "expect": {"resting": True}})
    # Grabbing it mid-glide follows from where it is.
    steps.append({"t": 7.0, "send": "strip.dragstart"})
    steps.append({"t": 7.0, "expect": {"state": ["dragging"], "values": {"strip.x": round(glide_at(x1, v1, m, 2.1, 7.0)[0], 9)}}})
    write("glide", {
        "conformance": "0.16",
        "name": "Glide: a released value slows down by itself, travelling velocity × momentum; past a bound it settles there with its spring; it rests when what is left is under 0.001",
        "doc": STRIP,
        "steps": steps,
    })


def validation_v16_cases():
    def doc():
        return json.loads(json.dumps(STRIP))

    out = []
    d = doc(); d["nudg"] = "0.15"
    out.append(("needs-version", d, [("needs-version", "/states/free/glide")]))
    d = doc(); d["states"]["free"]["glide"]["strip.x"]["momentum"] = 0
    out.append(("momentum", d, [("invalid-value", "/states/free/glide/strip.x/momentum")]))
    d = doc(); d["states"]["free"]["set"] = {"strip.x": 0}
    out.append(("set-conflict", d, [("glide-conflict", "/states/free/glide/strip.x")]))
    d = doc(); d["values"]["strip.color"] = "#000000"; d["states"]["free"]["glide"]["strip.color"] = {}
    out.append(("color", d, [("glide-not-numeric", "/states/free/glide/strip.color")]))
    d = doc(); d["states"]["free"]["glide"]["strip.x"]["range"] = [0, 0]
    out.append(("range", d, [("invalid-value", "/states/free/glide/strip.x/range")]))
    write("validation-0.16", {
        "conformance": "0.16",
        "name": "Validator (0.16): glide",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


# --- v0.17: targets read from inputs ------------------------------------------

GAUGE = {
    "nudg": "0.17",
    "host": {"events": ["live", "off"], "inputs": {"level": {"range": [0, 1]}}},
    "targets": ["needle"],
    "values": {"needle.rotation": -10},
    "animate": {"needle.rotation": spring_json(0.4, 0.2)},
    "initial": "off",
    "states": {
        "off": {"when": {"host.live": "live"}},
        "live": {"set": {"needle.rotation": {"input": "host.level", "times": 180, "plus": -90}}, "when": {"host.off": "off"}},
    },
}


def input_target_cases():
    n = Prop(-10)
    steps = [{"t": 0, "expect": {"state": ["off"], "values": {"needle.rotation": -10}}}]
    # Entering reads the input's latest value, 0 before any sample: -90.
    steps.append({"t": 0.1, "send": "host.live"})
    n.retarget(-90, spring(0.4, 0.2), 0.1)
    steps.append({"t": 0.2, "expect": {"state": ["live"], "values": {"needle.rotation": n.value(0.2)}}})
    # A new sample retargets with the property's motion, keeping its velocity.
    steps.append({"t": 0.3, "input": "host.level", "value": 0.5})
    n.retarget(0, spring(0.4, 0.2), 0.3)
    steps.append({"t": 0.4, "expect": {"values": {"needle.rotation": n.value(0.4)}}})
    steps.append({"t": 0.5, "input": "host.level", "value": 1})
    n.retarget(90, spring(0.4, 0.2), 0.5)
    steps.append({"t": 0.6, "expect": {"values": {"needle.rotation": n.value(0.6)}, "resting": False}})
    steps.append({"t": 2.0, "expect": {"values": {"needle.rotation": n.value(2.0)}}})
    # Samples while the state isn't active change nothing; leaving springs back to the base.
    steps.append({"t": 2.1, "send": "host.off"})
    n.retarget(-10, spring(0.4, 0.2), 2.1)
    steps.append({"t": 2.2, "input": "host.level", "value": 0.2})
    steps.append({"t": 2.3, "expect": {"state": ["off"], "values": {"needle.rotation": n.value(2.3)}}})
    write("input-targets", {
        "conformance": "0.17",
        "name": "Input targets: a state target read from an input, scaled and offset; a new sample retargets with the property's motion",
        "doc": GAUGE,
        "steps": steps,
    })


def start_input_cases():
    # Inputs the host knows before the first frame (`inputs` on the runtime): a state that reads one
    # starts at its value, at rest, instead of moving there from 0.
    n = Prop(0)
    steps = [{"t": 0, "expect": {"state": ["live"], "values": {"needle.rotation": 0}, "resting": True}}]
    steps.append({"t": 0.1, "input": "host.level", "value": 1})
    n.retarget(90, spring(0.4, 0.2), 0.1)
    steps.append({"t": 0.2, "expect": {"values": {"needle.rotation": n.value(0.2)}, "resting": False}})
    write("start-inputs", {
        "conformance": "1.17",
        "name": "Start inputs: a state that reads an input the host gave before the first frame starts at its value, at rest",
        "doc": GAUGE,
        "start": ["live"],
        "inputs": {"host.level": 0.5},
        "steps": steps,
    })
    # Starting in a state that doesn't read it, the value is kept for when one does.
    m = Prop(-10)
    steps = [{"t": 0, "expect": {"state": ["off"], "values": {"needle.rotation": -10}, "resting": True}}]
    steps.append({"t": 0.1, "send": "host.live"})
    m.retarget(0, spring(0.4, 0.2), 0.1)
    steps.append({"t": 0.2, "expect": {"state": ["live"], "values": {"needle.rotation": m.value(0.2)}}})
    write("start-inputs-later", {
        "conformance": "1.17",
        "name": "Start inputs: a state entered later reads the input the host gave at the start",
        "doc": GAUGE,
        "inputs": {"host.level": 0.5},
        "steps": steps,
    })


def validation_v17_cases():
    def doc():
        return json.loads(json.dumps(GAUGE))

    target = "/states/live/set/needle.rotation"
    out = []
    d = doc(); d["nudg"] = "0.16"
    out.append(("needs-version", d, [("needs-version", target)]))
    d = doc(); d["states"]["live"]["set"]["needle.rotation"]["input"] = "host.levle"
    out.append(("undeclared", d, [("undeclared-host-input", target + "/input")]))
    d = doc(); d["states"]["live"]["set"]["needle.rotation"]["times"] = "big"
    out.append(("times", d, [("invalid-value", target + "/times")]))
    d = doc(); d["values"]["needle.color"] = "#000000"; d["states"]["live"]["set"]["needle.color"] = {"input": "host.level"}
    out.append(("color", d, [("invalid-type", "/states/live/set/needle.color")]))
    write("validation-0.17", {
        "conformance": "0.17",
        "name": "Validator (0.17): targets read from inputs",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


# --- v0.18: pinch ---------------------------------------------------------------

PINCH = {
    "nudg": "0.18",
    "targets": ["image"],
    "values": {"image.scale": 1, "image.x": 0},
    "initial": "held",
    "states": {
        "held": {"when": {"image.pinchstart": "pinching"}},
        "pinching": {
            "follow": {
                "image.scale": {"input": "image.pinch.scale", "multiply": True, "range": [1, 4], "overdrag": 0.3},
                "image.x": "image.pinch.x",
            },
            "when": {"image.pinchend": {"to": "held", "commit": ["image.scale", "image.x"]}},
        },
    },
}


def pinch_cases():
    steps = [
        {"t": 0.1, "send": "image.pinchstart"},
        # The pinch inputs start over at ratio 1 and travel 0.
        {"t": 0.1, "expect": {"state": ["pinching"], "values": {"image.scale": 1, "image.x": 0}}},
        {"t": 0.15, "input": "image.pinch.scale", "value": 1.5},
        {"t": 0.15, "input": "image.pinch.x", "value": 20},
        {"t": 0.15, "expect": {"values": {"image.scale": 1.5, "image.x": 20}}},
        {"t": 0.2, "send": "image.pinchend"},
        {"t": 0.2, "expect": {"state": ["held"], "values": {"image.scale": 1.5, "image.x": 20}}},
        # A second pinch multiplies from where the first left it: 1.5 x 2 = 3; travel adds.
        {"t": 0.5, "send": "image.pinchstart"},
        {"t": 0.5, "expect": {"values": {"image.scale": 1.5, "image.x": 20}}},
        {"t": 0.55, "input": "image.pinch.scale", "value": 2},
        {"t": 0.55, "input": "image.pinch.x", "value": -5},
        {"t": 0.55, "expect": {"values": {"image.scale": 3, "image.x": 15}}},
        # Past the range the scale moves at the overdrag ratio: 1.5 x 4 = 6 -> 4 + 2 x 0.3.
        {"t": 0.6, "input": "image.pinch.scale", "value": 4},
        {"t": 0.6, "expect": {"values": {"image.scale": 4.6}}},
    ]
    write("pinch", {
        "conformance": "0.18",
        "name": "Pinch: inputs start over at each pinchstart; a multiplying follow scales by the ratio since entry, within its range",
        "doc": PINCH,
        "steps": steps,
    })


def validation_v18_cases():
    def doc():
        return json.loads(json.dumps(PINCH))

    follow = "/states/pinching/follow"
    out = []
    d = doc(); d["nudg"] = "0.17"
    out.append(("needs-version", d, [
        ("needs-version", "/states/held/when/image.pinchstart"),
        ("needs-version", follow + "/image.scale/input"),
        ("needs-version", follow + "/image.x"),
        ("needs-version", "/states/pinching/when/image.pinchend"),
    ]))
    d = doc(); d["states"]["pinching"]["follow"]["image.scale"]["multiply"] = "yes"
    out.append(("multiply", d, [("invalid-value", follow + "/image.scale/multiply")]))
    write("validation-0.18", {
        "conformance": "0.18",
        "name": "Validator (0.18): pinch events, pinch inputs and multiplying follows",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


def rest_time(prop, motion, start, limit=5.0, step=1e-3):
    """When a spring comes to rest: its remaining amplitude, position and velocity
    together (sqrt(x^2 + v^2 m/k)), drops below the rest threshold. Energy never grows."""
    _, k, _, m = motion
    t = start
    while t < limit:
        t += step
        prop.advance(t)
        if math.hypot(prop.pos[0] - prop.target[0], prop.vel[0] * math.sqrt(m / k)) < REST_NUMBER:
            return t
    raise ValueError("never rests")


def rest_cases():
    doc = {
        "nudg": "0.7",
        "targets": ["toast"],
        "values": {"toast.y": 12, "toast.opacity": 0, "toast.scale": {"map": "host.level", "from": [0, 1], "to": [1, 1.2]}},
        "animate": {"toast.y": spring_json(0.4, 0.2), "toast.opacity": {"tween": {"duration": 0.2, "ease": "linear"}}},
        "initial": "hidden",
        "when": {"host.show": "shown"},
        "states": {
            "hidden": {},
            "shown": {
                "set": {"toast.y": 0, "toast.opacity": 1},
                "when": {"after:2s": {"to": "hidden", "pause": [{"on": "toast.hoverstart", "off": "toast.hoverend"}]}},
            },
        },
    }
    s = spring(0.4, 0.2)
    y = Prop(12)
    y.retarget(0, s, 0.1)
    shown = rest_time(y, s, 0.1)
    assert shown + 0.05 < 1.05, shown
    # Hover pauses the timer from 1.1 to 1.3, so it fires at 0.1 + 2 + 0.2 = 2.3.
    y = Prop(0)
    y.retarget(12, s, 2.3)
    hidden = rest_time(y, s, 2.3)
    ms = lambda t: round(t, 3)
    steps = [
        {"t": 0, "expect": {"resting": True, "settled": True}},
        {"t": 0.1, "send": "host.show"},
        {"t": 0.2, "expect": {"state": ["shown"], "resting": False, "settled": False}},
        # A tween rests exactly at its duration; the spring is still moving.
        {"t": 0.31, "expect": {"values": {"toast.opacity": 1}, "resting": False}},
        {"t": ms(shown - 0.05), "expect": {"resting": False}},
        # At rest while the dismiss timer runs: resting, but not settled.
        {"t": ms(shown + 0.05), "expect": {"resting": True, "settled": False}},
        # A value mapped from an app input jumps with it; that is never motion.
        {"t": 1.05, "input": "host.level", "value": 1},
        {"t": 1.05, "expect": {"values": {"toast.scale": 1.2}, "resting": True}},
        # A paused timer doesn't keep the runtime awake.
        {"t": 1.1, "send": "toast.hoverstart"},
        {"t": 1.2, "expect": {"resting": True, "settled": True}},
        {"t": 1.3, "send": "toast.hoverend"},
        {"t": 1.4, "expect": {"resting": True, "settled": False}},
        {"t": 2.35, "expect": {"state": ["hidden"], "resting": False, "settled": False}},
        {"t": ms(hidden - 0.05), "expect": {"resting": False}},
        {"t": ms(hidden + 0.05), "expect": {"resting": True, "settled": True}},
    ]
    write("rest", {
        "conformance": "0.7",
        "name": "Rest: springs rest when their remaining amplitude is below 0.001, tweens at their duration; inputs never move; resting ignores timers, settled waits for unpaused ones",
        "doc": doc,
        "steps": steps,
    })


# --- v1.2: a delay read from an input ---------------------------------------

RISE = {
    "nudg": "1.2",
    "host": {"events": ["show"], "inputs": {"index": {"range": [0, 100]}}},
    "targets": ["card"],
    "values": {"card.y": 20},
    "animate": {"card.y": {**spring_json(0.3, 0), "delay": {"input": "host.index", "times": 0.06, "plus": 0.02, "max": 0.2}}},
    "initial": "hidden",
    "states": {
        "hidden": {"when": {"host.show": "shown"}},
        "shown": {"set": {"card.y": 0}},
    },
}


def delay_input_cases():
    # The third card (index 2) waits 2 × 0.06 + 0.02 = 0.14 s. The delay is read when the
    # transition fires; a later change of the input doesn't move a motion already waiting.
    y = Prop(20)
    y.retarget(0, spring(0.3, 0), 0.1 + 0.14)
    write("delay-input", {
        "conformance": "1.2",
        "name": "Delay from an input: input × times + plus seconds, read when the transition fires",
        "doc": RISE,
        "steps": [
            {"t": 0, "input": "host.index", "value": 2},
            {"t": 0.1, "send": "host.show"},
            {"t": 0.15, "input": "host.index", "value": 0},
            {"t": 0.2, "expect": {"state": ["shown"], "values": {"card.y": 20}, "resting": False}},
            {"t": 0.3, "expect": {"values": {"card.y": y.value(0.3)}}},
            {"t": 0.5, "expect": {"values": {"card.y": y.value(0.5)}}},
        ],
    })
    # The tenth card would wait 0.56 s; "max" holds it to 0.2.
    y = Prop(20)
    y.retarget(0, spring(0.3, 0), 0.1 + 0.2)
    write("delay-input-max", {
        "conformance": "1.2",
        "name": "Delay from an input: max caps it, so a long list doesn't wait for its last row",
        "doc": RISE,
        "steps": [
            {"t": 0, "input": "host.index", "value": 9},
            {"t": 0.1, "send": "host.show"},
            {"t": 0.29, "expect": {"values": {"card.y": 20}}},
            {"t": 0.4, "expect": {"values": {"card.y": y.value(0.4)}}},
        ],
    })


def validation_v1_2_cases():
    def doc():
        return json.loads(json.dumps(RISE))

    out = [("valid", doc(), [])]
    d = doc(); d["nudg"] = "1.1"
    out.append(("needs-version", d, [("needs-version", "/animate/card.y/delay")]))
    d = doc(); d["animate"]["card.y"]["delay"]["input"] = "card.drag.y"
    out.append(("not-an-app-input", d, [("invalid-value", "/animate/card.y/delay/input")]))
    d = doc(); d["animate"]["card.y"]["delay"]["input"] = "host.order"
    out.append(("undeclared", d, [("undeclared-host-input", "/animate/card.y/delay/input")]))
    d = doc(); d["animate"]["card.y"]["delay"]["times"] = "fast"
    out.append(("times", d, [("invalid-value", "/animate/card.y/delay/times")]))
    d = doc(); d["animate"]["card.y"]["delay"]["max"] = -1
    out.append(("max", d, [("invalid-value", "/animate/card.y/delay/max")]))
    d = doc(); d["motions"] = {"late": {**spring_json(0.3, 0), "delay": {"input": "host.index"}}}
    out.append(("named", d, [("delay-outside-animate", "/motions/late/delay")]))
    write("validation-1.2", {
        "conformance": "1.2",
        "name": "Validator (1.2): a delay read from an input",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


LIFT = {
    "nudg": "1.3",
    "host": {"events": ["lift", "drop"], "custom": ["glow"]},
    "targets": ["card"],
    "values": {"card.y": 0, "card.shadowY": 2, "card.shadowBlur": 4, "card.shadowColor": "#00000033", "card.blur": 0, "card.custom.glow": 0},
    "animate": {
        "card.y": spring_json(0.3, 0.2),
        "card.shadowY": spring_json(0.3, 0.2),
        "card.shadowBlur": spring_json(0.3, 0.2),
        "card.shadowColor": {"tween": {"duration": 0.2, "ease": "out"}},
        "card.blur": {"tween": {"duration": 0.2, "ease": "linear"}},
        "card.custom.glow": spring_json(0.4, 0),
    },
    "initial": "resting",
    "when": {"host.lift": "lifted", "host.drop": "resting"},
    "states": {
        "resting": {},
        "lifted": {"set": {"card.y": -8, "card.shadowY": 12, "card.shadowBlur": 24, "card.shadowColor": "#00000059", "card.blur": 2, "card.custom.glow": 1}},
    },
}


def shadow_blur_custom_cases():
    # Shadow, blur and custom properties are ordinary numbers and colors: each moves with its
    # own motion, like x and y. Every runtime plays them; adapters decide how they are drawn.
    y, sy, sb, sc, bl, gl = Prop(0), Prop(2), Prop(4), Prop("#00000033"), Prop(0), Prop(0)
    y.retarget(-8, spring(0.3, 0.2), 0.1)
    sy.retarget(12, spring(0.3, 0.2), 0.1)
    sb.retarget(24, spring(0.3, 0.2), 0.1)
    sc.retarget("#00000059", tween(0.2, "out"), 0.1)
    bl.retarget(2, tween(0.2, "linear"), 0.1)
    gl.retarget(1, spring(0.4, 0), 0.1)
    steps = [{"t": 0, "expect": {"state": ["resting"], "values": {"card.shadowY": 2, "card.shadowColor": "#00000033", "card.custom.glow": 0}}},
             {"t": 0.1, "send": "host.lift"}]
    for t in (0.15, 0.2, 0.3, 0.6):
        steps.append({"t": t, "expect": {"state": ["lifted"], "values": {
            "card.y": y.value(t), "card.shadowY": sy.value(t), "card.shadowBlur": sb.value(t),
            "card.shadowColor": sc.value(t), "card.blur": bl.value(t), "card.custom.glow": gl.value(t)}}})
    write("shadow-blur-custom", {
        "conformance": "1.3",
        "name": "Shadow, blur and a custom property move like any number or color, each with its own motion",
        "doc": LIFT,
        "steps": steps,
    })



def cue(t, sound=None, haptic=None, intensity=1.0, pitch=0.0):
    out = {"t": round(t, 9)}
    if sound is not None:
        out["sound"] = sound
    if haptic is not None:
        out["haptic"] = haptic
    out["intensity"] = intensity
    out["pitch"] = pitch
    return out


def cue_cases():
    # Cues (1.3) are moments the runtime reports at exact times; the host plays them.
    doc = {
        "nudg": "1.3",
        "host": {"events": ["go", "stop"]},
        "targets": ["card"],
        "values": {"card.x": 0},
        "animate": {"card.x": spring_json(0.3, 0)},
        "initial": "idle",
        "states": {
            "idle": {"when": {"host.go": {"to": "running", "cue": {"haptic": "light", "intensity": 0.6}}}},
            "running": {
                "set": {"card.x": 100},
                "cue": [{"sound": "start", "delay": 0.1}, {"sound": "tick", "repeat": {"count": 3, "every": 0.2}}],
                "when": {"host.stop": "idle"},
            },
        },
    }
    write("cues", {
        "conformance": "1.3",
        "name": "Cues: on a transition and on entering a state, with delay and repeat; leaving the state drops the rest",
        "doc": doc,
        "steps": [
            {"t": 0, "expect": {"cues": []}},
            {"t": 0.1, "send": "host.go"},
            {"t": 0.15, "expect": {"state": ["running"], "cues": [cue(0.1, haptic="light", intensity=0.6), cue(0.1, sound="tick")], "settled": False}},
            {"t": 0.4, "send": "host.stop"},
            {"t": 0.45, "expect": {"cues": [cue(0.2, sound="start"), cue(0.3, sound="tick")]}},
            {"t": 1.0, "expect": {"cues": []}},
        ],
    })

    beats = {
        "nudg": "1.3",
        "host": {"events": ["invalid", "valid"], "inputs": {"level": {"range": [0, 1]}}},
        "targets": ["field", "dot"],
        "values": {"field.x": 0, "dot.opacity": 1},
        "animate": {"field.x": spring_json(0.3, 0)},
        "initial": "idle",
        "states": {
            "idle": {"when": {"host.invalid": "invalid"}},
            "invalid": {
                "enter": {"field.x": {"keyframes": [{"at": 0.25, "value": -10, "cue": "tick"}, {"at": 0.75, "value": 5, "cue": {"haptic": "tick", "intensity": 0.5}}], "duration": 0.4}},
                "loop": {"dot.opacity": {"keyframes": [{"at": 0.5, "value": -0.5, "cue": {"sound": "blip", "pitch": {"input": "host.level", "times": 12}}}], "to": 0, "duration": 0.2, "delay": 0.1}},
                "when": {"host.valid": "idle"},
            },
        },
    }
    write("cue-beats", {
        "conformance": "1.3",
        "name": "Cues on beats: entry keyframes and every cycle of a loop; a name that is a haptic plays as both",
        "doc": beats,
        "steps": [
            {"t": 0, "input": "host.level", "value": 0.5},
            {"t": 0.1, "send": "host.invalid"},
            {"t": 0.6, "send": "host.valid"},
            {"t": 0.65, "expect": {"cues": [cue(0.2, sound="tick", haptic="tick"), cue(0.3, sound="blip", pitch=6), cue(0.4, haptic="tick", intensity=0.5), cue(0.5, sound="blip", pitch=6)]}},
            {"t": 1.0, "expect": {"cues": []}},
        ],
    })
    write("cue-beats-reduced", {
        "conformance": "1.3",
        "name": "Cues under reduced motion: skipped entry beats leave their first cue at the moment of entry; a fade loop still beats",
        "doc": beats,
        "reducedMotion": True,
        "steps": [
            {"t": 0, "input": "host.level", "value": 0.5},
            {"t": 0.1, "send": "host.invalid"},
            {"t": 0.6, "send": "host.valid"},
            {"t": 0.65, "expect": {"cues": [cue(0.1, sound="tick", haptic="tick"), cue(0.3, sound="blip", pitch=6), cue(0.5, sound="blip", pitch=6)]}},
        ],
    })

    taps = {
        "nudg": "1.3",
        "host": {"events": ["show"], "inputs": {"index": {"range": [0, 100]}}},
        "targets": ["card"],
        "values": {"card.y": 0},
        "initial": "idle",
        "states": {
            "idle": {"when": {"card.tap": {"to": "idle", "cue": {"haptic": "select", "throttle": 0.1}}, "host.show": "shown"}},
            "shown": {"cue": {"sound": "pop", "delay": {"input": "host.index", "times": 0.05, "max": 0.12}}},
        },
    }
    write("cue-throttle-delay", {
        "conformance": "1.3",
        "name": "Cues: throttle drops firings closer than its gap; a delay read from an input, capped by max",
        "doc": taps,
        "steps": [
            {"t": 0.05, "send": "card.tap"},
            {"t": 0.1, "send": "card.tap"},
            {"t": 0.2, "send": "card.tap"},
            {"t": 0.25, "expect": {"cues": [cue(0.05, haptic="select"), cue(0.2, haptic="select")]}},
            {"t": 0.3, "input": "host.index", "value": 4},
            {"t": 0.3, "send": "host.show"},
            {"t": 0.41, "expect": {"cues": []}},
            {"t": 0.43, "expect": {"cues": [cue(0.42, sound="pop")]}},
        ],
    })


def validation_v1_3_cases():
    def doc():
        return json.loads(json.dumps(LIFT))

    out = [("valid", doc(), [])]
    d = doc(); d["nudg"] = "1.2"
    # Like any property the file can't use, each place that names it is reported.
    new = ["card.shadowY", "card.shadowBlur", "card.shadowColor", "card.blur", "card.custom.glow"]
    everywhere = lambda code, keys: [(code, f"{where}/{k}") for k in keys for where in ("/values", "/animate", "/states/lifted/set")]
    out.append(("needs-version", d, everywhere("needs-version", new) + [("needs-version", "/host/custom")]))
    d = doc(); d["host"]["custom"] = []
    out.append(("undeclared", d, everywhere("undeclared-custom", ["card.custom.glow"])))
    d = doc(); del d["host"]
    out.append(("no-host", d, everywhere("undeclared-custom", ["card.custom.glow"])))
    d = doc(); d["host"]["custom"] = ["glow", "shadow"]
    out.append(("shadows-built-in", d, [("custom-is-built-in", "/host/custom/1")]))
    d = doc(); d["host"]["custom"] = ["glow", "Bad name"]
    out.append(("invalid-name", d, [("invalid-name", "/host/custom/1")]))
    d = doc(); d["values"]["card.custom.glow"] = "#ffffff"
    out.append(("custom-is-a-number", d, [("invalid-value", "/values/card.custom.glow")]))
    d = doc(); d["values"]["card.custom.glow.extra"] = 0
    out.append(("path", d, [("invalid-path", "/values/card.custom.glow.extra")]))
    d = doc(); d["states"]["lifted"]["cue"] = {"haptic": "buzz"}
    out.append(("unknown-haptic", d, [("unknown-haptic", "/states/lifted/cue/haptic")]))
    d = doc(); d["host"]["custom"] = ["glow", "buzz"]; d["states"]["lifted"]["cue"] = {"haptic": "buzz"}
    out.append(("custom-haptic", d, []))
    d = doc(); d["states"]["lifted"]["cue"] = {"intensity": 0.5}
    out.append(("cue-needs-a-name", d, [("invalid-cue", "/states/lifted/cue")]))
    d = doc(); d["states"]["lifted"]["cue"] = [{"sound": "pop", "intensity": 2}, {"sound": "pop", "repeat": {"count": 0, "every": 0.1}}]
    out.append(("cue-values", d, [("invalid-value", "/states/lifted/cue/0/intensity"), ("invalid-value", "/states/lifted/cue/1/repeat")]))
    d = doc(); d["nudg"] = "1.2"; d["host"].pop("custom"); d["values"] = {"card.y": 0}; d["animate"] = {}; d["states"]["lifted"] = {"set": {"card.y": -8}, "cue": "pop"}
    out.append(("cue-needs-version", d, [("needs-version", "/states/lifted/cue")]))
    write("validation-1.3", {
        "conformance": "1.3",
        "name": "Validator (1.3): shadow, blur, declared custom properties, and cues",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })



def piece_random(seed, wave, index, field):
    M = 0xFFFFFFFF
    h = (seed * 0x9E3779B1 + wave * 0x85EBCA77 + index * 0xC2B2AE3D + field * 0x27D4EB2F) & M
    h ^= h >> 15
    h = (h * 0x2C1B3C6D) & M
    h ^= h >> 12
    h = (h * 0x297A2D39) & M
    h ^= h >> 15
    return h / 4294967296


def piece_at(name, e, wave, index, age):
    u = lambda f: piece_random(e["seed"], wave, index, f)
    pick = lambda r, f: r[0] + u(f) * (r[1] - r[0])
    life = pick(e["life"], 3)
    if age < 0 or age > life:
        return None
    angle = math.radians(pick(e["angle"], 0))
    speed = pick(e["speed"], 1)
    vx, vy = speed * math.cos(angle), speed * math.sin(angle)
    x0 = (u(5) - 0.5) * e["area"][0]
    y0 = (u(6) - 0.5) * e["area"][1]
    k, g = e["drag"], e["gravity"]
    if k > 1e-9:
        decay = (1 - math.exp(-k * age)) / k
        x = x0 + vx * decay
        y = y0 + (vy - g / k) * decay + (g / k) * age
    else:
        x = x0 + vx * age
        y = y0 + vy * age + 0.5 * g * age * age
    opacity = max(0.0, (life - age) / e["fade"]) if e["fade"] > 0 and age > life - e["fade"] else 1.0
    return {"emitter": name, "wave": wave, "index": index, "x": x, "y": y, "rotation": pick(e["spin"], 2) * age, "scale": pick(e["scale"], 4), "opacity": opacity}


def check_piece_physics():
    # The closed form must be the motion it claims: dv/dt = g - k*v (y down), integrated in small steps
    # here, independently. (Until 1.14.1 the drag form had gravity's sign flipped: with drag, the default,
    # pieces were pushed up for ever.)
    for k, g, vy in ((1.2, 1600, -700), (6, 3000, -4000), (0, 1200, -500)):
        e = {"seed": 1, "life": [5, 5], "angle": [-90, -90], "speed": [-vy, -vy], "area": [0, 0], "drag": k, "gravity": g, "fade": 0, "spin": [0, 0], "scale": [1, 1]}
        y, v, dt = 0.0, float(vy), 1e-5
        for step in range(1, 300001):
            v += (g - k * v) * dt
            y += v * dt
            if step % 50000 == 0:
                closed = piece_at("c", e, 0, 0, step * dt)["y"]
                assert abs(closed - y) < 0.5, (k, g, step * dt, closed, y)


def particle_cases():
    # Emitters (1.4): seeded, closed-form pieces, the same in every runtime.
    check_piece_physics()
    emitter = {"from": "button", "count": 3, "angle": [-150, -30], "speed": [500, 900], "gravity": 1600, "drag": 1.2,
               "spin": [-720, 720], "life": [0.6, 0.9], "fade": 0.3, "scale": [0.6, 1], "area": [10, 4], "stagger": 0.05, "seed": 7}
    doc = {
        "nudg": "1.4",
        "host": {"events": ["celebrate"]},
        "targets": ["button", "confetti"],
        "values": {"button.scale": 1},
        "emitters": {"confetti": emitter},
        "initial": "idle",
        "states": {"idle": {"when": {"host.celebrate": {"emit": "confetti", "cue": "success"}}}},
    }
    full = {"at": "center", **emitter}

    def all_pieces(t, waves):
        out = []
        for wave, t0 in waves:
            for i in range(emitter["count"]):
                p = piece_at("confetti", full, wave, i, t - t0 - i * emitter["stagger"])
                if p:
                    out.append(p)
        return out

    waves = [(0, 0.1), (1, 0.3)]
    steps = [{"t": 0.1, "send": "host.celebrate"}]
    steps.append({"t": 0.2, "expect": {"pieces": all_pieces(0.2, waves[:1]), "settled": False, "resting": False}})
    steps.append({"t": 0.3, "send": "host.celebrate"})
    steps.append({"t": 0.45, "expect": {"pieces": all_pieces(0.45, waves)}})
    steps.append({"t": 0.8, "expect": {"pieces": all_pieces(0.8, waves)}})
    steps.append({"t": 2.0, "expect": {"pieces": [], "settled": True}})
    write("particles", {
        "conformance": "1.4",
        "name": "Particles: each wave's pieces fly on seeded, closed-form paths and fade at the end of their life; the runtime settles after the last",
        "doc": doc,
        "steps": steps,
    })
    # A piece thrown straight up with drag slows, stops and falls back past where it started.
    up = {"from": "button", "count": 1, "angle": -90, "speed": 800, "gravity": 1500, "drag": 2, "spin": 0, "life": 2, "fade": 0, "scale": 1, "seed": 1}
    up_full = {"at": "center", "area": [0, 0], "stagger": 0, **{f: ([v, v] if isinstance(v, (int, float)) and f not in ("count", "drag", "gravity", "fade", "seed") else v) for f, v in up.items()}}
    up_doc = json.loads(json.dumps(doc))
    up_doc["emitters"] = {"confetti": up}
    up_steps = [{"t": 0, "send": "host.celebrate"}]
    ys = []
    for t in (0.1, 0.3, 0.6, 1.2, 1.9):
        p = piece_at("confetti", up_full, 0, 0, t)
        ys.append(p["y"])
        up_steps.append({"t": t, "expect": {"pieces": [p]}})
    assert ys[0] < 0 and ys[1] < ys[0] and ys[-1] > 0, ys  # up, higher, then below the start
    write("particles-gravity", {
        "conformance": "1.4",
        "name": "Particles with drag: gravity pulls down — a piece thrown up slows, stops and falls back past where it started",
        "doc": up_doc,
        "steps": up_steps,
    })
    write("particles-reduced", {
        "conformance": "1.4",
        "name": "Particles under reduced motion: nothing is emitted; the transition's other effects still happen",
        "doc": doc,
        "reducedMotion": True,
        "steps": [
            {"t": 0.1, "send": "host.celebrate"},
            {"t": 0.2, "expect": {"pieces": [], "settled": True}},
        ],
    })


def validation_v1_4_cases():
    base = {
        "nudg": "1.4", "host": {"events": ["go"]}, "targets": ["button", "confetti"], "values": {"button.scale": 1},
        "emitters": {"confetti": {"from": "button"}},
        "initial": "idle", "states": {"idle": {"when": {"host.go": {"emit": "confetti"}}}},
    }

    def doc():
        return json.loads(json.dumps(base))

    out = [("valid", doc(), [])]
    d = doc(); d["nudg"] = "1.3"
    out.append(("needs-version", d, [("needs-version", "/emitters"), ("needs-version", "/states/idle/when/host.go/emit")]))
    d = doc(); d["targets"] = ["button"]
    out.append(("not-a-target", d, [("emitter-not-target", "/emitters/confetti"), ("unknown-emitter", "/states/idle/when/host.go/emit")]))
    d = doc(); d["states"]["idle"]["when"]["host.go"]["emit"] = "sparkle"
    out.append(("unknown-emitter", d, [("unknown-emitter", "/states/idle/when/host.go/emit")]))
    d = doc(); d["emitters"]["confetti"] = {"count": 500, "angle": [10, -10], "life": [0, 1], "at": "middle", "drag": -1}
    out.append(("values", d, [("invalid-value", "/emitters/confetti/count"), ("invalid-value", "/emitters/confetti/angle"), ("invalid-value", "/emitters/confetti/life"), ("invalid-value", "/emitters/confetti/at"), ("invalid-value", "/emitters/confetti/drag")]))
    d = doc(); d["emitters"]["confetti"]["from"] = "badge"
    out.append(("from", d, [("unknown-target", "/emitters/confetti/from")]))
    write("validation-1.4", {
        "conformance": "1.4",
        "name": "Validator (1.4): emitters and emit",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


# --- 1.5: measured entry keyframes, an ease per frame ------------------------

def legs_at(points, eases, duration, t0, t, h=1e-6):
    """Keyframes through `points` [(at, value)], each leg with its own ease; value and velocity."""
    def pos(time):
        u = (time - t0) / duration
        if u >= 1:
            return points[-1][1]
        for (a0, v0), (a1, v1), e in zip(points, points[1:], eases):
            if u <= a1:
                return v0 + (v1 - v0) * ease_at(e, max(0.0, (u - a0) / (a1 - a0)))
        return points[-1][1]
    return pos(t), (pos(t + h) - pos(t - h)) / (2 * h)


def keyframe_v1_5_cases():
    # A menu slides in from its own width off screen, overshoots by 5% of it and settles:
    # CSS's translateX(-100%) -> translateX(5%) -> none. The frame reads the width live.
    doc = {
        "nudg": "1.5",
        "targets": ["menu"],
        "values": {"menu.x": {"measure": "menu.width", "times": -1}},
        # Keyframes start from the value before the state changed, as long as the change has a motion.
        "animate": {"menu.x": {"tween": {"duration": 0.3, "ease": "out"}}},
        "initial": "hidden",
        "when": {"host.show": "shown"},
        "states": {
            "hidden": {},
            "shown": {
                "set": {"menu.x": 0},
                "enter": {"menu.x": {"keyframes": [{"at": 0.6, "value": {"measure": "menu.width", "times": 0.05}}], "duration": 0.5, "ease": "out"}},
            },
        },
    }
    steps = [{"t": 0, "input": "menu.layout.width", "value": 200},
             {"t": 0, "expect": {"state": ["hidden"], "values": {"menu.x": -200}}},
             {"t": 0.1, "send": "host.show"}]
    eases = [EASES["out"], EASES["out"]]
    for t in (0.2, 0.3):
        steps.append({"t": t, "expect": {"state": ["shown"], "values": {"menu.x": round(legs_at([(0, -200), (0.6, 10), (1, 0)], eases, 0.5, 0.1, t)[0], 9)}}})
    # A relayout during the sequence moves the frame with it; the start stays where entry sampled it.
    steps.append({"t": 0.32, "input": "menu.layout.width", "value": 300})
    for t in (0.35, 0.45, 0.55):
        steps.append({"t": t, "expect": {"values": {"menu.x": round(legs_at([(0, -200), (0.6, 15), (1, 0)], eases, 0.5, 0.1, t)[0], 9)}}})
    steps.append({"t": 0.7, "expect": {"values": {"menu.x": 0}, "resting": True}})
    write("keyframes-measured", {
        "conformance": "1.5",
        "name": "Keyframes (1.5): a frame measured from the element's size, read live as layout changes",
        "doc": doc,
        "steps": steps,
    })

    # Not reported yet: the measured frame is left out and its neighbours join.
    unreported = json.loads(json.dumps(doc))
    unreported["values"]["menu.x"] = -50
    steps = [{"t": 0.1, "send": "host.show"}]
    for t in (0.2, 0.4):
        steps.append({"t": t, "expect": {"values": {"menu.x": round(legs_at([(0, -50), (1, 0)], [EASES["out"]], 0.5, 0.1, t)[0], 9)}}})
    write("keyframes-measured-unreported", {
        "conformance": "1.5",
        "name": "Keyframes (1.5): a measured frame not reported yet is left out; its neighbours join",
        "doc": unreported,
        "steps": steps,
    })

    # A bounce: up with ease-out, down with ease-in. A frame's ease times the leg after it;
    # the effect's ease times the first leg and any frame without one. Loops read it the same way.
    bounce = {
        "nudg": "1.5",
        "targets": ["ball", "dot"],
        "values": {"ball.y": 0, "dot.y": 0},
        "initial": "idle",
        "when": {"host.hop": "hop"},
        "states": {
            "idle": {},
            "hop": {
                "enter": {"ball.y": {"keyframes": [{"at": 0.4, "value": -40, "ease": "in"}, {"at": 0.7, "value": -12}], "duration": 0.6, "ease": "out"}},
                "loop": {"dot.y": {"keyframes": [{"at": 0.5, "value": -8, "ease": "in"}], "duration": 0.4, "ease": "out"}},
            },
        },
    }
    steps = [{"t": 0.1, "send": "host.hop"}]
    for t in (0.15, 0.25, 0.32, 0.4, 0.5, 0.65):
        ball = legs_at([(0, 0), (0.4, -40), (0.7, -12), (1, 0)], [EASES["out"], EASES["in"], EASES["out"]], 0.6, 0.1, t)[0]
        u = ((t - 0.1) % 0.4) / 0.4
        dot = -8 * ease_at(EASES["out"], u / 0.5) if u <= 0.5 else -8 + 8 * ease_at(EASES["in"], (u - 0.5) / 0.5)
        steps.append({"t": t, "expect": {"state": ["hop"], "values": {"ball.y": round(ball, 9), "dot.y": round(dot, 9)}}})
    write("keyframes-ease", {
        "conformance": "1.5",
        "name": "Keyframes (1.5): a frame's ease times the leg after it, in entry keyframes and loops",
        "doc": bounce,
        "steps": steps,
    })


def validation_v1_5_cases():
    base = {
        "nudg": "1.5", "targets": ["menu"], "values": {"menu.x": 0, "menu.color": "#ffffff"},
        "initial": "idle",
        "states": {
            "idle": {"when": {"host.show": "shown"}},
            "shown": {"enter": {
                "menu.x": {"keyframes": [{"at": 0.5, "value": {"measure": "menu.width", "times": 0.1}, "ease": "in"}], "duration": 0.3},
                "menu.color": {"keyframes": [{"at": 0.5, "value": "#ff0000", "ease": "out"}], "duration": 0.3},
            }},
        },
    }

    def doc():
        return json.loads(json.dumps(base))

    kf = "/states/shown/enter/menu.x/keyframes/0"
    out = [("valid", doc(), [])]
    d = doc(); d["nudg"] = "1.4"
    out.append(("needs-version", d, [("needs-version", kf + "/value"), ("needs-version", kf + "/ease"), ("needs-version", "/states/shown/enter/menu.color/keyframes/0/ease")]))
    d = doc(); d["states"]["shown"]["enter"]["menu.x"]["keyframes"][0]["ease"] = "bouncy"
    out.append(("unknown-ease", d, [("unknown-ease", kf + "/ease")]))
    d = doc(); d["states"]["shown"]["enter"]["menu.color"]["keyframes"][0]["value"] = {"measure": "menu.width"}
    out.append(("measured-color", d, [("invalid-value", "/states/shown/enter/menu.color/keyframes/0/value")]))
    d = doc(); d["states"]["shown"]["enter"]["menu.x"]["keyframes"][0]["value"] = {"measure": "panel.width"}
    out.append(("unknown-target", d, [("unknown-target", kf + "/value/measure")]))
    write("validation-1.5", {
        "conformance": "1.5",
        "name": "Validator (1.5): measured entry keyframes and an ease per frame",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


# --- 1.6: shadow spread, inner shadow ----------------------------------------

def shadow_spread_inner_cases():
    # A ring that spreads and fades, and an inner outline that flashes: ordinary lengths and
    # colors, each with its own motion. Adapters decide how they are drawn.
    doc = {
        "nudg": "1.6",
        "targets": ["button"],
        "values": {"button.shadowSpread": 0, "button.shadowColor": "#ff6a00cc", "button.innerSpread": 0, "button.innerColor": "#ff6a0000"},
        "animate": {
            "button.shadowSpread": spring_json(0.4, 0),
            "button.shadowColor": {"tween": {"duration": 0.4, "ease": "out"}},
            "button.innerSpread": {"tween": {"duration": 0.2, "ease": "linear"}},
            "button.innerColor": {"tween": {"duration": 0.2, "ease": "linear"}},
        },
        "initial": "idle",
        "when": {"host.pop": "popped", "host.reset": "idle"},
        "states": {
            "idle": {},
            "popped": {"set": {"button.shadowSpread": 12, "button.shadowColor": "#ff6a0000", "button.innerSpread": 2, "button.innerColor": "#ff6a00ff"}},
        },
    }
    sp, sc, isp, ic = Prop(0), Prop("#ff6a00cc"), Prop(0), Prop("#ff6a0000")
    sp.retarget(12, spring(0.4, 0), 0.1)
    sc.retarget("#ff6a0000", tween(0.4, "out"), 0.1)
    isp.retarget(2, tween(0.2, "linear"), 0.1)
    ic.retarget("#ff6a00ff", tween(0.2, "linear"), 0.1)
    steps = [{"t": 0, "expect": {"state": ["idle"], "values": {"button.shadowSpread": 0, "button.innerSpread": 0}}},
             {"t": 0.1, "send": "host.pop"}]
    for t in (0.15, 0.2, 0.3, 0.6):
        steps.append({"t": t, "expect": {"state": ["popped"], "values": {
            "button.shadowSpread": sp.value(t), "button.shadowColor": sc.value(t),
            "button.innerSpread": isp.value(t), "button.innerColor": ic.value(t)}}})
    write("shadow-spread-inner", {
        "conformance": "1.6",
        "name": "Shadow spread and an inner shadow move like any length and color, each with its own motion",
        "doc": doc,
        "steps": steps,
    })


def validation_v1_6_cases():
    base = {"nudg": "1.6", "targets": ["card"], "values": {"card.shadowSpread": 4, "card.innerX": 0, "card.innerY": 1, "card.innerBlur": 2, "card.innerSpread": 0, "card.innerColor": "#00000040"}, "initial": "idle", "states": {"idle": {}}}

    def doc():
        return json.loads(json.dumps(base))

    out = [("valid", doc(), [])]
    d = doc(); d["nudg"] = "1.5"
    out.append(("needs-version", d, [("needs-version", "/values/card." + p) for p in ("shadowSpread", "innerX", "innerY", "innerBlur", "innerSpread", "innerColor")]))
    d = doc(); d["values"]["card.innerColor"] = 3
    out.append(("inner-color", d, [("invalid-value", "/values/card.innerColor")]))
    write("validation-1.6", {
        "conformance": "1.6",
        "name": "Validator (1.6): shadow spread and the inner shadow",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


# --- 1.7: entry effects that wait ---------------------------------------------

POP_IN = {
    "nudg": "1.7",
    "host": {"events": ["show", "hide"], "inputs": {"index": {"range": [0, 100]}}},
    "targets": ["tag", "dot"],
    "values": {"tag.scale": 0.6, "tag.opacity": 0, "dot.y": 0},
    "animate": {
        "tag.scale": {**spring_json(0.3, 0), "delay": {"input": "host.index", "times": 0.05}},
        "tag.opacity": {"tween": {"duration": 0.15, "ease": "linear"}, "delay": {"input": "host.index", "times": 0.05}},
    },
    "initial": "hidden",
    "states": {
        "hidden": {"when": {"host.show": "shown"}},
        "shown": {
            "set": {"tag.scale": 1, "tag.opacity": 1},
            "enter": {
                "tag.scale": {"kick": 6, **spring_json(0.4, 0.5), "delay": {"input": "host.index", "times": 0.05}},
                "dot.y": {"keyframes": [{"at": 0.5, "value": -10}], "duration": 0.3, "ease": "linear", "delay": 0.1},
            },
            "when": {"host.hide": "hidden"},
        },
    },
}


def entry_delay_cases():
    # The fourth tag (index 3) waits 0.15 s with its card: its scale and opacity hold, then the
    # kick lands with the rise. The dot's keyframes wait 0.1 s and start from where it is then.
    start = 0.1 + 0.15
    scale, opacity = Prop(0.6), Prop(0)
    scale.retarget(1, spring(0.4, 0.5), start)
    scale.kick(6, spring(0.4, 0.5), start)
    opacity.retarget(1, tween(0.15, "linear"), start)
    steps = [{"t": 0, "input": "host.index", "value": 3}, {"t": 0.1, "send": "host.show"},
             {"t": 0.15, "expect": {"state": ["shown"], "values": {"tag.scale": 0.6, "tag.opacity": 0, "dot.y": 0}, "resting": False}}]
    for t in (0.2, 0.3, 0.4, 0.6):
        dot = keyframes_at(0, 0, [(0.5, -10)], 0.3, 0.2, t)[0] if t >= 0.2 else 0
        steps.append({"t": t, "expect": {"values": {"tag.scale": 0.6 if t < start else scale.value(t), "tag.opacity": 0 if t < start else opacity.value(t), "dot.y": round(dot, 9)}}})
    write("entry-delay", {
        "conformance": "1.7",
        "name": "Entry delay: a kick waits for its card's indexed delay and lands with the rise; keyframes wait and start from where the value is",
        "doc": POP_IN,
        "steps": steps,
    })
    # Leaving before the delay ends drops the waiting effects: no kick, no keyframes.
    write("entry-delay-leave", {
        "conformance": "1.7",
        "name": "Entry delay: leaving the state before the delay ends drops the waiting kick and keyframes",
        "doc": POP_IN,
        "steps": [
            {"t": 0, "input": "host.index", "value": 3},
            {"t": 0.1, "send": "host.show"},
            {"t": 0.18, "send": "host.hide"},
            {"t": 0.3, "expect": {"state": ["hidden"], "values": {"tag.scale": 0.6, "dot.y": 0}}},
            {"t": 0.6, "expect": {"values": {"tag.scale": 0.6, "tag.opacity": 0, "dot.y": 0}}},
        ],
    })


def validation_v1_7_cases():
    def doc():
        return json.loads(json.dumps(POP_IN))

    kick = "/states/shown/enter/tag.scale/delay"
    frames = "/states/shown/enter/dot.y/delay"
    out = [("valid", doc(), [])]
    d = doc(); d["nudg"] = "1.6"
    out.append(("older-format", d, [("delay-outside-animate", kick), ("delay-outside-animate", frames)]))
    d = doc(); d["states"]["shown"]["enter"]["dot.y"]["delay"] = -0.1
    out.append(("negative", d, [("invalid-value", frames)]))
    d = doc(); d["states"]["shown"]["enter"]["tag.scale"]["delay"] = {"input": "host.size", "times": 0.05}
    out.append(("undeclared-input", d, [("undeclared-host-input", kick + "/input")]))
    # "keep" (1.7): critique codes a person decided to keep. Tools read it; runtimes ignore it.
    d = doc(); d["keep"] = ["slow-transition"]
    out.append(("keep", d, []))
    d = doc(); d["keep"] = ["slow-transitions", 3]
    out.append(("keep-unknown", d, [("invalid-value", "/keep/0"), ("invalid-value", "/keep/1")]))
    d = doc(); d["nudg"] = "1.6"; d["states"]["shown"]["enter"]["tag.scale"].pop("delay"); d["states"]["shown"]["enter"]["dot.y"].pop("delay"); d["keep"] = ["slow-exit"]
    out.append(("keep-needs-version", d, [("needs-version", "/keep")]))
    write("validation-1.7", {
        "conformance": "1.7",
        "name": "Validator (1.7): a delay on an entry kick or entry keyframes, and \"keep\"",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


# --- 1.8: colors the app names ----------------------------------------------------

THEMED_ROW = {
    "nudg": "1.8",
    "note": "A row tinted on hover with colors from the app's theme, which can change while it shows.",
    "host": {"colors": {"surface": {"default": "#FFFFFF"}, "hover": {"default": "#E5E7EB"}}},
    "targets": ["row"],
    "values": {"row.color": {"color": "surface"}},
    "animate": {"row.color": {"tween": {"duration": 0.2, "ease": "out"}}},
    "initial": "idle",
    "states": {
        "idle": {"when": {"row.hoverstart": "over"}},
        "over": {"set": {"row.color": {"color": "hover"}}, "when": {"row.hoverend": "idle"}},
    },
}


def host_color_cases():
    tw = tween(0.2, "out")
    row = Prop("#FFFFFF")
    # Until the app supplies a color, its default shows.
    steps = [{"t": 0, "expect": {"state": ["idle"], "values": {"row.color": "#ffffff"}}}]
    steps.append({"t": 0.1, "send": "row.hoverstart"})
    row.retarget("#E5E7EB", tw, 0.1)
    for t in (0.15, 0.2):
        steps.append({"t": t, "expect": {"state": ["over"], "values": {"row.color": row.value(t)}}})
    # The theme changes mid-flight: the property moves to the new color with its own motion.
    steps.append({"t": 0.25, "color": "hover", "value": "#374151"})
    row.retarget("#374151", tw, 0.25)
    for t in (0.3, 0.4, 0.6):
        steps.append({"t": t, "expect": {"values": {"row.color": row.value(t)}}})
    # A color nothing shows right now changes nothing until a state shows it.
    steps.append({"t": 0.7, "color": "surface", "value": "#111827"})
    steps.append({"t": 0.75, "expect": {"values": {"row.color": row.value(0.75)}, "resting": True}})
    steps.append({"t": 0.8, "send": "row.hoverend"})
    row.retarget("#111827", tw, 0.8)
    for t in (0.85, 0.9, 1.1):
        steps.append({"t": t, "expect": {"state": ["idle"], "values": {"row.color": row.value(t)}}})
    write("host-colors", {
        "conformance": "1.8",
        "name": "Colors the app names: the default until supplied; a theme change moves each property showing it with its own motion",
        "doc": THEMED_ROW,
        "steps": steps,
    })

    # Colors supplied when the runtime starts are where things are, not somewhere they move to.
    row = Prop("#0B0B0F")
    steps = [{"t": 0, "expect": {"state": ["idle"], "values": {"row.color": "#0b0b0f"}, "resting": True}}]
    steps.append({"t": 0.1, "send": "row.hoverstart"})
    row.retarget("#27272A", tw, 0.1)
    for t in (0.2, 0.4):
        steps.append({"t": t, "expect": {"values": {"row.color": row.value(t)}}})
    write("host-colors-start", {
        "conformance": "1.8",
        "name": "Colors the app names, supplied at the start: shown at once, then animated to like any color",
        "doc": THEMED_ROW,
        "colors": {"surface": "#0B0B0F", "hover": "#27272A"},
        "steps": steps,
    })


def validation_v1_8_cases():
    def doc():
        return json.loads(json.dumps(THEMED_ROW))

    over = "/states/over/set/row.color"
    out = [("valid", doc(), [])]
    d = doc(); d["nudg"] = "1.7"
    out.append(("older-format", d, [("needs-version", "/host/colors"), ("needs-version", "/values/row.color"), ("needs-version", over)]))
    d = doc(); d["states"]["over"]["set"]["row.color"] = {"color": "hovr"}
    out.append(("undeclared", d, [("undeclared-host-color", over + "/color")]))
    d = doc(); d["host"]["colors"]["hover"] = {}
    out.append(("no-default", d, [("missing-default", "/host/colors/hover")]))
    d = doc(); d["host"]["colors"]["hover"] = {"default": "var(--hover)"}
    out.append(("default-not-hex", d, [("invalid-value", "/host/colors/hover/default")]))
    d = doc(); d["values"]["row.y"] = 0; d["states"]["over"]["set"]["row.y"] = {"color": "hover"}
    out.append(("not-a-color-property", d, [("invalid-type", "/states/over/set/row.y")]))
    d = doc(); d["states"]["over"]["enter"] = {"row.color": {"keyframes": [{"at": 0.5, "value": {"color": "hover"}}], "duration": 0.3}}
    out.append(("not-in-keyframes", d, [("invalid-value", "/states/over/enter/row.color/keyframes/0/value")]))
    write("validation-1.8", {
        "conformance": "1.8",
        "name": "Validator (1.8): colors the app names",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


# --- 1.9: emitter paths -----------------------------------------------------------

PATH_PROPS = ["x", "y", "rotation", "scale", "opacity"]
PATH_START = {"x": 0.0, "y": 0.0, "rotation": 0.0, "scale": 1.0, "opacity": 1.0}


def path_piece_at(name, e, wave, index, age):
    """A piece on a designed path (1.9): each frame's values are drawn from the seed."""
    u = lambda f: piece_random(e["seed"], wave, index, f)
    pick = lambda r, f: r[0] + u(f) * (r[1] - r[0])
    age -= pick(e.get("delay", [0, 0]), 7)
    life = pick(e["life"], 3)
    if age < 0 or age > life:
        return None
    s = age / life
    path = e["path"]
    base_ease = EASES[path.get("ease", "out")] if isinstance(path.get("ease", "out"), str) else tuple(path["ease"])

    def value(prop):
        k = PATH_PROPS.index(prop)
        pts = [(0.0, PATH_START[prop], base_ease)]
        for j, f in enumerate(path["frames"]):
            if prop in f:
                r = f[prop] if isinstance(f[prop], list) else [f[prop], f[prop]]
                fe = f.get("ease")
                ease = base_ease if fe is None else (EASES[fe] if isinstance(fe, str) else tuple(fe))
                pts.append((f["at"], pick(r, 16 + j * 5 + k), ease))
        if len(pts) == 1:
            return None
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            if s <= b[0]:
                w = ease_at(a[2], (s - a[0]) / (b[0] - a[0]))
                return a[1] + (b[1] - a[1]) * w
        return pts[-1][1]

    x0 = (u(5) - 0.5) * e["area"][0]
    y0 = (u(6) - 0.5) * e["area"][1]
    x, y, rot, sc, op = (value(p) for p in PATH_PROPS)
    fade = max(0.0, (life - age) / e["fade"]) if e["fade"] > 0 and age > life - e["fade"] else 1.0
    return {
        "emitter": name, "wave": wave, "index": index,
        "x": x0 + (x or 0.0), "y": y0 + (y or 0.0),
        "rotation": rot if rot is not None else pick(e["spin"], 2) * age,
        "scale": pick(e["scale"], 4) * (sc if sc is not None else 1.0),
        "opacity": (op if op is not None else 1.0) * fade,
    }


CELEBRATE_PATH = {
    "from": "button", "count": 4, "area": [40, 0], "spin": [0, 0], "life": [0.9, 1.3], "fade": 0.2, "scale": [0.8, 1],
    "stagger": 0, "delay": [0, 0.3], "seed": 11,
    "path": {
        "ease": "out",
        "frames": [
            {"at": 0.4, "x": [-60, 60], "y": [-160, -120], "rotation": [-90, 90], "ease": "in"},
            {"at": 1, "x": [-90, 90], "y": [40, 80], "rotation": [-360, 360], "opacity": 0.6},
        ],
    },
}


def emitter_path_cases():
    doc = {
        "nudg": "1.9",
        "host": {"events": ["celebrate"]},
        "targets": ["button", "confetti"],
        "values": {"button.scale": 1},
        "emitters": {"confetti": CELEBRATE_PATH},
        "initial": "idle",
        "states": {"idle": {"when": {"host.celebrate": {"emit": "confetti"}}}},
    }
    full = {"at": "center", **CELEBRATE_PATH}

    def all_pieces(t, t0=0.1):
        out = []
        for i in range(full["count"]):
            p = path_piece_at("confetti", full, 0, i, t - t0 - i * full["stagger"])
            if p:
                out.append(p)
        return out

    steps = [{"t": 0.1, "send": "host.celebrate"}]
    for t in (0.15, 0.4, 0.7, 1.0, 1.4):
        steps.append({"t": t, "expect": {"pieces": all_pieces(t)}})
    # The last piece lands at most delay 0.3 + life 1.3 after the wave.
    steps.append({"t": 1.75, "expect": {"pieces": [], "settled": True}})
    write("emitter-path", {
        "conformance": "1.9",
        "name": "Emitter paths: each piece follows the designed frames, its values and its delay drawn from the seed, an ease per leg",
        "doc": doc,
        "steps": steps,
    })


def validation_v1_9_cases():
    base = {
        "nudg": "1.9", "host": {"events": ["go"]}, "targets": ["button", "confetti"], "values": {"button.scale": 1},
        "emitters": {"confetti": {"from": "button", "path": {"frames": [{"at": 0.4, "y": [-160, -120]}, {"at": 1, "y": 60}]}}},
        "initial": "idle", "states": {"idle": {"when": {"host.go": {"emit": "confetti"}}}},
    }

    def doc():
        return json.loads(json.dumps(base))

    path = "/emitters/confetti/path"
    out = [("valid", doc(), [])]
    d = doc(); d["nudg"] = "1.8"
    out.append(("needs-version", d, [("needs-version", path)]))
    d = doc(); d["emitters"]["confetti"]["delay"] = [0, 0.2]; d["nudg"] = "1.8"; d["emitters"]["confetti"].pop("path")
    out.append(("delay-needs-version", d, [("needs-version", "/emitters/confetti/delay")]))
    d = doc(); d["emitters"]["confetti"]["path"]["frames"][1]["at"] = 0.3
    out.append(("order", d, [("invalid-value", path + "/frames/1/at")]))
    d = doc(); d["emitters"]["confetti"]["path"]["frames"][0]["y"] = [-120, -160]
    out.append(("range", d, [("invalid-value", path + "/frames/0/y")]))
    d = doc(); d["emitters"]["confetti"]["path"]["frames"][0]["size"] = 2
    out.append(("unknown", d, [("unknown-key", path + "/frames/0/size")]))
    d = doc(); d["emitters"]["confetti"]["path"]["frames"] = []
    out.append(("empty", d, [("invalid-value", path + "/frames")]))
    d = doc(); d["emitters"]["confetti"]["gravity"] = 900
    out.append(("with-physics", d, [("path-with-physics", "/emitters/confetti/gravity")]))
    d = doc(); d["emitters"]["confetti"]["delay"] = [0.3, 0.1]
    out.append(("delay", d, [("invalid-value", "/emitters/confetti/delay")]))
    write("validation-1.9", {
        "conformance": "1.9",
        "name": "Validator (1.9): emitter paths and delays",
        "documents": [{"name": n, "doc": dd, "errors": [{"code": c, "path": pp} for c, pp in e]} for n, dd, e in out],
    })


if __name__ == "__main__":
    toggle_cases()
    spring_form_cases()
    kick_cases()
    machine_cases()
    tween_cases()
    validation_cases()
    drag_cases()
    tabs_cases()
    validation_v02_cases()
    timer_cases()
    step_commit_cases()
    commit_moving_case()
    reduced_motion_cases()
    reduced_loop_cases()
    validation_v03_cases()
    layout_cases()
    validation_v04_cases()
    continuous_input_cases()
    validation_v05_cases()
    layout_arithmetic_cases()
    validation_v06_cases()
    pausable_timer_cases()
    validation_v07_cases()
    keyframe_cases()
    validation_v08_cases()
    measured_endpoint_cases()
    validation_v09_cases()
    loop_cases()
    validation_v10_cases()
    measured_map_value_cases()
    validation_v11_cases()
    delay_cases()
    validation_v12_cases()
    validation_v13_cases()
    gesture_cases()
    validation_v14_cases()
    threshold_cases()
    validation_v15_cases()
    glide_cases()
    validation_v16_cases()
    input_target_cases()
    start_input_cases()
    validation_v17_cases()
    pinch_cases()
    validation_v18_cases()
    delay_input_cases()
    validation_v1_2_cases()
    shadow_blur_custom_cases()
    cue_cases()
    validation_v1_3_cases()
    particle_cases()
    validation_v1_4_cases()
    keyframe_v1_5_cases()
    validation_v1_5_cases()
    shadow_spread_inner_cases()
    validation_v1_6_cases()
    entry_delay_cases()
    validation_v1_7_cases()
    host_color_cases()
    validation_v1_8_cases()
    emitter_path_cases()
    validation_v1_9_cases()
    rest_cases()
    print("wrote", ", ".join(sorted(f for f in os.listdir(HERE) if f.endswith(".json"))))
