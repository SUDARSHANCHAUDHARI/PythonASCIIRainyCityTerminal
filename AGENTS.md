# PythonASCIIRainyCityTerminal Repository Instructions

## Scope

PythonASCIIRainyCityTerminal is a single Python 3 script, `rainy_city.py`, that draws a neon city street on a rainy night in the terminal with 24-bit ANSI colour. It uses the standard library only and has no build step. Do not add third-party packages, a framework, a backend or analytics unless the project owner explicitly asks.

## Behavior contracts

- Standard library only. `termios` and `tty` are optional: without them (non-POSIX) the night plays without keyboard or mouse controls.
- The simulation (from `TAU` down to `emit_dynamic`) is a line-for-line port of the `SIM-START` ... `SIM-END` block in the three.js page (`ThreeJSASCIIRainyCity/index.html`): same constants, same mulberry32 `Rng`, same `hash2` and `vnoise`, same step order, the same order of random draws and the same emitters, so the same seed gives the same signs, windows, puddles, cars, walkers, lightning and raindrops in both. Keep the two in step.
- The view is `WORLD_H` = 60 units tall with y up from the bottom edge, and as wide as the terminal's shape allows; a terminal cell counts as twice as tall as it is wide. Everything in `layout(W)` stands at a fraction of the width, so a resize starts the night again.
- Rain: `drizzle`, `rain` (default) or `downpour` (`RAIN` = drops, wind, haze, strength). Wind, haze and strength ease toward the new mode; a downpour adds gusts and lightning (first after 5-12 s, then every 7-18 s).
- Signs: a different word over every shop, plus HOTEL and BAR hanging down two taller buildings; one sign has a blinking letter. A lit sign stutters on its own every 5-14 s. Windows switch after 8-60 s each.
- A left click is `poke`: a click within `SIGN_HIT` = 1.2 units of a sign's letters switches it off or on with 0.5 s of flicker; otherwise a click in a puddle throws up 28 droplets and 5 rings. Elsewhere it does nothing.
- Cars: the near lane drives right, the far lane left. The first car in each lane comes after 1-4 s, then every 4-11 s; a car starts only when its lane is clear and is never faster than the car ahead. `C` sends a car now, the lanes in turn.
- Rendering ports the page's street shader (`street`). Everything that never moves is computed once per terminal size in `Canvas`: each cell's colour, how wet it is, its static reflections (windows and lamps, times the streak texture), each sign's reflection weight, its haze and flash weights, the gutter phase, and the lamp posts and bollards stamped into cells. Each frame adds the sign reflections at their current level with a rain ripple on wet cells, the gutter stream, the car beams and reflections (at most 8 cars), the haze and the flash, then layers 0 (windows, signs, lightning, far walkers), 1 (static stamp), 2 (rings, splashes, cars, spray, near walkers), 3 (static stamp), 4 (rain, blended by the share of the cell it covers) and 5 (additive glow).
- The glyph comes from the brightest channel over the 17-glyph ramp ` .,:-~=+*vxo%#&W@`, the same rule as the page, after a black floor (`FLOOR` = 0.07) so faint haze stays blank in big terminal cells.
- `--at T` runs the night from 0 to T seconds in 1/30 s steps and prints one plain-text frame (no escape codes, trailing spaces trimmed) plus the status line, sized to the terminal (`COLUMNS` and `LINES` win), and exits 0. `--rain` sets the start.
- The live view needs at least 40 × 16; below that it shows "Make the terminal at least 40x16." instead of drawing.
- On every exit (`Q`, `Esc`, Ctrl+C or an error) the terminal is restored: input mode, mouse reporting off, cursor shown, alternate screen left.
- Change the look only when the project owner asks, one part at a time.

## Verification

Byte-compile the script and print snapshots before committing:

```sh
python3 -m py_compile rainy_city.py
COLUMNS=100 LINES=34 python3 rainy_city.py --at 20                    # exit 0: 33 rows of up to 100 characters, then "rainy city · rain · signs 8/8 lit · windows N/104 lit · 2 cars · next car in 6 s ..."
COLUMNS=100 LINES=34 python3 rainy_city.py --rain downpour --at 20    # exit 0: the downpour, "rainy city · downpour · ..."
COLUMNS=30 LINES=10 python3 rainy_city.py --at 1                      # exit 0: "Make the terminal at least 40x16."
```

`py_compile` writes `__pycache__/`, which Git ignores. If the simulation changes, make the same change in the three.js page and compare the two: build `make_sim(aspect, seed, rain)` here and `makeSim(aspect, seed, rain)` there for each rain mode and a few aspects and seeds, step both at 1/30 s with clicks on a puddle and a sign, sent cars, a rain change and lightning on the way, and compare the signs, windows, cars, walkers, drops, rings, spray, wind, haze, flash, the emitted points (static and moving) and the status text: the numbers must agree to about 1e-12 and the strings exactly.

A frame must render well under 100 ms at 160 × 47. The live view, colours, keys and mouse only show in a real terminal, so ask the owner to run `python3 rainy_city.py` and confirm. Do not use screenshots or recordings unless the project owner explicitly authorizes that exact action in the current request.

## Repository safety

- Use `SUDARSHANCHAUDHARI <sunny.sudarshan@gmail.com>` for Git operations.
- Stage files explicitly; do not use `git add .`.
- Never commit `.env*`, credentials, private keys, host-local state, or generated caches.
- This repository is **public**: the project owner approved public visibility on 2026-12-05. Everything committed here is world-readable, so never add anything that should not be.
- Do not add GitHub Actions workflows.
