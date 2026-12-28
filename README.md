> This is now EOL since I have worked on integrating the animations (with many improvements in the animations themselves) into a fork of the official [BadgeMagic app](https://github.comfossasia/badgemagic-app). I also reworked the CLI tool into a standalone tool (Dart) that is based on the app resources and supports BT transfer. Will properly release both soon, but if you want to check it out, here is the [repository](https://github.com/Lartsch/badgemagic-app) and [release page](https://github.com/Lartsch/badgemagic-app/releases) - use at your own discretion, no support at this time!

# badgemagic-animations

Procedural animations for **44×11 FOSSASIA / LS32 LED name badges** — a
single-file effect engine (`led_badge.py`) with **69 effects**, live terminal
preview, GIF export, playlists, portrait mode, emoji text banners and direct
USB flashing.

I want to update this regularly. Lots of ideas for other animations (and some of the existing ones need improvements).

<table>
<tr>
<td align="center"><img src="previews/plasma.gif" width="352" alt="Multi-sine interference plasma"><br><code>plasma</code></td>
<td align="center"><img src="previews/subwoofer.gif" width="352" alt="Dense dot mosaic pulsing in dots only: every kick bursts a 1px-gap wave outward from the centre"><br><code>subwoofer</code></td>
</tr>
<tr>
<td align="center"><img src="previews/pulse2.gif" width="352" alt="TEMP pulse variant: same ripple physics, improved heart seed"><br><code>pulse2</code></td>
<td align="center"><img src="previews/fire.gif" width="352" alt="Licking flame tongues with rising ember sparks"><br><code>fire</code></td>
</tr>
</table>

## Features

- **69 effects** in one dependency-light Python file — demoscene classics
  (plasma, tunnel, twister), retro simulations (Pac-Man, Game of Life, boids),
  meters & scopes, cartoon gags, 10 upright **portrait** effects and 7
  emoji-aware **`--text`** banners.
- **Live terminal preview** rendered at true 44×11 aspect (no window needed).
- **GIF export** and **PNG spritesheets** — the spritesheet is exactly the
  bitmap the badge receives.
- **Playlists**: merge effects into one slot, or fill all 8 badge slots with
  frame auto-budgeting to the CH582's 8 KB flash.
- **USB flashing** through the official FOSSASIA flash tool (see below).

## Quick start

**Prerequisites:** `git`, `python3` (with `venv` support — on Debian/Ubuntu:
`sudo apt install git python3-venv`).

**Setup:**

```bash
git clone https://github.com/Lartsch/badgemagic-animations.git
cd badgemagic-animations
chmod +x setup.sh
./setup.sh
```

`setup.sh` creates `./venv` and installs **everything that has to run** — the
engine's `numpy`/`Pillow` *and* the flash tool's `pyusb`/`pyserial` — clones
the FOSSASIA flash tool into `./led-name-badge-ls32/`, verifies both paths
resolve, and offers the udev rule for passwordless flashing.

If you don't want to use the setup script, feel free to do it manually /
adjust the script.

> **Windows:** `setup.sh` won't work there, and `led_badge.py` is not tested
> on Windows either — but it should work if set up correctly. I only support Linux as of now.

**Basic usage (for flashing animations continue reading):**

```
venv/bin/python led_badge.py --help           # show help
venv/bin/python led_badge.py --list           # every effect + text/notes info
venv/bin/python led_badge.py plasma --preview # plays the animation in your terminal
venv/bin/python led_badge.py all --preview    # ...every effect, back-to-back
venv/bin/python led_badge.py starfield --gif --frames 120 --outdir out
```

`all` just stands in for every effect name; `--preview` runs a now-playing
box in the terminal — controls: `SPACE` pause/resume · `n` or `.` / `b` or
`,` step frames while paused · `q` next effect · `Ctrl+C` cancel.

## Flashing the badge

Flashing uses the upstream FOSSASIA flash tool, which is *referenced, not
vendored*. **If you used `setup.sh`, nothing else is to do** — it cloned the
flash tool into `./led-name-badge-ls32/` and `led_badge.py` finds it there.

For a manual setup, the flasher is searched in this order — first hit wins:

1. `--flasher /path/to/led-badge-11x44.py` / `--python /path/to/python`
2. `$LED_BADGE_FLASHER` / `$LED_BADGE_PYTHON`
3. `led-name-badge-ls32/` inside this repository
4. `led-name-badge-ls32/` in the directory above this repository

If no venv is found, the flasher runs on your current interpreter; the udev
rule for passwordless flashing (`99-led-badge-44x11.rules`) lives inside the
flasher repo.

```bash
# separate slots: the badge switches between them with its own mode
venv/bin/python led_badge.py plasma fire matrix --flash

# ONE merged slot: same byte budget, effects play back-to-back in order
venv/bin/python led_badge.py plasma fire --playlist --flash

# 'all' works too, but drops every effect to 15 frames -- generally not
# recommended for the best display
```

**Flashing trouble?** USB/serial quirks are the flasher's domain: check
[github.com/fossasia/led-name-badge-ls32](https://github.com/fossasia/led-name-badge-ls32)
first — its README and issue tracker cover device-permission errors,
`udev` rules, drivers, method selection (`hidapi`/`libusb`/`serial`) and
recovery ("badge not found / permission denied / device not writable" lives
there; search past issues before asking).

### How the 8 KB divides

`--flash` auto-budgets `--frames` to the flash size and reports headroom
before writing. The badge's flash holds **one** config blob: a fixed
64-byte header (all 8 slots' metadata lives there — slot *count* is nearly
free) plus the concatenated bitmap data of the slots you flash. Data costs
**66 bytes per frame, drawn from one shared pool**:

| flash | total frames | bytes written | headroom |
|---|---|---|---|
| `plasma` (default) | 120 | 7,920 + 64 → **8,000** B | 192 B |
| `plasma` + `fire` (auto-budget 61+61) | 122 | 8,052 + 64 → **8,128** B | 64 B |
| `plasma fire --playlist --frames 60` (merged) | 120 | 7,920 + 64 → **8,000** B | 192 B |
| all 8 slots (auto-budget 15 each) | 120 | 7,920 + 64 → **8,000** B | 192 B |

Two animations fit because they share the pool — 60+60 frames costs exactly
the *same* bytes as one 120-frame animation; the wallet is **123 total
frames** (of the 8,192-byte cap), never per-slot. `--flash` splits it
automatically (`123 ÷ effects`), and if a payload is ever too big the
upstream tool refuses before sending anything: *"Writing more than 8192
bytes damages the display! Nothing written."*

> A flash rewrites the whole config — slots you *don't* include are left
> empty.

> **Warning:** flashing many effects at once is *supported* but not
> recommended for the best display: each animation is re-rendered at fewer
> frames — at 8 slots that's 15 frames (≈1 s per pass instead of ≈8 s).
> Nothing is clipped or broken: every effect regenerates its complete loop —
> it just reads coarser and cycles faster. **For top quality, flash fewer
> effects at a time.**

## The effect gallery

All GIFs live in the [`previews/`](previews/) folder.

<!-- BEGIN GENERATED: EFFECTS -->

### Landscape

<table>
<tr>  <td align="center"><img src="previews/plasma.gif" width="230" alt="Multi-sine interference plasma"><br><code>plasma</code></td>  <td align="center"><img src="previews/fire.gif" width="230" alt="Licking flame tongues with rising ember sparks"><br><code>fire</code></td>  <td align="center"><img src="previews/matrix.gif" width="230" alt="Periodic digital rain with shimmering trails"><br><code>matrix</code></td></tr>
<tr>  <td align="center"><img src="previews/starfield.gif" width="230" alt="Center-emergence starfield: non-touching runs radiating from one pixel, 1px wide growing to 2px at the rim"><br><code>starfield</code></td>  <td align="center"><img src="previews/starfield2.gif" width="230" alt="ALT starfield: center-origin polar rays off one emitter pixel, ramped depth speed"><br><code>starfield2</code></td>  <td align="center"><img src="previews/warp.gif" width="230" alt="Hyperspace vector speed-lines from vanishing point"><br><code>warp</code></td></tr>
<tr>  <td align="center"><img src="previews/tunnel.gif" width="230" alt="90s demoscene XOR checkerboard wormhole"><br><code>tunnel</code></td>  <td align="center"><img src="previews/raypulse.gif" width="230" alt="Warp dashes streaming outward along 8 converging rays"><br><code>raypulse</code></td>  <td align="center"><img src="previews/flythrough.gif" width="230" alt="Rings sweep outward past you, eating the corridor walls behind them"><br><code>flythrough</code></td></tr>
<tr>  <td align="center"><img src="previews/flythrough2.gif" width="230" alt="gate-seated tunnel: hairline depth rings marching out of a portal"><br><code>flythrough2</code></td>  <td align="center"><img src="previews/twister.gif" width="230" alt="Amiga 3D horizontal rotating twister bar"><br><code>twister</code></td>  <td align="center"><img src="previews/dna.gif" width="230" alt="3D rotating double helix with base rungs"><br><code>dna</code></td></tr>
<tr>  <td align="center"><img src="previews/wave.gif" width="230" alt="Rolling surf: early-rising swells that roll out and break into fizz"><br><code>wave</code></td>  <td align="center"><img src="previews/wavecurl.gif" width="230" alt="Breaking swell rises, curls and splashes a static shoreline"><br><code>wavecurl</code></td>  <td align="center"><img src="previews/oscilloscope.gif" width="230" alt="AM/FM synthesizer waveform with harmonic overtones"><br><code>oscilloscope</code></td></tr>
<tr>  <td align="center"><img src="previews/heartbeat.gif" width="230" alt="Hospital ICU ECG cardiac monitor with pulsing heart"><br><code>heartbeat</code></td>  <td align="center"><img src="previews/pulse.gif" width="230" alt="Pulsating centered heart sending ripples to all four edges"><br><code>pulse</code></td>  <td align="center"><img src="previews/pulse2.gif" width="230" alt="TEMP pulse variant: same ripple physics, improved heart seed"><br><code>pulse2</code></td></tr>
<tr>  <td align="center"><img src="previews/lissajous.gif" width="230" alt="Parametric Lissajous knot with phosphor trail"><br><code>lissajous</code></td>  <td align="center"><img src="previews/metaballs.gif" width="230" alt="Liquid organic merging metaball blobs"><br><code>metaballs</code></td>  <td align="center"><img src="previews/cylon.gif" width="230" alt="Battlestar / K.I.T.T. sweeping scanner eye"><br><code>cylon</code></td></tr>
<tr>  <td align="center"><img src="previews/rasterbars.gif" width="230" alt="C64/Amiga overlapping copper raster bars"><br><code>rasterbars</code></td>  <td align="center"><img src="previews/equalizer.gif" width="230" alt="22-band spectrum meter with song-style beat ballistics"><br><code>equalizer</code></td>  <td align="center"><img src="previews/subwoofer.gif" width="230" alt="Dense dot mosaic pulsing in dots only: every kick bursts a 1px-gap wave outward from the centre"><br><code>subwoofer</code></td></tr>
<tr>  <td align="center"><img src="previews/radar.gif" width="230" alt="Rotating sonar sweep illuminating target blips"><br><code>radar</code></td>  <td align="center"><img src="previews/signal.gif" width="230" alt="Slim radio tower transmitting expanding wave arcs"><br><code>signal</code></td>  <td align="center"><img src="previews/newton.gif" width="230" alt="5-ball Newton's Cradle pendulum physics"><br><code>newton</code></td></tr>
<tr>  <td align="center"><img src="previews/raindrops.gif" width="230" alt="Sparse, gentle concentric water ripples"><br><code>raindrops</code></td>  <td align="center"><img src="previews/rain.gif" width="230" alt="Side-view storm: ordered 1px drop curtains, drifting clouds, splash sparkles, lightning"><br><code>rain</code></td>  <td align="center"><img src="previews/fireworks.gif" width="230" alt="Staggered rocket launches & radial starbursts"><br><code>fireworks</code></td></tr>
<tr>  <td align="center"><img src="previews/nyan-cat.gif" width="230" alt="Nyan cat: 13-frame embedded pixel-art loop, bobbing cat on a wiggling trail"><br><code>nyan-cat</code></td>  <td align="center"><img src="previews/pacman.gif" width="230" alt="Arcade Pac-Man eating dots & chasing ghost"><br><code>pacman</code></td>  <td align="center"><img src="previews/breakout.gif" width="230" alt="Autonomous Atari Breakout with brick destruction"><br><code>breakout</code></td></tr>
<tr>  <td align="center"><img src="previews/pong.gif" width="230" alt="Autonomous retro Pong rally with AI paddles"><br><code>pong</code></td>  <td align="center"><img src="previews/snake.gif" width="230" alt="Self-playing AI Snake hunting food pellets"><br><code>snake</code></td>  <td align="center"><img src="previews/invaders.gif" width="230" alt="Space Invaders formation & bottom laser defense"><br><code>invaders</code></td></tr>
<tr>  <td align="center"><img src="previews/life.gif" width="230" alt="Conway's Game of Life with glider injection"><br><code>life</code></td>  <td align="center"><img src="previews/boids.gif" width="230" alt="Toroidal flocking boids with motion trails"><br><code>boids</code></td>  <td align="center"><img src="previews/gum.gif" width="230" alt="A face blows a gum bubble until it bursts"><br><code>gum</code></td></tr>
<tr>  <td align="center"><img src="previews/boing.gif" width="230" alt="Slapstick squash-and-stretch ball slamming side to side"><br><code>boing</code></td>  <td align="center"><img src="previews/splat.gif" width="230" alt="A fly rattles the wall, SPLAT, then its legs wiggle"><br><code>splat</code></td>  <td align="center"><img src="previews/moody.gif" width="230" alt="Cartoon face cycling smiles, frowns, surprise and goof"><br><code>moody</code></td></tr>
<tr>  <td align="center"><img src="previews/coffee.gif" width="230" alt="Coffee break: googly mug steams, caffeinated vibration, contented sip"><br><code>coffee</code></td>  <td align="center"><img src="previews/drive.gif" width="230" alt="Night drive: a car cruises rolling hills past swaying street lamps"><br><code>drive</code></td>  <td align="center"><img src="previews/ufo.gif" width="230" alt="A saucer slides in, beams up a cow and exits stage right"><br><code>ufo</code></td></tr>
<tr>  <td align="center"><img src="previews/jelly.gif" width="230" alt="Jellyfish drifting on a current, wrapping both panel edges"><br><code>jelly</code></td>  <td align="center"><img src="previews/cat-mouse.gif" width="230" alt="Cartoon gag: a cat bolts after a mouse and trots back to nap"><br><code>cat-mouse</code></td>  <td align="center"><img src="previews/tank.gif" width="230" alt="Tank hunts a man on a one-row floor: duck, hit, rise, two shells"><br><code>tank</code></td></tr>
<tr>  <td align="center"><img src="previews/moon.gif" width="230" alt="Moonrise over a one-row floor; a wolf howls while the moon is high"><br><code>moon</code></td>  <td align="center"><img src="previews/sinescroll.gif" width="230" alt="Amiga sine-wave scrolling text + emoji banner"><br><code>sinescroll</code></td>  <td align="center"><img src="previews/marquee.gif" width="230" alt="Smooth LED ticker with animated chase borders"><br><code>marquee</code></td></tr>
<tr>  <td align="center"><img src="previews/typewriter.gif" width="230" alt="Terminal typewriter with blinking block cursor"><br><code>typewriter</code></td>  <td align="center"><img src="previews/bounce.gif" width="230" alt="DVD-screensaver bouncing text/emoji logo"><br><code>bounce</code></td>  <td align="center"><img src="previews/splitflap.gif" width="230" alt="Airport split-flap / password-cracker glyph lock"><br><code>splitflap</code></td></tr>
<tr>  <td align="center"><img src="previews/sparkle.gif" width="230" alt="Centered banner surrounded by twinkling stars"><br><code>sparkle</code></td>  <td align="center"><img src="previews/glitch.gif" width="230" alt="Cyberpunk static burst & scanline tear reveal"><br><code>glitch</code></td>  <td align="center"><img src="previews/peekaboo.gif" width="230" alt="Cute robot peeks in from all four edges and says hi"><br><code>peekaboo</code></td></tr>
<tr>  <td align="center"><img src="previews/wipers.gif" width="230" alt="Windshield wipers sweep arcs across rain-dotted glass"><br><code>wipers</code></td>  <td align="center"><img src="previews/live.gif" width="230" alt="REC: blinking recording dot on the left, static LIVE banner"><br><code>live</code></td></tr>
</table>

### Portrait

<table>
<tr>  <td align="center"><img src="previews/pulse-portrait.gif" width="90" alt="Portrait pulse: heart-balloons' heart low on the strip, pulse's ripples climbing to the top"><br><code>pulse-portrait</code></td>  <td align="center"><img src="previews/heart-balloons.gif" width="90" alt="Portrait: a big 3-stage heartbeat releases static heart balloons upward"><br><code>heart-balloons</code></td>  <td align="center"><img src="previews/palm.gif" width="90" alt="Sun over a swaying palm; bird crossing, a coconut dropping, still sand"><br><code>palm</code></td>  <td align="center"><img src="previews/rocket.gif" width="90" alt="Portrait liftoff: a ship ignites on the pad and climbs out of frame"><br><code>rocket</code></td>  <td align="center"><img src="previews/fireworks-portrait.gif" width="90" alt="Portrait: rockets climb a tall night sky and bloom over a skyline"><br><code>fireworks-portrait</code></td>  <td align="center"><img src="previews/satellite.gif" width="90" alt="Portrait: a satellite glides down the sky past a swirl of shooting stars"><br><code>satellite</code></td>  <td align="center"><img src="previews/beam.gif" width="90" alt="Portrait: a hovering saucer beams up a stick figure and pockets it"><br><code>beam</code></td></tr>
<tr>  <td align="center"><img src="previews/diver.gif" width="90" alt="Portrait: a diver holds depth; bubbles race to the surface"><br><code>diver</code></td>  <td align="center"><img src="previews/periscope.gif" width="90" alt="Portrait: a submarine scope rises, scans and retracts"><br><code>periscope</code></td>  <td align="center"><img src="previews/fishing.gif" width="90" alt="Portrait: the line drops, a fish nibbles exactly once, then leaves"><br><code>fishing</code></td></tr>
</table>

69 effects — every GIF above is rendered from the current source:
run `venv/bin/python gen_previews.py` after a change and the gallery
updates itself.
<!-- END GENERATED: EFFECTS -->

## Regenerating the previews

Every GIF above is rendered from the current source — after changing an
effect (or adding one to the `EFFECTS` registry), run:

```bash
venv/bin/python gen_previews.py               # re-render all GIFs + rebuild the gallery
venv/bin/python gen_previews.py --only fire   # just one effect (repeatable)
venv/bin/python gen_previews.py --skip-render # gallery markup only
```

and commit `led_badge.py` + `previews/*.gif` + `previews/png/*.png` + the README block together —
the gallery can never drift from the code it documents.

## Repository layout

```
led_badge.py     the engine: font, every effect, preview/GIF/flash pipeline
setup.sh         one-command installer (venv + deps + flasher clone)
gen_previews.py  renders previews/<effect>.gif for all effects + syncs README
previews/        generated GIF gallery + previews/png/ flash spritesheets
requirements.txt numpy, Pillow, pyusb, pyserial
```

## Credits & links

- Badge ecosystem & firmware: [badgemagic (FOSSASIA)](https://badgemagic.fossasia.org)
- USB flash tool: [fossasia/led-name-badge-ls32](https://github.com/fossasia/led-name-badge-ls32)
- No work taken from there, but also make sure to look into [fossasia/badgemagic-art](https://github.com/fossasia/badgemagic-art)
- Firmware: [fossasia/badgemagic-firmware](https://github.com/fossasia/badgemagic-firmware)

## License

[MIT](LICENSE) — use it, flash it, fork it.

## Contribute

Feel free to fork or create pull requests.

## AI disclaimer

Parts of this project (code, documentation and commit messages) were
generated with AI assistance; a human maintainer reviews and ships every
change.
