#!/usr/bin/env python3
"""ASCII rainy city at night for the terminal (truecolor, no dependencies).

Run:       python3 rainy_city.py [--rain drizzle|rain|downpour]
Snapshot:  python3 rainy_city.py --at 20 [--rain MODE]   (one plain-text frame)

Keys:  W rain (drizzle / rain / downpour) · C send a car · Space pause · R restart · Q/Esc quit
Mouse: click a puddle and it splashes; click a neon sign to switch it off or on.
Tip:   shrink the terminal font (Cmd -) for more detail; the street scales to fit.

The simulation is a line-for-line port of the SIM-START ... SIM-END block in the three.js page
(ThreeJSASCIIRainyCity/index.html). Keep the two in step. The view is WORLD_H units tall with y up from the
bottom edge; x runs across and the layout scales with the view's width.
"""
import argparse
import math
import os
import re
import select
import shutil
import sys
import time

try:
    import termios
    import tty
except ImportError:  # non-POSIX: run without keyboard or mouse controls
    termios = tty = None

# ---------- simulation (port of the page's SIM block) ----------
TAU = math.tau
RAIN_MODES = ["drizzle", "rain", "downpour"]
RAIN = {"drizzle": (350, 0.8, 0.25, 0.3), "rain": (900, 2.5, 0.5, 0.65), "downpour": (1800, 6, 0.95, 1)}   # drops, wind (units/s), haze, strength
WORLD_H = 60
KERB_Y0, GUT_Y0, ROAD_Y0, FAR_GUT, FAR_PAVE, SHOP_Y = 7.4, 8, 8.9, 23.5, 24.3, 27.5   # bands from the near pavement up to the shopfronts
AWN_Y0, AWN_Y1, FAS_Y1 = SHOP_Y + 6.6, SHOP_Y + 8, SHOP_Y + 11.2   # the awnings, then the fascia the signs hang on
LANES = ((10.2, 1, 1.25), (17.2, -1, 0.8))                        # ground y, direction, scale: near lane to the right, far lane to the left
MAX_DROPS, MAX_RINGS, MAX_SPLASH, MAX_SPRAY, MAX_BITS = 1800, 90, 160, 260, 160
CAR_FIRST, CAR_GAP, CAR_LEN = (1, 4), (4, 11), (15, 15, 17)      # sedan, taxi, van
SIGN_PX, VSIGN_PX, SIGN_HIT = 0.55, 0.5, 1.2
HAZE = (0.1, 0.085, 0.13)
NEON = ((1, 0.2, 0.6), (0.2, 0.9, 1), (0.35, 1, 0.45), (1, 0.55, 0.15), (0.7, 0.35, 1), (1, 0.18, 0.15))
SHOP_COLS = ((1, 0.72, 0.4), (0.75, 0.88, 1), (0.55, 1, 0.7), (1, 0.55, 0.75))
CAR_COLS = ((0.55, 0.06, 0.07), (0.08, 0.16, 0.4), (0.5, 0.52, 0.55), (0.06, 0.06, 0.07), (0.12, 0.3, 0.2), (0.75, 0.75, 0.78))
TAXI = (0.85, 0.62, 0.08)
UMBS = ((0.75, 0.08, 0.1), (0.85, 0.7, 0.1), (0.05, 0.05, 0.06), (0.38, 0.42, 0.48), (0.1, 0.25, 0.7), (0.1, 0.5, 0.25), (0.8, 0.3, 0.55))
COATS = ((0.16, 0.15, 0.17), (0.35, 0.27, 0.18), (0.12, 0.15, 0.28), (0.22, 0.25, 0.16))
FAR_LAMP, NEAR_LAMP = (0.85, 0.92, 1), (1, 0.7, 0.35)
WORDS = ["NOODLES", "RAMEN", "CAFE", "DINER", "OPEN", "24H", "BOOKS", "TEA", "SUSHI"]
GLYPHS = {   # a 3 x 5 neon font, top row first
    "A": ("010", "101", "111", "101", "101"), "B": ("110", "101", "110", "101", "110"), "C": ("011", "100", "100", "100", "011"),
    "D": ("110", "101", "101", "101", "110"), "E": ("111", "100", "110", "100", "111"), "F": ("111", "100", "110", "100", "100"),
    "H": ("101", "101", "111", "101", "101"), "I": ("111", "010", "010", "010", "111"), "K": ("101", "101", "110", "101", "101"),
    "L": ("100", "100", "100", "100", "111"), "M": ("101", "111", "111", "101", "101"), "N": ("110", "101", "101", "101", "101"),
    "O": ("010", "101", "101", "101", "010"), "P": ("110", "101", "110", "100", "100"), "R": ("110", "101", "110", "101", "101"),
    "S": ("011", "100", "010", "001", "110"), "T": ("111", "010", "010", "010", "010"), "U": ("101", "101", "101", "101", "111"),
    "2": ("110", "001", "010", "100", "111"), "4": ("101", "101", "111", "001", "001"),
}
M32 = 0xFFFFFFFF


def imul(a, b):
    return (a * b) & M32


class Rng:
    """mulberry32, bit for bit the same as the page's rng()."""

    def __init__(self, seed):
        self.a = seed & M32

    def __call__(self):
        self.a = (self.a + 0x6D2B79F5) & M32
        t = self.a
        t = imul(t ^ (t >> 15), t | 1)
        t ^= (t + imul(t ^ (t >> 7), t | 61)) & M32
        return ((t ^ (t >> 14)) & M32) / 4294967296

    def uniform(self, lo, hi):
        return lo + (hi - lo) * self()


def hash2(x, y):
    h = (imul(x & M32, 374761393) + imul(y & M32, 668265263)) & M32
    h = imul(h ^ (h >> 13), 1274126177)
    return ((h ^ (h >> 16)) & M32) / 4294967296


def vnoise(x, y):
    xi, yi = math.floor(x), math.floor(y)
    xf, yf = x - xi, y - yi
    u, v = xf * xf * (3 - 2 * xf), yf * yf * (3 - 2 * yf)
    a, b, c, d = hash2(xi, yi), hash2(xi + 1, yi), hash2(xi, yi + 1), hash2(xi + 1, yi + 1)
    return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v


def clamp(x, lo, hi):
    return min(hi, max(lo, x))


def hz(c, k):
    """Fade a colour toward the rain haze."""
    return (c[0] + (HAZE[0] - c[0]) * k, c[1] + (HAZE[1] - c[1]) * k, c[2] + (HAZE[2] - c[2]) * k)


def depth(y):
    """Perspective scale on the ground: 1 at the bottom edge, smaller toward the shops."""
    return clamp(1 - y / 45, 0.4, 1)


def drop_floor(z):
    """Where a drop at depth z lands: near drops on the near pavement, far ones by the shops."""
    return 1 + 25.5 * (1 - z)


class Obj:
    def __init__(self, **kw):
        self.__dict__.update(kw)


# ---- the street: everything stands at a fraction of the view's width W
def layout(W):
    return Obj(
        W=W,
        buildings=[(a * W, b * W, top, k) for a, b, top, k in
                   ((0, 0.17, 52, 1), (0.17, 0.36, 59, 0.8), (0.36, 0.5, 47, 0.9), (0.5, 0.71, 64, 0.75),
                    (0.71, 0.86, 50, 1), (0.86, 1, 56, 0.85))],                        # left, right, roof height, shade
        lamps=[(0.36 * W, FAR_PAVE + 0.4, 17), (0.5 * W, FAR_PAVE + 0.4, 17), (0.71 * W, FAR_PAVE + 0.4, 17)],   # far lamps
        near=(0.17 * W, 0.4, 50),                                                       # the near lamp: x, base y, height
        bollards=(0.36 * W, 0.56 * W, 0.78 * W),
    )


def skyline(L, x):
    for b in L.buildings:
        if b[0] <= x < b[1]:
            return b[2]
    return SHOP_Y


def sign_box(s):
    """Half width and half height of a sign's letters."""
    n = len(s.text)
    return (1.5 * s.px, (6 * n - 1) * s.px / 2) if s.vert else ((4 * n - 1) * s.px / 2, 2.5 * s.px)


def in_puddle(sim, x, y, m):
    for i, (px, py, rx, ry) in enumerate(sim.puddles):
        dx, dy = (x - px) / (rx + m), (y - py) / (ry + m)
        if dx * dx + dy * dy < 1:
            return i
    return -1


def make_ped(sim, side, x):
    r = sim.r
    d = -1 if r() < 0.5 else 1
    y = 2.2 + 2.4 * r() if side == 0 else FAR_PAVE + 0.9 + 1.2 * r()
    speed = r.uniform(1.4, 2.2)
    umb = math.floor(r() * len(UMBS))
    coat = math.floor(r() * len(COATS))
    walk = r() * TAU
    return Obj(side=side, x=x, y=y, dir=d, speed=speed, s=1 if side == 0 else 0.5, umb=umb, coat=coat, walk=walk)


def make_sim(aspect, seed=1, rain="rain"):
    Wu = WORLD_H * aspect
    sim = Obj(seed=seed, rain=rain, Wu=Wu, Hu=WORLD_H, t=0.0, r=Rng(seed * 977 + 13), L=layout(Wu),
              wind=RAIN[rain][1], haze=RAIN[rain][2], rk=RAIN[rain][3], shops=[], windows=[], signs=[], puddles=[],
              drops=[], rings=[], splashes=[], spray=[], bits=[], cars=[], peds=[], laneT=[0, 0], nextLane=0,
              nextFlick=0.0, bolt=None, boltT=0.0, flash=0.0, flashT=9.0)
    r = sim.r
    for _ in sim.L.buildings:
        sim.shops.append(math.floor(r() * len(SHOP_COLS)))
    for x0, x1, top, _ in sim.L.buildings:
        n, m = math.floor((x1 - x0 - 2) / 2.6), math.floor((top - FAS_Y1 - 2) / 3.4)
        left = x0 + (x1 - x0 - n * 2.6) / 2 + 0.65
        for j in range(m):
            for i in range(n):
                lit = r() < 0.5
                timer = r.uniform(6, 50)
                sim.windows.append(Obj(x=left + i * 2.6, y=FAS_Y1 + 1.4 + j * 3.4, lit=lit, level=1.0 if lit else 0.0,
                                       timer=timer, kind=r()))
    pool = list(WORDS)
    for x0, x1, _, _ in sim.L.buildings:   # a different sign over every shop
        fits = [w for w in pool if (4 * len(w) - 1) * SIGN_PX <= x1 - x0 - 3]
        if not fits:                                                       # a narrow view: the shortest words, drawn smaller
            m = min(len(w) for w in pool)
            fits = [w for w in pool if len(w) == m]
        text = fits[math.floor(r() * len(fits))]
        pool.remove(text)
        col = NEON[math.floor(r() * len(NEON))]
        sim.signs.append(Obj(text=text, vert=False, x=(x0 + x1) / 2, y=(AWN_Y1 + FAS_Y1) / 2, px=max(0.2, min(SIGN_PX, (x1 - x0 - 3) / (4 * len(text) - 1))), col=col, on=True,
                             level=1.0, flick=0.0, bad=-1))
    for i, text in ((1, "HOTEL"), (3, "BAR")):   # and two hanging down the taller buildings
        _, x1, top, _ = sim.L.buildings[i]
        h = (6 * len(text) - 1) * VSIGN_PX
        col = NEON[math.floor(r() * len(NEON))]
        sim.signs.append(Obj(text=text, vert=True, x=x1 - 1.8, y=min(top, 58) - 3.5 - h / 2, px=VSIGN_PX, col=col, on=True,
                             level=1.0, flick=0.0, bad=-1))
    bs = sim.signs[math.floor(r() * len(sim.signs))]   # one sign has a letter on its way out
    bs.bad = math.floor(r() * len(bs.text))
    sim.nextFlick = r.uniform(4, 10)
    for k in range(3):   # puddles: x, y, half width, half height
        x = (0.12 + 0.3 * k + 0.12 * r()) * Wu
        y = 1.5 + 4 * r()
        rx = 4 + 4 * r()
        ry = 0.8 + 0.6 * r()
        sim.puddles.append((x, y, rx, ry))
    for k in range(4):
        x = (0.08 + 0.23 * k + 0.1 * r()) * Wu
        y = ROAD_Y0 + 0.6 + 12 * r()
        rx = 2.5 + 3 * r()
        ry = 0.5 + 0.4 * r()
        sim.puddles.append((x, y, rx, ry))
    for k in range(2):
        x = (0.2 + 0.45 * k + 0.2 * r()) * Wu
        y = FAR_PAVE + 0.8 + 1.5 * r()
        rx = 1.5 + 1.5 * r()
        ry = 0.3 + 0.2 * r()
        sim.puddles.append((x, y, rx, ry))
    for _ in range(MAX_DROPS):
        z = r()
        x = r() * Wu
        fl = drop_floor(z)
        y = fl + r() * (WORLD_H + 8 - fl)
        sim.drops.append(Obj(x=x, y=y, z=z))
    for _ in range(2):
        sim.peds.append(make_ped(sim, 0, r() * Wu))
    for _ in range(6):
        sim.peds.append(make_ped(sim, 1, r() * Wu))
    a = r.uniform(CAR_FIRST[0], CAR_FIRST[1])
    sim.laneT = [a, r.uniform(CAR_FIRST[0], CAR_FIRST[1]) + 2]
    sim.boltT = r.uniform(5, 12)
    return sim


def set_rain(sim, mode):
    if mode in RAIN_MODES:
        sim.rain = mode


def land(sim, x, y):
    """A drop hits the ground: a ring in a puddle, otherwise now and then a little splash."""
    r = sim.r
    if x < 0 or x > sim.Wu:
        return
    if in_puddle(sim, x, y, 0) >= 0:
        if len(sim.rings) < MAX_RINGS:
            sim.rings.append(Obj(x=x, y=y, age=0.0, life=0.7, rmax=(0.5 + 0.7 * r()) * depth(y) * 2))
    elif r() < 0.25 + 0.35 * sim.rk and len(sim.splashes) < MAX_SPLASH:
        sim.splashes.append(Obj(x=x, y=y, age=0.0))


def step_drops(sim, dt):
    n, r = RAIN[sim.rain][0], sim.r
    for i in range(n):
        d = sim.drops[i]
        d.x += sim.wind * (0.5 + 0.5 * d.z) * dt
        d.y -= (26 + 30 * d.z) * dt
        fl = drop_floor(d.z)
        if d.y < fl:
            land(sim, d.x, fl)
            d.y = WORLD_H + 2 + r() * 6
            d.x = r() * sim.Wu
        if d.x > sim.Wu + 3:
            d.x -= sim.Wu + 6
        elif d.x < -3:
            d.x += sim.Wu + 6


def step_rings(sim, dt):
    for g in sim.rings:
        g.age += dt
    sim.rings = [g for g in sim.rings if g.age < g.life]
    for p in sim.splashes:
        p.age += dt
    sim.splashes = [p for p in sim.splashes if p.age < 0.2]
    for b in sim.bits:
        b.x += b.vx * dt
        b.y += b.vy * dt
        b.vy -= 22 * dt
        b.age += dt
    sim.bits = [b for b in sim.bits if not (b.vy < 0 and b.y < b.y0)]


def step_windows(sim, dt):
    r = sim.r
    for w in sim.windows:
        w.timer -= dt
        if w.timer <= 0:
            w.lit = not w.lit
            w.timer = r.uniform(8, 60)
        w.level += ((1 if w.lit else 0) - w.level) * min(1, dt * 2.5)


def step_signs(sim, dt):
    sim.nextFlick -= dt
    if sim.nextFlick <= 0:                      # now and then a sign stutters on its own
        k = math.floor(sim.r() * len(sim.signs))
        if sim.signs[k].on:
            sim.signs[k].flick = sim.r.uniform(0.6, 1.8)
        sim.nextFlick = sim.r.uniform(5, 14)
    for k, s in enumerate(sim.signs):
        s.flick = max(0, s.flick - dt)
        target = 1 if s.on else 0
        if s.flick > 0:
            target = (1 if s.on else 0.4) * (1 if hash2(math.floor(sim.t * 16), k * 7 + 3) > 0.4 else 0.1)
        s.level += (target - s.level) * min(1, dt * 20)


def toggle_sign(sim, k):
    s = sim.signs[k]
    s.on = not s.on
    s.flick = 0.5
    return "the %s sign switched %s" % (s.text, "on" if s.on else "off")


def lane_clear(sim, lane):
    for c in sim.cars:
        if c.lane != lane:
            continue
        rear = c.x - c.dir * c.len * c.s
        if (rear < 6) if c.dir > 0 else (rear > sim.Wu - 6):
            return False
    return True


def spawn_car(sim, lane):
    r, d, s = sim.r, LANES[lane][1], LANES[lane][2]
    kind = math.floor(r() * 3)
    col = CAR_COLS[math.floor(r() * len(CAR_COLS))]
    speed = r.uniform(13, 20) * s
    for c in sim.cars:
        if c.lane == lane:
            speed = min(speed, c.speed)       # never catch up with the car ahead
    sim.cars.append(Obj(lane=lane, x=-2 if d > 0 else sim.Wu + 2, dir=d, s=s, len=CAR_LEN[kind], kind=kind,
                        col=TAXI if kind == 1 else col, speed=speed, spray=0.0))


def step_cars(sim, dt):
    r = sim.r
    for lane in range(2):
        sim.laneT[lane] -= dt
        if sim.laneT[lane] <= 0:
            if lane_clear(sim, lane):
                spawn_car(sim, lane)
                sim.laneT[lane] = r.uniform(CAR_GAP[0], CAR_GAP[1])
            else:
                sim.laneT[lane] = 0.5
    for c in sim.cars:
        c.x += c.dir * c.speed * dt
        if sim.rk <= 0.2:
            continue
        c.spray += dt * 30 * sim.rk
        while c.spray >= 1:                   # spray thrown up behind the back wheel
            c.spray -= 1
            ly, wx = LANES[c.lane][0], c.x - c.dir * (c.len - 3.2) * c.s
            x = wx - c.dir * r() * 1.5 * c.s
            vx = c.dir * c.speed * (0.15 + 0.35 * r())
            vy = (1.5 + 3.5 * r()) * c.s
            life = 0.35 + 0.3 * r()
            sim.spray.append(Obj(x=x, y=ly + 0.3 * c.s, vx=vx, vy=vy, age=0.0, life=life, s=c.s))
            if len(sim.spray) > MAX_SPRAY:
                sim.spray.pop(0)
    sim.cars = [c for c in sim.cars if (c.x - c.len * c.s < sim.Wu + 2 if c.dir > 0 else c.x + c.len * c.s > -2)]


def step_spray(sim, dt):
    for p in sim.spray:
        p.age += dt
        p.x += p.vx * dt
        p.y += p.vy * dt
        p.vy -= 16 * p.s * dt
    sim.spray = [p for p in sim.spray if p.age < p.life]


def send_car(sim):
    lane = sim.nextLane
    sim.nextLane = 1 - lane
    sim.laneT[lane] = 0
    return "a car is coming from the left" if lane == 0 else "a car is coming from the right"


def step_peds(sim, dt):
    r = sim.r
    for p in sim.peds:
        p.x += p.dir * p.speed * p.s * dt
        p.walk += p.speed * dt * 2.6
        m = 5 * p.s
        if p.x > sim.Wu + m or p.x < -m:        # gone round the corner: someone new comes in on the other side
            p.x = -m if p.dir > 0 else sim.Wu + m
            p.umb = math.floor(r() * len(UMBS))
            p.coat = math.floor(r() * len(COATS))
            p.speed = r.uniform(1.4, 2.2)


def strike(sim):
    r = sim.r
    x0 = r.uniform(0.15, 0.85) * sim.Wu
    main, branch = [(x0, WORLD_H + 1)], []
    x = x0
    for k in range(1, 13):
        x += (r() - 0.5) * 3.4
        main.append((x, WORLD_H + 1 - k * 2.2))
    bx = main[4][0]
    lean = -1 if r() < 0.5 else 1
    branch.append((bx, main[4][1]))
    for k in range(1, 6):
        bx += lean * (0.6 + 1.2 * r())
        branch.append((bx, main[4][1] - k * 1.6))
    sim.bolt = Obj(main=main, branch=branch)
    sim.flashT = 0.0


def step_bolt(sim, dt):
    sim.flashT += dt
    if sim.rain == "downpour":
        sim.boltT -= dt
        if sim.boltT <= 0:
            strike(sim)
            sim.boltT = sim.r.uniform(7, 18)
    f = sim.flashT
    sim.flash = math.exp(-f * 7) + (0.7 * math.exp(-(f - 0.16) * 9) if f > 0.16 else 0) if f < 1.2 else 0
    if f > 0.5:
        sim.bolt = None


def step_sim(sim, dt):
    sim.t += dt
    P = RAIN[sim.rain]
    gust = 1 + 0.4 * math.sin(sim.t * 0.5) + 0.2 * math.sin(sim.t * 1.9) if sim.rain == "downpour" else 1
    sim.wind += (P[1] * gust - sim.wind) * min(1, dt * 0.8)
    sim.haze += (P[2] - sim.haze) * min(1, dt * 0.6)
    sim.rk += (P[3] - sim.rk) * min(1, dt * 0.6)
    step_drops(sim, dt)
    step_rings(sim, dt)
    step_windows(sim, dt)
    step_signs(sim, dt)
    step_cars(sim, dt)
    step_spray(sim, dt)
    step_peds(sim, dt)
    step_bolt(sim, dt)


def poke(sim, x, y):
    """A click at (x, y): the sign under it switches off or on, or the puddle under it splashes."""
    for k, s in enumerate(sim.signs):
        hw, hh = sign_box(s)
        if abs(x - s.x) < hw + SIGN_HIT and abs(y - s.y) < hh + SIGN_HIT:
            return toggle_sign(sim, k)
    if in_puddle(sim, x, y, 1) >= 0:
        r, s = sim.r, depth(y)
        for k in range(5):
            sim.rings.append(Obj(x=x, y=y, age=-0.16 * k, life=1.6, rmax=(2.5 + k) * s * 1.4))
        for _ in range(28):
            a = r.uniform(0.15, math.pi - 0.15)
            v = r.uniform(5, 11) * s
            sim.bits.append(Obj(x=x, y=y, y0=y, vx=math.cos(a) * v, vy=math.sin(a) * v * 1.2, age=0.0))
        while len(sim.rings) > MAX_RINGS:
            sim.rings.pop(0)
        while len(sim.bits) > MAX_BITS:
            sim.bits.pop(0)
        return "splash"
    return "click a puddle or a neon sign"


def light_at(sim, x, y):
    """Coloured light from the signs and lamps at (x, y), used to light the rain and the umbrellas."""
    lr = lg = lb = 0
    for s in sim.signs:
        if s.level < 0.02:
            continue
        hw, hh = sign_box(s)
        dx, dy = (x - s.x) / (hw + 4), (y - s.y) / (hh + 4)
        f = s.level * math.exp(-(dx * dx + dy * dy))
        lr += s.col[0] * f
        lg += s.col[1] * f
        lb += s.col[2] * f
    for lx, base, h in sim.L.lamps:
        dx, dy = x - lx - 1.9, y - base - h
        f = 0.7 * math.exp(-(dx * dx + dy * dy) / 36)
        lr += FAR_LAMP[0] * f
        lg += FAR_LAMP[1] * f
        lb += FAR_LAMP[2] * f
    nx, nb, nh = sim.L.near
    dx, dy = x - nx - 5.6, y - nb - nh
    f = math.exp(-(dx * dx + dy * dy) / 150)
    return (lr + NEAR_LAMP[0] * f, lg + NEAR_LAMP[1] * f, lb + NEAR_LAMP[2] * f)


def signs_on(sim):
    return sum(1 for s in sim.signs if s.on)


def windows_lit(sim):
    return sum(1 for w in sim.windows if w.lit)


def car_text(sim):
    n, nxt = len(sim.cars), max(0, math.ceil(min(sim.laneT[0], sim.laneT[1])))
    return "%d %s · next car in %d s" % (n, "car" if n == 1 else "cars", nxt)


def status_text(sim):
    return "rainy city · %s · signs %d/%d lit · windows %d/%d lit · %s" % (
        sim.rain, signs_on(sim), len(sim.signs), windows_lit(sim), len(sim.windows), car_text(sim))


# ---- drawing as points: push(x, y, r, g, b, size, layer). Layers, back to front: 0 windows, signs, lightning and the far
# walkers, 1 far lamp posts (static), 2 ripples, splashes, cars, spray and the near walkers, 3 the near lamp post and
# bollards (static), 4 rain, 5 soft additive glow.
IRON = (0.03, 0.035, 0.045)


def fill(push, x0, x1, y0, y1, step, col, size, layer):
    y = y0 + step / 2
    while y < y1:
        x = x0 + step / 2
        while x < x1:
            push(x, y, col[0], col[1], col[2], size, layer)
            x += step
        y += step


def emit_posts(sim, push):
    for x, base, h in sim.L.lamps:
        top = base + h
        fill(push, x - 0.2, x + 0.2, base, top, 0.25, IRON, 0.3, 1)
        fill(push, x - 0.35, x + 0.35, base, base + 1.2, 0.25, IRON, 0.3, 1)
        u = 0
        while u <= 1 + 1e-9:
            push(x + 1.9 * u, top + 0.35 * math.sin(u * math.pi), IRON[0], IRON[1], IRON[2], 0.3, 1)
            u += 0.05
        fill(push, x + 1.1, x + 2.7, top - 0.35, top + 0.15, 0.2, (0.85, 0.9, 0.95), 0.25, 1)


def emit_near(sim, push):
    x, base, h = sim.L.near
    top = base + h
    fill(push, x - 1.2, x + 1.2, base, base + 3, 0.3, IRON, 0.36, 3)
    y = base + 3
    while y < top:
        u = -0.6
        while u < 0.6 + 1e-9:
            k = 0.07 + 0.05 * max(0, 1 - abs(y - top) / 30) if u > 0.2 else 0   # the lamp catches the post's right edge
            push(x + u, y, IRON[0] + k, IRON[1] + k * 0.7, IRON[2] + k * 0.4, 0.36, 3)
            u += 0.3
        y += 0.3
    u = 0
    while u <= 1 + 1e-9:
        push(x + 5.6 * u, top + math.sin(u * math.pi) - 0.3 * u, IRON[0], IRON[1], IRON[2], 0.5, 3)
        u += 0.02
    fill(push, x + 4.6, x + 6.6, top - 0.9, top - 0.2, 0.25, (1, 0.82, 0.5), 0.3, 3)
    for bx in sim.L.bollards:
        fill(push, bx - 0.45, bx + 0.45, 4.8, 8.2, 0.3, IRON, 0.34, 3)
        fill(push, bx - 0.45, bx + 0.45, 7.3, 7.7, 0.3, (0.5, 0.5, 0.52), 0.34, 3)


def emit_static(sim, push):
    """The parts that never move, drawn once per layout."""
    emit_posts(sim, push)
    emit_near(sim, push)


WIN, WIN_DARK = ((1, 0.62, 0.3), (1, 0.82, 0.5), (0.5, 0.65, 0.95)), (0.03, 0.035, 0.05)


def emit_windows(sim, push):
    for i, w in enumerate(sim.windows):
        kind = 0 if w.kind < 0.5 else 1 if w.kind < 0.85 else 2 if w.kind < 0.95 else 0
        k = w.level
        if kind == 2:
            k *= 0.6 + 0.4 * vnoise(sim.t * 2.5, i * 1.7)                           # a television
        elif w.kind >= 0.95:
            k *= 1 if hash2(math.floor(sim.t * 10), i) > 0.3 else 0.2               # a failing bulb
        c = WIN[kind]
        col = hz((WIN_DARK[0] + (c[0] - WIN_DARK[0]) * k, WIN_DARK[1] + (c[1] - WIN_DARK[1]) * k,
                  WIN_DARK[2] + (c[2] - WIN_DARK[2]) * k), 0.1 + sim.haze * 0.4)
        for a in range(2):
            for b in range(3):
                push(w.x + 0.33 + a * 0.65, w.y + 0.3 + b * 0.6, col[0], col[1], col[2], 0.66, 0)


def emit_signs(sim, push):
    for k, s in enumerate(sim.signs):
        hw, hh = sign_box(s)
        px = s.px
        lv = s.level * (0.9 + 0.1 * hash2(math.floor(sim.t * 24), k + 40))   # the neon hums
        if s.vert:
            fill(push, s.x - hw - 0.5, s.x + hw + 0.5, s.y - hh - 0.6, s.y + hh + 0.6, 0.35, (0.03, 0.03, 0.035), 0.4, 0)
        for i, ch in enumerate(s.text):
            lk = lv
            if i == s.bad:
                lk *= 1 if hash2(math.floor(sim.t * 5), 77) > 0.4 else 0.08

            def tube(c):                                                    # dark glass when off, a white-hot core when lit
                return 0.1 * (1 - lk) + c * lk + 0.22 * lk * lk

            cr, cg, cb = tube(s.col[0]), tube(s.col[1]), tube(s.col[2])
            g = GLYPHS[ch]
            ox = s.x - hw if s.vert else s.x - hw + i * 4 * px
            oy = s.y + hh - i * 6 * px if s.vert else s.y + hh
            for j in range(5):
                for c in range(3):
                    if g[j][c] != "1":
                        continue
                    for a in range(2):
                        for b in range(2):
                            push(ox + (c + 0.25 + 0.5 * a) * px, oy - (j + 0.25 + 0.5 * b) * px, cr, cg, cb, 0.6 * px, 0)
        if lv > 0.02:                                                       # the glow it casts on the wall and the rain
            gr, gg, gb = s.col[0] * 0.16 * lv, s.col[1] * 0.16 * lv, s.col[2] * 0.16 * lv
            if s.vert:
                y = s.y - hh
                while y <= s.y + hh + 1e-9:
                    push(s.x, y, gr, gg, gb, 7, 5)
                    y += 2.2
            else:
                x = s.x - hw
                while x <= s.x + hw + 1e-9:
                    push(x, s.y, gr, gg, gb, 7, 5)
                    x += 2.2


def emit_bolt(sim, push):
    if not sim.bolt or sim.flash < 0.05:
        return
    k = min(1, sim.flash * 1.3)
    for pts in (sim.bolt.main, sim.bolt.branch):
        for i in range(len(pts) - 1):
            (x0, y0), (x1, y1) = pts[i], pts[i + 1]
            n = max(1, math.ceil(math.hypot(x1 - x0, y1 - y0) / 0.3 - 1e-9))
            for a in range(n + 1):
                x, y = x0 + (x1 - x0) * a / n, y0 + (y1 - y0) * a / n
                if y > skyline(sim.L, x):                                    # only where the sky shows
                    push(x, y, 0.85 * k, 0.88 * k, k, 0.45, 0)


def emit_ped(sim, p, push, layer):
    s, d, st, umb = p.s, p.dir, 0.26, UMBS[p.umb]
    lt = light_at(sim, p.x, p.y + 11 * s)
    C0 = COATS[p.coat]
    C, LEG = (C0[0] + 0.15 * lt[0], C0[1] + 0.15 * lt[1], C0[2] + 0.15 * lt[2]), (0.08, 0.08, 0.09)

    def dot(u, v, c):
        push(p.x + d * u * s, p.y + v * s, c[0], c[1], c[2], 0.34 * s, layer)

    for k in range(2):
        sw = 0.5 * math.sin(p.walk + k * math.pi)
        v = 0
        while v < 4:
            dot(sw * (1 - v / 4) + (0.2 if k else -0.2), v, LEG)
            v += st
    v = 3.6
    while v < 8:
        hw = 1.05 - 0.2 * (v - 3.6) / 4.4
        u = -hw
        while u < hw:
            dot(u, v, (C[0] * 1.5 + 0.35 * lt[0] + 0.05, C[1] * 1.5 + 0.35 * lt[1] + 0.05, C[2] * 1.5 + 0.35 * lt[2] + 0.05)
                if u > hw - 0.35 else C)                                     # a lit edge
            u += st
        v += st
    v = 8.05
    while v < 9.3:
        u = -0.6
        while u < 0.62:
            if math.hypot(u - 0.05, v - 8.65) < 0.62:
                dot(u, v, (0.08, 0.06, 0.05) if v > 8.75 else (0.42, 0.3, 0.24))
            u += st
        v += st
    v = 7.4
    while v < 12:                                                          # the shaft
        dot(0.25, v, (0.08, 0.08, 0.09))
        v += st
    R, H, v0 = 3.3, 1.9, 10.1
    v = v0 - 0.35
    while v < v0 + H:
        u = -R
        while u <= R:
            sn = abs(math.sin(u * math.pi / (R * 0.5)))
            top, bot = v0 + H * math.sqrt(max(0, 1 - (u / R) * (u / R))), v0 - 0.3 * (1 - sn)   # rib tips hang lowest
            if bot <= v <= top:
                k = (0.5 + 0.5 * (v - v0) / H) * (0.65 if sn < 0.15 else 1)
                dot(u, v, (umb[0] * k + 0.2 * lt[0], umb[1] * k + 0.2 * lt[1], umb[2] * k + 0.2 * lt[2]))
            u += st
        v += st


def emit_rings(sim, push):
    for g in sim.rings:
        if g.age < 0:
            continue
        p = g.age / g.life
        R, k, s = g.rmax * (1 - (1 - p) * (1 - p)), (1 - p) * 0.6, depth(g.y)
        n = max(8, math.ceil(R * 9))
        for i in range(n):
            a = i / n * TAU
            push(g.x + math.cos(a) * R, g.y + math.sin(a) * R * 0.3, 0.05 + 0.5 * k, 0.05 + 0.57 * k, 0.07 + 0.68 * k, 0.26 * s, 2)
    for p in sim.splashes:
        s, f = depth(p.y), 1 - p.age / 0.2
        h = 0.25 * s * (1 + p.age * 4)
        push(p.x - 0.25 * s, p.y + h, 0.4 * f, 0.45 * f, 0.55 * f, 0.22 * s, 2)
        push(p.x + 0.25 * s, p.y + h, 0.4 * f, 0.45 * f, 0.55 * f, 0.22 * s, 2)
    for b in sim.bits:
        push(b.x, b.y, 0.55, 0.65, 0.8, 0.3 * depth(b.y0), 2)


def emit_car(sim, c, push):
    s, ly, L, st, van = c.s, LANES[c.lane][0], c.len, 0.34, c.kind == 2
    lt = light_at(sim, c.x - c.dir * L * s / 2, ly + 4 * s)
    B = (c.col[0] + 0.2 * lt[0], c.col[1] + 0.2 * lt[1], c.col[2] + 0.2 * lt[2])   # paint catches the neon
    GLASS, DARK, HUB = (0.1 + 0.3 * lt[0], 0.13 + 0.3 * lt[1], 0.17 + 0.3 * lt[2]), (0.02, 0.02, 0.025), (0.22, 0.22, 0.24)

    def at(u, v, col):
        push(c.x - c.dir * (L - u) * s, ly + v * s, col[0], col[1], col[2], 0.42 * s, 2)

    roof, mid = 6 if van else 4.9, (3.4 + L - 4.2) / 2
    v = 0.2
    while v < roof:
        u = 0.2
        while u < L:
            w1, w2 = math.hypot(u - 3.2, v - 1.05), math.hypot(u - (L - 3.4), v - 1.05)
            col = None
            if w1 < 1.05 or w2 < 1.05:
                col = HUB if w1 < 0.45 or w2 < 0.45 else DARK
            elif v < 0.8:
                pass
            elif u > L - 0.7 and 1.8 < v < 2.6:
                col = (1, 0.95, 0.8)                                                 # headlight
            elif u < 0.9 and 2 < v < 2.7:
                col = (1, 0.1, 0.08)                                                 # tail light
            elif v < 1.2:
                col = (0.06, 0.06, 0.07)                                             # bumpers and sills
            elif van:
                if u > L - 2.2 and v > 6 - (u - (L - 2.2)) * 1.2:
                    pass                                                             # the sloping nose
                elif 3.6 < v < 5.4 and (L - 4 < u < L - 1 or (1.5 < u < L - 5 and (u - 1.5) % 3 > 0.4)):
                    col = GLASS
                else:
                    col = (B[0] * 0.7, B[1] * 0.7, B[2] * 0.7) if v < 1.8 else B
            elif v < 2.9:
                if u > L - 1 and v > 2.9 - (u - (L - 1)) * 0.8:
                    pass                                                             # the bonnet slopes down
                elif v > 2.55:
                    col = (min(1, B[0] * 1.4 + 0.05), min(1, B[1] * 1.4 + 0.05), min(1, B[2] * 1.4 + 0.05))
                else:
                    col = (B[0] * 0.7, B[1] * 0.7, B[2] * 0.7) if v < 1.8 else B
            elif u < 3.4 + (v - 2.9) * 0.9 or u > L - 4.2 - (v - 2.9) * 1.3:
                pass                                                                 # the sloping back and front windows
            elif v > 4.6:
                col = B                                                              # roof
            elif v > 3.2 and abs(u - mid) > 0.35:
                col = GLASS
            else:
                col = (B[0] * 0.8, B[1] * 0.8, B[2] * 0.8)
            if col is not None:
                at(u, v, col)
            u += st
        v += st
    if c.kind == 1:                                                                  # the taxi light
        u = L / 2 - 1.2
        while u < L / 2 + 0.6:
            v = 4.95
            while v < 5.6:
                at(u, v, (1, 0.8, 0.3))
                v += st
            u += st
    push(c.x + c.dir * 0.4 * s, ly + 2.2 * s, 0.85, 0.8, 0.65, 9 * s, 5)
    push(c.x - c.dir * (L + 0.2) * s, ly + 2.35 * s, 0.6, 0.03, 0.02, 4.5 * s, 5)


def emit_spray(sim, push):
    for p in sim.spray:
        k = 1 - p.age / p.life
        push(p.x, p.y, 0.1 + 0.4 * k, 0.1 + 0.45 * k, 0.12 + 0.5 * k, (0.35 + 0.3 * p.age) * p.s, 2)


def emit_drops(sim, push):
    n = RAIN[sim.rain][0]
    for i in range(n):
        d = sim.drops[i]
        lt, k, ln = light_at(sim, d.x, d.y), 0.22 + 0.38 * d.z, 1.6 + 3.4 * d.z
        slant, size, gl = sim.wind * (0.5 + 0.5 * d.z) / (26 + 30 * d.z), 0.26 + 0.26 * d.z, 0.7 * (0.4 + 0.6 * d.z)
        for j in range(5):
            t = j / 4
            f = 1 - 0.45 * t
            push(d.x - slant * ln * t, d.y + ln * t, min(1.4, (0.45 * k + gl * lt[0]) * f), min(1.4, (0.5 * k + gl * lt[1]) * f),
                 min(1.4, (0.6 * k + gl * lt[2]) * f), size, 4)


def emit_lamp_glow(sim, push):
    for x, base, h in sim.L.lamps:
        push(x + 1.9, base + h - 0.1, 0.45, 0.5, 0.58, 9, 5)
        push(x + 1.9, base + h - 0.1, 0.8, 0.85, 0.9, 2.6, 5)
    nx, nb, nh = sim.L.near
    push(nx + 5.6, nb + nh - 0.6, 0.7, 0.46, 0.2, 24, 5)
    push(nx + 5.6, nb + nh - 0.6, 1, 0.8, 0.5, 6, 5)


def emit_dynamic(sim, push):
    """The parts that move or change, every frame."""
    emit_windows(sim, push)
    emit_signs(sim, push)
    emit_bolt(sim, push)
    for p in sim.peds:
        if p.side == 1:
            emit_ped(sim, p, push, 0)
    emit_rings(sim, push)
    for lane in (1, 0):
        for c in sim.cars:
            if c.lane == lane:
                emit_car(sim, c, push)
    emit_spray(sim, push)
    for p in sim.peds:
        if p.side == 0:
            emit_ped(sim, p, push, 2)
    emit_drops(sim, push)
    emit_lamp_glow(sim, push)


# ---------- terminal rendering (ports the page's street shader; static cells are cached) ----------
RAMP = " .,:-~=+*vxo%#&W@"
BG = (5, 4, 11)
SEED = 1
FPS = 24
MIN_W, MIN_H = 40, 16
FLASH = (0.55, 0.58, 0.75)
FLOOR = 0.07
MOUSE_ON, MOUSE_OFF = "\x1b[?1000h\x1b[?1006h", "\x1b[?1000l\x1b[?1006l"   # SGR click reports
MOUSE_RE = re.compile(r"\x1b\[<(\d+);(\d+);(\d+)([Mm])")
ESC_PREFIX_RE = re.compile(r"\x1b[\[O](<[\d;]*)?")


def fract(v):
    return v - math.floor(v)


def mix3(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def refl(x, y, sx, sy, hw, ym):
    """A light at (sx, sy), hw wide, standing on the line ym, seen in the wet ground below that line: a long soft streak."""
    if y >= ym:
        return 0.0
    d, h = ym - y, sy - ym
    yi = ym - h * 0.7
    a, b = (x - sx) / (hw + 0.5 + 0.04 * d), (y - yi) / (1.0 + 0.3 * h + 0.35 * d)
    return 0.6 * math.exp(-a * a - b * b)


def pool(alb, c, w):
    return (w * (alb[0] * c[0] * 1.6 + c[0] * 0.3), w * (alb[1] * c[1] * 1.6 + c[1] * 0.3), w * (alb[2] * c[2] * 1.6 + c[2] * 0.3))


def street(sim, x, y):
    """The page's street shader at one point, without the parts that change.
    Returns (colour, wet, static reflection, sign reflection weights, haze weight, flash weight)."""
    L = sim.L
    if y >= SHOP_Y:                                                         # sky, far towers, the street's buildings and shops
        t = (y - SHOP_Y) / (sim.Hu - SHOP_Y)
        sk = clamp((y - 44) / 18, 0, 1)
        col = mix3((0.26, 0.11, 0.19), (0.08, 0.05, 0.12), sk * sk * (3 - 2 * sk))
        n = 0.08 * (vnoise(x * 0.07 + 7, y * 0.16) - 0.4) * (1 - 0.6 * t)  # low cloud lit by the city
        col = (col[0] + n, col[1] + n * 0.6, col[2] + n * 0.8)
        h, fk = 0.6 + 0.4 * (1 - t), 0.5 + 0.4 * t
        tw = SHOP_Y + 12 + 24 * hash2(math.floor(x / 5.5), 5)
        if y < tw:
            col = (0.1, 0.09, 0.12) if y > tw - 0.4 else (0.055, 0.045, 0.07)
            if hash2(math.floor(x * 1.3), math.floor(y * 0.8)) > 0.88:
                col = (0.32, 0.27, 0.2)
            h, fk = 0.95, 0.2
        for i, (bx0, bx1, top, bk) in enumerate(L.buildings):
            if x < bx0 or x >= bx1 or y >= top:
                continue
            sc = SHOP_COLS[sim.shops[i]]
            c = (0.028 * bk, 0.025 * bk, 0.038 * bk)
            if y > FAS_Y1 and fract((y - FAS_Y1) / 3.4) < 0.07:
                c = tuple(v * 1.5 for v in c)                                  # floor slabs
            if x < bx0 + 0.8 or x > bx1 - 0.5:
                c = tuple(v * 0.65 for v in c)                                 # the corners
            if y > top - 0.6:
                c = (0.12 * bk, 0.11 * bk, 0.14 * bk)                           # parapet
            if y < AWN_Y0:                                                     # the shopfront
                c = (0.018, 0.018, 0.022)
                if bx0 + 0.9 < x < bx1 - 3.9 and SHOP_Y + 1.0 < y < SHOP_Y + 6.2:
                    k = 0.36 + 0.14 * vnoise(x * 0.5, y * 0.7)
                    c = (sc[0] * k, sc[1] * k, sc[2] * k)
                    if fract((y - SHOP_Y - 1.0) / 1.3) < 0.16:
                        c = tuple(v * 0.45 for v in c)                         # shelves
                    if y < SHOP_Y + 1.6:
                        c = tuple(v * 0.6 for v in c)
                elif bx1 - 3.3 < x < bx1 - 0.9 and y < SHOP_Y + 6.2:
                    c = (sc[0] * 0.22, sc[1] * 0.22, sc[2] * 0.22)             # the glass door
                    if abs(x - (bx1 - 2.1)) < 0.12:
                        c = (0.02, 0.02, 0.02)
            elif y < AWN_Y1:                                                   # striped awning
                c = (sc[0] * 0.3 + 0.02, sc[1] * 0.3 + 0.02, sc[2] * 0.3 + 0.02) if fract(x / 1.4) < 0.5 else (0.09, 0.09, 0.1)
                if y < AWN_Y0 + 0.3:
                    c = tuple(v * 0.6 for v in c)
            elif y < FAS_Y1:
                c = (0.012, 0.012, 0.016)                                      # the fascia the sign hangs on
            col, h, fk = c, 0.7, 0.12
        return col, 0.0, (0.0, 0.0, 0.0), [], h, fk
    n = vnoise(x * 0.6, y * 1.4)                                            # the wet street
    if y >= FAR_PAVE:
        alb = tuple(v * (0.85 + 0.3 * n) for v in (0.07, 0.07, 0.085))
        if fract(x / 2.2) < 0.06 or fract((y - FAR_PAVE) / 1.05) < 0.08:
            alb = tuple(v * 0.6 for v in alb)
        if y < FAR_PAVE + 0.3:
            alb = (0.15, 0.15, 0.16)
        wet = 0.45
    elif y >= FAR_GUT:
        alb, wet = (0.025, 0.03, 0.04), 0.7
    elif y >= ROAD_Y0:
        alb = tuple(v * (0.75 + 0.5 * n) for v in (0.045, 0.05, 0.06))
        if abs(y - 16.4) < 0.22 and fract(x / 7.0) < 0.45:
            alb = (0.3, 0.29, 0.24)                                            # the dashed centre line
        if abs(y - ROAD_Y0 - 0.5) < 0.12:
            alb = (0.22, 0.22, 0.2)
        wet = 0.6
    elif y >= GUT_Y0:
        alb, wet = (0.02, 0.025, 0.035), 0.85
    elif y >= KERB_Y0:
        alb = tuple(v * (0.85 + 0.3 * n) for v in (0.13, 0.13, 0.14))
        if fract(x / 5.0) < 0.04:
            alb = tuple(v * 0.5 for v in alb)
        if y > GUT_Y0 - 0.25:
            alb = (0.26, 0.26, 0.27)                                           # the kerb's top edge
        wet = 0.2
    else:
        alb = tuple(v * (0.85 + 0.3 * n) for v in (0.09, 0.09, 0.105))
        row = math.floor(y / 2.2)
        if fract(x / 4.5 + (0.5 if row % 2 == 1 else 0.0)) < 0.03 or fract(y / 2.2) < 0.06:
            alb = tuple(v * 0.55 for v in alb)                                 # paving slabs
        wet = 0.4
    for px, py, rx, ry in sim.puddles:                                      # puddles: dark, mirror-like, a faint rim
        dx, dy = (x - px) / rx, (y - py) / ry
        e = dx * dx + dy * dy
        if e < 1:
            alb = tuple(v * 0.3 for v in alb)
            wet = 1.6
            if e > 0.8:
                alb = (alb[0] + 0.06, alb[1] + 0.065, alb[2] + 0.08)
    if hash2(math.floor(x * 3), math.floor(y * 3)) > 0.997:
        alb = (0.3, 0.33, 0.4)                                                 # glints
    col = list(alb)
    R = [0.0, 0.0, 0.0]
    for lx, base, lh in L.lamps:                                            # far lamps: pools and reflections
        dx, dy = (x - lx - 1.9) / 7, (y - base + 0.2) / 2.6
        p = pool(alb, FAR_LAMP, 0.8 * math.exp(-(dx * dx + dy * dy) * 1.2))
        col = [col[0] + p[0], col[1] + p[1], col[2] + p[2]]
        f = refl(x, y, lx + 1.9, base + lh, 0.7, base) * 0.9
        R = [R[0] + f * FAR_LAMP[0], R[1] + f * FAR_LAMP[1], R[2] + f * FAR_LAMP[2]]
    nx = L.near[0]
    dx, dy = (x - nx - 5.6) / 13, (y - 3.5) / 4.5
    p = pool(alb, NEAR_LAMP, math.exp(-(dx * dx + dy * dy) * 1.2))
    col = [col[0] + p[0], col[1] + p[1], col[2] + p[2]]
    for i, (bx0, bx1, _, _) in enumerate(L.buildings):                      # shop windows: light spilled on the pavement, reflections
        sc = SHOP_COLS[sim.shops[i]]
        cx, hw = (bx0 + 0.9 + bx1 - 3.9) * 0.5, (bx1 - 3.9 - bx0 - 0.9) * 0.5
        dx, dy = (x - cx) / (hw + 1.5), (y - FAR_PAVE - 1.2) / 1.8
        p = pool(alb, sc, 0.5 * math.exp(-(dx * dx + dy * dy)))
        col = [col[0] + p[0], col[1] + p[1], col[2] + p[2]]
        f = refl(x, y, cx, SHOP_Y + 3.7, hw, SHOP_Y) * 0.35
        R = [R[0] + f * sc[0], R[1] + f * sc[1], R[2] + f * sc[2]]
    sn = vnoise(x * 1.6, y * 0.2)
    streak = wet * (0.25 + 1.1 * sn * sn)                                   # the wet ground breaks the reflections into streaks
    signs = []
    for k, s in enumerate(sim.signs[:8]):                                   # the neon signs, scaled by their light each frame
        f = refl(x, y, s.x, s.y, sign_box(s)[0], SHOP_Y) * streak
        if f > 0.002:
            signs.append((k, f * s.col[0], f * s.col[1], f * s.col[2]))
    return col, wet, (R[0] * streak, R[1] * streak, R[2] * streak), signs, 0.12 + 0.5 * y / SHOP_Y, 0.08


class Canvas:
    """Everything that never moves, worked out once per terminal size: the street shader's colour, wetness, static
    reflections, sign reflection weights, haze and flash weights for every cell, and the lamp posts stamped into cells."""

    def __init__(self, W, rows, sim):
        self.W, self.rows = W, rows
        self.cu, self.ru = sim.Wu / W, WORLD_H / rows
        self.cells = []
        for r in range(rows):
            y = (rows - 1 - r + 0.5) * self.ru
            row = []
            for c in range(W):
                x = (c + 0.5) * self.cu
                col, wet, rs, signs, h, fk = street(sim, x, y)
                gut = None
                if GUT_Y0 <= y < ROAD_Y0 or FAR_GUT <= y < FAR_PAVE:      # water running in the gutters
                    gut = (1.0 if y < ROAD_Y0 else 0.6, x * 1.1 + 6 * vnoise(x * 0.3, y * 4))
                row.append((x, y, col, wet, rs, signs, h, fk, gut, x * 1.9 + y * 4.7, x * 0.7 - y * 2.9))
            self.cells.append(row)
        self.stamps = ({}, {})                                             # layer 1, layer 3: cell -> colour
        pick = {1: self.stamps[0], 3: self.stamps[1]}

        def push(x, y, r, g, b, size, layer):
            c, rr = self.cell(x, y)
            if 0 <= c < W and 0 <= rr < rows:
                pick[layer][(rr, c)] = (r, g, b)

        emit_static(sim, push)

    def cell(self, x, y):
        return math.floor(x / self.cu), self.rows - 1 - math.floor(y / self.ru)


def render(sim, cv):
    W, rows, cu, ru = cv.W, cv.rows, cv.cu, cv.ru
    t, rk = sim.t, sim.rk
    levels = [s.level for s in sim.signs]
    col, shim = [], []
    for crow in cv.cells:
        row, srow = [], []
        for x, y, base, wet, rs, signs, _, _, gut, a1, a2 in crow:
            cr, cg, cb = base
            sh = 0.0
            if wet:
                sh = 1 + rk * 0.35 * math.sin(a1 + t * 2.3) * math.sin(a2 - t * 1.3)   # rain on the water
                rr, rg, rb = rs
                for k, wr, wg, wb in signs:
                    lv = levels[k]
                    rr += lv * wr
                    rg += lv * wg
                    rb += lv * wb
                cr += sh * rr
                cg += sh * rg
                cb += sh * rb
            if gut:
                f = max(0.0, math.sin(gut[1] - t * 3.85)) ** 8 * rk * gut[0] * 0.3
                cr += f * 0.5
                cg += f * 0.6
                cb += f * 0.72
            row.append([cr, cg, cb])
            srow.append(sh * wet)
        col.append(row)
        shim.append(srow)

    for car in sim.cars[:8]:                                                # headlight beams, head and tail lights in the wet
        s, ly, d = car.s, LANES[car.lane][0], car.dir
        fx, rear = car.x, car.x - d * car.len * s
        xa, xb = min(fx, rear, fx + d * 26 * s) - 6, max(fx, rear, fx + d * 26 * s) + 6
        for c in range(max(0, math.floor(xa / cu)), min(W, math.floor(xb / cu) + 1)):
            x = (c + 0.5) * cu
            dd = (x - fx) * d
            for r in range(rows):
                y = (rows - 1 - r + 0.5) * ru
                if y >= ly + 9:
                    continue
                sw = shim[r][c]
                if not sw:
                    continue
                cell = col[r][c]
                if 0 < dd < 26 * s:
                    q, k = (y - ly - 0.4 * s) / (1.2 * s + 0.06 * dd), 1 - dd / (26 * s)
                    f = 0.55 * k * k * math.exp(-q * q)
                    cell[0] += f
                    cell[1] += f * 0.92
                    cell[2] += f * 0.75
                fh = refl(x, y, fx, ly + 2.2 * s, 0.4 * s, ly) * 1.3 * sw
                ft = refl(x, y, rear, ly + 2.35 * s, 0.4 * s, ly) * 1.1 * sw
                cell[0] += fh + ft
                cell[1] += fh * 0.92 + ft * 0.1
                cell[2] += fh * 0.75 + ft * 0.06

    hk, fl = sim.haze * 0.55, sim.flash
    for crow, row in zip(cv.cells, col):
        for cell, (_, _, _, _, _, _, h, fk, _, _, _) in zip(row, crow):
            tt = hk * h
            cell[0] += (HAZE[0] - cell[0]) * tt + fl * fk * FLASH[0]
            cell[1] += (HAZE[1] - cell[1]) * tt + fl * fk * FLASH[1]
            cell[2] += (HAZE[2] - cell[2]) * tt + fl * fk * FLASH[2]

    layers = ([], [], [], [], [], [])
    emit_dynamic(sim, lambda x, y, r, g, b, size, layer: layers[layer].append((x, y, r, g, b, size)))

    def put(pts):
        for x, y, r, g, b, _ in pts:
            c, rr = cv.cell(x, y)
            if 0 <= c < W and 0 <= rr < rows:
                col[rr][c] = [r, g, b]

    def stamp(st):
        for (rr, c), rgb in st.items():
            col[rr][c] = list(rgb)

    put(layers[0])
    stamp(cv.stamps[0])
    put(layers[2])
    stamp(cv.stamps[1])
    area = cu * ru
    for x, y, r, g, b, size in layers[4]:                                 # rain, blended by the share of the cell it covers
        c, rr = cv.cell(x, y)
        if 0 <= c < W and 0 <= rr < rows:
            a = min(1.0, size * size / area * 1.6)
            cell = col[rr][c]
            cell[0] += (r - cell[0]) * a
            cell[1] += (g - cell[1]) * a
            cell[2] += (b - cell[2]) * a
    for x, y, r, g, b, size in layers[5]:                                 # soft additive glow
        rad = size / 2
        ca0, rb = cv.cell(x - rad, y - rad)
        ca1, ra = cv.cell(x + rad, y + rad)
        for rr in range(max(0, ra), min(rows, rb + 1)):
            cy = (rows - 1 - rr + 0.5) * ru
            for c in range(max(0, ca0), min(W, ca1 + 1)):
                d = math.hypot((c + 0.5) * cu - x, cy - y) / rad
                if d < 1:
                    f = (1 - d) ** 2
                    cell = col[rr][c]
                    cell[0] += r * f
                    cell[1] += g * f
                    cell[2] += b * f

    chars, colours = [], []
    n = len(RAMP)
    for row in col:
        crow, ccol = [], []
        for rr, gg, bb in row:
            lum = max(rr, gg, bb)
            gl = (lum - FLOOR) / (1 - FLOOR)   # a black floor: big terminal cells turn faint haze into noise
            idx = int(min(0.999, max(0.0, gl ** 0.75 * 1.1 if gl > 0 else 0.0)) * n)
            crow.append(RAMP[idx])
            k = (0.45 + 0.75 * lum) / max(lum, 1e-3)
            ccol.append((min(255, max(0, int(rr * k * 255))), min(255, max(0, int(gg * k * 255))),
                         min(255, max(0, int(bb * k * 255)))))
        chars.append(crow)
        colours.append(ccol)
    return chars, colours


def status(sim, paused, W, last_click):
    line = " " + status_text(sim) + (" · paused" if paused else "") + (" · " + last_click if last_click else "")
    line += " · W C click Space R Q"
    return line[:W].ljust(W)


def to_ansi(ch, co, line):
    out = ["\x1b[H", "\x1b[48;2;%d;%d;%dm" % BG]
    last = None
    for crow, ccol in zip(ch, co):
        for s, rgb in zip(crow, ccol):
            if rgb != last:
                out.append("\x1b[38;2;%d;%d;%dm" % rgb)
                last = rgb
            out.append(s)
        out.append("\r\n")
    out.append("\x1b[38;2;138;129;153m" + line)
    return "".join(out)


_pending = ""   # unfinished escape sequence carried over to the next read


def read_keys(fd):
    """Return keys pressed since the last frame: names, plus ("mouse", b, x, y, down) for SGR mouse events."""
    global _pending
    fresh = ""
    while select.select([fd], [], [], 0)[0]:
        chunk = os.read(fd, 64)
        if not chunk:
            break
        fresh += chunk.decode(errors="ignore")
    data, _pending = _pending + fresh, ""
    keys, i = [], 0
    while i < len(data):
        if data[i] == "\x1b":
            if data[i + 1:i + 2] in ("[", "O") and data[i + 2:i + 3] in ("A", "B", "C", "D"):
                i += 3                                   # arrow keys do nothing here
                continue
            m = MOUSE_RE.match(data, i)
            if m:
                keys.append(("mouse", int(m[1]), int(m[2]), int(m[3]), m[4] == "M"))
                i = m.end()
                continue
            if fresh and ESC_PREFIX_RE.fullmatch(data, i):   # split mid-sequence: finish it next frame
                _pending = data[i:]
                break
            if data.startswith("\x1b[<", i):   # malformed mouse report: skip it, never treat it as Esc
                i += 3
                continue
            keys.append("esc")
        else:
            keys.append(data[i].lower())
        i += 1
    return keys


def parse_args(argv):
    ap = argparse.ArgumentParser(description="ASCII rainy city at night for the terminal.")
    ap.add_argument("--at", type=float, metavar="T", help="print one plain-text frame at T seconds and exit")
    ap.add_argument("--rain", choices=RAIN_MODES, default="rain", help="drizzle, rain or downpour (default rain)")
    return ap.parse_args(argv)


def view_size():
    W, H = shutil.get_terminal_size((100, 40))
    return W, H - 1                      # the last row is the status line


def main():
    args = parse_args(sys.argv[1:])
    rain = args.rain

    def new_sim(W, rows):
        return make_sim(W / (rows * 2), SEED, rain)   # a terminal cell is about twice as tall as it is wide

    if args.at is not None:
        W, rows = view_size()
        if W < MIN_W or rows < MIN_H - 1:
            print("Make the terminal at least %dx%d." % (MIN_W, MIN_H))
            return
        sim = new_sim(W, rows)
        while sim.t + 1e-9 < args.at:
            step_sim(sim, min(1 / 30, args.at - sim.t))
        ch, _ = render(sim, Canvas(W, rows, sim))
        print("\n".join("".join(r).rstrip() for r in ch))
        print(status(sim, False, W, "").rstrip())
        return

    out = sys.stdout
    fd = sys.stdin.fileno()
    old = None
    if termios and sys.stdin.isatty():
        old = termios.tcgetattr(fd)
        tty.setcbreak(fd)
    out.write("\x1b[?1049h\x1b[?25l\x1b[48;2;%d;%d;%dm\x1b[2J" % BG + (MOUSE_ON if old else ""))
    sim, cv, size, paused, last_click = None, None, None, False, ""
    last = time.monotonic()
    try:
        while True:
            now = time.monotonic()
            dt, last = min(0.1, now - last), now
            W, rows = view_size()
            if (W, rows) != size:
                size = (W, rows)
                out.write("\x1b[2J")
                if W >= MIN_W and rows >= MIN_H - 1:
                    sim = new_sim(W, rows)
                    cv = Canvas(W, rows, sim)
                    last = time.monotonic()        # building the view is not night time
                else:
                    sim = cv = None
            for k in read_keys(fd) if old else []:
                if isinstance(k, tuple):
                    _, b, x, y, down = k
                    if down and not b & 64 and not b & 3 and sim:   # left button press; wheel ignored
                        last_click = poke(sim, (x - 0.5) * cv.cu, (rows - (y - 0.5)) * cv.ru)
                    continue
                if k in ("q", "esc"):
                    return
                if not sim:
                    continue
                if k == " ":
                    paused = not paused
                elif k == "r":
                    sim, last_click = new_sim(W, rows), ""
                elif k == "w":
                    rain = RAIN_MODES[(RAIN_MODES.index(rain) + 1) % len(RAIN_MODES)]
                    set_rain(sim, rain)
                elif k == "c":
                    last_click = send_car(sim)
            if not sim:
                out.write("\x1b[H\x1b[38;2;255;255;255mMake the terminal at least %dx%d." % (MIN_W, MIN_H))
                out.flush()
                time.sleep(0.3)
                continue
            if not paused:
                step_sim(sim, dt)
            ch, co = render(sim, cv)
            out.write(to_ansi(ch, co, status(sim, paused, W, last_click)))
            out.flush()
            time.sleep(max(0.0, 1 / FPS - (time.monotonic() - now)))
    except KeyboardInterrupt:
        pass
    finally:
        if old:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
        out.write((MOUSE_OFF if old else "") + "\x1b[0m\x1b[2J\x1b[?25h\x1b[?1049l")
        out.flush()


if __name__ == "__main__":
    main()
