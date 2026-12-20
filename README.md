# PythonASCIIRainyCityTerminal

**Web version:** https://rainycity.three.sudarshantechlabs.com

![License: MIT](https://img.shields.io/badge/license-MIT-green) ![Python 3](https://img.shields.io/badge/python-3-blue) ![Terminal](https://img.shields.io/badge/platform-terminal-lightgrey)

> A neon street on a rainy night, drawn in coloured ASCII letters right in your terminal. Rain streaks past buzzing signs and lit windows, cars hiss by both ways, and every light shimmers in the wet road.

PythonASCIIRainyCityTerminal is the terminal version of the ASCII rainy city. A row of shops with awnings and neon signs stands under apartment blocks whose windows switch on and off. Cars pass both ways with headlights, tail lights and spray, people walk by under umbrellas, and every sign leaves a wavering streak on the wet road. Click a puddle and it splashes, click a sign to switch it off or on, send a car, or turn the rain up to a downpour with lightning. It is a single Python file with no dependencies, for anyone who wants a rainy evening in a terminal window.

## Screenshots

![PythonASCIIRainyCityTerminal screenshot 1](screenshots/screenshot-1.jpg)
![PythonASCIIRainyCityTerminal screenshot 2](screenshots/screenshot-2.jpg)
![PythonASCIIRainyCityTerminal screenshot 3](screenshots/screenshot-3.jpg)
![PythonASCIIRainyCityTerminal screenshot 4](screenshots/screenshot-4.jpg)
![PythonASCIIRainyCityTerminal screenshot 5](screenshots/screenshot-5.jpg)

## Overview

`rainy_city.py` runs the same seeded simulation as the three.js twin, [ThreeJSASCIIRainyCity](https://github.com/SUDARSHANCHAUDHARI/ThreeJSASCIIRainyCity), ported line for line, so the signs, the windows, the cars, the walkers and every raindrop come out the same in both. It paints the street with the same maths as the page's shader, one character per terminal cell, in 24-bit colour. The street does not scroll, so everything that never moves is worked out once per terminal size; each frame only adds the sign reflections, the ripples, the gutter stream, the car lights, the haze and the moving things.

## Features

- **Rain** in three strengths: drizzle, rain (the default) and a downpour with gusting wind, twice the drops, a thick haze and lightning every 7 to 18 seconds. Drops near a sign or a lamp take on its colour.
- **Neon signs**: a made-up word over every shop and two signs hanging down the taller buildings. They hum, now and then one stutters on its own, and one has a letter on its way out. Click a sign to switch it off or on, with a short flicker.
- **Wet reflections**: every sign, window and lamp leaves a wavering streak in the road, and the rain makes it shimmer.
- **Puddles** on both pavements and in the road, with small rings from the rain. Click one for a big splash and five spreading rings.
- **Cars** both ways, with headlight beams, red tail lights and spray. A new one comes every 4 to 11 seconds in each lane. Press `C` to send one now.
- **People with umbrellas** on both pavements, and a stream running along the gutter.
- A status line such as `rainy city · rain · signs 8/8 lit · windows 57/104 lit · 2 cars · next car in 6 s`.
- Follows the terminal size and starts the night again on resize, down to a 40 × 16 minimum.
- A snapshot mode (`--at`) that prints one plain-text frame and exits, with the size settable through `COLUMNS` and `LINES`.

## Usage

```sh
git clone https://github.com/SUDARSHANCHAUDHARI/PythonASCIIRainyCityTerminal.git
cd PythonASCIIRainyCityTerminal
python3 rainy_city.py
```

The street fills the terminal and follows it when you resize the window. Shrink the terminal font (`Cmd -`) for a more detailed street. Quit with `Q`, `Esc` or `Ctrl-C`; the terminal is restored on the way out.

## Keys

- Mouse click: splash a puddle, or switch a neon sign off or on
- `W` drizzle / rain / downpour
- `C` send a car
- `Space` pause and resume
- `R` restart the night
- `Q` or `Esc` quit

## Options

- `--rain {drizzle,rain,downpour}`: the starting rain (default `rain`).
- `--at T` prints one plain-text frame (no colour codes) at `T` seconds and exits. Handy for a quick look or a test:

  ```sh
  python3 rainy_city.py --at 20
  python3 rainy_city.py --rain downpour --at 20
  ```

- The frame size follows the terminal. Set `COLUMNS` and `LINES` to pick a size, for example `COLUMNS=100 LINES=34 python3 rainy_city.py --at 20`. The smallest size is 40 × 16.

## Requirements

- Python 3, standard library only. Nothing to install.
- A terminal with truecolor (24-bit) support, such as iTerm2, Kitty, WezTerm or Windows Terminal.
- The keys and the mouse need a POSIX terminal (macOS or Linux). Elsewhere the night plays without controls.

## How It Works

- **Simulation.** `make_sim`, `step_sim` and `poke` are a line-for-line port of the three.js page's simulation: the same mulberry32 generator, integer hash and value noise, the same constants, the same order of steps and random draws, and the same drawing code. The view is 60 units tall and every part of the street stands at a fraction of its width; a terminal cell is treated as twice as tall as it is wide.
- **Static cells.** For each terminal size, `Canvas` works out once what the page's shader paints in every cell: the sky, towers, buildings, shopfronts and awnings, the pavements, road, kerb and gutter, the puddles, the light pools, how wet the cell is, the streaks of the windows and lamps, and how much of each sign's streak it takes. The lamp posts and bollards are stamped into their cells once too.
- **Each frame.** `render()` adds each sign's streak at its current brightness with a ripple of rain over the wet cells, the gutter stream, the cars' beams and reflections, the haze and the lightning flash; then draws the windows, signs and far walkers, the lamp posts, the rings, cars, spray and near walkers, the near lamp, the rain (blended by how much of the cell it covers) and the soft glow of the signs, lamps and car lights. Each cell's letter is picked by its brightest channel from ` .,:-~=+*vxo%#&W@`, with a small black floor so faint haze stays blank in big terminal cells. At 160 × 47 a frame takes about 16 ms in rain and 24 ms in a downpour.
- **Timings.** Windows switch after 8 to 60 seconds; a sign stutters on its own every 5 to 14 seconds; the first car in each lane comes after 1 to 4 seconds, then every 4 to 11; in a downpour the first lightning comes after 5 to 12 seconds, then every 7 to 18.

## Tech Stack

- **Language**: Python 3, standard library only — no `pip install`, no `requirements.txt`
- **Rendering**: 24-bit ANSI escape codes, one character per terminal cell, chosen by brightness from ` .,:-~=+*vxo%#&W@`
- **Input**: `termios` and `tty` for cbreak-mode keys and SGR mouse reports, both optional — without them (Windows) the night plays without controls
- **Maths**: hash, value noise, street shading and drawing ported from the three.js twin's simulation and shader
- **Build**: none

## License

MIT © 2026 Sudarshan Kishor Chaudhari (SudarshanTechLabs) — see [LICENSE](LICENSE).

---

## About

I'm Sudarshan Kishor Chaudhari, a Senior Quality Engineer, Test Automation specialist, and AI systems builder based in Bangkok, Thailand.

I have 13+ years of experience in software quality engineering, working across SaaS, fintech, gaming, web, mobile, cloud, and digital signage platforms. My background combines hands-on test automation with QA leadership, test strategy, CI/CD, release quality, production investigation, and cross-platform validation.

Alongside my professional QA career, I run [SudarshanTechLabs](https://sudarshantechlabs.com/), my independent engineering and product lab where I design, build, test, and ship software across Android, web, AI, cybersecurity, developer tooling, and cross-platform applications.

### What I work on

- ⚙️ **Quality Engineering & Test Automation** — Playwright, Selenium, Cypress, Appium, API testing, automation frameworks, end-to-end testing, CI/CD, release gates, GitHub Actions, risk-based testing, and production validation
- 🤖 **AI Systems & Automation** — AI agents, multi-agent orchestration, MCP servers, AI-assisted QA, prompt tooling, developer workflows, automation systems, and Claude Code plugins
- 📱 **Mobile & Cross-Platform Applications** — Android applications built with Kotlin and Jetpack Compose, Google Play releases, automated build and publishing pipelines, and cross-platform development spanning iOS, web, Windows, and macOS
- 🌐 **Web Applications & Platforms** — Full-stack applications using Next.js, TypeScript, Firebase, Cloudflare, REST APIs, and modern web infrastructure
- 🛠️ **Developer Tooling & CLI Engineering** — Rust, Python, TypeScript, CLI utilities, multi-repository tooling, build automation, release tooling, and engineering productivity systems
- 🛡️ **Cybersecurity & Observability** — Threat detection, log analysis, security auditing, vulnerability assessment, monitoring, and security-focused developer tools
- 📺 **Digital Signage & Device Platforms** — Content validation, playback testing, device compatibility, production investigation, monitoring, and QA across diverse hardware and operating-system environments

My work sits at the intersection of quality engineering, automation, AI, and software development. I approach products with a QA mindset from the beginning: understanding failure modes, designing for testability, automating repetitive work, and building release confidence into the engineering process.

Through SudarshanTechLabs, I also build products and tools from idea to production, covering architecture, development, testing, CI/CD, release automation, monitoring, and ongoing maintenance.

🌐 [sudarshantechlabs.com](https://sudarshantechlabs.com/) · 💼 [LinkedIn](https://linkedin.com/in/sudarshan-chaudhari) · 🐙 [GitHub](https://github.com/SUDARSHANCHAUDHARI) · ✉️ [sunny.sudarshan@gmail.com](mailto:sunny.sudarshan@gmail.com)
