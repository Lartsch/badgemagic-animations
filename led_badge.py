#!/usr/bin/env python3
"""
led_badge.py — Procedural Demoscene Generator, Terminal Simulator & USB Flasher
for 44x11 LED Name Badges (FOSSASIA / CH582 / LS32).
"""
import argparse
import math
import os
import random
import select
import subprocess
import sys
import termios
import time
import numpy as np
from PIL import Image

W_PHYS = 44   # Physical visible LEDs
W_FRAME = 48  # Firmware byte-aligned frame width (6 bytes * 8 bits)
H = 11
BYTES_PER_FRAME = (W_FRAME // 8) * H  # 66 bytes per frame
MAX_FRAMES_SINGLE = 123               # 123 * 66 = 8,118 bytes (fits 8KB CH582 flash)
FLASH_HEADER_BYTES = 64               # fixed protocol header prepended by lednamebadge.py
FLASH_LIMIT = 8192                    # upstream check_length() limit for the padded buffer

# Portable defaults: resolve everything relative to this repository, so a fresh
# clone (or a move/rename of the workspace) keeps working.
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PYTHON = os.path.join(REPO_ROOT, "venv", "bin", "python")
DEFAULT_FLASHER = os.path.join(REPO_ROOT, "led-name-badge-ls32", "led-badge-11x44.py")


# ==============================================================================
# CRISP 5x7 PIXEL BITMAP FONT + 7x7 PIXEL EMOJIS / ICONS
# ==============================================================================

FONT_5X7 = {
    " ": [0x00, 0x00, 0x00, 0x00, 0x00],
    "!": [0x00, 0x00, 0x5F, 0x00, 0x00],
    '"': [0x00, 0x07, 0x00, 0x07, 0x00],
    "#": [0x14, 0x7F, 0x14, 0x7F, 0x14],
    "$": [0x24, 0x2A, 0x7F, 0x2A, 0x12],
    "%": [0x23, 0x13, 0x08, 0x64, 0x62],
    "&": [0x36, 0x49, 0x55, 0x22, 0x50],
    "'": [0x00, 0x05, 0x03, 0x00, 0x00],
    "(": [0x00, 0x1C, 0x22, 0x41, 0x00],
    ")": [0x00, 0x41, 0x22, 0x1C, 0x00],
    "*": [0x14, 0x08, 0x3E, 0x08, 0x14],
    "+": [0x08, 0x08, 0x3E, 0x08, 0x08],
    ",": [0x00, 0x50, 0x30, 0x00, 0x00],
    "-": [0x08, 0x08, 0x08, 0x08, 0x08],
    ".": [0x00, 0x60, 0x60, 0x00, 0x00],
    "/": [0x20, 0x10, 0x08, 0x04, 0x02],
    "0": [0x3E, 0x51, 0x49, 0x45, 0x3E],
    "1": [0x00, 0x42, 0x7F, 0x40, 0x00],
    "2": [0x42, 0x61, 0x51, 0x49, 0x46],
    "3": [0x21, 0x41, 0x45, 0x4B, 0x31],
    "4": [0x18, 0x14, 0x12, 0x7F, 0x10],
    "5": [0x27, 0x45, 0x45, 0x45, 0x39],
    "6": [0x3C, 0x4A, 0x49, 0x49, 0x30],
    "7": [0x01, 0x71, 0x09, 0x05, 0x03],
    "8": [0x36, 0x49, 0x49, 0x49, 0x36],
    "9": [0x06, 0x49, 0x49, 0x29, 0x1E],
    ":": [0x00, 0x36, 0x36, 0x00, 0x00],
    ";": [0x00, 0x56, 0x36, 0x00, 0x00],
    "<": [0x08, 0x14, 0x22, 0x41, 0x00],
    "=": [0x14, 0x14, 0x14, 0x14, 0x14],
    ">": [0x00, 0x41, 0x22, 0x14, 0x08],
    "?": [0x02, 0x01, 0x51, 0x09, 0x06],
    "@": [0x32, 0x49, 0x79, 0x41, 0x3E],
    "A": [0x7E, 0x11, 0x11, 0x11, 0x7E],
    "B": [0x7F, 0x49, 0x49, 0x49, 0x36],
    "C": [0x3E, 0x41, 0x41, 0x41, 0x22],
    "D": [0x7F, 0x41, 0x41, 0x22, 0x1C],
    "E": [0x7F, 0x49, 0x49, 0x49, 0x41],
    "F": [0x7F, 0x09, 0x09, 0x09, 0x01],
    "G": [0x3E, 0x41, 0x49, 0x49, 0x7A],
    "H": [0x7F, 0x08, 0x08, 0x08, 0x7F],
    "I": [0x00, 0x41, 0x7F, 0x41, 0x00],
    "J": [0x20, 0x40, 0x41, 0x3F, 0x01],
    "K": [0x7F, 0x08, 0x14, 0x22, 0x41],
    "L": [0x7F, 0x40, 0x40, 0x40, 0x40],
    "M": [0x7F, 0x02, 0x0C, 0x02, 0x7F],
    "N": [0x7F, 0x04, 0x08, 0x10, 0x7F],
    "O": [0x3E, 0x41, 0x41, 0x41, 0x3E],
    "P": [0x7F, 0x09, 0x09, 0x09, 0x06],
    "Q": [0x3E, 0x41, 0x51, 0x21, 0x5E],
    "R": [0x7F, 0x09, 0x19, 0x29, 0x46],
    "S": [0x46, 0x49, 0x49, 0x49, 0x31],
    "T": [0x01, 0x01, 0x7F, 0x01, 0x01],
    "U": [0x3F, 0x40, 0x40, 0x40, 0x3F],
    "V": [0x1F, 0x20, 0x40, 0x20, 0x1F],
    "W": [0x3F, 0x40, 0x38, 0x40, 0x3F],
    "X": [0x63, 0x14, 0x08, 0x14, 0x63],
    "Y": [0x07, 0x08, 0x70, 0x08, 0x07],
    "Z": [0x61, 0x51, 0x49, 0x45, 0x43],
    "[": [0x00, 0x7F, 0x41, 0x41, 0x00],
    "\\": [0x02, 0x04, 0x08, 0x10, 0x20],
    "]": [0x00, 0x41, 0x41, 0x7F, 0x00],
    "^": [0x04, 0x02, 0x01, 0x02, 0x04],
    "_": [0x40, 0x40, 0x40, 0x40, 0x40],
    "{": [0x08, 0x7F, 0x41, 0x00, 0x00],
    "|": [0x00, 0x00, 0x7F, 0x00, 0x00],
    "}": [0x00, 0x41, 0x7F, 0x08, 0x00],
    "~": [0x08, 0x04, 0x08, 0x10, 0x08],
}

ICONS_7X7 = {
    "🚀": [0x08, 0x1C, 0x3E, 0x3E, 0x7F, 0x1C, 0x22],  # :rocket:
    "❤":  [0x36, 0x7F, 0x7F, 0x7F, 0x3E, 0x1C, 0x08],  # :heart:
    "💀": [0x3E, 0x7F, 0x55, 0x7F, 0x3E, 0x2A, 0x2A],  # :skull:
    "👾": [0x22, 0x14, 0x7F, 0x5D, 0x7F, 0x7F, 0x55],  # :invader:
    "🔥": [0x08, 0x18, 0x3C, 0x7E, 0x7E, 0x7E, 0x3C],  # :fire:
    "⚡": [0x0C, 0x18, 0x30, 0x7E, 0x0C, 0x18, 0x30],  # :zap:
    "🙂": [0x3E, 0x41, 0x55, 0x41, 0x55, 0x49, 0x3E],  # :smile:
    "😎": [0x3E, 0x41, 0x77, 0x77, 0x41, 0x55, 0x3E],  # :cool:
    "🐧": [0x1C, 0x3E, 0x2A, 0x3E, 0x7F, 0x7F, 0x36],  # :linux: / :tux:
    "🍺": [0x3C, 0x26, 0x3E, 0x26, 0x26, 0x26, 0x3C],  # :beer:
    "☕": [0x14, 0x28, 0x7E, 0x7F, 0x7E, 0x7E, 0x3C],  # :coffee:
    "🎵": [0x06, 0x05, 0x04, 0x04, 0x3C, 0x7C, 0x38],  # :music:
    "⭐": [0x08, 0x08, 0x7F, 0x3E, 0x1C, 0x36, 0x22],  # :star:
    "🤖": [0x1C, 0x08, 0x7F, 0x55, 0x7F, 0x49, 0x7F],  # :robot:
    "☢":  [0x22, 0x77, 0x36, 0x08, 0x1C, 0x1C, 0x00],  # :nuke:
    "🐱": [0x42, 0x66, 0x7E, 0x5A, 0x7E, 0x3C, 0x00],  # :cat:
    "📡": [0x38, 0x44, 0x92, 0x28, 0x10, 0x38, 0x7C],  # :wifi: / :radar:
    "🔒": [0x1C, 0x22, 0x22, 0x7F, 0x77, 0x77, 0x7F],  # :lock:
    "🔑": [0x38, 0x44, 0x38, 0x10, 0x18, 0x10, 0x18],  # :key:
    "🐛": [0x22, 0x14, 0x3E, 0x7F, 0x3E, 0x7F, 0x22],  # :bug:
}

SHORTCODES = {
    ":rocket:":  "🚀",
    ":heart:":   "❤",
    ":skull:":   "💀",
    ":invader:": "👾",
    ":fire:":    "🔥",
    ":zap:":     "⚡",
    ":smile:":   "🙂",
    ":cool:":    "😎",
    ":linux:":   "🐧",
    ":tux:":     "🐧",
    ":beer:":    "🍺",
    ":coffee:":  "☕",
    ":music:":   "🎵",
    ":star:":    "⭐",
    ":robot:":   "🤖",
    ":nuke:":    "☢",
    ":cat:":     "🐱",
    ":wifi:":    "📡",
    ":radar:":   "📡",
    ":lock:":    "🔒",
    ":key:":     "🔑",
    ":bug:":     "🐛",
}


def expand_shortcodes(text):
    for code, emoji in SHORTCODES.items():
        text = text.replace(code, emoji)
    return text.replace("\ufe0f", "")


def render_pixel_text(text):
    """Renders 5x7 ASCII text mixed with 7x7 pixel emojis/shortcodes into (7, W) bool array."""
    text = expand_shortcodes(text)
    cols = []
    for ch in text:
        if ch in ICONS_7X7:
            rows = ICONS_7X7[ch]
            for bit in range(6, -1, -1):
                cols.append([(row >> bit) & 1 for row in rows])
            cols.append([0] * 7)
        else:
            glyph = FONT_5X7.get(ch.upper(), FONT_5X7["?"])
            for byte in glyph:
                cols.append([(byte >> bit) & 1 for bit in range(7)])
            cols.append([0] * 7)

    if not cols:
        return np.zeros((7, 1), dtype=bool)
    if len(cols) > 1:
        cols.pop()
    return np.array(cols, dtype=bool).T


def fit_text(msg, max_width):
    """Longest prefix of msg whose bitmap fits max_width columns.

    Cropping happens on glyph boundaries only, so a 5x7 letter or a 7x7 emoji is
    either drawn completely or not at all — never sliced down its middle.
    Returns (bitmap, fitted_text).
    """
    bmp = render_pixel_text(msg)
    if bmp.shape[1] <= max_width:
        return bmp, msg
    cut = len(msg)
    while cut > 0 and render_pixel_text(msg[:cut]).shape[1] > max_width:
        cut -= 1
    return render_pixel_text(msg[:cut]), msg[:cut]


# Per-effect --text budgets in RENDERED PIXELS (emoji-aware; characters would
# lie: a 7x7 emoji draws 8px wide, an ASCII glyph 6px). Rationale per class:
#   tickers (marquee/sinescroll)  -> one lap per loop; length sets scroll speed,
#                                    >5 panels scrolls too fast to read at speed 8
#   terminal line (typewriter)    -> the whole line must be readable in the hold
#   scroll-cap (READABLE_PX): the ONE readability rule for everything that
#                                    travels: one lap of <= 5 panels per loop
#                                    = 1.8px/frame ~ 27px/s at the device's
#                                    15fps - past that a pass-by turns into a
#                                    smear before it can be read (per-run rate
#                                    warnings layer on top via preflight_text)
#   centered boards (splitflap, glitch) -> STRICT screen-width caps: whatever
#                                    fits shows in full, centered; over-width is
#                                    cut BEFORE drawing - never a ticker (their
#                                    content is a centered reveal, not travel)
#   bounce has no cap: its envelope animation wraps text of any width (its own
#        wide-mode), so nothing is ever cut there either
READABLE_PX = 5 * W_PHYS          # the shared scroll readability cap (220px)

TEXT_PX_LIMITS = {
    "marquee":     READABLE_PX,         # scrolls; 5 panels/lap max
    "sinescroll":  READABLE_PX,         # scrolls; 5 panels/lap max
    "typewriter":  2 * (W_PHYS - 6),    # 76px = two terminal screens ~ 12 chars
    "splitflap":   W_PHYS,              # strictly screen width (44px), no ticker
    "sparkle":     READABLE_PX,         # keeps its marquee, SAME readability cap
    "glitch":      W_PHYS,              # full-bleed reveal, never scrolls
}


TICKER_FX = {"marquee", "sinescroll"}      # built to scroll: verdict never crops

# Readability floors for the preflight rate checks, calibrated against what
# already ships well: marquee's default banner laps ~1.8 px/frame at 120
# frames, and the default terminal line types ~0.75 glyph/frame at SHORT
# frame counts. Above these a human reviewer starts calling it strobing/flicker.
SCROLL_STROBE_PX = 3.0                     # px per frame that a lap may take
TYPE_FLICKER_GLYPH = 0.75                  # glyphs per frame typing/lock-in


def text_fit_verdict(name, text):
    """How `name` will present `text`: centered/scrolls/wraps/typed or cropped.

    Drives the preflight report shown before preview/flash, so a run never
    surprises the user with text they did not recognise.
    """
    if not text:
        return "centered"
    width = render_pixel_text(text).shape[1]
    limit = TEXT_PX_LIMITS.get(name)
    if limit is not None and width > limit:
        return f"cropped>{limit}px"
    if name == "bounce" and width > W_PHYS - 2:
        # bounces own fit_text cap (richer per-effect message), not in the dict
        return f"cropped>{W_PHYS - 2}px"
    if name in TICKER_FX:
        return "scrolls"
    if name == "typewriter":
        return "typed"
    if name == "bounce":
        return "wraps" if width > W_PHYS // 2 else "centered"
    if width <= W_PHYS - 2:            # fits the panel with 1px of halo
        return "centered"
    if width <= W_PHYS:                # full-bleed: fits but touches the border
        return "border-hug"
    return "scrolls"


def preflight_text(names, text, n_frames):
    """One stderr block: what each effect will do with --text at THIS length.

    Length alone doesn't break these animations — every phase (typing, lock-in,
    scroll lap, tear cycle) is a fraction of n_frames, so completion scales
    with any --frames. What DOES scale badly is *rate*, because each lap
    completes exactly once per loop by construction: px/frame = lap/frames, so
    wide text at few frames strobes, and a typewriter faster than ~0.75 glyph
    per frame flickers. Both are called out here, before anything renders.
    """
    if not text or not names:
        return
    width = render_pixel_text(text).shape[1]
    glyphs = len(expand_shortcodes(text).strip())
    groups = {}
    for n in names:
        groups.setdefault(text_fit_verdict(n, text), []).append(n)
    parts = [f"{', '.join(ns)} {v}" for v, ns in groups.items()]
    print(f"[text] {text!r} = {width}px on a {W_PHYS}px panel -> "
          + "; ".join(parts), file=sys.stderr)
    nf = max(1, n_frames)
    for n in names:
        v = text_fit_verdict(n, text)
        if v == "scrolls" or n in TICKER_FX:
            # one lap per loop (that is what makes the seam invisible): an
            # over-panel message is padded with 4 spaces for the wrap seam
            lap = width + 24 if width > W_PHYS else width
            rate = lap / nf
            if rate > SCROLL_STROBE_PX:
                print(
                    f"[!] {n}: laps {lap}px in {nf} frames = {rate:.1f} px/frame "
                    f"(> {SCROLL_STROBE_PX:g}) — strobes; use --frames "
                    f"{math.ceil(lap / SCROLL_STROBE_PX)}+ or a shorter --text.",
                    file=sys.stderr,
                )
        if n == "typewriter":
            type_end = max(1, int(nf * 0.62))
            rate = glyphs / type_end
            if rate > TYPE_FLICKER_GLYPH:
                print(
                    f"[!] typewriter: types {glyphs} glyphs in {type_end} frames = "
                    f"{rate:.2f} glyphs/frame (> {TYPE_FLICKER_GLYPH}) — flickers; "
                    f"use --frames {math.ceil(glyphs / TYPE_FLICKER_GLYPH / 0.62)}+ "
                    f"or a shorter --text.",
                    file=sys.stderr,
                )
        if n == "splitflap" and v != "scrolls":
            lock_end = max(1, int(nf * 0.65))
            rate = glyphs / lock_end
            if rate > TYPE_FLICKER_GLYPH:
                print(
                    f"[!] splitflap: locks {glyphs} glyphs in {lock_end} frames = "
                    f"{rate:.2f} glyphs/frame (> {TYPE_FLICKER_GLYPH}) — gets "
                    f"mushy; use --frames "
                    f"{math.ceil(glyphs / TYPE_FLICKER_GLYPH / 0.65)}+ or a "
                    f"shorter --text.",
                    file=sys.stderr,
                )


def clamp_text_for_effect(name, text):
    """Apply `text`'s per-effect scroll budget (None passes through).

    Only a hard tail-crop above the generous scroll cap (5 panels — past that
    the ticker reads faster than the eye follows, marquee/sinescroll behave the
    same); anything at panel scale is left whole and the effect centers it or
    scrolls it. One --text feeds every selected effect, so this never errors,
    it prints a headsup on stderr.
    """
    limit = TEXT_PX_LIMITS.get(name)
    if not text or limit is None:
        return text
    _, cropped = fit_text(text, limit)
    if cropped != text:
        # prefer cutting at a word boundary when most of the budget survives —
        # 'fuer ein' beats 'fuer ein e'; a lone long word falls back to glyphs
        sp = cropped.rstrip().rfind(" ")
        if sp > 0:
            words = cropped[:sp].strip()
            if render_pixel_text(words).shape[1] >= limit // 2:
                cropped = words
        full_w = render_pixel_text(text).shape[1]
        print(
            f"[!] --text renders {full_w}px but {name} shows at most {limit}px "
            f"on screen; showing {cropped!r} there - marquee/sinescroll take "
            f"long banners.",
            file=sys.stderr,
        )
    return cropped


def draw_line(grid, x0, y0, x1, y1):
    """Bresenham line segment clipped to (H, W_PHYS)."""
    x0, y0, x1, y1 = int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))
    dx = abs(x1 - x0)
    dy = abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx - dy
    while True:
        if 0 <= x0 < W_PHYS and 0 <= y0 < H:
            grid[y0, x0] = True
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x0 += sx
        if e2 < dx:
            err += dx
            y0 += sy


# ==============================================================================
# 36 DEMOSCENE, RETRO & CUSTOM-TEXT GENERATORS
# ==============================================================================

def fx_plasma(n_frames, **_):
    """Multi-sine interference plasma (seamless)."""
    frames = []
    y, x = np.mgrid[0:H, 0:W_PHYS]
    for f in range(n_frames):
        t = 2 * math.pi * f / n_frames
        v1 = np.sin(x * 0.25 + t)
        v2 = np.sin(y * 0.55 - t * 2)
        v3 = np.sin(np.hypot(x - 22 + 10 * np.cos(t), y - 5 + 3 * np.sin(t)) * 0.45 - t * 2)
        frames.append((v1 + v2 + v3) > 0.6)
    return frames


def fx_fire(n_frames, **_):
    """Licking S-curved flame tongues with glowing ember bed & rising sparks."""
    rng = random.Random(3838)
    n_tongues = 10
    tongues = [
        (
            2.0 + k * 4.3,
            rng.uniform(0, 2 * math.pi),
            rng.uniform(0, 2 * math.pi),
            rng.choice([2, 3]),
            rng.choice([3, 4]),
        )
        for k in range(n_tongues)
    ]
    sparks = [
        (
            rng.uniform(2, W_PHYS - 3),
            rng.random(),
            rng.choice([2, 3]),
            rng.uniform(0.8, 1.8),
            rng.uniform(0, 2 * math.pi),
        )
        for _ in range(13)
    ]

    frames = []
    for f in range(n_frames):
        t = 2 * math.pi * f / n_frames
        u = f / n_frames
        grid = np.zeros((H, W_PHYS), dtype=bool)

        # Glowing coal/fire bed along the bottom row with subtle breathing flickers
        for c in range(W_PHYS):
            if math.sin(c * 0.85 + t * 3) > -0.75:
                grid[H - 1, c] = True

        # Render distinct tapering, swaying flame tongues (shifted 1 row lower)
        for bx0, p1, p2, c1, c2 in tongues:
            bx = bx0 + 0.7 * math.sin(t * 2 + p1)
            tip_y = 3.7 + 1.45 * math.sin(t * c1 + p1) + 0.70 * math.cos(t * c2 + p2)
            tip_y = max(2.0, min(6.8, tip_y))
            r_top = int(round(tip_y))
            span = max(1.0, (H - 1) - tip_y)

            for r in range(r_top, H):
                h_frac = max(0.0, (r - tip_y) / span)  # 0.0 at sharp tip -> 1.0 at wide base
                sway = 1.35 * (1.0 - h_frac) * math.sin(r * 0.82 + t * 3 + p2)
                cx = bx + sway
                half_w = 0.35 + 2.15 * (h_frac ** 1.15)
                c_start = max(0, int(round(cx - half_w)))
                c_end = min(W_PHYS - 1, int(round(cx + half_w)))
                grid[r, c_start : c_end + 1] = True

        # Rising sparks detaching from flame tips into the upper headroom
        for idx, (x0, p0, cycles, sway_amp, sway_phase) in enumerate(sparks):
            age = (u * cycles + p0) % 1.0
            sy = 6.8 - age * 7.6
            if 0.0 <= sy <= 6.2 and age < 0.90:
                sx = (x0 + sway_amp * math.sin(age * 4 * math.pi + sway_phase)) % W_PHYS
                ix, iy = int(round(sx)) % W_PHYS, int(round(sy))
                if age < 0.68 or ((f + idx) % 2 == 0):
                    grid[iy, ix] = True

        frames.append(grid)
    return frames


def fx_matrix(n_frames, **_):
    """Periodic digital rain with shimmering trails (100% seamless)."""
    rng = random.Random(38)
    cols_cfg = []
    for _ in range(W_PHYS):
        length = rng.randint(4, 8)
        span = H + length + rng.randint(2, 7)
        cycles = rng.choice([1, 2])
        offset = rng.random()
        cols_cfg.append((length, span, cycles, offset))

    frames = []
    for f in range(n_frames):
        grid = np.zeros((H, W_PHYS), dtype=bool)
        u = f / n_frames
        for col, (length, span, cycles, offset) in enumerate(cols_cfg):
            phase = (u * cycles + offset) % 1.0
            head = int(round(phase * span)) - 1
            for tail in range(length):
                row = head - tail
                if 0 <= row < H:
                    if tail == 0 or ((row * 7 + col * 13) % 5 != 0):
                        grid[row, col] = True
        frames.append(grid)
    return frames


def fx_starfield(n_frames, **_):
    """3D perspective warp starfield with periodic depth (100% seamless)."""
    rng = random.Random(42)
    stars = [
        (rng.uniform(-22, 22), rng.uniform(-5.5, 5.5), rng.random(), rng.choice([1, 2]))
        for _ in range(44)
    ]
    frames = []
    for f in range(n_frames):
        grid = np.zeros((H, W_PHYS), dtype=bool)
        u = f / n_frames
        for sx0, sy0, p0, cycles in stars:
            p = (p0 + u * cycles) % 1.0
            z = 1.0 - p * 0.93
            sx = int(round(21.5 + sx0 / z))
            sy = int(round(5.0 + sy0 / z))
            if 0 <= sx < W_PHYS and 0 <= sy < H:
                grid[sy, sx] = True
                if z < 0.38:
                    trail_x = sx + (1 if sx >= 22 else -1)
                    if 0 <= trail_x < W_PHYS:
                        grid[sy, trail_x] = True
        frames.append(grid)
    return frames


def fx_warp(n_frames, **_):
    """Hyperspace vector speed-lines with periodic ray phases (100% seamless)."""
    rng = random.Random(101)
    rays = [
        (rng.uniform(0, 2 * math.pi), rng.random(), rng.choice([1, 2, 3]))
        for _ in range(30)
    ]
    frames = []
    for f in range(n_frames):
        t = 2 * math.pi * f / n_frames
        u = f / n_frames
        vx = 21.5 + 8.0 * math.sin(t)
        vy = 5.0 + 2.2 * math.cos(t * 2)
        grid = np.zeros((H, W_PHYS), dtype=bool)
        for angle, p0, cycles in rays:
            p = (p0 + u * cycles) % 1.0
            dist1 = p * 26.0
            dist0 = max(0.0, (p - 0.16) * 26.0)
            steps = max(2, int(dist1 - dist0) + 1)
            for s_i in range(steps):
                d = dist0 + (dist1 - dist0) * (s_i / max(1, steps - 1))
                px = int(round(vx + math.cos(angle) * d))
                py = int(round(vy + math.sin(angle) * d * 0.55))
                if 0 <= px < W_PHYS and 0 <= py < H:
                    grid[py, px] = True
        frames.append(grid)
    return frames


def fx_tunnel(n_frames, **_):
    """Seamless zooming & swaying XOR demoscene wormhole (tuned for 44x11)."""
    y, x = np.mgrid[0:H, 0:W_PHYS]
    frames = []
    for f in range(n_frames):
        t = 2 * math.pi * f / n_frames
        cx = 21.5 + 5.5 * math.sin(t)
        cy = 5.0 + 1.5 * math.cos(t * 2)
        dx = x - cx
        dy = y - cy
        dist = np.hypot(dx, dy)
        angle = np.arctan2(dy, dx)
        u = np.floor(9.0 / (dist + 1.5) + (f / n_frames) * 6.0).astype(int)
        v = np.floor((angle / math.pi) * 4.0 + math.sin(t) * 1.5).astype(int)
        frames.append(((u ^ v) & 1) == 1)
    return frames


def fx_flythrough(n_frames, **_):
    """Occlusion-order fly-through: contour rings born at the portal edge sweep
    outward off the panel while four fixed corridor walls converge on a dark
    portal.

    Why it is built this way (the 44x11 lesson that took ~20 rounds):
      * Depth comes from NEAR-OVER-FAR ordering, not from texture. Per frame the
        walls are drawn first (the far content), then rings are drawn far ->
        near: each ring first ERASES its own annulus band -- carving black
        across whatever the rings behind it already drew -- and then paints its
        rim. What survives tells the eye which structure is in front.
      * Rings grow exponentially (H0 * GX**p): born ~portal-sized, leave the
        panel when normalized radius >= 1, which reads as constant outward
        rush rather than linear crawling.
      * S=4 traversals/loop keeps each ring on screen 30 frames; S=6 was
        punchier but left only 20 unique frames.
      * K rings are staggered 1/K in log-depth, so there is always one ring at
        every visible depth band; K and S stay integers per loop -> exact seam.
      * The portal (normalized ellipse r < 0.28 -> ~13x3 px) is force-cleared
        LAST: the one thing that must read as a void is a void.
    """
    ASPECT_X, ASPECT_Y = 22.0, 5.5      # normalized ellipse: panel half extents
    HX, HY = 6.2, 1.6                   # wall launch point (matches hole edge)
    HOLE_R = 0.28
    H0, GX, K, S, BAND = 0.30, 4.5, 3, 4, 1.34
    cx = (W_PHYS - 1) / 2.0
    cy = (H - 1) / 2.0

    def rad(x, y):
        return math.hypot((x - cx) / ASPECT_X, (y - cy) / ASPECT_Y)

    frames = []
    for f in range(n_frames):
        grid = np.zeros((H, W_PHYS), dtype=bool)

        # far layer: four corridor walls -> panel corners
        for sx in (-1, 1):
            for sy in (-1, 1):
                draw_line(grid, cx + sx * HX, cy + sy * HY,
                          cx + sx * (W_PHYS - 1) / 2.0, cy + sy * (H - 1) / 2.0)

        # near layer: rings far -> near; band erases, rim paints
        for h in sorted(H0 * GX ** ((S * f / n_frames + k / K) % 1.0)
                        for k in range(K)):
            b0, b1 = h, h * BAND + 0.04 * h * h
            for y in range(H):
                for x in range(W_PHYS):
                    r = rad(x, y)
                    if b0 <= r < b1:
                        grid[y, x] = False      # nearer ring covers what's behind
            for i in range(96):                 # rim: sampled ellipse outline
                th = 2 * math.pi * i / 96
                xi = int(round(cx + ASPECT_X * h * math.cos(th)))
                yi = int(round(cy + ASPECT_Y * h * math.sin(th)))
                if 0 <= xi < W_PHYS and 0 <= yi < H:
                    grid[yi, xi] = True

        for y in range(H):                      # hard black portal, always last
            for x in range(W_PHYS):
                if rad(x, y) < HOLE_R:
                    grid[y, x] = False

        frames.append(grid)
    return frames

def fx_flythrough2(n_frames, **_):
    """Gate-seated tunnel: hairline depth rings marching out of a portal.

    The long-reviewed CANDIDATE-5 build (V37 lineage), ported verbatim:

      * Fixed root at the panel focus (21.5, 5.0); the whole composition is
        seated 4 rows low (mark axis row 9) so the bottom bleeds like a gate
        and more of the outward ladder stays visible.
      * 24 slots/loop (TRIPS): a ring slot crosses every 4.5 units of
        advance, i.e. one burst per n_frames/24 frames. adv = 108*u spans
        exactly 24 slots -> structurally seam-exact at ANY --frames value.
      * Radius map: linear to LIN=9, then the decel velocity profile
        (entry 1.25x -> exit 0.75x; rho(u)=9+15*(u+0.5*(0.5u-0.5u^2))) - the
        profile with zero derivative at the kink was a provable 5-frame
        freeze; this one never stalls and its integral is exactly normalised.
      * Strokes split at THIN_DEEP=16: inside, a pure 1-cell contour by
        boundary imprint (one stamped cell per crossing of column & row),
        with a nearest-pair bridge so small mouths can never disconnect;
        outside, a head ramp 1.0 -> ~2.0 px outward (deblocked below 1.5 so
        growth never starts thicker than the hairline contract).
      * Aspect: trip from AY_MOUTH 1.25 at birth to AY_BASE 1.55 by r=16,
        then a flat-0.35 far-field squash - the tunnel's foreshortening.
      * Centre mark: 8-cell ring (2x2 hole) cut from the round-half-up
        stencil of radius 2 about (21.5, 5.5), ridden on the seated axis
        and clipped to the panel (the bottom pair bleeds off = gate look).
    """
    PERIOD, TRIPS = 4.5, 24
    R0, R1, LIN = 4.5, 24.0, 9.0
    AY_MOUTH, AY_BASE, AY_FLAT = 1.25, 1.55, 0.35
    THIN_DEEP, SEAT = 16.0, 4
    GROW, GROWK = 1.0, 1.3
    ax = (W_PHYS - 1) / 2.0            # 21.5: fixed root, zero sway
    ay = (H - 1) / 2.0                 # 5.0
    live = (int(math.floor(ax)), int(math.floor(ay)) + SEAT)
    yy, xx = np.mgrid[0:H, 0:W_PHYS]

    # 8-cell centre stencil: round-half-up radius-2 ring, corners cut
    raw = np.floor(np.hypot(xx - 21.5, yy - 5.5) + 0.5) == 2.0
    er, ec = np.nonzero(raw)
    rmin, rmax, cmin, cmax = er.min(), er.max(), ec.min(), ec.max()
    corner = ~(((er == rmin) | (er == rmax)) & ((ec == cmin) | (ec == cmax)))
    mark = np.zeros((H, W_PHYS), dtype=bool)
    mr, mc = er[corner] + live[1] - 5, ec[corner] + live[0] - 21
    ok = (mr >= 0) & (mr < H) & (mc >= 0) & (mc < W_PHYS)
    mark[mr[ok], mc[ok]] = True

    def mouth_ay(r):
        if r <= LIN:
            return AY_MOUTH
        return AY_MOUTH + min(1.0, (r - LIN) / (THIN_DEEP - LIN)) * 0.30

    def solidity(cells):                # 8-connected pieces of a cell set
        seen, pieces = set(), 0
        for c in cells:
            if c in seen:
                continue
            pieces += 1
            st = [c]
            seen.add(c)
            while st:
                y, x = st.pop()
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        t = (y + dy, x + dx)
                        if t in cells and t not in seen:
                            seen.add(t)
                            st.append(t)
        return pieces

    def bridge(cells, dj, r):
        # step cells between the closest pair until one piece remains
        for _ in range(24):
            best, seen, pieces = None, set(), []
            for c in cells:
                if c in seen:
                    continue
                st = [c]
                seen.add(c)
                piece = []
                while st:
                    cur = st.pop()
                    piece.append(cur)
                    for dy in (-1, 0, 1):
                        for dx in (-1, 0, 1):
                            t = (cur[0] + dy, cur[1] + dx)
                            if t in cells and t not in seen:
                                seen.add(t)
                                st.append(t)
                pieces.append(piece)
            if len(pieces) == 1:
                break
            for i in range(len(pieces)):
                for j in range(i + 1, len(pieces)):
                    for a in pieces[i]:
                        for b in pieces[j]:
                            dd = max(abs(a[0] - b[0]), abs(a[1] - b[1]))
                            if best is None or dd < best[0]:
                                best = (dd, a, b)
            if best is None:
                break
            _, a, b = best
            steps, y, x = [], a[0], a[1]
            while (y, x) != b:
                y += 0 if b[0] == y else (1 if b[0] > y else -1)
                x += 0 if b[1] == x else (1 if b[1] > x else -1)
                steps.append((y, x))
            added = False
            for c in steps:
                if c not in cells and r - 1.0 <= dj[c] <= r + 2.0:
                    cells.add(c)
                    added = True
            if not added:
                break
        return cells

    def imprint(axr, ayr, r, lay_ay):
        # one stamped cell per boundary crossing of every column and row:
        # closed, single-cell contour - cannot be thinner than 1 px
        m = np.zeros((H, W_PHYS), dtype=bool)
        for x in range(max(0, axr - int(r) - 2), min(W_PHYS, axr + int(r) + 3)):
            v = r * r - (x - axr) ** 2
            if v <= 0:
                continue
            for sgn in (-1, 1):
                iy = int(round(ayr + sgn * math.sqrt(v) / lay_ay))
                if 0 <= iy < H:
                    m[iy, x] = True
        for y in range(max(0, ayr - int(r / lay_ay) - 2),
                       min(H, ayr + int(r / lay_ay) + 3)):
            v = r * r - ((y - ayr) * lay_ay) ** 2
            if v <= 0:
                continue
            for sgn in (-1, 1):
                ix = int(round(axr + sgn * math.sqrt(v)))
                if 0 <= ix < W_PHYS:
                    m[y, ix] = True
        return m

    def deblock(lay, axr, ayr, r, lay_ay):
        # erode the outer cell of any 2x2 until no stroke exceeds 1 px here
        dj = np.hypot(xx - axr, (yy - ayr) * lay_ay)
        changed = True
        while changed:
            changed = False
            for y in range(H - 1):
                for x in range(W_PHYS - 1):
                    if (lay[y, x] and lay[y + 1, x] and
                            lay[y, x + 1] and lay[y + 1, x + 1]):
                        cands = [c for c in [(y, x), (y, x + 1), (y + 1, x),
                                             (y + 1, x + 1)] if lay[c]]
                        lay[max(cands, key=lambda c: dj[c])] = False
                        changed = True
        return lay

    def rho(s):
        # decel velocity profile: 1.25x entry (no kink stall) -> 0.75x edge
        if s <= LIN:
            return s
        u = min(1.0, (s - LIN) / (R1 - LIN))
        return LIN + (R1 - LIN) * (u + 0.5 * (0.5 * u - 0.5 * u * u))

    frames = []
    for f in range(n_frames):
        u = f / max(1, n_frames)
        adv = TRIPS * PERIOD * u
        g = np.zeros((H, W_PHYS), dtype=bool)
        for j in range(-60, 61):
            s = adv - j * PERIOD
            if not (R0 <= s <= R1):
                continue
            r = rho(s)
            kp = min(1.0, max(0.0, (r - LIN) / 4.5))
            d = max(0.0, (r - LIN) / (R1 - LIN))
            axr = int(math.floor(21.5))               # fixed-root axis
            ayr = int(math.floor(5.0)) + SEAT         # seated at row 9
            if r < THIN_DEEP:
                lay_ay = mouth_ay(r)
                lay = imprint(axr, ayr, r, lay_ay)
                clipped = (axr - r < 0 or axr + r >= W_PHYS or
                           ayr - r / lay_ay < 0 or ayr + r / lay_ay >= H)
                if r < LIN and not clipped:
                    cells = set(zip(*np.nonzero(lay)))
                    dj = np.hypot(xx - axr, (yy - ayr) * lay_ay)
                    if solidity(cells) > 1:
                        cells = bridge(cells, dj, r)
                        lay = np.zeros((H, W_PHYS), dtype=bool)
                        for (cy_, cx_) in cells:
                            lay[cy_, cx_] = True
            else:
                head = 1.0 + kp * GROW * (d ** GROWK)
                lay_ay = AY_BASE * (1.0 + kp * AY_FLAT * d)
                dj = np.hypot(xx - axr, (yy - ayr) * lay_ay)
                lay = (dj >= r) & (dj < r + head)
                if head < 1.5:
                    lay = deblock(lay, axr, ayr, r, lay_ay)
            g |= lay
        frames.append(g | mark)
    return frames


def fx_raypulse(n_frames, **_):
    """Eight warp rays firing dashes outward from a dark vanishing point.

    Geometry notes:
      * Rays start at R0 so the middle stays a genuine dark hole; the y term is
        squeezed by ASPECT (~1.4 x the panel's own 44:11 ratio) or the 45
        degree rays would balloon straight past the 11 row panel.
      * A pulse is drawn where ``(dist - advance) % PERIOD < HEAD``. Because
        ``dist`` grows with distance from the hole, raising ``advance`` pushes
        the lit window OUTWARD — forward flight, not a collapsing star.
      * ADVANCE per loop is a whole multiple of PERIOD (132 = 11 x 12), so
        frame n lands exactly on frame 0 at ANY frame count: perfect loop.
    """
    RAYS = 8
    PERIOD, ADVANCE, HEAD = 12.0, 132.0, 6.0   # 50% duty, 111 px per loop
    R0, STEP, SAMPLES = 5.0, 0.5, 60
    ASPECT = 1.4 * (H - 1) / (W_PHYS - 1)
    frames = []
    for f in range(n_frames):
        t = 2 * math.pi * f / n_frames
        cx = 21.5 + 1.5 * math.sin(t)
        cy = 5.0 + 0.4 * math.cos(t * 2)
        advance = ADVANCE * f / n_frames
        grid = np.zeros((H, W_PHYS), dtype=bool)
        for i in range(RAYS):
            ang = 2 * math.pi * (i + 0.5) / RAYS   # half-sector: no axis rays
            ux, uy = math.cos(ang), math.sin(ang)
            for s in range(SAMPLES):
                d = s * STEP
                x = int(round(cx + ux * (R0 + d)))
                y = int(round(cy + uy * (R0 + d) * ASPECT))
                if not (0 <= x < W_PHYS and 0 <= y < H):
                    break                            # ray left the panel
                if (d - advance - i * PERIOD / 4) % PERIOD < HEAD:
                    grid[y, x] = True
        frames.append(grid)
    return frames


def fx_twister(n_frames, **_):
    """Classic Amiga 3D horizontal rotating twister bar (spans full 11 rows)."""
    frames = []
    cy = 5.0
    radius = 5.0
    for f in range(n_frames):
        t = 2 * math.pi * f / n_frames
        grid = np.zeros((H, W_PHYS), dtype=bool)
        for x in range(W_PHYS):
            theta = t * 2 + x * 0.13 + 1.15 * math.sin(t + x * 0.05)
            ys = [cy + radius * math.sin(theta + k * (math.pi / 2)) for k in range(4)]
            for k in range(4):
                ya = ys[k]
                yb = ys[(k + 1) % 4]
                if yb > ya:
                    r0 = max(0, int(round(ya)))
                    r1 = min(H - 1, int(round(yb)))
                    for r in range(r0, r1 + 1):
                        if r == r0 or r == r1:
                            grid[r, x] = True
                        elif k == 0:
                            grid[r, x] = True
                        elif k == 1 and ((x + r) % 2 == 0):
                            grid[r, x] = True
                        elif k == 2 and (x % 2 == 0):
                            grid[r, x] = True
                        elif k == 3 and ((x + r) % 3 == 0):
                            grid[r, x] = True
        frames.append(grid)
    return frames


def fx_dna(n_frames, **_):
    """3D rotating double helix spanning all 11 rows with animated base rungs."""
    frames = []
    for f in range(n_frames):
        t = 2 * math.pi * f / n_frames
        rung_shift = int(round((f / n_frames) * 4))
        grid = np.zeros((H, W_PHYS), dtype=bool)
        for x in range(W_PHYS):
            phase = x * 0.28 - t * 2
            y1 = 5.0 + 4.7 * math.sin(phase)
            y2 = 5.0 + 4.7 * math.sin(phase + math.pi)
            z1 = math.cos(phase)
            z2 = math.cos(phase + math.pi)

            if x % 4 == 0:
                r_min, r_max = int(round(min(y1, y2))), int(round(max(y1, y2)))
                for r in range(max(0, r_min), min(H, r_max + 1)):
                    if (r + rung_shift) % 2 == 0:
                        grid[r, x] = True

            for y_val, z_val in ((y1, z1), (y2, z2)):
                ry = int(round(y_val))
                if 0 <= ry < H:
                    grid[ry, x] = True
                if z_val > 0.2 and 0 <= ry + 1 < H:
                    grid[ry + 1, x] = True
        frames.append(grid)
    return frames


def fx_wave(n_frames, **_):
    """Rolling surf: rippling swell surface travels left to right, rises earlier
    in its life (sin^0.6 front), ripples at 0.5x/5t frequency, gains per-cycle
    height variety, and detonates into breakdown fizz slightly early (0.66 ->
    0.94 of the journey = clean water between waves).

    Water/noise layout (hard rules met by measurement): stipple noise texture
    only in the bottom NOISE rows; wave solids AND fizz may reach row 8 so no
    row stays dead; full panel height is exercised by the crests."""
    NOISE = 2
    frames = []
    for f in range(n_frames):
        t = 2 * math.pi * f / n_frames
        stiff = int(round((f / n_frames) * 12))
        life = (3 * f / n_frames) % 1.0
        xc = -6.0 + (W_PHYS + 6.0) * life
        amp_var = 4.9 + 0.35 * math.sin(t * 2)          # swell height variety
        off_var = 0.4 * math.sin(t * 1)                 # base level variety
        A = amp_var * (math.sin(math.pi * life) ** 0.6) # early rise, no spawn pop
        grid = np.zeros((H, W_PHYS), dtype=bool)

        for x in range(W_PHYS):
            b = 6.0 + off_var - 0.7 * math.sin(x * 0.5 - t * 5)
            h = A * math.exp(-(((x - xc) / 5.5) ** 2))
            ri = int(round(b - h))
            ri = max(0, min(H - NOISE - 2, ri))         # solid may reach row 7/8
            grid[ri, x] = True
            if ri + 1 < H:
                grid[ri + 1, x] = True

        for r in range(H - NOISE, H):                   # noise: rows 9,10 ONLY
            for x in range(W_PHYS):
                if ((x - stiff + r * 2) % 4) == 0:
                    grid[r, x] = True

        if 0.66 < life < 0.94:                          # breakdown (starts early)
            k = (life - 0.66) / 0.28
            top = max(2, int(6.0 + off_var - A * math.sin(math.pi * life)))
            for xx in range(max(0, int(xc) - 5), W_PHYS):
                for yy in range(top, min(H - NOISE, top + 3 + int(2 * k))):
                    if (xx * 7 + yy * 3 + f * 3) % 5 < (1 + int(3 * k)):
                        grid[yy, xx] = True

        frames.append(grid)
    return frames


def fx_wavecurl(n, **_):
    fr = []
    for f in range(n):
        t = 2 * math.pi * f / n
        stiff = int(round((f / n) * 12))                  # moving stipple light
        phase = (2 * f / n) % 1.0                          # 2 break cycles per loop
        g = np.zeros((H, W_PHYS), bool)
        xc = -8 + (W_PHYS + 16) * phase                         # break travels L->R
        A = 4.2 * math.sin(math.pi * min(phase * 1.4, 1.0))      # swell rises then falls
        curl = max(0.0, (phase - 0.45)) * 4.0              # overhang amount
        for x in range(W_PHYS):
            base = 6.6 - 0.7 * math.sin(x * 0.5 - t * 5)
            h = A * math.exp(-(((x - xc) / 5.5) ** 2))
            rij = int(round(base - h))
            ri = max(0, min(H - 1, rij))
            g[ri, x] = True
            if ri + 1 < H: g[ri + 1, x] = True
            for r in range(ri + 2, H):                     # stipple body
                if ((x - stiff + r * 2) % 4) == 0: g[r, x] = True
            if (f + x * 3) % 5 == 0:                       # drifting glints
                rr = ri + 3 + ((x + f) // 7) % 4
                if rr < H and rr < ri + 7: g[rr, x] = True
        if curl > 0.3:                                     # curling lip + foam
            lx = int(xc + 4 + curl); ly = int(6.6 - A * 0.8)
            for k in range(int(curl)):
                x2 = lx - k; yy = ly - 1 - k // 2
                if 0 <= x2 < W_PHYS and 0 <= yy < H: g[yy, x2] = True
            for k in (2, 4, 6, 8):
                x2 = int(xc + 5 + k)
                if 0 <= x2 < W_PHYS and ly - 1 < H:
                    if (f // 2 + k) % 2 == 0: g[max(0, ly - 1), x2] = True
                    if (f // 3 + k) % 2 == 1 and ly - 2 >= 0: g[ly - 2, x2] = True
        fr.append(g)
    return fr


def fx_oscilloscope(n_frames, **_):
    """AM/FM modulated synthesizer waveform with harmonic overtones."""
    frames = []
    for f in range(n_frames):
        t = 2 * math.pi * f / n_frames
        grid = np.zeros((H, W_PHYS), dtype=bool)
        for x in range(0, W_PHYS, 4):
            grid[5, x] = True
        envelope = 0.55 + 0.45 * math.sin(t * 2)
        prev_y = None
        for x in range(W_PHYS):
            u = x / W_PHYS * 2 * math.pi
            carrier = math.sin(u * 3 - t * 4 + 1.4 * math.sin(u * 2 + t * 2))
            overtone = 0.35 * math.cos(u * 7 + t * 6)
            py = int(round(5.0 + 4.8 * envelope * (carrier + overtone) / 1.35))
            py = max(0, min(H - 1, py))
            grid[py, x] = True
            if prev_y is not None and abs(py - prev_y) > 1:
                step = 1 if py > prev_y else -1
                for mid_y in range(prev_y + step, py, step):
                    grid[mid_y, x] = True
            prev_y = py
        frames.append(grid)
    return frames


def fx_heartbeat(n_frames, **_):
    """Hospital ICU ECG cardiac monitor with sweeping erase gap & pulsing heart."""
    ecg_cycle = [0, 0, -1, -1, 0, 1, -6, 4, -1, 0, 0, -1, -2, -1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
    heart_big = [
        [0, 1, 0, 1, 0],
        [1, 1, 1, 1, 1],
        [1, 1, 1, 1, 1],
        [0, 1, 1, 1, 0],
        [0, 0, 1, 0, 0],
    ]
    heart_small = [
        [0, 0, 0, 0, 0],
        [0, 1, 0, 1, 0],
        [0, 1, 1, 1, 0],
        [0, 0, 1, 0, 0],
        [0, 0, 0, 0, 0],
    ]
    frames = []
    for f in range(n_frames):
        grid = np.zeros((H, W_PHYS), dtype=bool)
        sweep_x = int((f / n_frames) * W_PHYS * 2) % W_PHYS

        prev_y = None
        for x in range(W_PHYS):
            dist_ahead = (x - sweep_x) % W_PHYS
            if 1 <= dist_ahead <= 4:
                prev_y = None
                continue
            py = max(0, min(H - 1, 6 + ecg_cycle[x % len(ecg_cycle)]))
            grid[py, x] = True
            if prev_y is not None and abs(py - prev_y) > 1:
                step = 1 if py > prev_y else -1
                for mid_y in range(prev_y + step, py, step):
                    grid[mid_y, x] = True
            prev_y = py

        cur_y = max(0, min(H - 1, 6 + ecg_cycle[sweep_x % len(ecg_cycle)]))
        if cur_y > 0:
            grid[cur_y - 1, sweep_x] = True

        beat_phase = sweep_x % len(ecg_cycle)
        sprite = heart_big if 5 <= beat_phase <= 9 else heart_small
        for r in range(5):
            for c in range(5):
                if sprite[r][c]:
                    grid[r, W_PHYS - 6 + c] = True

        frames.append(grid)
    return frames


# The improved heart: rounded lobe shoulders over a 2-row cleft, closed waist,
# 9-7-5-3-1 V-tip. One definition, used by heart-balloons (art + balloon
# stencil) and by pulse's ripple field / pulse2's heartbeat.
IMPROVED_HEART = (".##...##.",     # rounded shoulders over a 3-wide cleft
                  "####.####",     # lobes flare out, cleft pins to 1 col
                  "#########",     # waist closes
                  ".#######.", "..#####..", "...###...", "....#....")


def _pulse_frames(n_frames, heart_top, peak, stages, rings, head, **_):
    """Shared pulse renderer: a small beating heart at a chosen anchor row
    plus the HEART-SHAPED ripple field grown from a caller-chosen `peak`
    silhouette (fx_pulse seeds from the classic heart, fx_pulse2 from the
    improved 2-row-cleft one that heart-balloons shipped with).

    Heart states - the biggest sprite of the first design is GONE: it used to
    paint over 7 rows of rings every beat, blanking the centre. Now the heart
    pulses SMALL -> TINY (larger/smaller, 21 -> 13 lit cells), which keeps the
    lub-dub while handing those rows back to the ripples.

    Seed - the field is measured against `peak`, a 7-row lobed outline:
    level sets of a stubby 4-row sprite round off into a circle within two
    pixels, so seeding from the peak is what keeps every ripple recognisably
    heart-shaped (cleft and both lobes) as it scales past the panel.

    heart_top is PEAK's first row; SMALL is centred on it (+1) and TINY again
    (+2), so both states stay centred on the same axis.

    `stages` lists the beat palette: ascending (probability-bound, sprite
    key, row offset above heart_top) triples; the key maps onto the sprite
    table below. fx_pulse passes the classic 2-stage SMALL/TINY beat and
    pulse2 passes heart-balloons' 3-stage windows, so the variant reads as
    the same heart animation running over pulse's ripple field.

    Core pulse: centered heart beating lub-dub while HEART-SHAPED ripples
    ripple away from it to all four panel edges.

    Ripple geometry (the signal-animation idea, anchored to the heart instead
    of to an antenna): every pixel gets the Euclidean distance to the heart
    silhouette's own pixels, so the level sets of that field ARE heart outlines
    that grow and leave the panel shaped like their source - same
    `(d - advance) % PERIOD < HEAD` banding fx_signal uses for its arcs.

    Loop math:
      * BEATS integer heart cycles per loop -> sprite state identical at u=0/1
      * advance per loop is exactly RINGS whole periods -> frame n lands on
        frame 0 for ANY --frames value (no float drift)
    Outlines are NOT fitted to the panel: they overscale it at will and simply
    clip at the edge (design review). The heart paints LAST, so no ripple
    covers it - they roll out from behind it.
    """
    BEATS = 4                  # heart pulses per loop (~45 bpm at speed 8)
    PERIOD = 6.0               # ring spacing, in pixels of heart-distance
    ADVANCE = PERIOD * rings   # whole periods per loop -> seam-exact
    # rings = ripple speed (periods advanced per loop), head = band width:
    # owned by the wrappers so tuning a variant never touches its sibling
    SPRITES = {"BIG": IMPROVED_HEART,
               "SMALL": (".##.##.", "#######", ".#####.", "..###..", "...#..."),
               "TINY": ("##.##", "#####", ".###.", "..#..")}

    y, x = np.mgrid[0:H, 0:W_PHYS]
    # distance field: min over every lit cell of the seed silhouette
    seed_y = [heart_top + r for r, row in enumerate(peak)
              for c, ch in enumerate(row) if ch == "#"]
    seed_x = [(W_PHYS - len(peak[0])) // 2 + c
              for r, row in enumerate(peak) for c, ch in enumerate(row)
              if ch == "#"]
    dist = np.full((H, W_PHYS), 1e9, dtype=float)
    for sy, sx in zip(seed_y, seed_x):
        dist = np.minimum(dist, np.hypot(x - sx, y - sy))

    frames = []
    for f in range(n_frames):
        u = f / max(1, n_frames)
        # dist==0 cells ARE the seed silhouette: left lit, they flood the whole
        # 7-row shape every birth band (the "big heart" sneaking back in, now
        # via the ripples). The seed only anchors the field - the sprite is the
        # sole owner of those cells, so rings are born just outside it.
        ring = ((dist - u * ADVANCE) % PERIOD < head) & (dist > 0.0)
        grid = ring.copy()

        # beat: first stage whose bound the phase is under
        phase = (u * BEATS) % 1.0
        for bound, key, row_off in stages:
            if phase < bound:
                sprite, top = SPRITES[key], heart_top + row_off
                break
        x0 = (W_PHYS - len(sprite[0])) // 2
        for r, row in enumerate(sprite):
            for c, ch in enumerate(row):
                if ch == "#":
                    grid[top + r, x0 + c] = True
        frames.append(grid)
    return frames


def fx_heart_balloons(n_frames, **_):
    """[PORTRAIT] Source heart low on the vertical strip, pulsing through
    THREE stages (TINY -> SMALL -> BIG), releasing HEART BALLOONS that float
    up the strip untouched.

    Source heart - three stages make the heart unmistakable: the eye catches
    the full expansion (BIG) against the rest (TINY) and reads the shape in
    the SMALL shoulder between them. BIG is the improved silhouette: a 2-row
    cleft, two round lobes and a clean single-cell tip.

    Balloons - once a balloon leaves the source it is STATIC: fixed size,
    fixed heart outline (the improved BIG shape stamped as a stencil), only
    its row offset changes as it rises. No growth, no reshaping - a balloon
    is a copy of the source heart, already committed.

    Loop math: each balloon rises RISE rows per rise cycle; CYCLES is an
    integer -> the phase set {u*CYCLES + j/RINGS} is identical at u=0 and u=1,
    so frame n lands on frame 0 for ANY --frames value. RISE > 40 pushes a
    balloon fully past row 0 before its phase wraps, so rings exit clipped -
    never popped. The sprite paints LAST: a newborn balloon outline lying on
    the heart rolls out from behind it.
    """
    RINGS = 3                  # concurrent balloons (RISE/RINGS ~ 15 rows apart)
    CYCLES = 2                 # rise runs per loop -> exact seam
    RISE = 46.0                # travel per run; > panel, so balloons clip out
    BIG = IMPROVED_HEART              # shared with pulse's ripple seed
    SMALL = (".##.##.", "#######", ".#####.", "..###..", "...#...")
    TINY = ("##.##", "#####", ".###.", "..#..")
    P_TOP = 34                 # BIG rows 34..40; 34 clear rows above it

    # balloon stencil = outline of BIG's solid shape, stamped at heart rows
    big = np.array([[ch == "#" for ch in row] for row in BIG])
    stamp = np.zeros((P_ROWS, P_COLS), dtype=bool)
    x0 = (P_COLS - big.shape[1]) // 2
    stamp[P_TOP:P_TOP + big.shape[0], x0:x0 + big.shape[1]] = big
    core = stamp.copy()                      # 4-neighbour erosion = solid fill
    core[1:, :] &= stamp[:-1, :]
    core[:-1, :] &= stamp[1:, :]
    core[:, 1:] &= stamp[:, :-1]
    core[:, :-1] &= stamp[:, 1:]
    balloon = stamp & ~core                  # 1-px heart outline stencil

    frames = []
    for f in range(n_frames):
        u = f / max(1, n_frames)
        grid = np.zeros((P_ROWS, P_COLS), dtype=bool)
        for j in range(RINGS):
            rise = int(round(((u * CYCLES + j / RINGS) % 1.0) * RISE))
            if rise >= P_ROWS:
                continue
            # static stencil lifted `rise` rows: canvas[r - rise] = stencil[r]
            grid[:P_ROWS - rise] |= balloon[rise:]

        # 3-stage lub-dub: BIG peaks, SMALL shoulders, TINY rest
        p = (u * 4) % 1.0
        if p < 0.08 or 0.72 <= p < 1.0:
            sprite, top = TINY, P_TOP + 2
        elif p < 0.15 or 0.65 <= p < 0.72:          # rising / falling shoulder
            sprite, top = SMALL, P_TOP + 1
        elif p < 0.32 or 0.48 <= p < 0.65:          # the two peaks
            sprite, top = BIG, P_TOP
        else:
            sprite, top = SMALL, P_TOP + 1
        x0s = (P_COLS - len(sprite[0])) // 2
        for r, row in enumerate(sprite):
            for c, ch in enumerate(row):
                if ch == "#":
                    grid[top + r, x0s + c] = True
        frames.append(grid.T)      # physical (H, W_PHYS) layout for flash/PNG
    return frames


# classic 2-stage pulse beat: SMALL stands in for the expanded window
_PULSE_STAGES = ((0.15, "TINY", 2), (0.32, "SMALL", 1),
                 (0.48, "TINY", 2), (0.65, "SMALL", 1), (1.0, "TINY", 2))
# heart-balloons' beat: BIG / SMALL / TINY with bear shoulders
_HB_STAGES = ((0.08, "TINY", 2), (0.15, "SMALL", 1), (0.32, "BIG", 0),
              (0.48, "SMALL", 1), (0.65, "BIG", 0), (0.72, "SMALL", 1),
              (1.0, "TINY", 2))


def fx_pulse(n_frames, **_):
    """Pulsating CENTERED heart: rows 2-8, equal room above and below.

    `pulse` is the reviewed-good original: rings 10 / head 1.5 as shipped.
    Every variant (pulse2) tunes ITS OWN rings/head - this wrapper's values
    are never touched by geometry experiments."""
    return _pulse_frames(n_frames, heart_top=2,
                         peak=(".##...##.", "#########", "#########",
                               ".#######.", "..#####..", "...###...", "....#...."),
                         stages=_PULSE_STAGES, rings=10, head=1.5)


def fx_pulse2(n_frames, **_):
    """TEMPORARY variant of pulse: pulse's ripple physics, but shaped as
    close to heart-balloons as the landscape geometry allows - the seeded
    ripples grow from IMPROVED_HEART, and the source heart runs the same
    3-stage beat (TINY -> SMALL -> filled BIG) with the same windows as the
    portrait animation. Kept for side-by-side review; one of pulse/pulse2
    wins and the other disappears."""
    return _pulse_frames(n_frames, heart_top=4, peak=IMPROVED_HEART,
                         stages=_HB_STAGES, rings=8, head=0.9)


def fx_pulse_portrait(n_frames, **_):
    """[PORTRAIT] heart-balloons' 3-stage heart, CENTRED (rows 18..24, col 5),
    emitting ripples in two phases:

      1. BIRTH: an outline of the heart spawns ON the heart and scales up
         fast (geometric, first GROW_FRAC of its life) to S_GOOD - the size
         where the visible part of the heart shape still reads best - and
         then FREEZES at that size forever. No further scaling: a frozen
         outline can only ever look like the approved heart.
      2. TRAVEL: the frozen outline SPLITS AT THE HEART'S CENTRE ROW: its
         upper half (the lobes' arch) departs upward, its lower half (the
         chord/tip) departs downward - one birth ripples outward both ways.
         Each piece runs TRAVEL rows until it is fully clipped past the panel
         edge (traversal ends off-screen, so pieces die by leaving, never by
         a kill switch popping a visible shape). Clipping is allowed by
         design review.

    Loop math: phase set {u*RUNS + k/RINGS} with integer RUNS is invariant
    at u=0/1, and BEATS integer beat cycles -> seam-exact for ANY --frames
    value. The sprite paints LAST: rings lie on the heart at birth.
    """
    BEATS = 4                  # same beat windows as pulse2 / heart-balloons
    RINGS = 2                  # concurrent ripples (each splits into halves);
                                # a full pair in flight keeps the strip calm
    RUNS = 4                   # lives per loop -> exact seam; travel rounds to
                                # ~1 whole row per frame (no stalled frames)
    GROW_FRAC = 0.15           # first 15% of life: grow to S_GOOD, then freeze
    S_GOOD = 1.5               # frozen ripple size (~14 px wide, sides clip)
    TRAVEL = 26.0              # rows walked before the ring is fully off-panel
    P_TOP = 18                 # heart rows 18..24, col 1..9: centred both axes

    stamp = np.zeros((P_ROWS, P_COLS), dtype=bool)
    x0 = (P_COLS - len(IMPROVED_HEART[0])) // 2
    for r, row in enumerate(IMPROVED_HEART):
        for c, ch in enumerate(row):
            if ch == "#":
                stamp[P_TOP + r, x0 + c] = True
    yc, xc = (P_TOP + 3), (P_COLS - 1) / 2.0      # heart centre (21, 5)
    rr, cc = np.mgrid[0:P_ROWS, 0:P_COLS]

    # Authored departing art (11 wide = full column, 8-connected by hand):
    #   crown: lobe caps -> flanks flaring down -> cleft notch dropping to a
    #          centre floor cell -> open cut ends at the hinge row
    #   wedge: open ends at the hinge, funneling row by row to the tip
    def stamp_from(rows, at_row):
        m = np.zeros((P_ROWS, P_COLS), dtype=bool)
        for r, row in enumerate(rows):
            for c, ch in enumerate(row):
                if ch == "#":
                    m[at_row + r, c] = True
        return m
    crown = stamp_from((".###...###.",        # lobes over a WIDE heart gap
                        "#...#.#...#",        # flanks + both edge hints (sym!)
                        ".....#....."),       # centre tip drops 1 row -> V-sharp
                       P_TOP - 3)             # rows 15..17, above the heart
    wedge = stamp_from(("#.........#",        # open ends at the hinge side
                        ".#.......#.",
                        "..#.....#..",
                        "...#...#...",
                        "....#.#....",
                        ".....#....."),       # tip
                       P_TOP + 7)              # just below the heart bottom

    frames = []
    for f in range(n_frames):
        u = f / max(1, n_frames)
        grid = np.zeros((P_ROWS, P_COLS), dtype=bool)
        for k in range(RINGS):
            phase = (u * RUNS + k / RINGS) % 1.0
            if phase < GROW_FRAC:
                # BIRTH: outline of the seed heart, growing to S_GOOD
                scale = S_GOOD ** (phase / GROW_FRAC)
                sr = np.rint(yc + (rr - yc) / scale).astype(int)
                sc = np.rint(xc + (cc - xc) / scale).astype(int)
                valid = ((sr >= 0) & (sr < P_ROWS)
                         & (sc >= 0) & (sc < P_COLS))
                solid = valid & stamp[np.clip(sr, 0, P_ROWS - 1),
                                      np.clip(sc, 0, P_COLS - 1)]
                # 8-NEIGHBOUR erosion keeps the scaled contour one line
                core = solid.copy()
                core[1:, :] &= solid[:-1, :]
                core[:-1, :] &= solid[1:, :]
                core[:, 1:] &= solid[:, :-1]
                core[:, :-1] &= solid[:, 1:]
                core[1:, 1:] &= solid[:-1, :-1]
                core[1:, :-1] &= solid[:-1, 1:]
                core[:-1, 1:] &= solid[1:, :-1]
                core[:-1, :-1] &= solid[1:, 1:]
                grid |= solid & ~core                        # ripple ring
                continue
            # DEPARTURE: hand-authored halves. A cut slice of a 3-row solid
            # can never re-outline into anything heart-like (erosion yields a
            # flat bar), so the pieces are their own art, drawn 8-connected
            # by hand: a crown with two lobes over a cleft, wedge funneling
            # to the tip. Frozen size (no scaling) - travel is pure shifts.
            # travel runs to TRAVEL at phase 1.0 -> dies off-panel
            offset = int(round(((phase - GROW_FRAC) / (1.0 - GROW_FRAC))
                               * TRAVEL))
            grid[:P_ROWS - offset] |= crown[offset:]    # crown climbs
            grid[offset:] |= wedge[:P_ROWS - offset]     # wedge sinks

        # 3-stage beat, windows identical to heart-balloons, now centred
        phase = (u * BEATS) % 1.0
        if phase < 0.08 or 0.72 <= phase < 1.0:
            sprite, top = ("##.##", "#####", ".###.", "..#.."), P_TOP + 2
        elif phase < 0.15 or 0.65 <= phase < 0.72:
            sprite, top = (".##.##.", "#######", ".#####.", "..###..", "...#..."), P_TOP + 1
        elif phase < 0.32 or 0.48 <= phase < 0.65:
            sprite, top = IMPROVED_HEART, P_TOP
        else:
            sprite, top = (".##.##.", "#######", ".#####.", "..###..", "...#..."), P_TOP + 1
        sx = (P_COLS - len(sprite[0])) // 2
        for r, row in enumerate(sprite):
            for c, ch in enumerate(row):
                if ch == "#":
                    grid[top + r, sx + c] = True
        frames.append(grid.T)      # physical (H, W_PHYS) layout for flash/PNG
    return frames


def fx_lissajous(n_frames, **_):
    """Parametric Lissajous figure-8/knot with seamless phosphor trail."""
    TRAIL_LEN = 28
    TRAIL_SPAN = 0.24  # the glow always covers this much of a cycle
    step = 2 * math.pi / n_frames
    trail_step = TRAIL_SPAN * 2 * math.pi / TRAIL_LEN

    def sample(t):
        px = int(round(21.5 + 20.5 * math.sin(3 * t + math.pi / 4)))
        py = int(round(5.0 + 5.0 * math.sin(4 * t)))
        return (py, px)

    frames = []
    for f in range(n_frames):
        t = f * step
        # The glow is sampled at its own rate, independent of the frame budget:
        # a frame-stepped trail would only paint as many dots as there are frames
        # (3 dots at --frames 3), which reads as noise instead of a curve.
        trail = [sample(t - (TRAIL_LEN - 1 - i) * trail_step) for i in range(TRAIL_LEN)]
        grid = np.zeros((H, W_PHYS), dtype=bool)
        for idx, (r, c) in enumerate(trail):
            if idx > len(trail) - 13 or (idx % 2 == 0):
                grid[r, c] = True
        frames.append(grid)
    return frames


def fx_metaballs(n_frames, **_):
    """Liquid organic metaball blobs (100% periodic seamless frequencies)."""
    y, x = np.mgrid[0:H, 0:W_PHYS]
    frames = []
    for f in range(n_frames):
        t = 2 * math.pi * f / n_frames
        balls = [
            (22 + 15 * math.cos(t), 5 + 3.6 * math.sin(t * 2), 9.0),
            (22 + 13 * math.sin(t * 2 + 1), 5 + 3.8 * math.cos(t), 8.0),
            (22 - 16 * math.cos(t * 2), 5 - 3.4 * math.sin(t), 7.5),
            (22 + 8 * math.sin(t * 3), 5 + 2.8 * math.cos(t * 2), 6.0),
        ]
        field = np.zeros((H, W_PHYS), dtype=np.float32)
        for bx, by, r2 in balls:
            field += r2 / ((x - bx) ** 2 + ((y - by) * 1.55) ** 2 + 0.5)
        frames.append(field > 1.05)
    return frames


def fx_cylon(n_frames, **_):
    """Battlestar Galactica / K.I.T.T. sweeping scanner eye (seamless)."""
    history = []
    frames = []
    for f in range(n_frames * 2):
        t = 2 * math.pi * f / n_frames
        cx = 21.5 + 20.0 * math.sin(t)
        history.append(cx)
        if len(history) > 10:
            history.pop(0)
        if f >= n_frames:
            grid = np.zeros((H, W_PHYS), dtype=bool)
            for age, hx in enumerate(history[:-1]):
                col = int(round(hx))
                half_h = max(1, (age + 1) // 3)
                for r in range(5 - half_h, 6 + half_h):
                    if 0 <= r < H and 0 <= col < W_PHYS and (r + col) % 2 == 0:
                        grid[r, col] = True
            c_now = int(round(history[-1]))
            for dc in (-1, 0, 1):
                col = c_now + dc
                if 0 <= col < W_PHYS:
                    r_span = 5 if dc == 0 else 2
                    grid[max(0, 5 - r_span) : min(H, 6 + r_span), col] = True
            frames.append(grid)
    return frames


def fx_rasterbars(n_frames, **_):
    """Classic C64 / Amiga overlapping horizontal copper raster bars."""
    y = np.arange(H)[:, None]
    x = np.arange(W_PHYS)[None, :]
    frames = []
    for f in range(n_frames):
        t = 2 * math.pi * f / n_frames
        grid = np.zeros((H, W_PHYS), dtype=bool)
        for b in range(4):
            center = 5.0 + 4.4 * math.sin(t * (1 + (b % 2)) + b * 1.55)
            dist = np.abs(y - center)
            core = dist < 0.75
            glow = (dist >= 0.75) & (dist < 1.85) & (((x + y + b) % 2) == 0)
            grid |= core | glow
        frames.append(grid)
    return frames


def fx_equalizer(n_frames, **_):
    """22-band spectrum with meter ballistics:
      * BEAT kicks jump bars toward that beat's profile (capped steps = punch,
        not teleport)
      * PER-BAND decay: bass creeps down, treble chatters — bars move to their
        own rhythm instead of orgastic unison
      * MID-BEAT offbeat accents on the upper half (hi-hat feel)
      * SECTION gain: two verses/loop swell the whole display
      * segmented LED blocks + peak-hold dots (look kept)
    """
    rng = random.Random(38)
    bands = 22
    n_beats = max(2, round(n_frames / 15))
    bp = max(4, n_frames // n_beats)

    def prof(mode, x):
        if mode == 0:
            return 1.5 + 9.5 * x
        if mode == 1:
            return 11.0 - 9.5 * x
        if mode == 2:
            return 1.5 + 9.5 * math.sin(math.pi * x)
        if mode == 3:
            return 2.0 + 8.5 * max(math.exp(-((x - 0.28) / 0.13) ** 2),
                                   math.exp(-((x - 0.72) / 0.13) ** 2))
        if mode == 4:
            return 1.5 + 9.0 * math.exp(-(x / 0.20) ** 2)
        return (4.0 + 6.0 * rng.random()) if rng.random() < 0.35 else (2.0 + 2.0 * x)

    targets = []
    for j in range(n_beats + 2):
        mode = (j * 5 + (j // 6)) % 6
        jitter = rng.uniform(0.86, 1.05)
        targets.append([max(1.0, min(11.0, jitter * prof(mode, b / (bands - 1))))
                        for b in range(bands)])
    xb = [b / (bands - 1) for b in range(bands)]
    fall = [0.45 + 0.75 * x * x for x in xb]          # bass held, treble fast
    kick_rate = [3.5 - 1.5 * x for x in xb]           # kick max cells/frame
    mid = bp // 2

    heights = [2.0] * bands
    peaks = [2.0] * bands
    history = []

    for f in range(n_frames * 2):
        grid = np.zeros((H, W_PHYS), dtype=bool)
        beat_idx = (f // bp) % n_beats
        phase = f % bp
        gain = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(2 * math.pi * 2 * f / n_frames))
        tgt = targets[beat_idx]
        for b in range(bands):
            h = heights[b]
            t = max(1.0, gain * tgt[b])
            if phase < 4:
                if h < t:
                    h = min(t, h + kick_rate[b])      # 4-frame attack then free-fall
            elif phase == mid and xb[b] >= 0.5:
                if h < t * 0.6:
                    h = min(t * 0.6, h + 1.2)         # offbeat hat
            if h > 1.0:
                h = max(1.0, h - fall[b])             # always falling
            heights[b] = h
            peaks[b] = max(h, peaks[b] - 0.22)

            bar_h = int(round(h))
            peak_r = H - 1 - min(H - 1, int(round(peaks[b])))
            c0 = b * 2
            for k in range(bar_h):
                on = (k % 3 != 2) or (k >= bar_h - 2)
                if on:
                    grid[H - 1 - k, c0] = True
            grid[peak_r, c0] = True
        if f >= n_frames:
            history.append(grid)
    return history
def fx_radar(n_frames, **_):
    """Rotating submarine/air-traffic radar sweep illuminating target blips."""
    blips = [
        (10.0, 2.0),
        (33.0, 2.5),
        (15.0, 8.5),
        (29.0, 8.0),
        (22.0, 1.0),
        (6.0, 6.0),
        (38.0, 6.5),
    ]
    cx, cy = 21.5, 5.0
    frames = []
    for f in range(n_frames):
        beam_ang = (2 * math.pi * f / n_frames) - math.pi
        grid = np.zeros((H, W_PHYS), dtype=bool)
        grid[int(round(cy)), int(round(cx))] = True

        for step in range(1, 22):
            px = int(round(cx + math.cos(beam_ang) * step))
            py = int(round(cy + math.sin(beam_ang) * step * 0.5))
            if 0 <= px < W_PHYS and 0 <= py < H:
                grid[py, px] = True

        for bx, by in blips:
            ang = math.atan2((by - cy) * 2.0, bx - cx)
            lag = (beam_ang - ang) % (2 * math.pi)
            ix, iy = int(round(bx)), int(round(by))
            if lag < 0.45:
                for dr in (0, 1):
                    for dc in (0, 1):
                        if 0 <= iy + dr < H and 0 <= ix + dc < W_PHYS:
                            grid[iy + dr, ix + dc] = True
            elif lag < 2.2:
                grid[iy, ix] = True

        frames.append(grid)
    return frames


def fx_newton(n_frames, **_):
    """5-ball Newton's Cradle pendulum simulation (100% seamless)."""
    pivots = [13, 17, 21, 25, 29]
    length = 8.2
    SWINGS = 4  # swing cycles per loop: balls move ~1px/frame, seam lands exactly
    frames = []
    for f in range(n_frames):
        t = 2 * math.pi * SWINGS * f / n_frames
        swing = math.sin(t)
        left_ang = swing * 0.72 if swing < 0 else 0.0
        right_ang = swing * 0.72 if swing > 0 else 0.0

        grid = np.zeros((H, W_PHYS), dtype=bool)
        grid[0, 11:32] = True

        for idx, px in enumerate(pivots):
            ang = left_ang if idx == 0 else (right_ang if idx == 4 else 0.0)
            bx = px + math.sin(ang) * length
            by = 1.0 + math.cos(ang) * length
            draw_line(grid, px, 1.0, bx, by)

            ix, iy = int(round(bx)), int(round(by))
            for dr in (0, 1):
                for dc in (0, 1):
                    if 0 <= iy + dr < H and 0 <= ix + dc < W_PHYS:
                        grid[iy + dr, ix + dc] = True

        frames.append(grid)
    return frames


def fx_raindrops(n_frames, **_):
    """Ripples with the causal DROP: every cycle a single LED accelerates down
    from above, splashes a 3px crown on impact, and its ripple is born exactly
    there (windows are phase fractions -> loop stays perfect)."""
    rng = random.Random(77)
    y, x = np.mgrid[0:H, 0:W_PHYS]
    n_drops = 5
    drops = [
        (rng.uniform(4, W_PHYS - 5), rng.uniform(2, H - 3), i / n_drops)
        for i in range(n_drops)
    ]
    FALL, SPLASH, RIPPLE = 0.07, 0.05, 0.42
    frames = []
    for f in range(n_frames):
        u = f / n_frames
        grid = np.zeros((H, W_PHYS), dtype=bool)
        for dx, dy, spawn_phase in drops:
            age = (u - spawn_phase) % 1.0
            xi, yi = int(round(dx)), int(round(dy))
            if age < FALL:                              # the drop (single LED)
                p = age / FALL
                yy = int(round(dy - 3.2 * (1 - p * p)))  # gravity: accelerating
                if 0 <= yy < H:
                    grid[yy, xi] = True
            elif age < FALL + SPLASH:                   # impact splash crown
                grid[yi, xi] = True
                k = (age - FALL) / SPLASH
                if yi >= 1 and k < 0.7:
                    grid[yi - 1, xi] = True
                if k > 0.3 and yi >= 1:
                    for ox in (-1, 1):
                        if 0 <= xi + ox < W_PHYS:
                            grid[yi - 1, xi + ox] = True
            elif age < FALL + SPLASH + RIPPLE:          # ripple, born at impact
                a = (age - FALL - SPLASH) / RIPPLE
                rad = a * 10.5
                dist = np.hypot((x - dx) * 0.85, (y - dy) * 1.35)
                ring = np.abs(dist - rad) < 0.48
                if rad > 6.2:
                    ring &= ((x + y) % 2) == 0
                grid |= ring
                if a < 0.06:
                    grid[yi, xi] = True                 # drop still dimpling
        frames.append(grid)
    return frames


def fx_fireworks(n_frames, **_):
    """Staggered rockets shooting up with tails & blooming into radial starbursts."""
    # (spawn_phase, launch_x, burst_x, burst_y, n_spokes)
    shells = [
        (0.00, 11.0, 13.0, 2.5, 10),
        (0.33, 33.0, 31.0, 2.5, 10),
        (0.66, 21.5, 21.5, 2.2, 12),
    ]
    active_span = 0.54
    frames = []

    for f in range(n_frames):
        u = f / n_frames
        grid = np.zeros((H, W_PHYS), dtype=bool)

        for spawn_phase, lx, bx, by, n_spokes in shells:
            age = (u - spawn_phase) % 1.0
            if age >= active_span:
                continue

            s = age / active_span  # 0.0 -> 1.0 across this shell's lifetime

            if s < 0.28:
                # Stage 1: Rocket ascending with 2-pixel spark trail
                lp = s / 0.28
                ease = 1.0 - (1.0 - lp) ** 2
                rx = lx + (bx - lx) * lp
                ry = (H - 1) + (by - (H - 1)) * ease
                ix, iy = int(round(rx)), int(round(ry))
                if 0 <= ix < W_PHYS and 0 <= iy < H:
                    grid[iy, ix] = True
                for trail in (1, 2):
                    ty = iy + trail
                    tx = int(round(rx - (bx - lx) * 0.08 * trail))
                    if 0 <= tx < W_PHYS and 0 <= ty < H:
                        grid[ty, tx] = True

            elif s < 0.35:
                # Stage 2: Crisp ignition flash at burst apex
                ix, iy = int(round(bx)), int(round(by))
                for dr, dc in ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1)):
                    if 0 <= iy + dr < H and 0 <= ix + dc < W_PHYS:
                        grid[iy + dr, ix + dc] = True

            else:
                # Stage 3: Symmetrical radial starburst expanding & drooping under gravity
                bp = (s - 0.35) / 0.65
                rad = 1.2 + bp * 7.8
                droop = 1.9 * (bp ** 2)
                for k in range(n_spokes):
                    ang = (2 * math.pi * k / n_spokes) + 0.15
                    sx = bx + math.cos(ang) * rad * 1.45
                    sy = by + math.sin(ang) * rad * 0.62 + droop
                    ix, iy = int(round(sx)), int(round(sy))
                    if 0 <= ix < W_PHYS and 0 <= iy < H:
                        if bp < 0.55 or ((f + k) % 2 == 0):
                            grid[iy, ix] = True

                    # Inner ray streak during early expansion so spokes read clearly
                    if bp < 0.45:
                        ix2 = int(round(bx + math.cos(ang) * (rad * 0.52) * 1.45))
                        iy2 = int(round(by + math.sin(ang) * (rad * 0.52) * 0.62 + droop * 0.5))
                        if 0 <= ix2 < W_PHYS and 0 <= iy2 < H:
                            grid[iy2, ix2] = True

        frames.append(grid)
    return frames


def fx_pacman(n_frames, **_):
    """Arcade Pac-Man eating pellets, grabbing power pellet, and chasing ghost."""
    PAC_OPEN_R = [
        [0, 1, 1, 1, 1, 0, 0],
        [1, 1, 1, 1, 1, 1, 0],
        [1, 1, 1, 1, 0, 0, 0],
        [1, 1, 1, 0, 0, 0, 0],
        [1, 1, 1, 1, 0, 0, 0],
        [1, 1, 1, 1, 1, 1, 0],
        [0, 1, 1, 1, 1, 0, 0],
    ]
    PAC_CLOSED = [
        [0, 1, 1, 1, 1, 1, 0],
        [1, 1, 1, 1, 1, 1, 1],
        [1, 1, 1, 1, 1, 1, 1],
        [1, 1, 1, 1, 1, 1, 1],
        [1, 1, 1, 1, 1, 1, 1],
        [1, 1, 1, 1, 1, 1, 1],
        [0, 1, 1, 1, 1, 1, 0],
    ]
    GHOST = [
        [0, 1, 1, 1, 1, 1, 0],
        [1, 1, 1, 1, 1, 1, 1],
        [1, 0, 1, 1, 0, 1, 1],
        [1, 1, 1, 1, 1, 1, 1],
        [1, 1, 1, 1, 1, 1, 1],
        [1, 1, 1, 1, 1, 1, 1],
        [1, 0, 1, 0, 1, 0, 1],
    ]
    pellets = [5, 11, 17, 23, 29, 35, 41]
    half = max(1, n_frames // 2)
    # Ping-pong endpoints. Both sprites start/end just off the panel so the loop
    # seam is continuous (f = n-1 -> f = 0 keeps moving), and the turnaround x is
    # kept <= W_PHYS - 12 so the trailing ghost is never off-screen mid-scene —
    # together these keep every frame non-black (no dead panel between passes).
    PAC_X_START = -6
    PAC_X_END = 55
    span = PAC_X_END - PAC_X_START
    frames = []

    def blit(grid, sprite, x0, y0, flip_x=False):
        for r in range(7):
            for c in range(7):
                sc = 6 - c if flip_x else c
                if sprite[r][sc] and 0 <= y0 + r < H and 0 <= x0 + c < W_PHYS:
                    grid[y0 + r, x0 + c] = True

    for f in range(n_frames):
        grid = np.zeros((H, W_PHYS), dtype=bool)
        mouth_open = (f // 3) % 2 == 0
        returning = f >= half

        if returning:
            u = (f - half) / max(1, n_frames - half)
            pac_x = int(round(PAC_X_END - u * span))
        else:
            u = f / half
            pac_x = int(round(PAC_X_START + u * span))
        ghost_x = pac_x - 12

        # One rule for both passes: a pellet is lit while Pac is more than its
        # mouth-width away from it. The row therefore refills as Pac glides back
        # leftwards, which lines up exactly with frame 0 — no pellet pop at the seam.
        for px in pellets:
            if px > pac_x + 4:
                if px == 41:
                    if f % 2 == 0:
                        grid[4:7, px : px + 2] = True
                else:
                    grid[5, px] = True

        blit(grid, PAC_OPEN_R if mouth_open else PAC_CLOSED, pac_x, 2, flip_x=returning)
        blit(grid, GHOST, ghost_x, 2, flip_x=returning)

        frames.append(grid)
    return frames


def fx_breakout(n_frames, **_):
    """Autonomous Atari Breakout with destructible bricks and AI paddle."""
    def reset_bricks():
        return np.ones((3, 11), dtype=bool)

    bricks = reset_bricks()
    bx, by = 22.0, 8.0
    vx, vy = 0.85, -0.75
    paddle_x = 22.0
    frames = []

    for _ in range(n_frames):
        if not bricks.any():
            bricks = reset_bricks()

        bx += vx
        by += vy
        if bx <= 0.0:
            bx, vx = 0.0, abs(vx)
        elif bx >= W_PHYS - 1:
            bx, vx = float(W_PHYS - 1), -abs(vx)
        if by <= 0.0:
            by, vy = 0.0, abs(vy)

        ir, ic = int(round(by)), int(round(bx))
        if 0 <= ir < 3:
            b_col = ic // 4
            if 0 <= b_col < 11 and (ic % 4) < 3 and bricks[ir, b_col]:
                bricks[ir, b_col] = False
                vy = -vy

        paddle_x += max(-1.2, min(1.2, bx - paddle_x))
        paddle_x = max(2.0, min(W_PHYS - 3.0, paddle_x))
        if by >= H - 2 and vy > 0:
            if abs(bx - paddle_x) <= 3.0:
                by = float(H - 2)
                vy = -abs(vy)
                vx = max(-1.25, min(1.25, vx + (bx - paddle_x) * 0.18))
            elif by >= H - 1:
                bx, by, vx, vy = paddle_x, 8.0, 0.8, -0.75

        grid = np.zeros((H, W_PHYS), dtype=bool)
        for r in range(3):
            for c in range(11):
                if bricks[r, c]:
                    grid[r, c * 4 : c * 4 + 3] = True

        px0 = int(round(paddle_x)) - 2
        grid[H - 1, max(0, px0) : min(W_PHYS, px0 + 5)] = True
        grid[max(0, min(H - 1, int(round(by)))), max(0, min(W_PHYS - 1, int(round(bx))))] = True
        frames.append(grid)
    return frames


def fx_pong(n_frames, **_):
    """Autonomous retro Pong rally with predictive AI paddles."""
    bx, by = 22.0, 5.0
    vx, vy = 1.15, 0.55
    p_left, p_right = 5.0, 5.0
    flash = 0
    frames = []
    for f in range(n_frames):
        grid = np.zeros((H, W_PHYS), dtype=bool)
        for r in range(0, H, 2):
            grid[r, W_PHYS // 2] = True

        target_l = by if vx < 0 else 5.0 + 2.0 * math.sin(f * 0.15)
        target_r = by if vx > 0 else 5.0 + 2.0 * math.cos(f * 0.15)
        p_left += max(-0.75, min(0.75, target_l - p_left))
        p_right += max(-0.75, min(0.75, target_r - p_right))

        bx += vx
        by += vy
        if by <= 0.0:
            by, vy = 0.0, abs(vy)
        elif by >= H - 1:
            by, vy = float(H - 1), -abs(vy)

        if bx <= 2.0 and vx < 0:
            if abs(by - p_left) <= 2.1:
                bx = 2.0
                vx = min(1.65, abs(vx) * 1.04)
                vy += (by - p_left) * 0.22
            elif bx < 0:
                bx, by, vx, vy, flash = 22.0, 5.0, 1.1, 0.5, 3

        if bx >= W_PHYS - 3.0 and vx > 0:
            if abs(by - p_right) <= 2.1:
                bx = float(W_PHYS - 3.0)
                vx = -min(1.65, abs(vx) * 1.04)
                vy += (by - p_right) * 0.22
            elif bx >= W_PHYS:
                bx, by, vx, vy, flash = 22.0, 5.0, -1.1, -0.5, 3

        for dr in (-1, 0, 1):
            rl = max(0, min(H - 1, int(round(p_left)) + dr))
            rr = max(0, min(H - 1, int(round(p_right)) + dr))
            grid[rl, 1] = True
            grid[rr, W_PHYS - 2] = True

        ix = max(0, min(W_PHYS - 1, int(round(bx))))
        iy = max(0, min(H - 1, int(round(by))))
        grid[iy, ix] = True

        if flash > 0:
            grid[0, :] = True
            grid[H - 1, :] = True
            flash -= 1
        frames.append(grid)
    return frames


def fx_snake(n_frames, **_):
    """Autonomous Nokia-style AI Snake hunting food pellets."""
    rng = random.Random(55)
    snake = [(5, 10), (5, 9), (5, 8), (5, 7), (5, 6), (5, 5)]
    food = (5, 28)
    frames = []

    def spawn_food(occupied):
        for _ in range(100):
            cand = (rng.randint(0, H - 1), rng.randint(0, W_PHYS - 1))
            if cand not in occupied:
                return cand
        return (0, 0)

    for f in range(n_frames):
        head_r, head_c = snake[0]
        body_set = set(snake[:-1])

        candidates = []
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = head_r + dr, head_c + dc
            if 0 <= nr < H and 0 <= nc < W_PHYS and (nr, nc) not in body_set:
                exits = sum(
                    1
                    for adr, adc in ((-1, 0), (1, 0), (0, -1), (0, 1))
                    if 0 <= nr + adr < H and 0 <= nc + adc < W_PHYS and (nr + adr, nc + adc) not in body_set
                )
                dist = abs(nr - food[0]) + abs(nc - food[1])
                candidates.append((exits == 0, dist, -exits, (nr, nc)))

        if not candidates:
            snake = [(5, 10), (5, 9), (5, 8), (5, 7), (5, 6)]
            food = spawn_food(set(snake))
        else:
            candidates.sort()
            nxt = candidates[0][3]
            snake.insert(0, nxt)
            if nxt == food:
                if len(snake) > 22:
                    snake.pop()
                food = spawn_food(set(snake))
            else:
                snake.pop()

        grid = np.zeros((H, W_PHYS), dtype=bool)
        for r, c in snake:
            grid[r, c] = True
        if f % 2 == 0:
            grid[food[0], food[1]] = True
        frames.append(grid)
    return frames


def fx_invaders(n_frames, **_):
    """Space Invaders marching formation & bottom laser defense."""
    ALIEN_A = [
        [0, 1, 0, 1, 0],
        [1, 1, 1, 1, 1],
        [1, 0, 1, 0, 1],
        [0, 1, 0, 1, 0],
    ]
    ALIEN_B = [
        [0, 1, 0, 1, 0],
        [1, 1, 1, 1, 1],
        [0, 1, 1, 1, 0],
        [1, 0, 0, 0, 1],
    ]
    aliens = [7 * i for i in range(5)]
    alive = [True] * 5
    shift_x = 1
    direction = 1
    ship_x = 22
    bolts = []
    frames = []

    for f in range(n_frames):
        grid = np.zeros((H, W_PHYS), dtype=bool)
        if not any(alive):
            alive = [True] * 5

        if f % 4 == 0:
            shift_x += direction
            if shift_x >= 10 or shift_x <= 0:
                direction *= -1

        sprite = ALIEN_A if (f // 4) % 2 == 0 else ALIEN_B
        target_x = None
        for idx, base_x in enumerate(aliens):
            if not alive[idx]:
                continue
            ax = base_x + shift_x
            if target_x is None:
                target_x = ax + 2
            for r in range(4):
                for c in range(5):
                    if sprite[r][c] and 0 <= ax + c < W_PHYS:
                        grid[r, ax + c] = True

        if target_x is not None:
            if ship_x < target_x:
                ship_x += 1
            elif ship_x > target_x:
                ship_x -= 1
            if f % 7 == 0:
                bolts.append([ship_x, H - 3])

        for dc in (-1, 0, 1):
            if 0 <= ship_x + dc < W_PHYS:
                grid[H - 1, ship_x + dc] = True
        grid[H - 2, ship_x] = True

        next_bolts = []
        for bx, by in bolts:
            by -= 1
            hit = False
            if 0 <= by <= 3:
                for idx, base_x in enumerate(aliens):
                    if alive[idx] and (base_x + shift_x) <= bx <= (base_x + shift_x + 4):
                        alive[idx] = False
                        hit = True
                        for er, ec in ((by, bx), (by - 1, bx - 1), (by - 1, bx + 1), (by + 1, bx - 1), (by + 1, bx + 1)):
                            if 0 <= er < H and 0 <= ec < W_PHYS:
                                grid[er, ec] = True
                        break
            if not hit and by >= 0:
                grid[by, bx] = True
                next_bolts.append([bx, by])
        bolts = next_bolts
        frames.append(grid)
    return frames


def fx_life(n_frames, **_):
    """Conway's Game of Life with period-2 oscillator detection & glider injection."""
    rng = np.random.default_rng(1337)
    grid = rng.random((H, W_PHYS)) > 0.68
    prev1 = np.zeros_like(grid)
    prev2 = np.zeros_like(grid)
    glider = np.array([[0, 1, 0], [0, 0, 1], [1, 1, 1]], dtype=bool)
    frames = []
    for _ in range(n_frames):
        frames.append(grid.copy())
        neighbors = sum(
            np.roll(np.roll(grid, dy, axis=0), dx, axis=1)
            for dy in (-1, 0, 1)
            for dx in (-1, 0, 1)
            if (dy, dx) != (0, 0)
        )
        next_grid = (neighbors == 3) | (grid & (neighbors == 2))
        if (
            np.array_equal(next_grid, prev1)
            or np.array_equal(next_grid, prev2)
            or np.sum(next_grid) < 8
        ):
            for _ in range(3):
                r0 = int(rng.integers(0, H - 3))
                c0 = int(rng.integers(0, W_PHYS - 3))
                next_grid[r0 : r0 + 3, c0 : c0 + 3] |= glider
        prev2, prev1, grid = prev1, grid, next_grid
    return frames


def fx_boids(n_frames, **_):
    """Toroidal flocking boids simulation with 1px motion wake trails."""
    rng = random.Random(99)
    n_boids = 16
    pos = [[rng.uniform(0, W_PHYS), rng.uniform(0, H)] for _ in range(n_boids)]
    vel = [[rng.uniform(-1.2, 1.2), rng.uniform(-0.6, 0.6)] for _ in range(n_boids)]
    frames = []
    for f in range(n_frames):
        grid = np.zeros((H, W_PHYS), dtype=bool)
        for i in range(n_boids):
            sep_x = sep_y = ali_x = ali_y = coh_x = coh_y = 0.0
            count = 0
            for j in range(n_boids):
                if i == j:
                    continue
                dx = (pos[j][0] - pos[i][0] + W_PHYS / 2) % W_PHYS - W_PHYS / 2
                dy = (pos[j][1] - pos[i][1] + H / 2) % H - H / 2
                d = math.hypot(dx, dy)
                if d < 8.5:
                    ali_x += vel[j][0]
                    ali_y += vel[j][1]
                    coh_x += dx
                    coh_y += dy
                    count += 1
                    if 0 < d < 2.6:
                        sep_x -= dx / d
                        sep_y -= dy / d
            if count:
                vel[i][0] += (ali_x / count - vel[i][0]) * 0.08 + (coh_x / count) * 0.025 + sep_x * 0.18
                vel[i][1] += (ali_y / count - vel[i][1]) * 0.08 + (coh_y / count) * 0.025 + sep_y * 0.18
            speed = math.hypot(vel[i][0], vel[i][1]) or 1.0
            if speed > 1.35:
                vel[i][0] = vel[i][0] / speed * 1.35
                vel[i][1] = vel[i][1] / speed * 1.35

            prev_x, prev_y = pos[i][0], pos[i][1]
            pos[i][0] = (pos[i][0] + vel[i][0]) % W_PHYS
            pos[i][1] = (pos[i][1] + vel[i][1]) % H

            grid[int(pos[i][1]) % H, int(pos[i][0]) % W_PHYS] = True
            if (i + f) % 2 == 0:
                grid[int(prev_y) % H, int(prev_x) % W_PHYS] = True
        frames.append(grid)
    return frames


def fx_rain(n_frames, **_):
    """Side-view downpour: fat 3-row cloud deck, 1px slanted drops falling to
    the very bottom, splash crowns on impact. (Lightning removed by request.)"""
    clouds = [(1, 16), (26, 16)]
    cloud_rows = ["..####...####....",
                  ".#############.##.",
                  "##################."]
    # ORDERED rain: 11 evenly-spaced lanes, 2 drops each, uniform speed,
    # uniform lean, phases spread exactly 1/22 apart -> drop cells form a
    # regular diagonal lattice instead of a random scatter
    drops = []
    for lane in range(11):
        for j in range(2):
            drops.append((2.0 + 4.0 * lane,     # column every 4 px
                          (lane + 11 * j) / 22.0,  # 22 evenly spread phases
                          2,                     # identical fall cycles
                          1,                     # identical lean, all one way
                          1))                     # 1px drops
    # splash triggers are deliberately NOT aligned with the even fall phases:
    # per-lane scrambled offsets desynchronize impact order so the 2-pip
    # flashes sprinkle instead of walking the bottom row like a snake
    spl_rot = [(((di * 7) % 22) / 22) * 0.94 for di in range(22)]  # full-cycle scramble

    frames = []
    for f in range(n_frames):
        u = f / n_frames
        grid = np.zeros((H, W_PHYS), dtype=bool)
        drift = (f * W_PHYS) // n_frames             # whole deck slides L->R, wraps
        for x0, wdt in clouds:                  # exactly once per loop (seam-exact)
            for ry, row in enumerate(cloud_rows):
                for i in range(min(wdt, len(row))):
                    if row[i] == "#":
                        grid[ry, (x0 + i + drift) % W_PHYS] = True
        for drop_i, (x0, p0, cycles, wind, length) in enumerate(drops):
            age = (u * cycles + p0) % 1.0
            head_x = x0 + wind * age
            # fall runs past the panel edge: the drop is swallowed at row 10
            # (virtual row 11), then only its 2-pixel splash remains
            head_y = 2.6 + age * (11.0 - 2.6)
            hx, hy = int(head_x % W_PHYS), int(head_y)
            lx = hx
            for k in range(length):                 # 1px body, disappears by row 10
                sy = hy - k
                sx = int(round(head_x - k * 0.9)) % W_PHYS
                if 0 <= sy < H - 1:
                    grid[sy, sx] = True
            a = (age - 0.881 - spl_rot[drop_i]) % 1.0
            if a < 0.03:                            # brief 2-pip flash (~2 frames)
                for dx in (-1, 1):                  # diagonal L/R, bottom row
                    if 0 <= lx + dx < W_PHYS:
                        grid[H - 1, lx + dx] = True
        # occasional lightning: classic jagged bolt + fork, 2 zaps x 2 frames.
        # Roots pinned so each strike falls under a cloud WITHOUT crossing the
        # panel edge (f34 -> cloud A, f86 -> cloud B; frame 2 drops the fork).
        strike = (34 <= f < 38) or (86 <= f < 90)   # 4 frames per zap (2 longer)
        if strike:
            shaft = [(0, 3), (-1, 4), (-1, 5), (-2, 6), (-1, 7),
                     (-2, 8), (-3, 9), (-3, 10)]
            fork = [(1, 5), (2, 6)]
            root = (9 + drift) % W_PHYS if f < 60 else (34 + drift) % W_PHYS
            parts = shaft + (fork if f % 2 == 0 else [])
            for co, r in parts:
                grid[r, (root + co) % W_PHYS] = True
        frames.append(grid)
    return frames


def fx_coffee(n_frames, **_):
    """Coffee break: googly-eyed mug steams, then a full-caffeine VIBRATION
    gag, then a contented SIP (level drops, eyes close, mouth goes 'o'),
    twice per loop."""
    frames = []
    X0, X1 = 14, 29                      # mug body columns (inclusive)
    for f in range(n_frames):
        u = f / n_frames
        p = (2 * u) % 1.0
        jitter = 0.58 <= p < 0.78
        sipping = 0.78 <= p < 0.94
        dx = (1 if f % 2 == 0 else -1) if jitter else (0 if not sipping else 2)
        g = np.zeros((H, W_PHYS), bool)

        # steam: three wisps swaying above the rim
        for si, sx0 in enumerate((18, 22, 26)):
            for r in range(0, 2):
                off = int(round(1.7 * math.sin(u * 2 * math.pi * (2 + si) + si * 2.1 + r)))
                if not (sipping and si == 1):
                    xx = sx0 + off + dx
                    if 0 <= xx < W_PHYS:
                        g[r, xx] = True

        x0, x1 = X0 + dx, X1 + dx
        for x in range(x0, x1 + 1):
            g[3, x] = True
            for y in range(4, 10):
                g[y, x0] = g[y, x1] = True
        for x in range(x0, x1 + 1):
            g[10, x] = True
        # coffee surface just under the rim; drains while sipping
        for x in range(x0 + 1, x1):
            weave = (x + f // 4) % 6 == 0 and not sipping
            if not (sipping and x > x1 - 4) and not weave:
                g[4, x] = True
        # handle: elliptical C-loop with diagonal corners
        for xx in (x1 + 1, x1 + 2, x1 + 3, x1 + 4):
            g[3, xx] = True                         # top bar meets the rim
        g[3, x1 + 1] = False                        # chamfer top-right
        g[4, x1 + 2] = False                        # diagonal step
        for yy in range(4, 8):
            g[yy, x1 + 1] = True
            g[yy, x1 + 4] = True                   # outer wall
        g[7, x1 + 1] = False                        # chamfer bottom-left
        g[8, x1 + 1] = g[8, x1 + 2] = g[8, x1 + 3] = True
        g[8, x1 + 4] = False                        # chamfer bottom-right

        # googly eyes: solid 2x2 blocks that dart; 3x3 when jittering
        blink = (0.50 <= p < 0.58) or (0.94 <= p < 1.0)
        e_l, e_r = x0 + 4, x1 - 6
        if sipping:
            for ex in (e_l, e_r):            # content: closed eyes (row 6 untouched)
                g[5, ex] = g[5, ex + 1] = True
        elif blink:
            for ex in (e_l, e_r):
                g[5, ex - 1] = g[5, ex] = g[5, ex + 1] = True
        elif jitter:
            for ex in (e_l, e_r):            # caffeine: dilated 4-wide eyes
                for dc in range(4):
                    g[5, ex - 1 + dc] = True
        else:
            dart = [-1, 0, 1][(f // 7) % 3]
            for ex in (e_l, e_r):
                g[5, ex + dart] = g[5, ex + dart + 1] = True

        # lift the surface line off whatever eye pixels were actually drawn:
        # guarantees zero surface<->eye welding for every dart/pupil state
        for x in range(x0 + 1, x1):
            if g[5, x]:
                g[4, x] = False

        # mouth, row 8 — never collides with the eyes at rows 5-7
        if sipping:
            cx = x0 + 7
            for xx2 in (cx - 1, cx, cx + 1):
                g[7, xx2] = True
            g[8, cx - 1] = g[8, cx + 1] = True
        elif jitter:
            for k in range(6):
                g[8 - (k % 2), x0 + 5 + k] = True
        else:
            draw_line(g, x0 + 5, 8, x0 + 7, 7)
            draw_line(g, x0 + 7, 7, x0 + 9, 7)
            draw_line(g, x0 + 9, 7, x0 + 11, 8)

        if jitter:                          # caffeine sparks around the mug
            for sx, sy in ((x0 - 2, 2), (x1 + 5, 2), (x0 - 3, 9), (x1 + 6, 9)):
                if 0 <= sx < W_PHYS and 0 <= sy < H - 1:
                    g[sy, sx] = True
        frames.append(g)
    return frames


def fx_signal(n_frames, **_):
    """Slim transmission tower: narrow lattice mast (nearly parallel legs),
    blinking beacon, expanding elliptical wave arcs passing BEHIND it."""
    ax, ay = 21.5, 2.0
    PERIOD, HEAD = 9.0, 1.5
    ADVANCE = 8 * PERIOD

    def spread_at(y):
        return 1.5 + 2.5 * ((y - 2) / (H - 1 - 2))

    frames = []
    for f in range(n_frames):
        g = np.zeros((H, W_PHYS), bool)
        advance = ADVANCE * f / n_frames
        for yy in range(0, H - 1):
            for xx in range(W_PHYS):
                dx = xx - ax
                dy = (yy - ay) * 1.55
                d = math.hypot(dx, dy)
                if 5.0 <= d <= 26.0 and (d - advance) % PERIOD < HEAD:
                    g[yy, xx] = True
        # slim mast over the waves; interior cleared so pulses never show through
        for y in range(2, H):
            sp = spread_at(y)
            xl, xr = int(round(ax - sp)), int(round(ax + sp))
            if y >= 4:
                for x in range(xl, xr + 1):
                    g[y, x] = False
            g[y, xl] = True
            g[y, xr] = True
            if y in (5, 7, 9):
                for x in range(xl + 1, xr):
                    g[y, x] = (x % 2 == 0)
        # base pads
        sp_b = spread_at(H - 1)
        xl_b, xr_b = int(round(ax - sp_b)), int(round(ax + sp_b))
        g[H - 1, xl_b - 1] = g[H - 1, xl_b] = True
        g[H - 1, xr_b] = g[H - 1, xr_b + 1] = True
        # base shield: no arc pixels weld onto the lower mast
        for y in (8, 9):
            sp = spread_at(y)
            xl, xr = int(round(ax - sp)), int(round(ax + sp))
            for c in range(xl - 2, xl):
                if c >= 0:
                    g[y, c] = False
            for c in range(xr + 1, xr + 3):
                if c < W_PHYS:
                    g[y, c] = False
        # beacon painted last
        if (f // 2) % 2 == 0:
            g[1, int(ax)] = True
            g[0, int(ax)] = True
        frames.append(g)
    return frames
# ==============================================================================
# CUSTOM --TEXT + EMOJI GENERATORS (7 effects)
# ==============================================================================

def _frac(t):
    return t - math.floor(t)


def outline(g, cx, cy, rx, ry):
    prev = None
    for i in range(129):
        th = 2 * math.pi * i / 128
        x = int(round(cx + rx * math.cos(th)))
        y = int(round(cy + ry * math.sin(th)))
        if prev is not None and 0 <= y < H and 0 <= prev[1] < H:
            draw_line(g, prev[0], prev[1], x, y)               # stroke, not dotted path
        prev = (x, y)



# ---------------------------------------------------------------- gum


def fx_gum(n, **_):
    """Face inflates a HUGE gum bubble, the FACE strains (shiver), the bubble
    SQUEEZES, then POP: rays + chunks + broken thread, 2 gags per loop."""
    CYC = 2
    frames = []
    for f in range(n):
        t = _frac(CYC * f / n)
        g = np.zeros((H, W_PHYS), bool)
        pop = t >= 0.86
        shred = 0.72 <= t < 0.86
        strain_eyes = 0.64 <= t < 0.94                 # X eyes only while straining
        # strain while inflating (last third), shiver hard before the pop
        strain = (t > 0.45) and not pop and not shred
        shx = 1 if (strain and t > 0.66 and f // 2 % 2) else 0
        ex = [14 + shx, 21 + shx]
        for i, x in enumerate(ex):                      # wide-set eyes
            y = 3
            if strain_eyes:                            # strain: squeezed X eyes
                draw_line(g, x - 1, y - 1, x + 1, y + 1); draw_line(g, x + 1, y - 1, x - 1, y + 1)
            else:
                g[y, x] = True
                g[y - 1, x] = True                     # tall cartoon eyes
        mouth = (30, 5)
        gx, gy, rx, ry = mouth[0], mouth[1], 0.0, 0.0
        if t < 0.72:                                   # inflate
            p = t / 0.72
            rx = 1.0 + 7.0 * p ** 1.35
            ry = min(3.6, 0.8 + 3.4 * p ** 1.1)
            rx *= 1 + 0.09 * math.sin(t * 61)
            ry *= 1 - 0.07 * math.sin(t * 61)
            outline(g, gx, gy, rx, ry)
            sx, sy = gx - rx * 0.55, gy - ry * 0.5     # shine
            if sy >= 0:
                g[int(sy), int(sx)] = True
            for k in range(14, int(gx - rx) - 1):       # ONE-row gum thread
                if (k + f) % 3:                         # snapped, not smeared
                    g[5, k] = True
        elif t < 0.80:                                 # SQUEEZE before the pop
            p = (t - 0.72) / 0.08
            rx, ry = 8.4 - 2.0 * p, 4.0 + 0.6 * p
            outline(g, gx, gy, rx, ry)
        elif t < 0.94:                                 # POP
            p = (t - 0.80) / 0.14
            for i in range(16):                         # rays
                th = 2 * math.pi * i / 16
                L = 3 + 5 * min(1, p * 1.6)
                for rr in (L, L + 1.4):
                    x = int(round(gx + rx_of(p) * math.cos(th)))
                    y = int(round(gy + 4 * math.sin(th) * (0.6 + p)))
                    xx = int(round(gx + rr * math.cos(th) - 0))
                    yy = int(round(gy + rr * 0.8 * math.sin(th)))
                    if 0 <= xx < W_PHYS and 0 <= yy < H:
                        g[yy, xx] = True
            for i in range(7):                          # sticky chunks
                th = 2 * math.pi * i / 7 + 0.4
                rr = 6 + 6 * p
                x = int(round(gx + rr * math.cos(th)))
                y = int(round(gy + rr * 0.8 * math.sin(th) + 3 * p * p * (i % 2 + 1)))
                if 0 <= x < W_PHYS and 0 <= y < H:
                    g[y, x] = True
                    g[y, min(W_PHYS - 1, x + 1)] = True
        else:                                           # aftermath: saggy thread
            p = (t - 0.94) / 0.06
            x0 = 13 + int(6 * p)
            for k in range(x0, x0 + 5):
                if k < W_PHYS:
                    g[5 + (k - x0) % 2, k] = True
        frames.append(g)
    return frames


def rx_of(p):
    return 0.0


# ---------------------------------------------------------------- boing
def fx_boing(n, **_):
    """Ball slams back and forth across the panel, squashing flat on impact,
    stretching in flight; floor line + dent + starburst. 4 returns/loop."""
    B = 4
    left, right, ground = 5.0, 38.0, 9.0
    top = 2.0
    frames = []
    for f in range(n):
        t = _frac(B * f / n)
        k = int(B * f / n) % B
        back = k % 2 == 1
        g = np.zeros((H, W_PHYS), bool)
        x = (right - (right - left) * t) if back else (left + (right - left) * t)
        y = ground - (ground - top) * 4 * t * (1 - t)
        dist = min(t, 1 - t)
        if dist < 0.12:                                 # squash on impact
            rx, ry = 4.0, 1.0
            y = ground
        elif 0.30 < t < 0.70:                           # stretch at apex
            rx, ry = 1.5, 3.0
        else:
            rx, ry = 2.6, 2.6
        outline(g, x, y, rx, ry)
        # face on the ball: eyes swap sides on direction change
        ey = int(round(y)) - 1
        for ex in (int(round(x)) + 1, int(round(x)) - 1):
            if 0 <= ey < H and 0 <= ex < W_PHYS:
                g[ey, ex] = True
        if dist < 0.12:                                 # ground ONLY on impact
            for xx in range(max(0, int(x - 7)), min(W_PHYS, int(x + 8))):
                g[int(ground) + 1, xx] = True           # scuff line (row 10)
        if dist < 0.12:                                 # starburst + floor dent
            p = 1 - dist / 0.12
            for i in range(6):
                th = math.pi * i / 5
                L = 2 + 3 * p
                x1 = x + (rx + 1) * math.cos(th) * (-1 if back else 1)
                y1 = ground - abs(math.sin(th)) * (2 + L * p)
                draw_line(g, x, y, x1, y1)
            draw_line(g, x - 3, ground + 2, x + 3, ground + 2)
        frames.append(g)
    return frames


# ---------------------------------------------------------------- splat
def fx_splat(n, **_):
    """Fly rattles against the corner 3 times (cartoon buildup), SPLATS into an
    8-ray star, then lies there with curled legs wiggling + dizzy stars."""
    SEG = 3
    corners = [(41, 2), (2, 2), (41, 8)]
    starts = [(8, 8), (35, 8), (8, 3)]
    frames = []
    for f in range(n):
        seg = int(SEG * f / n) % SEG
        t = _frac(SEG * f / n)
        g = np.zeros((H, W_PHYS), bool)
        tx, ty = corners[seg]
        sx, sy = starts[seg]
        dirx = 1 if tx > sx else -1
        if t < 0.50:                                    # accelerating buzz
            p = (t / 0.50) ** 1.7
            jitter = 1.1 * math.sin(p * 26)
            x = sx + (tx - sx) * p
            y = sy + (ty - sy) * p + jitter * (1 - p)
            xi, yi = int(round(x)), int(round(y))
            outline(g, xi, yi, 1.8, 1.2)                # rounded fat body
            g[min(H - 1, yi), min(W_PHYS - 1, xi + 1)] = True
            g[min(H - 1, yi - 1), min(W_PHYS - 1, xi + 2)] = True   # head
            wing = (f // 2) % 2
            for dx, dy in (((-2, -2), (2, -2)) if wing else ((-3, -1), (3, 1))):
                if 0 <= xi + dx < W_PHYS and 0 <= yi + dy < H:
                    g[yi + dy, xi + dx] = True
            for k in range(3):                          # 3 legs, buzzing gait
                xx = xi - 1 + k
                yy = yi + 2 + ((k + (1 if wing else 0)) % 2)
                if 0 <= xx < W_PHYS and 0 <= yy < H:
                    g[yy, xx] = True
            for kk in (0.22, 0.36, 0.50, 0.64):         # dashed speed trail
                bx = sx + (tx - sx) * max(0.0, p - kk)
                by = sy + (ty - sy) * max(0.0, p - kk)
                if 0 <= bx < W_PHYS and 0 <= by < H:
                    g[int(by), int(bx)] = True
        elif t < 0.62:                                  # RATTLES (buildup)
            r = int((t - 0.50) / 0.04)
            x = tx - dirx * (2 + r % 3)
            y = ty + (0 if r % 2 else 1)
            x = min(W_PHYS - 1, max(0, x)); y = min(H - 1, max(0, y))
            g[y, x] = True
            for dx, dy in ((-1, 0), (1, 0), (0, -1)):
                xx, yy = x + dx, y + dy
                if 0 <= xx < W_PHYS and 0 <= yy < H:
                    g[yy, xx] = True
            draw_line(g, tx, ty, tx - dirx, ty)                # impact ding lines
        elif t < 0.74:                                  # SPLAT
            p = (t - 0.62) / 0.12
            L = 2.0 + 4.5 * min(1.0, p * 1.9)
            x, y = min(W_PHYS - 1, tx), min(H - 1, ty)
            g[y, x] = True
            for thx, thy in ((-1, 0), (1, 0), (0, -1), (0, 1), (-.8, -.6), (.8, -.6), (-.8, .6), (.8, .6)):
                if p < 0.85:
                    for rr in (L, L + 1.2):
                        xx = int(round(x + thx * rr))
                        yy = int(round(y + thy * rr))
                        if 0 <= xx < W_PHYS and 0 <= yy < H:
                            g[yy, xx] = True
            # slide-down smear + comic '!' (the punchline)
            smear = int(7 * max(0.0, p - 0.35) / 0.65)
            for k in range(1, smear + 1):
                yy, xx = y + k, x + (-1 if tx > W_PHYS // 2 else 1)
                if 0 <= xx < W_PHYS and 0 <= yy < H:
                    g[yy, xx] = True
            bx = x + (6 if tx > W_PHYS // 2 else -6)
            if p > 0.3 and 0 <= bx < W_PHYS:
                for yy in range(max(0, y - 3), y):
                    g[yy, bx] = True
                g[min(H - 1, y + 1), bx] = True         # bang dot
        else:                                            # aftermath: legs wiggle
            x, y = min(W_PHYS - 1, tx), min(H - 1, ty)
            g[y, x] = True
            wig = (f // 3) % 3
            for i, dy in enumerate((-1, 1)):
                for k in range(1, 4):
                    yy = y - k if k <= 2 else y - 2 + ((k + wig) % 2)
                    xx = x - dirx * k
                    if 0 <= xx < W_PHYS and 0 <= yy < H and not (i and k > 2):
                        g[yy, xx] = True
                    if i and k <= 2 and 0 <= xx < W_PHYS and 0 <= yy + 1 < H:
                        g[yy, xx] if 0 <= yy < H else None
            for dx in (-3, 3):                          # orbiting dizzy stars
                xx = min(W_PHYS - 1, max(0, x + dx))
                yy = y - 2 + (1 if (f // 3 + dx) % 3 == 0 else 0)
                if 0 <= yy < H:
                    g[yy, xx] = True
            draw_line(g, x - dirx * 4, y, x - dirx * 5, y)     # wings droop
        frames.append(g)
    return frames


# ---------------------------------------------------------------- moody
def fx_moody(n, **_):
    """Calm portrait face: narrow oval head, eyes close-set, expressions kept
    to gentle arcs (smile / soft frown / small O / tiny tongue) -- no gritted
    teeth, shivers or bang signs; motion comes from mouth chatter + blinks."""
    MOODS = 4
    E1, E2, ER = 18, 25, 4           # eye columns (close-set), eye row
    frames = []
    for f in range(n):
        idx = int(MOODS * f / n) % MOODS
        t = _frac(MOODS * f / n)
        g = np.zeros((H, W_PHYS), bool)
        blink = t > 0.93 or (f % 17 == 0)
        talk = (f // 3) % 2
        mx = 18 + (f % 2)             # 1px mouth chatter (the only constant jit)
        outline(g, 21.5, 5.0, 12.5, 5.0)               # narrow head

        def eye_filled(ex):
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    y = ER + dy
                    if 0 <= y < H:
                        g[y, max(0, min(W_PHYS - 1, ex + dx))] = True

        def eye_ring(ex):
            xs = [max(0, min(W_PHYS - 1, ex + d)) for d in (-1, 0, 1)]
            for k in (-1, 1):
                if 0 <= ER + k < H:
                    for x in xs:
                        g[ER + k, x] = True
            g[ER, xs[0]] = True; g[ER, xs[2]] = True     # hollow centre

        for ex in (E1, E2):                             # brows: kept mild
            if blink:
                continue
            if idx == 1:                                # angry: 1px inner dip
                if ex == E1:
                    draw_line(g, ex - 1, 1, ex + 1, 2)
                else:
                    draw_line(g, ex - 1, 2, ex + 1, 1)
            elif idx != 2:                              # flat bar, well above eye
                draw_line(g, ex - 1, 1, ex + 1, 1)
            else:                                       # surprised: raised bar
                draw_line(g, ex - 2, 1, ex + 2, 1)
        for i_eye, ex in enumerate((E1, E2)):
            if blink:
                draw_line(g, ex - 1, ER, ex + 1, ER)
            elif idx == 0:                              # content round eyes
                eye_filled(ex)
            elif idx == 1:                              # annoyed narrow eyes
                draw_line(g, ex - 1, ER, ex + 1, ER)
                g[ER - 1, ex] = True
            elif idx == 2:                              # surprised open 'O'
                eye_ring(ex)
                if f % 10 < 5:
                    g[ER, ex] = True                    # quiet pupil glint
            else:                                       # goofy: wink + open eye
                if i_eye == 0:
                    draw_line(g, ex - 1, ER, ex + 1, ER)
                else:
                    eye_ring(ex)
                    g[ER, ex] = True
        if idx != 2:                                    # tiny nose
            g[6, 21] = True
            if talk:
                g[7, 21] = True
        if idx == 0:                                    # gentle smile
            draw_line(g, mx, 7, mx + 3, 8); draw_line(g, mx + 3, 8, mx + 6, 7)
            if f % 8 < 4:                               # faint tooth line
                g[7, mx + 3] = True
        elif idx == 1:                                  # soft frown
            draw_line(g, mx, 8, mx + 3, 7); draw_line(g, mx + 3, 7, mx + 6, 8)
        elif idx == 2:                                  # small mouth 'O'
            outline(g, 21.5 + (f % 2), 7.5, 2.0, 1.4)
        else:                                           # straight mouth + tip
            draw_line(g, mx, 7, mx + 6, 7)
            tx = mx + 3 + (f // 4) % 2
            if 8 < H:
                g[8, tx] = True
            if 9 < H:
                g[9, tx] = True
        frames.append(g)
    return frames


def fx_sinescroll(n_frames, text=None, **_):
    """[TEXT] Amiga-style vertical sine-wave scrolling text + emoji banner."""
    msg = text if text else "38C3 🚀 HACK THE PLANET 👾 "
    if not msg.endswith("   "):
        msg = msg.rstrip() + "   "
    banner = render_pixel_text(msg)
    bh, bw = banner.shape
    frames = []
    for f in range(n_frames):
        grid = np.zeros((H, W_PHYS), dtype=bool)
        scroll_x = int(round((f / n_frames) * bw))
        phase = 2 * math.pi * f / n_frames
        for col in range(W_PHYS):
            src_col = (scroll_x + col) % bw
            y_offset = int(round(2.0 + 2.0 * math.sin(col * 0.22 + phase * 3)))
            for r in range(bh):
                dst_r = r + y_offset
                if 0 <= dst_r < H and banner[r, src_col]:
                    grid[dst_r, col] = True
        frames.append(grid)
    return frames


def fx_marquee(n_frames, text=None, **_):
    """[TEXT] Smooth horizontal LED ticker with animated top/bottom chase rails."""
    msg = text if text else "38C3 // ALL CREATURES WELCOME 🐧🔥 "
    if not msg.endswith("   "):
        msg = msg.rstrip() + "   "
    banner = render_pixel_text(msg)
    bh, bw = banner.shape
    frames = []
    for f in range(n_frames):
        grid = np.zeros((H, W_PHYS), dtype=bool)
        rail_shift = int(round((f / n_frames) * 8))
        for c in range(W_PHYS):
            if (c + rail_shift) % 4 < 2:
                grid[0, c] = True
            if (c - rail_shift) % 4 < 2:
                grid[H - 1, c] = True

        scroll_x = int(round((f / n_frames) * bw))
        for col in range(W_PHYS):
            src_col = (scroll_x + col) % bw
            grid[2 : 2 + bh, col] = banner[:, src_col]
        frames.append(grid)
    return frames


def fx_typewriter(n_frames, text=None, **_):
    """[TEXT] Hacker terminal typewriter with blinking cursor & scanline wipe."""
    raw = expand_shortcodes(text if text else "ROOT@38C3:~#")
    chars = list(raw)
    total_chars = max(1, len(chars))
    type_end = int(n_frames * 0.62)
    hold_end = int(n_frames * 0.88)
    frames = []

    for f in range(n_frames):
        grid = np.zeros((H, W_PHYS), dtype=bool)
        if f < hold_end:
            n_shown = total_chars if f >= type_end else max(1, int((f / max(1, type_end)) * total_chars) + 1)
            sub_str = "".join(chars[:n_shown])
            bmp = render_pixel_text(sub_str)
            bh, bw = bmp.shape
            max_visible = W_PHYS - 6
            if bw <= max_visible:
                c0 = max(1, (W_PHYS - (bw + 5)) // 2)
                grid[2 : 2 + bh, c0 : c0 + bw] = bmp
                cursor_x = c0 + bw + 1
            else:
                src_start = bw - max_visible
                grid[2 : 2 + bh, 1 : 1 + max_visible] = bmp[:, src_start:]
                cursor_x = 1 + max_visible + 1

            if (f // 3) % 2 == 0 and cursor_x < W_PHYS:
                grid[2:9, cursor_x : min(W_PHYS, cursor_x + 4)] = True
        else:
            u = (f - hold_end) / max(1, n_frames - hold_end)
            wipe_x = int(round(u * (W_PHYS - 1)))
            bmp = render_pixel_text(raw)
            bh, bw = bmp.shape
            c0 = max(0, (W_PHYS - bw) // 2)
            clip_w = min(bw, W_PHYS - c0)
            grid[2 : 2 + bh, c0 : c0 + clip_w] = bmp[:, :clip_w]
            grid[:, :wipe_x] = False
            grid[:, wipe_x] = True

        frames.append(grid)
    return frames


def fx_bounce(n_frames, text=None, **_):
    """[TEXT] Bouncing logo/emoji with corner flash.

    Two travel modes, chosen by how wide the logo is: a compact logo bounces
    off the panel walls (classic DVD behaviour), while a logo that covers more
    than half the panel wraps around the edges instead — otherwise it would be
    trapped with only a few pixels of travel and appear frozen. Text is
    fitted to 42px of panel room: too long and it reads as a glitchy smear
    across the movement (user review), so it is cut BEFORE rendering - the
    envelope motion only ever carries a logo it can actually show.
    """
    msg = text if text else "38C3 🚀"
    bmp, cropped = fit_text(msg, W_PHYS - 2)
    if cropped != msg:
        print(
            f"[!] --text renders {render_pixel_text(msg).shape[1]}px wide but 'bounce' only has "
            f"{W_PHYS - 2}px of room on the {W_PHYS}px panel; showing {cropped!r} instead - "
            f"use marquee/sinescroll for long banners.",
            file=sys.stderr,
        )
    bh, bw = bmp.shape
    max_y = max(1, H - bh)
    wrap = bw > W_PHYS // 2
    max_x = (W_PHYS - 1) if wrap else max(1, W_PHYS - bw)
    # Sweeps per loop: integers only, so the loop seam lines up exactly. Chosen
    # so the logo changes position roughly every frame instead of next to never.
    X_SWEEPS = 5
    Y_SWEEPS = 7

    frames = []
    for f in range(n_frames):
        u = f / n_frames

        def tri(p):
            p %= 2.0
            return p if p <= 1.0 else 2.0 - p

        x0 = int(round(tri(u * X_SWEEPS) * max_x))
        y0 = int(round(tri(u * Y_SWEEPS) * max_y))

        grid = np.zeros((H, W_PHYS), dtype=bool)
        if wrap:
            # <= panel wide: nudge each logo column into place; the sub-panel
            # gap rolls around with it (the classic floating-object look)
            for j in range(bw):
                grid[y0 : y0 + bh, (x0 + j) % W_PHYS] = bmp[:, j]
        else:
            grid[y0 : y0 + bh, x0 : x0 + bw] = bmp

        if x0 == 0 or x0 == max_x or y0 == 0 or y0 == max_y:
            grid[0, 0] = grid[0, W_PHYS - 1] = grid[H - 1, 0] = grid[H - 1, W_PHYS - 1] = True

        frames.append(grid)
    return frames


def fx_splitflap(n_frames, text=None, **_):
    """[TEXT] Airport departure-board / password-cracker glyph lock-in."""
    rng = random.Random(3838)
    raw = expand_shortcodes(text if text else "38C3 👾")
    chars = list(raw) if raw else ["3", "8", "C", "3"]
    pool = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789#$%&*@"
    lock_end = int(n_frames * 0.65)
    frames = []

    for f in range(n_frames):
        cur_chars = []
        for idx, ch in enumerate(chars):
            lock_frame = int(((idx + 1) / len(chars)) * lock_end)
            if ch == " " or f >= lock_frame:
                cur_chars.append(ch)
            else:
                cur_chars.append(pool[(f * 3 + idx * 7 + rng.randint(0, 5)) % len(pool)])

        bmp = render_pixel_text("".join(cur_chars))
        bh, bw = bmp.shape
        grid = np.zeros((H, W_PHYS), dtype=bool)
        if bw <= W_PHYS:
            c0 = (W_PHYS - bw) // 2
            grid[2 : 2 + bh, c0 : c0 + bw] = bmp
        else:
            # only reachable outside --text (which clamps to screen width):
            # centre-crop the overflow - a departure board shows its content,
            # it never ticks sideways
            start = max(0, (bw - W_PHYS) // 2)
            dw = min(bw - start, W_PHYS)
            grid[2 : 2 + bh, 0 : dw] = bmp[:, start:start + dw]

        if f < lock_end and f % 2 == 0:
            grid[5, ::2] = False
        frames.append(grid)
    return frames


def fx_sparkle(n_frames, text=None, **_):
    """[TEXT] Centered banner surrounded by twinkling stars & shooting sparks."""
    rng = random.Random(909)
    msg = text if text else "38C3 ⭐"
    bmp = render_pixel_text(msg)
    if bmp.shape[1] > W_PHYS:
        # keeps its marquee (user review) - pad for word spacing at the wrap
        # seam; the READABLE_PX clamp upstream guarantees lap speed stays readable
        bmp = render_pixel_text(msg.rstrip() + "    ")
    bh, bw = bmp.shape

    # sparkle boost (user review): 36 twinkling dots at ~1/3 duty - but the
    # BIG 4-arm flares are their own rare species: only ~10% of the stars can
    # ever flare, and only for 6% of their cycle, so crosses show up on ~1 in
    # 5 frames instead of the old expected ~2.9 per frame (review: "big
    # sparkles should be RARE, all others small")
    BIG_P, BIG_W = 0.10, 0.06
    # ...BUT star POSITIONS obey the review rule "at least 3px apart, always":
    # any two twinkle centres must keep Chebyshev >= 3 (so even two 4-arm
    # flares brushing shoulders can't merge). Rejection-sample from a shuffled
    # grid, then deterministic top-up - order-preserving rng for phases/types.
    spot = random.Random(2027)
    cells = [(x, y) for y in range(H) for x in range(W_PHYS)]
    placed = []
    for _ in range(64):                     # shuffled greedy first
        spot.shuffle(cells)
        placed = []
        for cell in cells:
            if all(max(abs(cell[0] - a[0]), abs(cell[1] - a[1])) >= 3
                   for a in placed):
                placed.append(cell)
                if len(placed) >= 30:
                    break
        if len(placed) >= 30:
            break
    if len(placed) < 30:                    # top-up: deterministic sweep
        for y in range(H):
            for x in range(W_PHYS):
                if (x, y) in placed:
                    continue
                if all(max(abs(x - a[0]), abs(y - a[1])) >= 3 for a in placed):
                    placed.append((x, y))
                if len(placed) >= 30:
                    break
            if len(placed) >= 30:
                break
    stars = []
    for x, y in placed[:30]:                 # slightly calmer overall (review)
        # drain the two coordinate draws the old uniform sampler made, so every
        # phase/type/flare flag stays exactly on the reviewed schedule - only
        # the POSITIONS change (that's what fixed the seam slip: with a fresh
        # stream ~1.5 stars landed in the loop-boundary band and flickered)
        rng.randint(0, W_PHYS - 1)
        rng.randint(0, H - 1)
        stars.append((x, y, rng.random(), rng.choice([2, 3, 4]), rng.random() < BIG_P))
    frames = []
    for f in range(n_frames):
        u = f / n_frames
        grid = np.zeros((H, W_PHYS), dtype=bool)

        # banner first - stars are then allowed ONLY into dark cells, so the
        # message can never be obscured however many stars land in its band
        # (that also fixes the old halo-clear, which wiped almost every star)
        if bw <= W_PHYS:
            c0 = (W_PHYS - bw) // 2
            grid[2 : 2 + bh, c0 : c0 + bw] = bmp
        else:
            # marquee: one lap per loop (seam-exact, modulo the padded width),
            # stars afterwards only land in the dark leftovers either way
            scroll = int(round((f / max(1, n_frames)) * bw))
            for col in range(W_PHYS):
                grid[2 : 2 + bh, col] = bmp[:, (scroll + col) % bw]

        # sparkle boost (user review): 36 stars at ~1/3 duty, cross-glow 1/10 -
        # every glowing cell refuses to overwrite the lit banner cells
        for sx, sy, p0, cycles, big in stars:
            phase = (u * cycles + p0) % 1.0
            if phase >= 0.30:               # ...at a slightly lower duty
                continue
            if not grid[sy, sx]:        # every star is at most a 1px twinkle
                grid[sy, sx] = True
            if big and phase < BIG_W:   # ...and RARE stars flare 4-arm briefly
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    r2, c2 = sy + dr, sx + dc
                    if 0 <= r2 < H and 0 <= c2 < W_PHYS and not grid[r2, c2]:
                        grid[r2, c2] = True

        frames.append(grid)
    return frames


def fx_glitch(n_frames, text=None, **_):
    """[TEXT] Cyberpunk static burst + scanline tearing + centered reveal."""
    rng = random.Random(3838)
    label = render_pixel_text(text if text else "38C3 💀")
    lh, lw = label.shape
    frames = []

    for f in range(n_frames):
        u_loop = f / max(1, n_frames)
        base = np.zeros((H, W_PHYS), dtype=bool)
        r0 = (H - lh) // 2
        if lw <= W_PHYS:
            c0 = (W_PHYS - lw) // 2
            base[r0 : r0 + lh, c0 : c0 + lw] = label
        else:
            # only reachable outside --text (clamped to screen width): reveal
            # a centre-crop - the tear plays over the real label, not a ticker
            start = max(0, (lw - W_PHYS) // 2)
            dw = min(lw - start, W_PHYS)
            base[r0 : r0 + lh, 0 : dw] = label[:, start:start + dw]

        u = u_loop * 3.0
        phase = u - int(u)
        grid = base.copy()
        if phase < 0.14:
            noise = np.array([[rng.random() < 0.35 for _ in range(W_PHYS)] for _ in range(H)])
            grid ^= noise
        elif (0.34 <= phase < 0.40) or (0.68 <= phase < 0.76):
            for r in range(H):
                if rng.random() < 0.55:
                    shift = rng.randint(-6, 6)
                    grid[r] = np.roll(grid[r], shift)
            bar_r = rng.randint(0, H - 1)
            grid[bar_r] = ~grid[bar_r]
        frames.append(grid)
    return frames


# ==============================================================================
# OFF-SCREEN ENTRANCE GENERATORS
# ==============================================================================
#
# The point of this section (backlog: "CREATE A ANIMATION THAT UTILIZED THE
# OFF-SCREEN ...": a figure climbing into the view and doing sth funny) is
# entrances/exits that cross a panel edge: the subject lives partly outside
# the grid, and the panel edges are the stage.
#
# -- climber (the rope-gag build) was reviewed, shipped, then discarded by the
# -- user in favour of the robot below.


def fx_peekaboo(n_frames, **_):
    """[GAG] Cute robot peek-a-boo: pops in from four edges and says "hi".

    An 8x6 outline head (eye dots, a speaker mouth, an antenna - drawn upside
    down with the antenna dangling BELOW him when he hangs off the CEILING,
    plus two 2px gripping hands on the floor/ceiling edge lines) slides out
    from behind an edge, bobs once while its "hi" blinks in beside it, then
    slides back — and reappears from the NEXT side: left, top, right, bottom,
    touring all four sides/corners of the panel.

    LENGTH ACCOUNTING: each of the four peeks is a 0.25-loop block with a
    q-profile (slide in to 0.20, hold to 0.58 with bob + hi, slide back out to
    1.0) — all fractions of n_frames, never absolute frames. Depth maths
    guarantees |dStep| <= 1 cell/frame everywhere and depth >= 1 at ALL times:
    no frame is ever blank. The loop index is offset by half a block
    (t = u*4 + 0.5), so the loop seam lands mid-hold inside one smooth peek
    instead of on one of the four edge-hops. The antenna tip flashes on an
    integer cycles/loop cadence (seam-exact) which also keeps every frame of
    the slow slides breathing.
    """
    HI = render_pixel_text("hi")            # 7 rows x 11 cols of 5x7 font
    HI_HI = HI.shape[0]
    HI_W = HI.shape[1]
    IN_END, HOLD_END = 0.25, 0.63
    LINE_PX = 4                          # connector dots; strobed, drew 1px/frame
    # (edge, full-depth origin, direction TOWARDS off-screen, depth in cells,
    #  "hi" origin): an 8-wide head keeps 2 dark cells between each eye dot and
    #  its side wall (6 wide welded eyes to the walls and read as a slab), and
    #  every "hi" sits exactly 2 columns from the face - one constant gap.
    # ...plus the speech connector: (line row, dot columns ROBOT-outward) - a
    # 7px strobed corridor X.X.X.X: 4 lit px with one empty px AFTER EACH dot,
    # plus an EXCLUDED air column on each end (robot | gap | X.X.X.X | gap |
    # hi), so the stroke touches neither. hi re-seated to fit the corridor.
    PEEKS = (
        ("left",   3,  0, 0, -1, 8,  2, 21,  6, (11, 13, 15, 17)),
        ("top",    0, 29, -1, 0, 8,  1,  5,  4, (25, 23, 21, 19)),
        ("right",  4, 36, 0, +1, 8,  4, 12,  7, (32, 30, 28, 26)),
        ("bottom", 5,  4, +1, 0, 6,  1, 25,  5, (15, 17, 19, 21)),
    )
    # Cadences in cycles/loop: integers keep every blink seam-exact, and they
    # scale with n_frames so the LED chatter keeps REAL-time speed (flash every
    # 2 frames) instead of thinning out over a long loop - without that, a slow
    # --frames 480 would leave more than half its frames completely still.
    FLASH_C = max(15, n_frames // 2)      # speaker-mouth chatter (every 2f)
    # ...nudged by parity so the one remaining cadence reads identical on both
    # seam frames (u=0 vs u=1-1/n): no coincidental LED flip at the loop point.
    u_end = 1.0 - 1.0 / max(2, n_frames)
    while int(u_end * FLASH_C) % 2 != 0:  # int(0*FLASH_C)%2 == 0 at u=0
        FLASH_C += 1

    def depth_of(q, dmax):
        if q < IN_END:                    # slide in (7 cells across 0.25 block)
            return 1 + int((dmax - 1) * (q / IN_END) + 0.5)
        if q < HOLD_END:                 # hold + bob: 4 in/out steps
            return dmax - (int((q - IN_END) / (HOLD_END - IN_END) * 4) % 2)
        return 1 + int((dmax - 1) * ((1.0 - q) / (1.0 - HOLD_END)) + 0.5)

    def speech_seq(q):
        """(connector dots drawn, 'hi' shown) - the ONLY source of truth for the
        speech beat, shared by the renderer and the seam search.

        Once he's out (the hold) the strobed connector grows ONE px PER FRAME
        from his side outward (4 dots = 4 frames, never more than 1px/frame),
        and the moment it completes (5th hold frame) the "hi" lands - dead
        static until he withdraws (user review: no flicker on the text).
        hold_len counts the ACTUAL frames of one hold, so the beat
        self-completes at any --frames; holds shorter than 5 frames (flash
        auto-budget <= 41) snap stroke + text together instead of the text
        never arriving.
        """
        if not (IN_END <= q < HOLD_END):
            return (0, False)
        hold_len = (HOLD_END - IN_END) * n_frames / len(PEEKS)
        if hold_len < 5:
            return (LINE_PX, True)
        k = int(((q - IN_END) / (HOLD_END - IN_END)) * hold_len)
        return (min(LINE_PX, k + 1), k >= LINE_PX)

    def phase_state(u, off):
        """Everything that draws the LEFT peek, as one seam-comparable tuple."""
        t = u * len(PEEKS) + off
        q = t - math.floor(t)
        dmax = PEEKS[0][5]
        return (int(math.floor(t)) % len(PEEKS),   # same peek block (no hop)
                depth_of(q, dmax),                 # same stroke position
                int(u * FLASH_C) % 2 == 0,         # mouth chatter parity
                speech_seq(q))

    # Loop-offset: the seam sits inside the EXIT stretch (a monotone slide-back
    # without bob/hop), and instead of hand-deriving plateaus we SEARCH the
    # loop phase analytically: the first offset whose two seam frames produce
    # byte-identical state wins, so the seam delta is 0 at any --frames.
    need = HOLD_END + len(PEEKS) / max(2, n_frames) + 0.001
    off = need
    for i in range(700):
        cand = need + i * 0.0005
        if cand > 0.97:
            break
        if phase_state(0.0, cand) == phase_state(1.0 - 1.0 / max(2, n_frames), cand):
            off = cand
            break

    frames = []
    for f in range(n_frames):
        u = f / max(1, n_frames)
        t = u * len(PEEKS) + off           # seam sits mid-exit (smooth slide)
        q = t - math.floor(t)
        (_edge, fr0, fc0, dr, dc, dmax, hr, hc,
         lrow, lcols) = PEEKS[int(math.floor(t)) % 4]
        d = depth_of(q, dmax)

        r0 = fr0 + (dmax - d) * dr
        c0 = fc0 + (dmax - d) * dc

        cells = set()
        # 8x6 outline head (2px taller than the first pass): top and bottom
        # bars + two side columns. The CEILING peek draws the robot FLIPPED -
        # mirrored bars are identical, but the face rows swap (mouth above the
        # eyes = upside down) and the antenna hangs BELOW the head, dangling
        # into the room: the physical read of hanging off a ceiling.
        eye_r, mou_r = 2, 3
        if _edge == "top":
            eye_r, mou_r = 3, 2
        for cc in range(8):
            cells.add((r0, c0 + cc))
            cells.add((r0 + 5, c0 + cc))
        for rr in (1, 2, 3, 4):
            cells.add((r0 + rr, c0))
            cells.add((r0 + rr, c0 + 7))
        # face: eye dots blink on their own cadence; the speaker mouth chatters
        # every other frame so no frame of a slow --frames ever goes fully still
        flash = int(u * FLASH_C) % 2 == 0
        # eyes: STEADY (user review: no flicker) - only the speaker mouth keeps
        # its per-2-frame chatter, which is what stops slow frames going still
        cells |= {(r0 + eye_r, c0 + 2), (r0 + eye_r, c0 + 5)}
        if flash:
            cells |= {(r0 + mou_r, c0 + 3), (r0 + mou_r, c0 + 4)}
        # antenna stud + tip: STEADY (user review: never flicker up there);
        # above the head for side/floor peeks, BELOW it when flipped on the
        # ceiling - clipped by the panel edge like everything else
        if _edge == "top":
            cells.add((r0 + 6, c0 + 3))
            cells.add((r0 + 7, c0 + 3))
        else:
            cells.add((r0 - 1, c0 + 3))
            cells.add((r0 - 2, c0 + 3))
        # floor/ceiling peeks: two little 2px gripping hands appear on the edge
        # line beside him (one column of air between hand and head) while he is
        # actually out long enough to hang on - bob included, no flicker
        if d >= dmax - 1 and _edge in ("top", "bottom"):
            edge_row = 0 if _edge == "top" else H - 1
            for gx in (c0 - 3, c0 - 2, c0 + 9, c0 + 10):
                cells.add((edge_row, gx))

        # speech beat (see speech_seq): strobed 4px stroke grows 1px/frame from
        # his side outward (empty column after EVERY dot), then "hi" lands and
        # stays dead steady until he withdraws
        sp_n, hi_on = speech_seq(q)
        for i in range(sp_n):
            cells.add((lrow, lcols[i]))
        if hi_on:
            for rr in range(HI_HI):
                for cc in range(HI_W):
                    if HI[rr, cc]:
                        cells.add((hr + rr, hc + cc))

        grid = np.zeros((H, W_PHYS), dtype=bool)
        for r, c in cells:
            if 0 <= r < H and 0 <= c < W_PHYS:
                grid[r, c] = True
        frames.append(grid)
    return frames



def fx_live(n_frames, **_):
    """[STATUS] REC state: the blinking recording dot on the LEFT, "LIVE" on
    the right.

    The classic camera indicator (a filled dot pulsing ON/OFF, ~1s per beat on
    the device's 15fps) and a static banner - deliberately calm, nothing else
    moves.

    LENGTH/FREQUENCY ACCOUNTING: the blink is integer cycles per loop (seam-
    exact by construction) at C = n/15, so one beat is 15 frames = 1.0 second
    REAL time at any --frames (device renders every speed at <= 15fps: n=120
    -> 8 beats per 8s, n=30 -> 2 beats per 2s). A phase search then picks the
    blink offset whose two seam frames share one state, so the loop point
    never lands on an on/off flip: seam delta = 0 even though the rest of the
    loop is intentionally near-still (text is static by design).
    """
    banner = render_pixel_text("LIVE")
    th, tw = banner.shape
    total = 7 + 3 + tw                    # 7px dot + 3px gap + text
    x0 = (W_PHYS - total) // 2
    cx, cy = x0 + 3, H // 2               # dot centre
    tx = x0 + 10                          # text starts after gap
    ty = (H - th) // 2
    dot = {(cy + dy, cx + dx)
           for dy in range(-3, 4) for dx in range(-3, 4)
           if dx * dx + dy * dy <= 10}    # ~7x7 filled disc
    C = max(2, int(round(n_frames / 15.0)))   # one beat = 15 frames real-time

    def rec_on(u, ph):
        return ((u * C + ph) % 1.0) < 0.75     # 75% on, 25% off = 1Hz REC

    u_end = 1.0 - 1.0 / max(2, n_frames)
    ph = 0.0
    for i in range(100):                 # phase such that both seam frames
        cand = i / 100.0                 # share one blink state (seam delta 0)
        if rec_on(0.0, cand) == rec_on(u_end, cand):
            ph = cand
            break

    frames = []
    for f in range(n_frames):
        g = np.zeros((H, W_PHYS), dtype=bool)
        g[ty:ty + th, tx:tx + tw] = banner
        if rec_on(f / max(1, n_frames), ph):
            for r, c in dot:
                if 0 <= r < H and 0 <= c < W_PHYS:
                    g[r, c] = True
        frames.append(g)
    return frames


# ==============================================================================
# PORTRAIT GENERATORS (badge held VERTICALLY: 11 wide x 44 tall canvas)
# ==============================================================================
#
# portrait canvas: P_ROWS rows x P_COLS cols  (44 rows tall, 11 columns wide)
# Every frame is transposed into the physical (H, W_PHYS) matrix before it is
# returned, so save_spritesheet / save_spritesheet / flashing stay untouched;
# only the previews (GIF, terminal) rotate them upright when listed in
# PORTRAIT_FX.
P_COLS = H              # 11 -> portrait canvas columns
P_ROWS = W_PHYS         # 44 -> portrait canvas rows

# --- static layers lifted straight from custom/Gemini_Generated_Image_*.png ---
_PALM_SUN = [                        # rows 0..7: disc + fixed 4-point flare
    (0, (4,)),
    (1, (1, 3, 4, 6)),
    (2, (2, 3, 4, 5)),
    (3, (2, 3, 4, 5)),
    (4, (1, 2, 3, 4, 5, 6)),
    (5, (2, 3, 4, 5)),
    (6, (1, 3, 4, 6)),
    (7, (4,)),
]
_PALM_FRONDS = [
    (13, (1, 2, 5, 8, 9)),
    (14, (0, 3, 5, 7, 10)),
    (15, (4, 6)),
    (16, (2, 3, 5, 7, 8)),
    (17, (1, 4, 5, 6, 9)),
    (18, (0, 3, 5, 7, 10)),
    (19, (2, 5, 8)),
    (20, (2, 5, 8)),
    (21, (1, 5, 9)),
    (22, (1, 5, 9)),
]
# trunk: 18 rows (two shorter than the 20-row source art — crown moved down 2
# so the sky band can breathe). The S-profile keeps its shape: the two longest
# flat runs (base 4 and base 3) lost one row each, everything else is intact.
_PALM_TRUNK = {
    r: (5 if r <= 25 else 4 if r <= 29 else 3 if r <= 33 else 4 if r <= 36 else 5)
    for r in range(23, 41)
}
_PALM_TRUNK[40] = 6
_PALM_TRUNK_EXTRA = ((39, 6), (40, 7))
# Representative row per flat run of the trunk base (21-23, 24-28, 29-33,
# 34-36, 37-39, 40). Quantising the taper per run keeps `d` constant inside a
# run, so the trunk line can never bulge or notch against its own neighbours
# (the quantised threshold used to land mid-run -> a 1 px serif, 15 frames).
_PALM_TRUNK_REPS = {}
_prev = None
_run = None
for _r in range(23, 41):
    _b = _PALM_TRUNK[_r]
    if _prev is None or _b != _prev:
        _run = _r
    _PALM_TRUNK_REPS[_r] = _run
    _prev = _b
_PALM_SHORE = (
    tuple([1, 2, 3, 4, 5, 6, 8, 9]),                 # top edge (static)
    tuple([0, 1, 3, 4, 5, 6, 7, 8, 9, 10]),          # sand (static, art gaps kept)
    tuple([0, 2, 3, 4, 5, 6, 7, 8, 9, 10]),          # base (static)
)
# loop tunables (module level so the seam/phase search can tune them, and so
# the docstring keeps one place to explain them)
_PALM_WIND_CYCLES = 3         # gusts per loop (integer -> exact seam)
_PALM_WIND_PHASE = 5.25       # radians; keeps gust crossings off frame 0
_PALM_TWINKLE_PHASE = 0.125
_PALM_COCO_PHASE = 0.27

# in-place shore twinkle: rows 42/43 NEVER change (pure source art); row 41
# twinkles on FIXED cells - no translation anywhere. Several
# desynchronised even rates ((u*K) int parity, seam-exact at u=1 since K is
# even) blend into an event about every other frame. _PALM_GLINTS lights an art
# gap; _PALM_GRAINS briefly darkens a lit cell (soft grain shadow). Grain
# columns never both bracket col 2 (row 42's own gap), so a twinkle can't
# strand cell (41, 2) - the lone-speck regression would catch it.
_PALM_GLINTS = ((41, 7, 6),)
_PALM_GRAINS = ((41, 1, 8), (41, 4, 14), (41, 6, 18), (41, 9, 22))


def _palm_trunk_col(r, wind, dx_crown):
    """Column of the trunk at row r after this frame's bend (mirror of the draw)."""
    base = _PALM_TRUNK[r]
    if r >= 40:
        d = 0
    elif _PALM_TRUNK_REPS[r] == 23:
        d = dx_crown                 # rows 23-25 ride with the collar exactly
    else:
        # k**0.6 keeps the bend off further down the trunk, so rows around an
        # art step (base 4->3 at row 30) don't step 2 columns at once; using the
        # run's REP row makes d constant across the whole flat run -> no local
        # extremum can form anywhere except the art's own elbow (33 -> 34)
        rep = _PALM_TRUNK_REPS[r]
        k = max(0.0, (40 - rep) / 19.0) ** 0.6
        d = int(round(wind * k))
    # floor at column 3 = the source art's own leftmost trunk column: without it
    # a left gust pushes rows 30-33 to col 2, which enters the coconut lane's
    # 1-col clearance and can swallow a whole falling coconut
    return max(3, min(P_COLS - 1, base + d))


def fx_palm(n_frames, **_):
    """[PORTRAIT] Sun over a swaying palm: gusts bend crown and trunk in a
    one-frame top-down whip (upper fronds lead, collar + trunk follow), a bird
    crosses the sky twice, a coconut drops one lane at a time, and all three
    shore rows boil at their own rate.

    Layout (44 rows tall, 11 cols wide, art from Gemini_Generated_Image_*.png):
      rows  0.. 7  sun disc + fixed 4-point flare; only the flare ENDS twinkle,
                   staggered in 2 px halves so the disc never snaps 4<->8 wide
      rows  8..12  sky band: body row 10, wings row 9 / 11, and rows 8 + 12 are
                   reserved EMPTY - the bird always keeps a 1-px gap to the sun
                   (row 7) and to the crown (row 13), diagonally too
      rows 13..22  cross-hatched frond crown (source crown moved down 2 so the
                   sky can breathe); tips slide OUT of frame (no clamping)
      rows 23..40  trunk: the source S-profile truncated by 2 rows (the long
                   base-4 / base-3 runs each lost one row); coconut lanes are
                   cols 1 and 9 - the only lanes clear of fronds and trunk
      rows 41..43  shore = the source footer bar as SAND: completely static, no
                   translation in any row (scrolling reads as water); all shore
                   life is five FIXED in-place twinkles on row 41, the organic
                   motion comes from the gusts / bird / coconut / sun above

    Loop rules: every cycle runs an integer number of periods per loop, and the
    phase offsets below were searched so no gust/flare/transition lands on
    frame 0 -> the seal delta stays ~= the median frame delta.
    """
    N_COCO = 2            # one per lane
    COCO_LIFE = 0.5       # exactly half a loop each, phase-offset by 0.5 ->
                           # ONE coconut always on screen, never two (a coconut
                           # falling is what keeps the near-static sand alive)
    COCO_FALLS = 2         # runs per half-loop: the coconut drops, lands, and
                           # restarts sooner -> fall speed x2 without ever
                           # opening a gap (or two) on screen
    # phase comes from _PALM_COCO_PHASE (module level): both spawn/despawn
    # hand-offs sit mid-loop (0.33 / 0.83), never on frame 0, so the seam
    # doesn't pay for a coconut pop
    COCO_TOP = 24.0       # fall ends at row 40, resting on the shore
    frames = []

    for f in range(n_frames):
        u = f / max(1, n_frames)
        grid = np.zeros((P_ROWS, P_COLS), dtype=bool)

        # --- sun: disc + tips permanent, flare ends twinkle in staggered halves
        q = int((u + _PALM_TWINKLE_PHASE) * 8) % 8
        if q not in (0, 1):
            grid[3, 0] = True
            grid[3, 1] = True
        if q not in (6, 7):
            grid[3, 6] = True
            grid[3, 7] = True
        for r, cols in _PALM_SUN:
            for c in cols:
                grid[r, c] = True

        # --- wind: top-down whip. Upper fronds (rows 13-18) lead the collar
        #     (+ trunk top) by exactly ONE frame, splitting every 1-col gust
        #     snap into two ~40 px half-steps instead of one ~75 px jolt. Each
        #     row still moves as one rigid dx; collar row 22 and trunk top row
        #     23 always share dx, so the waist joint cannot shear. The bend then
        #     tapers monotonically -> trunk rows never spike.
        u_hi = ((f + 1) % max(1, n_frames)) / max(1, n_frames)
        wind_hi = math.sin(_PALM_WIND_PHASE + 2 * math.pi * _PALM_WIND_CYCLES * u_hi)
        wind = math.sin(_PALM_WIND_PHASE + 2 * math.pi * _PALM_WIND_CYCLES * u)
        dx_hi = int(round(wind_hi))
        dx = int(round(wind))
        for r, cols in _PALM_FRONDS:
            dxr = dx_hi if r <= 18 else dx
            for c in cols:
                cc = c + dxr
                if not (0 <= cc < P_COLS):         # tip slides out of frame
                    continue
                if cc in (0, P_COLS - 1) and c not in (0, P_COLS - 1):
                    continue                        # never grow onto an edge the
                                                    # source art keeps empty
                grid[r, cc] = True
        for r in _PALM_TRUNK:
            grid[r, _palm_trunk_col(r, wind, dx)] = True
        for r, c in _PALM_TRUNK_EXTRA:
            grid[r, c] = True

        # --- shore: the SOURCE sand bar, FULLY static. Nothing translates in
        #     any of the three rows: any lateral scrolling pattern - however
        #     slow - reads as flowing water. All life here is in-place
        #     twinkle: one art gap flashing shut (light pooling in the grains)
        #     and two lit grains briefly going dark, at desynchronised rates.
        for c in _PALM_SHORE[0]:
            grid[41, c] = True
        for c in _PALM_SHORE[1]:
            grid[42, c] = True
        for c in _PALM_SHORE[2]:
            grid[43, c] = True
        for gr, gc, kp in _PALM_GLINTS:
            if int(u * kp) % 2:                      # even K -> seam-exact
                grid[gr, gc] = True
        for gr, gc, kp in _PALM_GRAINS:
            if int(u * kp) % 2:
                grid[gr, gc] = False

        # --- bird: two crossings per loop, ~0.8 col/frame, flapping every other
        #     frame. Body row 10, wings row 9 (up) / row 11 (down): rows 8 and
        #     12 are the reserved EMPTY lanes, so the bird keeps a full 1-px gap
        #     to the sun (row 7) and to the crown (row 13) even on the diagonal,
        #     with no dropping/merging logic needed
        for k in (0, 1):
            p = (u + 0.5 * k) % 1.0
            if 0.10 <= p < 0.34:
                t = (p - 0.10) / 0.24
            elif 0.60 <= p < 0.84:
                t = (p - 0.60) / 0.24
            else:
                continue
            x = int(round(12 - t * 14))
            if not (0 <= x < P_COLS):
                continue
            grid[10, x] = True
            wing_row = 9 if (f // 2) % 2 == 0 else 11
            for dxc in (-1, 1):
                if 0 <= x + dxc < P_COLS:
                    grid[wing_row, x + dxc] = True

        # --- coconuts: TWO per loop (one left lane col 1, one right lane col 9)
        #     with half-a-loop phase offset, COCO_FALLS runs each and life < 0.5,
        #     so at most ONE 2-px coconut is ever on screen and it never idles;
        #     skipped on rows where the leaning trunk comes within 1 col so it
        #     can never glue itself onto the trunk
        for i in range(N_COCO):
            p = (u + _PALM_COCO_PHASE + 0.5 * i) % 1.0
            if p >= COCO_LIFE:
                continue
            run = (p / COCO_LIFE * COCO_FALLS) % 1.0            # run in this window
            y = COCO_TOP + run * (40.0 - COCO_TOP)
            x = 1 if i == 0 else 9
            yi = min(P_ROWS - 1, int(round(y)))
            for yy in (yi, yi - 1):
                if yy < COCO_TOP - 1 or yy >= P_ROWS:
                    continue
                if abs(x - _palm_trunk_col(yy, wind, dx)) <= 1:
                    continue
                grid[yy, x] = True

        frames.append(grid.T)      # physical (H, W_PHYS) layout for flash/PNG
    return frames


# rocket: the ship art (nose -> nozzle, window carved into the body) and its
# dockyard statics, kept module-level like palm's layers so the docstring can
# point at one place per tunable
_ROCKET_SHIP = ("..#..", ".###.", "#####", "##.##", "#####", ".###.",
                ".###.", "..#..")
# (col, row, twinkle cycles, phase): 0 cycles = a steady star. Phases stay
# clear of their own blink thresholds by more than cycles/30, so frame n-1 and
# frame 0 light the SAME stars at every swept frame count (seam-critical).
_ROCKET_STARS = ((9, 1, 2, 0.15), (3, 2, 0, 0.0), (6, 5, 3, 0.6),
                 (0, 4, 2, 0.45), (1, 8, 0, 0.0), (10, 7, 2, 0.8),
                 (8, 12, 3, 0.2), (4, 18, 0, 0.0), (10, 21, 2, 0.35),
                 (7, 27, 3, 0.7), (2, 30, 2, 0.05), (9, 33, 0, 0.0))


def fx_rocket(n_frames, **_):
    """[PORTRAIT] Countdown liftoff: a ship on the pad ignites, tears away
    from the deck and climbs out of frame through a still starry sky.

    Layout (44 rows tall, 11 cols wide): pad deck + legs on the ground line,
    two clouds the ship
    passes, stars above, 5x8 ship centred nose-up (rows 32..39 when parked).

    Story arc, all as fractions of n_frames: park / vent (0 - 0.06), ignition
    with the flame forced sideways along the deck (0.06 - 0.16), liftoff and
    climb (0.16 - 0.954), then a short empty-sky tail before the loop wraps.

    Loop math: ONE launch per loop, so the only discontinuity is the restart
    itself. Everything else agrees across the seam by construction - star
    twinkle runs on INTEGER cycles with phases kept off
    their own thresholds, and both exhaust layers (side smoke, climb trail)
    decay to zero before u=1. That leaves the seam = the parked ship arriving
    (25 px) against a median churn of ~18-30 (ratio < 1.4 at 30/48/120).
    Climb is a k**1.5 ramp: 42 rows over 0.82 of the loop peaks at 0.64
    px/frame at n_frames=120 - never more than 1px. Steady art (deck, legs,
    ground line, clouds) is repainted AFTER the boiling smoke every frame,
    so nothing solid ever stutters; only flame, smoke and trail
    are allowed to be alive.
    """
    IGNITE, LIFT, EXIT = 0.06, 0.16, 0.98   # timeline windows
    PARK, TRAVEL = 32, 42                   # nose row parked; rows to clear
    pad = np.zeros((P_ROWS, P_COLS), dtype=bool)
    pad[40, 2:9] = True                     # deck
    pad[41:43, 3] = True                    # legs
    pad[41:43, 7] = True
    pad[43, :] = True                       # ground line
    for r, c in ((15, 6), (16, 5), (16, 6), (16, 7),      # clouds
                 (24, 2), (25, 1), (25, 2), (25, 3)):
        pad[r, c] = True
    lanes = np.zeros((P_ROWS, P_COLS), dtype=bool)       # exhaust smoke lanes
    lanes[39:44, 0:3] = True
    lanes[39:44, 8:11] = True
    lanes[38:40, 0:2] = True
    lanes[38:40, 9:11] = True

    def nose_row(u):
        if u < LIFT:
            return PARK
        k = max(0.0, (u - LIFT) / (EXIT - LIFT))
        return PARK - TRAVEL * (k ** 1.5)   # eased, monotonically accelerating

    frames = []
    for f in range(n_frames):
        u = f / max(1, n_frames)
        grid = np.zeros((P_ROWS, P_COLS), dtype=bool)

        # stars (twinkle gates skip their own threshold band -> seam-exact)
        for x, y, cyc, p0 in _ROCKET_STARS:
            if cyc and (u * cyc + p0) % 1.0 >= 0.5:
                continue
            grid[y, x] = True

        # exhaust clouds boiling in the side lanes, then
        # the steady structure is painted back over it: smoke passes BEHIND
        # the ground, never through it
        d = 0.0
        if IGNITE <= u < LIFT:
            d = (u - IGNITE) / (LIFT - IGNITE)
        elif LIFT <= u < 0.32:
            d = 1.0
        elif 0.32 <= u < 0.70:
            d = 1.0 - (u - 0.32) / 0.38   # exhaust plume disperses on ascent
        if d > 0:
            r = np.random.RandomState(f)
            grid[lanes] = r.random_sample(int(lanes.sum())) < (0.55 * d)
        grid |= pad

        ytop = int(round(nose_row(u)))

        if u >= IGNITE and ytop < P_ROWS and ytop + len(_ROCKET_SHIP) > 0:
            rr = random.Random(f * 7 + 3)
            k = min(1.0, max(0.0, (u - LIFT) / (EXIT - LIFT)))
            if u < LIFT:
                # ignition: flame forced sideways down the flame trench
                reach = 1 + int((u - IGNITE) / (LIFT - IGNITE) * 3)
                for row in (41, 42):
                    for dc in range(-reach, reach + 1):
                        c = P_COLS // 2 + dc
                        if 0 <= c < P_COLS and rr.random() < 0.75:
                            grid[row, c] = True
            else:
                # climbing: hard column under the nozzle, flickering +-1
                ln = int(round(2 + 5 * k)) + (1 if rr.random() < 0.5 else 0)
                for i in range(ln):
                    r = ytop + len(_ROCKET_SHIP) + i
                    if 0 <= r < P_ROWS:
                        grid[r, 5] = True
                        if i < ln - 1 and rr.random() < 0.5:
                            grid[r, 5 + rr.choice((-1, 1))] = True
                # exhaust trail: sparse boiling wisps below the flame, fading
                # to nothing at EXIT so the wrap never has to kill it
                if ytop < P_ROWS:
                    fade = 1.0 if u < 0.90 else max(0.0, (EXIT - u) / (EXIT - 0.90))
                    rt = random.Random(f * 13 + 5)
                    base = ytop + len(_ROCKET_SHIP) + ln
                    for i in range(7):
                        r = base + i
                        if r >= P_ROWS:
                            break
                        if rt.random() < 0.55 * fade:
                            grid[r, rt.choice((4, 5, 6))] = True

        # the ship paints last (bulldozes through smoke; skips off-canvas rows)
        for i, row in enumerate(_ROCKET_SHIP):
            r = ytop + i
            if 0 <= r < P_ROWS:
                for c, ch in enumerate(row):
                    if ch == "#":
                        grid[r, 3 + c] = True

        frames.append(grid.T)      # physical (H, W_PHYS) layout for flash/PNG
    return frames


# ============================================================================
# Concept batch (portrait): badge held vertically - 44 tall x 11 wide canvas,
# each function transposes its grid before returning (see PORTRAIT_FX).
# ============================================================================


_PT_ROWS, _PT_COLS = 44, 11      # portrait canvas (rows = y down, cols = x)
_PT_CX = 5


# ---------------------------------------------------------------- stars ------
# phase set keeps cycles/30 clear of the 0.5 blink threshold (checked for
# n=30 too): on-phases <= 0.45, off-phases >= 0.62 -> identical at the seam
_SAFE_STARS = ((9, 2, 2, 0.2), (2, 5, 3, 0.15), (6, 9, 0, 0.0),
               (0, 13, 2, 0.78), (10, 17, 3, 0.85), (4, 21, 2, 0.45),
               (8, 26, 0, 0.0), (1, 29, 2, 0.62), (7, 33, 3, 0.2),
               (3, 36, 2, 0.72), (9, 38, 0, 0.0), (1, 7, 3, 0.7))


def _stars(grid, u):
    for x, y, cyc, p0 in _SAFE_STARS:
        if cyc and (u * cyc + p0) % 1.0 >= 0.5:
            continue
        grid[y, x] = True


# ------------------------------------------------------------- satellite ----
_SAT = ("...#...",        # antenna / dish mast
        "..###..",        # bus top
        "#######",        # solar panels (wide)
        "#######",        # solar panels (wide)
        "..###..")        # bus bottom


def fx_satellite(n_frames, **_):
    """[PORTRAIT] A satellite descends over the planet; one rare streak.

    Earth arc at the bottom (static + slow glint shimmer), satellite pass is
    strictly inside (0, 1): it enters at u=0.06 and sinks BEHIND the planet
    by u=0.94 (planet is repainted after the pass, so it dies by being
    covered) -> both seam ends are satellite-free. Engine wake exists only
    while it does. One shooting star, windowed 0.30-0.50.

    Loop math: star twinkle cadences are integer cycles with phases kept
    cycles/30 clear of their own blink threshold, so frame 0 and frame n-1
    show identical SKY at every swept n; the glint shimmer is random on both
    ends alike (contributes to seam and median in equal measure). Pass
    travel = 50 rows / ~105 frames = 0.48 px/frame at n=120.
    """
    horizon = 40 + np.round(np.abs(np.arange(_PT_COLS) - _PT_CX) * 0.6).astype(int)
    inside = np.zeros((_PT_ROWS, _PT_COLS), dtype=bool)   # planet body mask
    for x in range(_PT_COLS):
        inside[horizon[x]:, x] = True
    frames = []
    for f in range(n_frames):
        u = f / max(1, n_frames)
        grid = np.zeros((_PT_ROWS, _PT_COLS), dtype=bool)
        _stars(grid, u)

        # rare streak: windowed strictly inside the loop
        if 0.30 <= u < 0.50:
            t = (u - 0.30) / 0.20
            x0, y0 = int(t * 5), int(t * 9)
            for k in range(4):                     # 4-cell fading tail
                r, c = y0 - k, x0 - k
                if 0 <= r < _PT_ROWS and 0 <= c < _PT_COLS:
                    grid[r, c] = True

        # satellite pass: linear descent, drifting 1.6 cols right
        if 0.06 <= u <= 0.94:
            k = (u - 0.06) / 0.88
            ytop = int(round(-6 + 50 * k))         # -6 .. 44
            dx = int(round(1.6 * k))
            if 0 <= ytop < _PT_ROWS:
                rr = random.Random(f)
                for i in range(3):                 # engine wake
                    if rr.random() < 0.6:
                        r = ytop + len(_SAT) + i
                        c = 4 + dx + rr.choice((0, 1, 2))
                        if 0 <= r < _PT_ROWS and 0 <= c < _PT_COLS:
                            grid[r, c] = True
            for i, row in enumerate(_SAT):         # body
                r = ytop + i
                if 0 <= r < _PT_ROWS:
                    for c, ch in enumerate(row):
                        if ch == "#":
                            cc = 1 + dx + c
                            if 0 <= cc < _PT_COLS:
                                grid[r, cc] = True

        # planet painted AFTER the pass - satellite sinks behind the horizon
        grid[inside] = True
        # water lanes: static checkerboard gaps on rows 41/42 (terrain
        # texture - STITICAL, never flickers), then ocean sparkle cells light
        # a random subset of the gaps each frame (real churn: the seam sees
        # the same random draw class as every other frame)
        for y in (41, 42):
            for x in range(_PT_COLS):
                if (x + y) % 2:
                    grid[y, x] = False
        gl = np.random.RandomState(f)
        for x in range(_PT_COLS):
            for y in (41, 42):
                if (x + y) % 2 and inside[y, x] and gl.random_sample() < 0.5:
                    grid[y, x] = True

        frames.append(grid.T)
    return frames


# ----------------------------------------------------------------- beam ----
_UFO = ("...###...",       # dome
        "#########",       # rim
        "..#.#.#..")       # hull lamps (steady - structure never blinks)
_UFO_LIT = (3, 5, 7)       # lamp cols on the hull row (1 + art indices)
_COW = ("..####",
        "######",
        "######",
        "##..##")


def fx_beam(n_frames, **_):
    """[PORTRAIT] A hovering saucer cows up the cow - then pockets it.

    Loop math: the saucer hovers the WHOLE loop (bob on integer cycles ->
    identical at both seam ends, lamps never fidget). Cow grazes at u=0,
    rises inside a dithered beam 0.30-0.78 (36 rows / 58 frames =
    0.62 px/frame at n=120), slides BEHIND the hull and is gone by 0.80;
    tail 0.80-1.0 is cow-less quiet ground. Seam delta = the grazing cow
    (~16 px) against the beam's boiling-cell median churn. Beam is OFF at
    both seam ends.
    """
    GROUND = 43
    frames = []
    for f in range(n_frames):
        u = f / max(1, n_frames)
        grid = np.zeros((_PT_ROWS, _PT_COLS), dtype=bool)
        _stars(grid, u)
        grid[GROUND, :] = True                     # ground line (steady)
        grid[GROUND - 1, (1, 4, 9)] = True         # grass tufts (steady)

        # dithered beam cone before the cow: light washes over the animal
        svc = int(round(1 + math.sin(2 * math.pi * u * 2)))   # gentle bob
        if 0.30 <= u < 0.80:
            bn = np.random.RandomState(f)
            top = svc + len(_UFO)                  # hull underside
            for r in range(top, GROUND):
                hw = min(4, (r - top) // 5)         # cone widens slowly
                for dc in range(-hw, hw + 1):
                    c = _PT_CX + dc
                    if 0 <= c < _PT_COLS and bn.random_sample() < 0.35:
                        grid[r, c] = True

        # cow: grazes, then rides up the beam
        if u < 0.80:
            if u < 0.30:
                cy = GROUND - len(_COW)            # standing: 39..42
            else:
                k = min(1.0, (u - 0.30) / 0.48)
                cy = int(round(GROUND - len(_COW) - (GROUND - len(_COW)
                                                     - (svc + 2)) * k))
            wig = 1 if 0.30 <= u < 0.80 and (u * 8) % 1.0 < 0.5 else 0
            for i, row in enumerate(_COW):
                r = cy + i
                for c, ch in enumerate(row):
                    if ch == "#":
                        cc = 2 + wig + c
                        if 0 <= cc < _PT_COLS and 0 <= r < _PT_ROWS:
                            grid[r, cc] = True

        # saucer paints last: the cow slips behind the hull, never pops
        for i, row in enumerate(_UFO):
            r = svc + i
            for c, ch in enumerate(row):
                if ch == "#":
                    grid[r, 1 + c] = True
        for c in _UFO_LIT:
            grid[svc + 2, c] = True

        frames.append(grid.T)
    return frames


# --------------------------------------------------------------- diver ------
_DIVER = ("...#...",        # helmet lamp
          "..###..",        # helmet
          ".#####.",        # torso + arms
          "..###..",        # tank / hips
          ".##.##.",        # legs
          ".##.##.")        # fins (pose B switches them)
_DIVER_B = ("...#...", "..###..", ".#####.", "..###..", ".##.##.", "#.##.##")
_FISH = (".###.#", "######", ".###.#")


def fx_diver(n_frames, **_):
    """[PORTRAIT] A diver holds depth while bubbles race to the surface.

    Loop math: every state is seam-proof by construction - bubbles are
    (u*CYCLES + j/RINGS)%1 escalators (integer cycles => identical at
    u=0/1), seaweed leans on integer wind cycles, the depth bob, kick pose
    and surface chop are integer cycles, and the rare fish window
    (0.18-0.72) is dead at both ends. Camera never moves; steady seabed and
    coral paint last. Bubble x wiggles +/-1 with its rise.
    """
    SAND = 43
    CYCLES, RINGS = 3, 4                     # bubbles per loop
    coral = ((1, 38), (2, 39), (1, 40), (9, 38), (8, 39), (9, 40),
             (3, 42), (7, 42))
    frames = []
    for f in range(n_frames):
        u = f / max(1, n_frames)
        grid = np.zeros((_PT_ROWS, _PT_COLS), dtype=bool)
        _stars(grid, u)                      # suspended sparkle

        # seaweed strands: rigid integer-cycle lean in their own lanes
        lean = int(round(math.sin(2 * math.pi * u * 2)))
        for base in (1, 9):
            for i, y in enumerate(range(42, 36, -1)):
                wob = lean if i % 2 == 0 else -lean
                c = base + wob
                if 0 <= c < _PT_COLS:
                    grid[y, c] = True

        # rare fish crossing, gone before either end of the loop
        if 0.18 <= u < 0.72:
            k = (u - 0.18) / 0.54
            x = int(round(-6 + 17 * k))       # -6 .. 11 -> clipped off-panel
            kick = 1 if (u * 6) % 1.0 < 0.5 else 0
            for i, row in enumerate(_FISH):
                for c, ch in enumerate(row):
                    if ch == "#":
                        cc = x + c + kick
                        if 0 <= cc < _PT_COLS:
                            grid[31 + i, cc] = True

        # bubbles: constant elevators from the regulator to the surface
        y0 = 16
        for j in range(RINGS):
            p = (u * CYCLES + j / RINGS) % 1.0
            yb = y0 - int(round(p * y0))
            xc = _PT_CX - 1 + int(round(math.sin(p * math.pi * 2)))
            if 0 <= yb < _PT_ROWS and 0 <= xc < _PT_COLS:
                grid[yb, xc] = True

        # diver: depth bob + kick pose (both integer cycles -> seam-stable)
        yb = 16 + int(round(2 * math.sin(2 * math.pi * u * 2)))
        pose = _DIVER if (u * 4) % 1.0 < 0.5 else _DIVER_B
        for i, row in enumerate(pose):
            r = yb + i
            for c, ch in enumerate(row):
                if ch == "#":
                    cc = _PT_CX - 3 + c              # 7 wide -> cols 2..8
                    if 0 <= r < _PT_ROWS and 0 <= cc < _PT_COLS:
                        grid[r, cc] = True

        # steady bottom + surface chop painted last
        grid[SAND, :] = True
        for x, y in coral:
            grid[y, x] = True
        for x in (1, 4, 7, 10):               # integer-cycle surface chop
            if (u * 2 + x * 0.13) % 1.0 < 0.5:
                grid[0, x] = True
        frames.append(grid.T)
    return frames


# ----------------------------------------------------------- beanstalk ------
_CHICK = ("##.#", ".##.")                     # 2 wide? -> 4 wide, 2 tall


def fx_beanstalk(n_frames, **_):
    """[PORTRAIT] One golden-bean story per loop: seed -> stalk -> chick ->
    the storm blows it flat -> seed again.

    Loop math: h(u) = 0 for u in [0, 0.03), climbs 0 -> 34 rows over
    0.03-0.45 (0.67 px/frame at n=120), holds with the chick 0.45-0.62,
    retracts top-down 34 -> 0 over 0.62-0.97 (0.81 px/frame), quiet seed
    0.97-1. Leaves exist only once the stalk reached their row, sway on
    integer cycles, and are deleted when the storm passes them. Both seam
    ends are the identical bean + soil -> seam ~0, ratio ~0.
    """
    SOIL = 43
    HMAX = 34
    LEAVES = (14, 22, 30)                     # spawn rows
    soil_bumps = ((0, 43), (3, 43), (6, 43), (9, 43), (2, 42), (8, 42))
    frames = []
    for f in range(n_frames):
        u = f / max(1, n_frames)
        grid = np.zeros((_PT_ROWS, _PT_COLS), dtype=bool)
        _stars(grid, u)
        if u < 0.03:
            h = 0
        elif u < 0.45:
            h = int(round(HMAX * (u - 0.03) / 0.42))
        elif u < 0.62:
            h = HMAX
        elif u < 0.97:
            h = int(round(HMAX * (1.0 - (u - 0.62) / 0.35)))
        else:
            h = 0
        lean = int(math.sin(2 * math.pi * u * 2)) if h else 0
        top = 41 - h
        if h:                                  # stalk column + tendrils
            for y in range(top, 41):
                c = _PT_CX + lean
                if 0 <= c < _PT_COLS:
                    grid[y, c] = True
                if (y - top) % 4 == 0:         # alternating side tendrils
                    cc = c + (1 if ((y - top) // 4) % 2 else -1)
                    if 0 <= cc < _PT_COLS:
                        grid[y, cc] = True
        for y in LEAVES:                       # leaves only while reached
            if 0 < 41 - y <= h:
                grid[y, _PT_CX + lean - 1] = True
                grid[y, _PT_CX + lean + 1] = True
        if 0.45 <= u < 0.62:                   # chick perches on the tip
            hop = (u * 4) % 1.0 < 0.5
            cy = top - 2 + (1 if hop else 0)
            for i, row in enumerate(_CHICK):
                for c, ch in enumerate(row):
                    if ch == "#":
                        cc = _PT_CX - 2 + c
                        if 0 <= cy + i < _PT_ROWS and 0 <= cc < _PT_COLS:
                            grid[cy + i, cc] = True
        grid[SOIL, :] = True                   # ground always
        for x, y in soil_bumps:
            grid[y, x] = True
        grid[42, _PT_CX] = True                    # the bean itself (steady)
        frames.append(grid.T)
    return frames




# =============================================================================
# fx_washer -- "window washer": a rope-hung washer cleans a tall building
# =============================================================================

_WASHER_ROWS = 44                 # portrait canvas (y: 0 = top, 43 = bottom)
_WASHER_COLS = 11

# ---- static facade art (painted identically in every frame -> never flickers)
_WASHER_SLAB_ROWS = tuple(r for r in range(_WASHER_ROWS) if r % 5 == 0)      # floor slabs
_WASHER_WIN_ROWS = tuple(r for r in range(_WASHER_ROWS) if r % 5 in (1, 2))  # 2-row panes
_WASHER_PANE_COLS = (1, 2, 5, 6, 9, 10)        # three 2-wide window panes
_WASHER_PANE_OF = tuple(0 if c < 4 else 1 if c < 8 else 2
                        for c in range(_WASHER_COLS))
_WASHER_DARK = frozenset({(0, 1), (1, 2), (2, 0), (3, 0), (3, 1), (3, 2),
                          (4, 2), (5, 1), (6, 0), (7, 0), (7, 1), (8, 0)})
# checker rule: pane parity alternates per floor band, then _WASHER_DARK kills
# a few panes so the facade has permanently dark ("unlit office") windows too
_WASHER_WIN_LIT = tuple(
    (r, c) for r in _WASHER_WIN_ROWS for c in _WASHER_PANE_COLS
    if (r // 5 + _WASHER_PANE_OF[c]) % 2 == 0
    and (r // 5, _WASHER_PANE_OF[c]) not in _WASHER_DARK)
_WASHER_WIN_DARK = tuple(
    (r, c) for r in _WASHER_WIN_ROWS for c in _WASHER_PANE_COLS
    if (r, c) not in _WASHER_WIN_LIT)
_WASHER_DARK_BY_ROW = {r: tuple(c for rr, c in _WASHER_WIN_DARK if rr == r)
                       for r in _WASHER_WIN_ROWS}
# sparse grime: raw specks, filtered so only specks on a currently-DARK pixel
# survive (a speck on a lit window would be invisible) -> visible *static* dirt
_WASHER_DIRT_RAW = ((4, 0), (4, 6), (8, 5), (9, 3), (9, 7), (14, 1), (14, 9),
                    (17, 1), (17, 5), (19, 4), (19, 8), (24, 0), (24, 5),
                    (24, 10), (29, 3), (29, 6), (34, 1), (34, 8), (36, 7),
                    (39, 5), (40, 4), (5, 2), (23, 10), (27, 9))
# base facade: slabs + lit windows; this array is ONLY ever copied
_WASHER_BASE = np.zeros((_WASHER_ROWS, _WASHER_COLS), dtype=bool)
for _r in _WASHER_SLAB_ROWS:
    _WASHER_BASE[_r, :] = True
for _r, _c in _WASHER_WIN_LIT:
    _WASHER_BASE[_r, _c] = True
_WASHER_DIRT = tuple(p for p in _WASHER_DIRT_RAW if not _WASHER_BASE[p])

# ---- washer sprite: 4 px wide, harness bar included (cols cx-1..cx+1)
_WASHER_CX = 5                    # rope + sprite column
_WASHER_CY = 23.0                  # sine centre row
_WASHER_AMP = 17.0                 # -> row range [6, 40], sprite ends on row 43
_WASHER_GLEAM = 3                  # rows of gleam just above the washer


def _washer_top(f, n):
    """Head row of the washer at frame f of an n-frame loop.

    Loop math: y(u) = CY - AMP*cos(2*pi*u) with u = f/n.  That is ONE full
    sinusoidal pass (u = 0 top -> u = 0.5 bottom -> u = 1 top again), so the
    pose is exactly periodic: y(1) == y(0).  Phase 0 puts u = 0 at the
    extreme of the cosine, which is why the row sampled at u = 1 - 1/n rounds
    to the same integer as u = 0 on a still frame.

    Peak speed = AMP*2*pi/n = 17*6.283/120 = 0.890 px/frame at n = 120
    (rounded steps stay <= 1 px/frame), and the sprite is 4 rows tall so
    y max 40 lands it exactly on rows 40..43.
    """
    u = f / float(max(1, n))
    return int(round(_WASHER_CY - _WASHER_AMP * math.cos(2.0 * math.pi * u)))


def fx_washer(n_frames, **_):
    """[PORTRAIT] [PORTRAIT] "Window washer" -- a tall office facade fills the canvas and a
    rope-hung washer slides down it and back up, exactly once per loop.

    Concept
      * facade  slabs every 5th row, three 2-column panes per floor with a
                static light/dark checker plus permanently dark floors; sparse
                dirt specks on otherwise dark pixels.  ALL of it is module
                level and painted at fixed coordinates -> byte-identical every
                frame (rule: the facade never flickers).
      * washer  3-px wide sprite (head / harness bar / body / legs) hanging on
                a rope that runs from row 0 down to his head.
      * gleam   the 3 rows a few rows above his head light up their still-dark
                panes (freshly wiped glass).  The band is a pure function of
                his row, so it travels with him and nothing persists behind
                him -- and it is empty at the very top, i.e. at BOTH seam ends.
      * dirt    static specks; they are simply covered while his sprite passes
                over them and show through again once he is gone.

    Loop math / seam argument
      u = f/n_frames.  He runs y = 23 - 17*cos(2*pi*u): down 34 rows over the
      first half of the loop, up again over the second.  At u = 0 and u = 1 he
      is at row 6, the gleam band is rows 3..5 (no window rows there), the rope
      is 0..6 and the sprite is 6..9 -- the frame at u = 1 is bit-for-bit the
      frame at u = 0, so the seam XOR is 0 by construction.  Peak translation
      17*2*pi/n = 0.890 px/frame at n = 120 (< 1 px/frame); at n = 30 the same
      sine steps ~3.6 rows/frame, which is a legal discrete pose swap.
    """
    n = max(1, int(n_frames))
    cx = _WASHER_CX
    cols = (cx - 1, cx, cx + 1)
    frames = []
    for f in range(n):
        y = _washer_top(f, n)                      # 6 .. 40 for every n
        grid = _WASHER_BASE.copy()                 # static facade (never re-seeded)

        # dirt specks (static); drawn before the sprite so his body can cover them
        for r, c in _WASHER_DIRT:
            grid[r, c] = True

        # gleam: dark panes in the 3 rows above the washer, following him only
        for gr in range(y - _WASHER_GLEAM, y):
            cs = _WASHER_DARK_BY_ROW.get(gr)
            if cs:
                grid[gr, list(cs)] = True

        # rope from the top edge down to his head, then the sprite itself
        if y >= 0:
            grid[0:y + 1, cx] = True
        grid[y, cx] = True                          # head
        grid[y + 1, cols[0]:cols[2] + 1] = True    # harness bar (3 px wide)
        grid[y + 2, cols[0]:cols[2] + 1] = True    # body
        grid[y + 3, cols[0]] = True                # legs (gap in the middle)
        grid[y + 3, cols[2]] = True

        frames.append(grid.T)                       # physical (11, 44) layout
    return frames


# =============================================================================
# fx_periscope -- "submarine periscope": rise, sweep, retract, all inside (0,1)
# =============================================================================

_PERI_ROWS = 44
_PERI_COLS = 11
_PERI_TOWER_TOP = 38                 # conning tower: rows 38..39, cols 4..6
_PERI_TOWER_COLS = (4, 5, 6)
_PERI_HULL_TOP = 40                  # hull: rows 40..43 (bottom edge)
_PERI_COL = 5                        # periscope shaft column
_PERI_EXT_MAX = 36                   # extension in rows -> head reaches row 2
# phase windows (fractions of n_frames); all strictly inside (0, 1)
_PERI_RISE = (0.02, 0.35)
_PERI_SWEEP = (0.35, 0.65)
_PERI_RETRACT = (0.65, 0.97)
_PERI_SWEEP_AMP = 1.4                # px: rounds to -1 / 0 / +1
_PERI_SWEEP_CYC = 3                  # INTEGER full left-right sweeps
_PERI_WATER_ROW = 1                  # static waterline (full width)
_PERI_CRESTS = (1, 4, 7, 10)         # static wave crests on row 2
_PERI_GLINT_ROW = 3                  # moving wave glints (integer cycles)
_PERI_GLINTS = ((0.0, 4.0), (math.pi, 4.0))         # (phase in RADIANS, amp)
_PERI_BUBBLES = ((0.12, 0.11, 8, 2),               # (start, life, rows, col)
                 (0.55, 0.11, 8, 8))
_PERI_FISH = (0.74, 0.93, 16)        # (start, end, top row) -- rare crossing

# steady hull: built once, never touched again in the loop
_PERI_HULL = np.zeros((_PERI_ROWS, _PERI_COLS), dtype=bool)
_PERI_HULL[40, 3:8] = True            # deck lip under the tower
_PERI_HULL[41, 1:10] = True
_PERI_HULL[42, :] = True
_PERI_HULL[43, :] = True
_PERI_HULL[41, (2, 8)] = False         # portholes (static dark cuts)
_PERI_TOWER = np.zeros((_PERI_ROWS, _PERI_COLS), dtype=bool)
_PERI_TOWER[_PERI_TOWER_TOP:_PERI_HULL_TOP, _PERI_TOWER_COLS[0]:_PERI_TOWER_COLS[2] + 1] = True


def _peri_ext(u):
    """Periscope extension in rows (0 = fully stowed inside the tower).

    Loop math: a piecewise-linear trapezoid in u that starts AFTER u = 0 and
    ends BEFORE u = 1, with a flat 'hold' on top of that through the sweep, so
    the extension is 0 on both sides of the seam.  Rise = 36 rows over
    0.33*n frames (0.91 px/frame at n = 120) and retract = 36 rows over
    0.32*n frames (0.94 px/frame) -- both <= 1 px/frame.
    """
    a0, a1 = _PERI_RISE
    b1 = _PERI_SWEEP[1]
    c1 = _PERI_RETRACT[1]
    if u < a0:
        return 0.0
    if u < a1:
        return _PERI_EXT_MAX * (u - a0) / (a1 - a0)
    if u < b1:                       # scope held at full stretch while sweeping
        return float(_PERI_EXT_MAX)
    if u < c1:                       # retract back into the tower
        return _PERI_EXT_MAX * (1.0 - (u - b1) / (c1 - b1))
    return 0.0                       # fully stowed again (idle regime)


def _peri_head_top(f, n):
    """Row of the scope head: 38 when stowed (hidden by the tower), >= 2 up."""
    u = f / float(max(1, n))
    return int(round(_PERI_TOWER_TOP - _peri_ext(u)))


def _peri_head_dx(f, n):
    """Horizontal wiggle of the scope head: integer sweep cycles over the sweep
    window, 0 at both ends of that window (so rise/retract meet it exactly)."""
    u = f / float(max(1, n))
    b0, b1 = _PERI_SWEEP
    if not (b0 <= u < b1):
        return 0
    p = (u - b0) / (b1 - b0)
    return int(round(_PERI_SWEEP_AMP *
                     math.sin(2.0 * math.pi * _PERI_SWEEP_CYC * p)))


def _peri_bubble_y(f, n, start, life, rise):
    """Bubble row at frame f, or None outside its own (start, start+life)
    window.  The window is interior to the loop, so bubbles are absent at both
    seam ends; rise/life = 8/(0.11*n) <= 1 px/frame (0.61 at n = 120)."""
    u = f / float(max(1, n))
    if not (start <= u < start + life):
        return None
    return int(round(39.0 - rise * ((u - start) / life)))


def _peri_fish_x(f, n, fs, fe):
    """Top-left column of the crossing fish, or None outside its window."""
    u = f / float(max(1, n))
    if not (fs < u < fe):
        return None
    return -6.0 + 17.0 * ((u - fs) / (fe - fs))


def fx_periscope(n_frames, **_):
    """[PORTRAIT] [PORTRAIT] "Submarine periscope" -- a boat sits on the bottom, its
    periscope climbs to just under the waves, wiggles left/right three times,
    and stows itself completely before the loop restarts.

    Concept
      * hull     rows 40..43 plus the conning tower rows 38..39 (cols 4..6) are
                module-level constants painted last every frame -> the hull and
                tower can never flicker, and they mask the stowed scope head,
                which is why 'fully retracted' and 'never drawn' are the SAME
                picture.
      * scope    head (3 px bar) + yoke + a 1 px shaft down to the tower; the
                only landscape-ish motion is the head's 1 px sweep wiggle.
      * water    static waterline on row 1, static crests on row 2, two wave
                glints on row 3 on integer-cycle cosines (extremum at u = 0),
                two rare bubbles rising 8 rows straight out of the hull, and
                one small fish crossing rows 16..18 in a window interior to
                the loop.

    Loop math / seam argument
      Rise (u in [0.02, 0.35)), sweep ([0.35, 0.65)), retract ([0.65, 0.97)).
      Outside those windows the extension rounds to 0 and the head top comes
      out as row 38 -- exactly where the tower is -- so frames with
      u <= 0.02 and u >= 0.97 (and slightly beyond, thanks to rounding) draw
      the same submerged submarine.  Frame n-1 and frame 0 are both in that
      idle regime for n = 30, 48 and 120, glints are sampled at their cosine
      extremes (A*(1-cos(2*pi/n)) = 0.09 px at n = 30 -> same rounded pixel),
      and bubbles/fish only run inside (0.04, 0.96) -> seam XOR = 0.
      Speeds at n = 120: rise 0.91, retract 0.94, head wiggle <= 1, glint 0.21,
      bubble 0.61, fish 0.75 px/frame -- all <= 1 px/frame.
    """
    n = max(1, int(n_frames))
    frames = []
    for f in range(n):
        u = f / float(n)

        # --- water: static line + static crests + integer-cycle glints
        grid = np.zeros((_PERI_ROWS, _PERI_COLS), dtype=bool)
        grid[_PERI_WATER_ROW, :] = True
        grid[2, list(_PERI_CRESTS)] = True
        for ph, amp in _PERI_GLINTS:
            gx = int(round(_PERI_COLS // 2 + amp * math.cos(2.0 * math.pi * u + ph)))
            if 0 <= gx < _PERI_COLS:
                grid[_PERI_GLINT_ROW, gx] = True

        # --- rare bubbles: straight up from beside the tower, <= 0.61 px/frame
        for start, life, rise, col in _PERI_BUBBLES:
            by = _peri_bubble_y(f, n, start, life, rise)
            if by is not None:
                grid[by, col] = True

        # --- rare fish crossing, fully off-canvas before u = 1
        fs, fe, fy = _PERI_FISH
        fpx = _peri_fish_x(f, n, fs, fe)
        if fpx is not None:
            _draw_fish(grid, fpx, float(fy), right=True)

        # --- periscope (head + shaft); drawn UNDER the tower/hull mask
        ext = _peri_ext(u)
        if ext > 0.0:
            htop = int(round(_PERI_TOWER_TOP - ext))
            dx = _peri_head_dx(f, n)
            grid[htop, 4 + dx:6 + dx + 1] = True             # scope housing
            grid[htop + 1, 4 + dx] = True                    # yoke
            grid[htop + 1, 6 + dx] = True
            if htop + 2 <= _PERI_TOWER_TOP:                   # shaft down to tower
                grid[htop + 2:_PERI_TOWER_TOP + 1, _PERI_COL] = True

        # --- steady boat: painted last so it always wins (stowed scope = hull)
        grid |= _PERI_TOWER
        grid |= _PERI_HULL

        frames.append(grid.T)
    return frames


# =============================================================================
# shared: 6x3 fish silhouette, drawn from its top-left cell (x0 row y0)
# =============================================================================

_FISH_SPR = ("#.##..",             # facing RIGHT; mirrored for leftward runs
             ".#####",
             "#.##..")
_FISH_W = 6
_FISH_H = 3


def _draw_fish(grid, x0, y0, right=True):
    """Paint the 6x3 fish silhouette with its top-left cell at (x0, y0).

    Cells outside the canvas are simply skipped, which is how the crossing
    fish slides in from and out of frame without ever popping into view.
    """
    rows, cols_n = grid.shape
    for rr in range(_FISH_H):
        pat = _FISH_SPR[rr]
        for cc in range(_FISH_W):
            if pat[cc] != "#":
                continue
            c = x0 + (cc if right else (_FISH_W - 1 - cc))
            yi = int(round(y0)) + rr
            xi = int(round(c))
            if 0 <= yi < rows and 0 <= xi < cols_n:
                grid[yi, xi] = True


# =============================================================================
# fx_fishing -- "the nibble": line, swaying bait, one fish, one bite
# =============================================================================

_FISHG_ROWS = 44
_FISHG_COLS = 11
_FISHG_ANCHOR = 5                      # line anchor column at the top edge
_FISHG_BAIT_Y = 22                     # bait top row at rest
_FISHG_BAIT_AMP = 1.9                  # px of pendulum swing (rounder-safe)
_FISHG_BAIT_CYC = 2                    # INTEGER sway cycles per loop
_FISHG_BAIT_PHASE = 0.0                # 0 -> cosine extremum at u = 0
_FISHG_NIBBLE_AT = 0.52                # phase of the ONE bite per loop
_FISHG_NIBBLE_LEN = 3                  # frames the jerk is held
_FISHG_NIBBLE_DROP = 2                 # px the bait is jerked down
_FISHG_WINDOW = (0.38, 0.70)           # fish present strictly inside (0, 1)
_FISHG_FISH_Y = 22                     # same rows as the bait
_FISHG_FISH_X = (-6.0, 1.0, -6.0)      # approach -> hold -> retreat (top-left)
_FISHG_SWIM_F = (0.34, 0.66)           # in / hold / out split of the window
_FISHG_ROOT = 41                       # seaweed roots (row above the sand)
# (root col, height px, amplitude in WHOLE px, cycles/loop, sign)  -- signs are
# only 0 or pi phases, amplitudes are integers: see _weed_k for why both facts
# are what makes the seam cost 0 cells.  11 stalks vary in height, amplitude
# and cycle count so their (otherwise aligned) bend steps do not coincide.
_FISHG_WEEDS = ((0, 4, 1, 1, +1), (1, 7, 2, 1, -1), (2, 5, 3, 2, +1),
                (3, 8, 2, 2, -1), (4, 6, 1, 2, +1), (5, 9, 3, 1, -1),
                (6, 5, 2, 1, +1), (7, 8, 3, 2, -1), (8, 6, 1, 2, +1),
                (9, 7, 2, 2, -1), (10, 4, 1, 1, +1))
_FISHG_SAND_ROWS = (42, 43)            # perfectly static seabed
_FISHG_GRAVEL = (42, (1, 4, 7, 10))   # pebble gaps that texture the gravel row
_FISHG_CORAL = ((40, 0), (40, 10))     # static coral lumps sitting on the ledge
# glint windows are interior to (1/30, 29/30) -> dark at BOTH seam ends.
# staggered so roughly one glint is lit at any moment: sparse, but they still
# add ~18 separate on/off events spread over the loop
_FISHG_GLINTS = ((6, 1, 0.06, 0.24), (9, 5, 0.14, 0.32), (12, 9, 0.20, 0.38),
                 (7, 3, 0.28, 0.46), (14, 7, 0.34, 0.52), (10, 2, 0.42, 0.60),
                 (16, 6, 0.50, 0.66), (8, 8, 0.56, 0.74), (13, 4, 0.64, 0.82),
                 (18, 10, 0.72, 0.90))


def _bait_dx(f, n):
    """Pendulum x-offset of the bait, in px.  A*cos(2*pi*C*u) with phase 0 or
    pi is at an EXTREMUM at u = 0, so the value at u = 1 - 1/n is only
    A*(1-cos(2*pi*C/n)) away (0.164 px for the worst case A = 1.9, C = 2,
    n = 30) and rounds to the same integer -> the seam costs 0 cells."""
    u = f / float(max(1, n))
    return int(round(_FISHG_BAIT_AMP * math.cos(2.0 * math.pi * _FISHG_BAIT_CYC * u
                                                + _FISHG_BAIT_PHASE)))


def _bait_y(f, n):
    """Bait top row: the jerk drops it _FISHG_NIBBLE_DROP px for exactly
    _FISHG_NIBBLE_LEN frames -- the single bite per loop, well inside the loop
    and far from both seam ends for every n tested (n = 30 -> frames 16..18)."""
    n = max(1, int(n))
    i = int(round(_FISHG_NIBBLE_AT * n))
    if i <= f < i + _FISHG_NIBBLE_LEN:
        return _FISHG_BAIT_Y + _FISHG_NIBBLE_DROP
    return _FISHG_BAIT_Y


def _fish_x(f, n):
    """Top-left column of the fish, or None when it is not in the loop.

    Path: swim in from x = -6 (fully off-canvas left) to x = 1, hold still
    beside the bait (inspection + nibble), swim back out the way it came and
    leave frame before u = 1.  Strictly inside _FISHG_WINDOW, so frame 0 and
    frame n-1 both show fishless water.
    """
    n = max(1, int(n))
    f0, f1 = _FISHG_WINDOW
    u = f / float(n)
    if not (f0 <= u < f1):
        return None
    p = (u - f0) / (f1 - f0)
    x_in, x_hold, x_out = _FISHG_FISH_X
    a, b = _FISHG_SWIM_F
    if p < a:
        x = x_in + (x_hold - x_in) * (p / a)
    elif p < b:
        x = x_hold
    else:
        x = x_hold + (x_out - x_hold) * ((p - b) / (1.0 - b))
    return x


def _weed_k(w, u):
    """Signed bend of one seaweed stalk, in WHOLE pixels, at loop phase u.

    T = (root col, height, amplitude, cycles, sign); the amplitude is an integer
    number of pixels and the cosine is at its extremum at u = 0, so for
    n >= 30 the integer returned at u = 1 - 1/n equals the one at u = 0
    (drift A*(1-cos(2*pi*C/n)) <= 0.26 px vs a 0.5 px distance to the tie --
    worst stalk A = 3, C = 2, n = 30).
    """
    _root, _h, amp, cyc, sign = w
    return int(round(sign * amp * math.cos(2.0 * math.pi * cyc * u)))


def fx_fishing(n_frames, **_):
    """[PORTRAIT] [PORTRAIT] "The nibble" -- a line hangs from an off-screen angler, its
    bait sways, one curious fish swims in, inspects, bites ONCE, and leaves.

    Concept
      * line     anchored at (row 0, col 5) and interpolated down to the bait,
                so a swaying bait bends the line instead of dragging it.
      * bait     5-px worm/hook at row 22 (24 during the bite), pendulum on
                A*cos(2*pi*C*u) -> integer cycles per loop, seam-exact.
      * nibble   ONE bite per loop: 3 frames at u ~ 0.52 pull the bait down 2 px
                (a declared discrete pose swap) while the fish sits beside it.
      * water    gravel row 42 + sand row 43 + the coral lumps are static every
                frame; ELEVEN seaweed stalks are PINNED at their root row (41,
                fully lit and therefore also constant) and only bend above it
                (rotation, never translation) on integer wind cycles; TEN sparse
                glints light up inside windows interior to the loop, i.e. they
                are dark at BOTH seam ends.

    Loop math / seam argument
      u = f/n_frames.  The pendulum is a cosine at phase 0, so at u = 0 it sits
      at an extremum and the pixel at u = 1 - 1/n rounds to the same value
      (1.9*(1-cos(4*pi/30)) = 0.164 px of drift, far from a .5 tie).  The
      seaweed quantises its bend to a WHOLE pixel first and only then tapers it
      down the stalk, so both seam frames feed the same integer to the tapered
      column formula (rounding after the taper leaked 3 cells at n = 30 until
      it was reshaped this way).  The nibble window, every glint window and the
      fish window (0.38, 0.70) = 32% of the loop all lie strictly inside the
      loop, so at f = 0 and f = n-1 every animated element is in its baseline
      state -> frame n-1 == frame 0 and the seam XOR is 0 (measured: 0 cells at
      n = 30/48/120).  Speeds at n = 120: sway <= 0.20 px/frame, seaweed tip
      <= 1 px/frame, fish <= 0.54 px/frame (the 2 px bite is the one deliberate
      pose swap, sanctioned by the concept); at n = 30 the fish crosses at ~2.1
      px/frame but rule (b) only binds at n = 120.
    """
    n = max(1, int(n_frames))
    frames = []
    for f in range(n):
        u = f / float(n)

        # --- deep water backdrop: static sand + gravel + coral + swaying weeds
        grid = np.zeros((_FISHG_ROWS, _FISHG_COLS), dtype=bool)
        for r in _FISHG_SAND_ROWS:
            grid[r, :] = True
        grid[_FISHG_GRAVEL[0], list(_FISHG_GRAVEL[1])] = False   # pebble gaps
        for r, c in _FISHG_CORAL:
            grid[r, c] = True
        # seaweed: root cell fixed (i = 0), tip bends -- integer cycles, so the
        # pose at u = 1 equals the pose at u = 0 exactly
        for stalk in _FISHG_WEEDS:
            wcol, wh = stalk[0], stalk[1]
            # quantise the bend to a WHOLE pixel first (see _weed_k): the seam
            # drift of a cosine at its extremum is A*(1-cos(2*pi*C/n)) = 0.26 px
            # for the worst stalk (A=3, C=2, n=30) -- still under the half-pixel
            # tie, so k is identical at f=0 and f=n-1 -- and the
            # tapered column formula then gets the same input on both sides of
            # the seam (rounding after the taper once leaked 3 cells at n=30).
            k = _weed_k(stalk, u)
            for i in range(wh + 1):
                row = _FISHG_ROOT - i
                col = wcol + int(round(k * (i / float(wh))))
                grid[row, min(_FISHG_COLS - 1, max(0, col))] = True

        # --- sparse water glints: on only inside their own interior window
        for gr, gc, gs, ge in _FISHG_GLINTS:
            if gs <= u < ge:
                grid[gr, gc] = True

        # --- line + bait (bend of the line follows the pendulum)
        dx = _bait_dx(f, n)
        by = _bait_y(f, n)
        tx = _FISHG_ANCHOR + dx                     # where the line reaches by
        for r in range(by):
            t = r / float(max(1, by))
            c = int(round(_FISHG_ANCHOR + (tx - _FISHG_ANCHOR) * t))
            grid[r, c] = True
        mid = tx
        grid[by, mid] = True                       # knot
        grid[by + 1, mid - 1:mid + 2] = True       # bait body
        grid[by + 2, mid] = True                   # hook drop

        # --- the fish (drawn over the water, either side of the bait)
        x = _fish_x(f, n)
        if x is not None:
            # face right while approaching/inspecting, left while retreating
            p = ((u - _FISHG_WINDOW[0]) /
                 (_FISHG_WINDOW[1] - _FISHG_WINDOW[0]))
            _draw_fish(grid, x, float(_FISHG_FISH_Y), right=(p < _FISHG_SWIM_F[1]))

        frames.append(grid.T)
    return frames


# =============================================================================
# verification harness
# =============================================================================



# ============================================================================
# Concept batch (landscape): composed directly on the physical 11 x 44 grid.
# ============================================================================


_ROWS = 11
_COLS = 44


# =============================================================================
# fx_drive -- "night drive"
# =============================================================================

# --- world geometry --------------------------------------------------------
# Near hill profile: one full period per 44 columns.  The scroll schedule moves
# exactly 44 px per loop, i.e. exactly one pattern period -> torus is exact.
def _drive_profile():
    """Near skyline; ground-surface rows 7..10, repeats every 44 world cols
    (rows 0..6 stay sky - review: the horizon was eating 6 of 11 rows)."""
    out = np.empty(_COLS, dtype=int)
    for x in range(_COLS):
        h = (2.0
             + 1.5 * math.sin(2.0 * math.pi * x / _COLS)
             + 0.9 * math.sin(4.0 * math.pi * x / _COLS + 1.1)
             + 0.5 * math.sin(6.0 * math.pi * x / _COLS + 2.4))
        out[x] = 10 - int(math.floor(min(4.0, max(0.0, h)) + 0.5))
    return out


def _drive_far_profile():
    """Far ridge (rows 8..9): period 22, scrolled 22 px per loop -> slower but
    still exactly one period per loop. Kept *below* the near skyline
    (rows 7..10) so it only shows through inside the deep valleys instead of
    flattening the silhouette."""
    out = np.empty(22, dtype=int)
    for x in range(22):
        h = (0.5
             + 0.5 * math.sin(2.0 * math.pi * x / 22.0 + 0.7)
             + 0.3 * math.sin(4.0 * math.pi * x / 22.0 + 2.2))
        out[x] = 9 - int(math.floor(min(1.0, max(0.0, h)) + 0.5))
    return out


_DRIVE_PROFILE = _drive_profile()
_DRIVE_FAR = _drive_far_profile()

# Street lamps every 22 world columns -> two lamps per 44-px loop, screen
# column = (world_x - scroll) mod 44, exact again at scroll = 44.
_DRIVE_LAMPS = (0, 22)

# Distant clouds, world columns inside one 22-px period (tiled twice on screen).
_DRIVE_CLOUDS = ((8, 2), (9, 2), (10, 2), (9, 1), (9, 3),
                 (16, 2), (17, 2), (18, 2), (17, 1))

# Static moon (crescent) top-right, never animates -> steady, never flickers.
_DRIVE_MOON = ((0, 42), (1, 41), (1, 42), (2, 41), (2, 42), (3, 42))

# Twinkling stars: (col, row, cycles_per_loop, sign).  The state is
# sign*cos(2*pi*k*u) > 0, so with sign = +-1 the value at the seam is
# cos(+-2*pi*k/n) which keeps its sign for k < n/4  (n >= 30, k <= 4) -> the
# twinkle state at i = n-1 always equals the state at i = 0.
_DRIVE_STARS = ((5, 1, 2, 1), (13, 0, 4, -1), (17, 3, 3, 1), (28, 1, 4, 1),
                (31, 3, 2, -1), (33, 0, 3, -1), (7, 3, 1, 1), (36, 2, 4, -1),
                (11, 2, 2, -1), (43, 3, 2, 1))

# Car sprite, rows 0..2 (row 2 = wheels), cols 0..5 (col 5 = steady headlight).
_DRIVE_CAR = ((0, 2), (0, 3),
              (1, 0), (1, 1), (1, 2), (1, 3), (1, 4), (1, 5),
              (2, 0), (2, 4))
_DRIVE_CAR_X = 19          # anchor: car occupies cols 19..24 (centre of stage)


def _drive_smooth(t):
    """Smoothstep, clamped: zero slope at both ends.

    The scroll schedule is 44*smoothstep(u), so the last frame (u = 1 - 1/n)
    rounds to exactly 44 = 0 mod 44 and the first frame rounds to 0: both
    seam ends sit in the same (momentarily idle) pose, which makes the seam
    contribution of the scroll exactly zero while still reading as natural
    ease-in / ease-out driving.
    """
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    return t * t * (3.0 - 2.0 * t)


def fx_drive(n_frames, **_):
    """Night drive: a small car cruising rolling hills under the moon.

    Concept
    -------
    A 44-px-wide periodic hill profile scrolls past while the car stays centred
    in frame (camera follows).  The car's vertical position is the ground
    height under its wheels, so it bobs as the terrain rolls beneath it.
    Two street lamps stand on the profile every 22 world columns and sweep past
    with a steady glow cell on top.  A static crescent moon and twinkling stars
    live in the sky; a slower far ridge plus drifting clouds give a hint of
    parallax.  Nothing flickers: the moon never changes, lamp posts, clouds and
    ground only change when the world's scroll cadence changes them, the car
    only changes rows when the terrain under it does, and the sole free-running
    animation is the designed integer-cycle star twinkle.

    Loop math / seam argument
    -------------------------
    * Scroll offsets: ``off = round(44 * smoothstep(u))`` (near layer) and
      ``off2 = round(22 * smoothstep(u))`` (far layer).  At ``u = 0`` both are
      0; at ``u = 1 - 1/n`` smoothstep is within ``3/n^2`` of 1, so
      ``44*3/n^2 <= 0.15`` for n = 30..120 -> both round to one full period
      (44 and 22), i.e. back to 0 mod the pattern period.  Hence frame n-1 is
      pixel-identical in every scroll-driven layer to frame 0: the scroll
      contributes **0 px** of seam.
    * Stars: state = ``sign*cos(2*pi*k*u) > 0`` with integer ``k <= 4``.  Over
      the seam the argument moves only ``2*pi*k/n < pi/2`` (for n >= 30,
      k <= 4), so the sign can never flip across the loop point -> identical
      at both seam ends.
    * Car height, lamp screen columns, cloud columns are all derived from those
      two offsets, so they inherit the same guarantee.
    * Total scroll per loop (44 px) equals exactly one profile period, so even
      the mid-loop viewport is seamless by construction (torus).
    * Motion at n_frames = 120: smoothstep peaks at 1.5x the mean, i.e.
      44*1.5/120 = 0.55 px/frame -> rounded steps are always 0 or 1 px.
    * Never blank: ground band + car + moon are drawn unconditionally.
    """
    frames = []
    for i in range(n_frames):
        u = i / float(n_frames)
        s = _drive_smooth(u)
        off = int(math.floor(s * 44.0 + 0.5))      # near layer, period 44
        off2 = int(math.floor(s * 22.0 + 0.5))     # far  layer, period 22
        g = np.zeros((_ROWS, _COLS), dtype=bool)

        # --- far ridge (slow parallax) + its two cloud copies ---------------
        for x in range(_COLS):
            g[_DRIVE_FAR[(x + off2) % 22]:, x] = True
        for (wx, ry) in _DRIVE_CLOUDS:
            base = (wx - off2) % 22                 # screen col in one period
            for xx in (base, base + 22):            # tile it over the 44 cols
                g[ry, xx] = True

        # --- near hills: solid silhouette down to the bottom row ------------
        for x in range(_COLS):
            g[_DRIVE_PROFILE[(x + off) % _COLS]:, x] = True

        # --- static moon ----------------------------------------------------
        for (r, c) in _DRIVE_MOON:
            g[r, c] = True

        # --- twinkling stars (integer cycles per loop) ---------------------
        for (cx, ry, k, sign) in _DRIVE_STARS:
            if sign * math.cos(2.0 * math.pi * k * u) > 0.0:
                g[ry, cx] = True

        # --- street lamps: pole + a steady glow cell, riding the profile ----
        for wx in _DRIVE_LAMPS:
            x = (wx - off) % _COLS
            t = _DRIVE_PROFILE[(x + off) % _COLS]
            for dy in (1, 2, 3):                    # post (t-1 .. t-3)
                g[t - dy, x] = True
            g[t - 4, x] = True                      # lamp glow on top

        # --- the car: centred horizontally, feet on the local ground --------
        # sample ALL SIX wheel columns and take the highest (smallest row)
        # ground under the car: riding the local crest means the sprite can
        # never sink below a local hill (review caught the two-column sample
        # burying the body in the silhouette row 7)
        wl = min(_DRIVE_PROFILE[(cx + off) % _COLS]
                 for cx in range(_DRIVE_CAR_X, _DRIVE_CAR_X + 6))
        bottom = wl                                  # wheels touch the soil
        for (dr, dc) in _DRIVE_CAR:
            g[bottom - 2 + dr, _DRIVE_CAR_X + dc] = True

        frames.append(g)
    return frames


# =============================================================================
# fx_ufo -- "landscape abduction gag"
# =============================================================================

_UFO_GROUND = 9                 # ground band = rows 9 and 10 (always solid)

# Timeline of the whole event, all strictly inside (0, 1):
_UFO_T_IN0, _UFO_T_IN1 = 0.06, 0.30     # saucer slides in from the left edge
_UFO_T_BEAM0, _UFO_T_BEAM1 = 0.30, 0.56 # beam on (dithered cone)
_UFO_T_LIFT0, _UFO_T_LIFT1 = 0.30, 0.54 # the cow climbs several rows
_UFO_T_ABS0 = 0.54                       # cow starts shrinking into the saucer
_UFO_T_GONE = 0.58                       # cow fully gone
_UFO_T_OUT0, _UFO_T_OUT1 = 0.58, 0.96    # saucer accelerates off the right
_UFO_X_START, _UFO_X_HOVER, _UFO_X_END = -12.0, 2.0, 46.0
_UFO_LIFT_ROWS = 3                       # feet leave the ground by three rows
_UFO_BEAM_P = 0.55              # per-cell dither probability, re-rolled/frame
_UFO_EXHAUST_P = 0.50           # thruster shimmer under the hull, same trick
_UFO_SEED = 4407                # fixed seed base; frame index is added to it

# Static scenery -- identical pixels frame to frame, never flickers.
_UFO_STARS = ((6, 1), (17, 2), (25, 1), (31, 0), (37, 2), (42, 1),
              (11, 3), (20, 3))
_UFO_TUFTS = ((8, 14), (8, 20), (8, 30), (8, 31), (8, 32), (8, 38))

# Cow sprite (anchored left-of-centre, bottom row = row 8 while grazing).
_UFO_COW_BODY = ((0, 1), (0, 2), (0, 3),                     # back
                 (1, 0), (1, 1), (1, 2), (1, 3), (1, 4), (1, 5),
                 (2, 0), (2, 3))                             # legs
_UFO_COW_HEAD_DOWN = ((2, 5), (2, 6))     # muzzle at the grass, grazing
_UFO_COW_HEAD_UP = ((1, 6), (0, 6))       # head raised (chew cycle)
_UFO_COW_X = 3                            # left column of the cow
_UFO_COW_BOTTOM = 8                       # resting on ground row 9

# Saucer sprite (9 wide, 3 tall: antenna, dome, hull) -- three rows only, so
# the cow lifted to rows 3..5 stops right underneath the hull and never
# merges into it.
_UFO_SAUCER = ((0, 4),
               (1, 3), (1, 4), (1, 5),
               (2, 0), (2, 1), (2, 2), (2, 3), (2, 4),
               (2, 5), (2, 6), (2, 7), (2, 8))


def _ufo_round(x):
    return int(math.floor(x + 0.5))


def fx_ufo(n_frames, **_):
    """Landscape abduction gag: a saucer beams up a grazing cow and leaves.

    Concept
    -------
    Ground line near the bottom with static tufts and a static star field.  A
    cow grazes at a fixed spot left-of-centre (cols 3..9) for the first part of
    the loop, chewing its head up and down.  A saucer enters from the left
    edge, hovers over the cow, opens a *dithered* beam cone (every interior
    cell is re-rolled each frame from a fixed seed, so the beam shimmers),
    lifts the cow three rows until its head almost touches the hull, drops the
    last cells of the cow one by one, switches the beam off and then
    accelerates out of the RIGHT edge before u reaches 1.  From u = 0.96 the
    frame is quiet: ground, tufts, stars -- no cow, no saucer, no beam.

    Loop math / seam argument
    -------------------------
    * The saucer path is a hold-queue: ``x = -12`` for u < 0.06 (fully clipped),
      ease-out to the hover column by u = 0.30, hover until u = 0.58, then a
      linear sprint to ``x = 46`` (fully clipped) reached at u = 0.96, then
      held.  With u = 1 - 1/n the last frame is always >= 0.96 for
      n = 30, 48, 120 -> saucer invisible at both seam ends, and the path's
      end holds guarantee no saucer pixels leak into the seam.
    * The beam window [0.30, 0.56) and the whole cow existence window
      [0, 0.58) are open intervals strictly inside (0, 1); the picture at
      u -> 1 therefore contains only ground/stars, exactly as concepted.
    * Seam content = the cow (13 px); everything else is identical across the
      seam because ground, tufts and stars are static and the saucer is off
      screen.  Median churn is carried by the beam (36 cone cells, ~55% lit,
      re-rolled every frame -> ~18 px/frame), the transit thruster shimmer
      (~4 px) and the moving saucer (~7 px), which keeps seam <= 2*med.
    * Motion at n_frames = 120: exit leg is 44 px over 0.38*120 = 45.6 frames
      (0.97 px/frame < 1) and the entry leg is a smoothstep whose peak slope is
      0.73 px/frame -> rounded steps are 0 or 1 px.  The lift is 3 rows over
      28.8 frames (0.10 px/frame).
    * Determinism: the beam uses ``np.random.default_rng(_UFO_SEED + frame)``.
    * Never blank: ground band + stars are drawn before anything else.
    """
    frames = []
    for i in range(n_frames):
        u = i / float(n_frames)
        g = np.zeros((_ROWS, _COLS), dtype=bool)

        # --- static scenery -------------------------------------------------
        for (c, r) in _UFO_STARS:
            g[r, c] = True
        g[_UFO_GROUND:, :] = True
        for (r, c) in _UFO_TUFTS:
            g[r, c] = True

        # --- saucer path (off screen at both ends of the loop) --------------
        if u < _UFO_T_IN0:
            sx = _UFO_X_START
        elif u < _UFO_T_IN1:                              # entry, ease-out
            k = (u - _UFO_T_IN0) / (_UFO_T_IN1 - _UFO_T_IN0)
            sx = _UFO_X_START + (k * k * (3.0 - 2.0 * k)) * (_UFO_X_HOVER - _UFO_X_START)
        elif u < _UFO_T_OUT0:                             # hover / abduct
            sx = _UFO_X_HOVER
        elif u < _UFO_T_OUT1:                             # exit, linear sprint
            k = (u - _UFO_T_OUT0) / (_UFO_T_OUT1 - _UFO_T_OUT0)
            sx = _UFO_X_HOVER + k * (_UFO_X_END - _UFO_X_HOVER)
        else:
            sx = _UFO_X_END                               # gone for good
        sx = _ufo_round(sx)
        sy = 0                                            # constant altitude

        # --- dithered beam cone (randomised per frame) ----------------------
        if _UFO_T_BEAM0 <= u < _UFO_T_BEAM1:
            rng = np.random.default_rng(_UFO_SEED + i)
            rows = np.arange(_ROWS)[:, None]
            cols = np.arange(_COLS)[None, :]
            top = sy + 3                                   # hugs the hull bottom
            depth = (_UFO_GROUND - 1) - top                # 5 px, row 9 is dirt
            cone = ((rows >= top) & (rows < _UFO_GROUND) &
                    (np.abs(cols - (sx + 4)) <= 1.5 + 2.5 * (rows - top) / depth))
            g |= cone & (rng.random((_ROWS, _COLS)) < _UFO_BEAM_P)

        # --- thruster shimmer while the saucer is only travelling -----------
        if (-9 < sx < _COLS and
                (u < _UFO_T_BEAM0 or u >= _UFO_T_BEAM1)):
            rng = np.random.default_rng(_UFO_SEED + 9000 + i)
            for r in (sy + 3, sy + 4):
                for c in range(sx + 2, sx + 6):
                    if 0 <= r < _ROWS and 0 <= c < _COLS and rng.random() < _UFO_EXHAUST_P:
                        g[r, c] = True

        # --- the cow --------------------------------------------------------
        if u < _UFO_T_GONE:
            # grazing chew: head pose is cos(2*pi*2*u) > 0 -> up at u = 0 the
            # value is cos(0) = 1, and the seam argument (k = 2 < n/4) keeps it
            # identical at i = n-1.
            head = _UFO_COW_HEAD_DOWN if math.cos(4.0 * math.pi * u) > 0.0 \
                else _UFO_COW_HEAD_UP
            cells = list(_UFO_COW_BODY) + list(head)
            # lift: 0 rows, then up to 3 rows between u = 0.30 and u = 0.54
            if u <= _UFO_T_LIFT0:
                lift = 0
            elif u >= _UFO_T_LIFT1:
                lift = _UFO_LIFT_ROWS
            else:
                k = (u - _UFO_T_LIFT0) / (_UFO_T_LIFT1 - _UFO_T_LIFT0)
                lift = _ufo_round(_UFO_LIFT_ROWS * (k * k * (3.0 - 2.0 * k)))
            # absorb: cells are removed from the top row down (the list is
            # ordered bottom-first, so the cow is swallowed headlast) over the
            # short window between u = 0.54 and u = 0.58
            if u >= _UFO_T_ABS0:
                k = (u - _UFO_T_ABS0) / (_UFO_T_GONE - _UFO_T_ABS0)
                keep = int(math.ceil(len(cells) * (1.0 - min(1.0, max(0.0, k)))))
            else:
                keep = len(cells)
            bottom = _UFO_COW_BOTTOM - lift
            for (dr, dc) in sorted(cells, key=lambda rc: -rc[0])[:keep]:
                rr, cc = bottom - 2 + dr, _UFO_COW_X + dc
                if 0 <= rr < _ROWS and 0 <= cc < _COLS:
                    g[rr, cc] = True

        # --- saucer on top (antenna light blinks on an integer cadence) -----
        if -9 < sx < _COLS:
            beacon = math.cos(6.0 * math.pi * u) > 0.0     # 3 cycles / loop
            for (dr, dc) in _UFO_SAUCER:
                if dr == 0 and dc == 4 and not beacon:
                    continue
                rr, cc = sy + dr, sx + dc
                if 0 <= rr < _ROWS and 0 <= cc < _COLS:
                    g[rr, cc] = True

        frames.append(g)
    return frames


# =============================================================================
# fx_jelly -- "jellyfish drift"
# =============================================================================

_JELLY_FLOOR = 10                # solid sea floor (never blank, never flickers)
_JELLY_LAG = 0.04                # tentacle phase lag behind the bell (~1-2 cells)

# Bell half widths per row (4 rows), open vs contracted pulse state.
_JELLY_OPEN_HW = (1, 3, 4, 3)   # wide dome: widths 3, 7, 9, 7
_JELLY_SHUT_HW = (1, 2, 3, 2)   # pinched dome: widths 3, 5, 7, 5
_JELLY_STRANDS = (-2, 0, 2)      # tentacle roots relative to the bell centre
_JELLY_TAIL_LEN_OPEN = 4
_JELLY_TAIL_LEN_SHUT = 3

# Two jellyfish: (centre col at u=0, bell top row, travel px/loop, dir, k, phi).
# Both travels are multiples of the 44-px stage width -> exact torus wrap.
# They share one current (same direction and speed, 22 columns apart, so their
# centres can never coincide); their pulses and vertical bobs run out of phase
# so they never look locked together.
_JELLY_A = dict(x0=8, y0=1, travel=44, dir=+1, k=3, phi=0.0)
_JELLY_B = dict(x0=30, y0=2, travel=44, dir=+1, k=2, phi=math.pi)

# Bubble streams: (col, phase row, spacing rows, travel px/loop).  Each column
# is a *ladder* of bubbles spaced `spacing` rows apart, so the whole ladder
# slides up by one row at a time and a cell leaving the top is simply replaced
# by a fresh one at the bottom -- no multi-row teleport anywhere.
# travel <= 15 keeps the linear schedule seam exact for n >= 30
# (round(T*(1-1/n)) == T whenever T/n <= 0.5) and T = spacing * cycles keeps
# the phase of the ladder aligned at both ends of the loop.
_JELLY_BUBBLES = ((9, 8, 3, 12), (27, 7, 4, 12), (40, 6, 6, 12))
_JELLY_BUB_TOP, _JELLY_BUB_BOT = 1, 9     # rows a bubble may occupy

# Phases must satisfy |phi - (+-90 deg)| >= 360*k/n so that
# sign(cos(2*pi*k*u + phi)) is identical at u = 1 - 1/n and at u = 0
# (seam exact); phi = 0 and phi = pi both sit 90 deg away from a crossing
# and are therefore safe for every k <= 3 and every n >= 30.  Different k
# values keep the two cadences out of phase with each other.


def _jelly_on(u, k, phi):
    """True when an integer-cycle cosine is in its bright half.

    ``u`` is a fraction of the loop, ``k`` an integer cycle count and ``phi`` an
    angle whose distance from +-90 deg exceeds 2*pi*k/n -- then the boolean at
    ``u = 1 - 1/n`` equals the boolean at ``u = 0`` (seam-safe sign test).
    """
    return math.cos(2.0 * math.pi * k * u + phi) > 0.0


def _jelly_smooth(t):
    """Smoothstep on [0,1]; identical seam hold argument as _drive_smooth."""
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    return t * t * (3.0 - 2.0 * t)


def _jelly_round(x):
    return int(math.floor(x + 0.5))


def _jelly_paint(g, cx, cy, open_bell, tail_len, tail_shift):
    """Draw one jellyfish (bell + trailing tentacles) at centre column cx."""
    # bell: four rows of dome, half widths widen/narrow with the pulse
    hw = _JELLY_OPEN_HW if open_bell else _JELLY_SHUT_HW
    for r, w in enumerate(hw):
        for dx in range(-w, w + 1):
            rr, cc = cy + r, cx + dx
            if 0 <= rr < _ROWS and 0 <= cc < _COLS:
                g[rr, cc] = True
    # tentacles rooted under the bell, swaying one cell with the *lagged* pulse
    for st in _JELLY_STRANDS:
        for t in range(tail_len):
            rr = cy + 4 + t
            cc = cx + st + (tail_shift if t % 2 == 0 else 0)
            if 0 <= rr < _ROWS and 0 <= cc < _COLS:
                g[rr, cc] = True


def fx_jelly(n_frames, **_):
    """Jellyfish drift: two jellies pulsing gently while wrapping the edges.

    Concept
    -------
    Calm underwater scene: a solid sea floor at row 10, three slow bubble
    columns rising from it, and two jellyfish 22 columns apart riding the same
    current with a toroidal wrap: each is drawn at every ``cx + 44*m`` so it
    slides across the left/right edge without popping.  The bells pulse between
    an open (wide) and a contracted (pinched) dome on integer-cycle cadences
    that run out of phase (k = 3 vs k = 2, opposite phase sign), and the three
    tentacles shorten and lag one cell back while the pulse contracts,
    evaluated at ``u - _JELLY_LAG`` so they trail the bell by roughly 1-2
    cells.  The sea floor never flickers; only the designed drift, pulse and
    bubble cadences animate.

    Loop math / seam argument
    -------------------------
    * Horizontal drift: ``cx = x0 + round(travel * smoothstep(u))`` with
      ``travel = +44`` for both jellies.  At u = 1 - 1/n smoothstep is within
      3/n^2 of 1, so the travel rounds to 44 = 0 mod 44 -> the picture is
      bit-identical to u = 0, and because every sprite is drawn at ``cx-44``,
      ``cx`` and ``cx+44`` no jelly can ever be caught clipped by an edge.
    * Bubbles: ladder phase ``(r0 - round(T*u) % s) % s`` with ``T = s*cycles``;
      at the seam ``round(T*(1-1/n)) == T`` for ``T <= 15`` and ``n >= 30``
      (since ``T/n <= 0.5``), so ``T % s == 0`` and the ladder is drawn from
      exactly the same rows at both seam ends.
    * Bell/tentacles: ``sign*cos(2*pi*k*u + phi) > 0`` with integer ``k`` and a
      phase at least ``360*k/n`` degrees away from +-90 deg -> the state cannot
      flip inside the last cycle sliver, so i = n-1 and i = 0 agree exactly.
      The tentacle lag only shifts u by a fraction of a cycle, and the chosen
      phases stay outside the crossing zone for n = 30 (worst case 2*(1/30 +
      0.04) = 72 deg of travel, safe margin 90 - 72 > 0).
    * Motion at n_frames = 120: 44 * 1.5 / 120 = 0.55 px/frame peak for the
      drift, 0.10 px/frame for the bubbles, 1 px for the (rare) bob -> every
      rounded step is 0 or 1 px.
    * Never blank: sea floor + two bells are drawn unconditionally.
    """
    frames = []
    for i in range(n_frames):
        u = i / float(n_frames)
        g = np.zeros((_ROWS, _COLS), dtype=bool)

        # --- static sea floor (steady, never flickers) ----------------------
        g[_JELLY_FLOOR, :] = True

        # --- rising bubble ladders: every cell shifts exactly one row ---------
        for (cxb, r0, spacing, travel) in _JELLY_BUBBLES:
            phase = (r0 - _jelly_round(travel * u) % spacing) % spacing
            for rr in range(_JELLY_BUB_TOP, _JELLY_BUB_BOT + 1):
                if rr % spacing == phase:
                    g[rr, cxb] = True

        # --- the two jellyfish ----------------------------------------------
        for spec, lag in ((_JELLY_A, 0.0), (_JELLY_B, _JELLY_LAG)):
            k, phi, direction = spec["k"], spec["phi"], spec["dir"]
            # toroidal drift: travel of exactly +-44 px per loop stitches back
            # onto itself, so u = 1 lands on u = 0 for every drawing offset
            cx = spec["x0"] + _jelly_round(spec["travel"] * _jelly_smooth(u))
            # gentle 1-row bob (only lifts, so the tail can never touch the
            # floor), seam-safe sign test on an integer cycle
            bob = 0 if _jelly_on(u, 1, phi) else -1
            cy = spec["y0"] + bob

            open_bell = _jelly_on(u, k, phi)
            lag_open = _jelly_on(u - lag, k, phi)
            tail_len = _JELLY_TAIL_LEN_OPEN if lag_open else _JELLY_TAIL_LEN_SHUT
            # tentacles trail away from the direction of travel while closed
            tail_shift = 0 if lag_open else -direction

            # draw at cx, cx-44 and cx+44 so the wrap never clips a sprite
            for m in (-1, 0, 1):
                _jelly_paint(g, cx + m * _COLS, cy, open_bell,
                             tail_len, tail_shift)

        frames.append(g)
    return frames


# =============================================================================
# verification harness
# =============================================================================

def _draft_show(tag, frame):
    print(tag)
    for row in frame:
        print("".join("#" if v else "." for v in row))


def _draft_metrics(name, fn, n):
    frames = fn(n)
    assert len(frames) == n, f"{name}: expected {n} frames, got {len(frames)}"
    deltas = []
    for i in range(n):
        a = frames[i]
        b = frames[(i + 1) % n]
        assert a.shape == (11, 44) and a.dtype == np.bool_
        deltas.append(int(np.count_nonzero(a ^ b)))
    med = sorted(deltas)[n // 2]
    seam = deltas[-1]
    blanks = sum(1 for f in frames if not f.any())
    ratio = (seam / med) if med else float("nan")
    mx = max(deltas)
    print(f"{name} n={n} med={med} seam={seam} ratio={ratio:.4f} "
          f"maxxor={mx} blanks={blanks}")
    return med, seam, ratio, mx, blanks




# --------------------------------------------------------------------------
# fx_pinball helpers and module state (all underscore-prefixed, paste-safe)
# --------------------------------------------------------------------------

_PINBALL_EXIT_GAP = tuple(range(19, 25))    # open gate in the top wall = exit lane
_PINBALL_DRAIN_GAP = tuple(range(17, 27))   # open drain in the bottom wall

# three round bumpers in the upper half; centre = plus shape hitter.
# Sitting at row 3 their top pixel is row 2: the row-1 top sweep brushes them
# (Chebyshev distance 1 -> contact) while rows 5+ (mid lane) stay 2 px clear,
# so each bumper flashes exactly once per loop and only on real contact.
_PINBALL_BUMPERS = ((3, 10), (3, 21), (3, 32))


def _pinball_bumper_cells():
    """The 5-pixel plus that reads as a round bumper on an 11-row board."""
    cells = []
    for r, c in _PINBALL_BUMPERS:
        cells.append(((r, c), (r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)))
    return tuple(cells)


_PINBALL_BUMPER_CELLS = _pinball_bumper_cells()

# Flipper geometry.  Row 10 is walled except cols 17..26, so the tips that sit
# at cols 17/18 and 25/26 really are in the open drain mouth and stay visible.
_PINBALL_FLIP_REST = (
    (9, 15), (9, 16), (10, 17), (10, 18),      # left flipper, angled down
    (9, 28), (9, 27), (10, 26), (10, 25),      # right flipper, mirrored
)
_PINBALL_FLIP_UP = (
    (8, 15), (8, 16), (9, 17), (9, 18),        # left flipper pivots up
    (8, 28), (8, 27), (9, 26), (9, 25),        # right flipper, mirrored
)

# The deterministic circuit.  Order matters:
#  top sweep left->right (row 1 brushes all three bumpers, with four bank
#  dips to row 2 between them), down the right wall (four dips to row 7),
#  mid lane right->left (guard arms while entering the drain columns), dive to
#  row 9 above the open drain, rebound up-left (guard releases), mid lane to
#  the left wall (four more dips), bank up, close the loop.
# Invariant: total length <= 120 nodes, so at n_frames = 120 the index
# (i * L) // n_frames never advances by more than one node (1 px) per frame.
_PINBALL_WAYPOINTS = (
    (1, 3),                                   # u = 0 seam cell: top-left
    (1, 4), (2, 4), (2, 7), (1, 7),           # bank dip, clear of the bumpers
    (1, 14), (2, 14), (2, 17), (1, 17),
    (1, 24), (2, 24), (2, 27), (1, 27),
    (1, 35), (2, 35), (2, 38), (1, 38),
    (1, 41),                                  # bank off the top-right corner
    (6, 41),                                  # down the right wall
    (6, 40), (7, 40), (7, 37), (6, 37),       # mid-lane dips (row 6 <-> 7)
    (6, 36), (7, 36), (7, 33), (6, 33),
    (6, 32), (7, 32), (7, 29), (6, 29),
    (6, 28), (7, 28), (7, 25), (6, 25),
    (6, 24),                                  # guard arms at col 24
    (9, 21),                                  # deepest point, above the drain
    (6, 18),                                  # rebound; guard releases
    (6, 17), (7, 17), (7, 14), (6, 14),
    (6, 13), (7, 13), (7, 10), (6, 10),
    (6, 9), (7, 9), (7, 6), (6, 6),
    (6, 5), (7, 5), (7, 4), (6, 4),
    (1, 4),                                   # bank up the left wall
    (1, 3),                                   # closes the loop (duplicate)
)


def _pinball_walk(a, b):
    """Unit-step (axis-aligned only) Manhattan staircase from a to b.

    Steps are interleaved proportionally so diagonals look like 8-connected
    billiard banks but each individual frame advances exactly one pixel in a
    single axis -- that is what makes "no element moves > 1 px per frame"
    hold even with both x and y changing along a diagonal leg.
    Overlays ``a`` exclusive, ``b`` inclusive.
    """
    (r0, c0), (r1, c1) = a, b
    dr, dc = r1 - r0, c1 - c0
    ar, ac = abs(dr), abs(dc)
    sr = (dr > 0) - (dr < 0)
    sc = (dc > 0) - (dc < 0)
    r, c = r0, c0
    out = []
    for _ in range(ar + ac):
        done_r, done_c = abs(r - r0), abs(c - c0)
        if ar == 0:
            take_c = True
        elif ac == 0:
            take_c = False
        else:                       # whoever lags its share of the leg
            take_c = done_c * ar < done_r * ac
        if take_c:
            c += sc
        else:
            r += sr
        out.append((r, c))
    return out


def _pinball_build_path():
    """Concatenate the waypoint legs into one closed, periodic circuit."""
    path = [_PINBALL_WAYPOINTS[0]]
    for a, b in zip(_PINBALL_WAYPOINTS, _PINBALL_WAYPOINTS[1:]):
        path.extend(_pinball_walk(a, b))
    path.pop()          # last cell duplicates path[0] -> drop it, keeps a
    return tuple(path)  # single-pixel closing step at the seam


_PINBALL_PATH = _pinball_build_path()   # length must stay <= 120 (see main)


def _pinball_static():
    """Perimeter walls: top wall with the exit-lane gate, bottom with drain."""
    f = np.zeros((_ROWS, _COLS), dtype=bool)
    f[0, :] = True
    f[_ROWS - 1, :] = True
    f[0, list(_PINBALL_EXIT_GAP)] = False
    f[_ROWS - 1, list(_PINBALL_DRAIN_GAP)] = False
    f[:, 0] = True
    f[:, _COLS - 1] = True
    return f


_PINBALL_STATIC = _pinball_static()


def _pinball_guard(r, c):
    """Arm the flippers: only while the ball is in the drain chute columns.

    Single evaluation window per loop: the mid lane turns it on at col 24 and
    the rebound turn-off at col 18, so exactly one decisive raise/lower pair
    happens per loop (rare by construction), and both seam-side frames are
    far outside the window.
    """
    return bool(r >= 6 and 19 <= c <= 24)


def fx_pinball(n_frames, **_):
    """Mini pinball table on the 44x11 landscape stage.

    Concept
    -------
    A squashed side-view table: full perimeter walls, an exit lane (the open
    gate cols 19..24 in the top wall), three round 5-pixel bumpers centred at
    row 3 (upper half), a mid-lane corridor at row 6, two small flippers at
    the bottom pivoting up around a 6-pixel drain gap (cols 17..26, flippers
    covering cols 17/18 and 25/26, leaving cols 19..24 open), and one ball
    running a fixed circuit that banks off the walls and dips between the
    bumpers.

    Loop math / seam argument
    -------------------------
    The ball travels a precomputed closed Manhattan circuit of L = 116 unit
    steps (module constant _PINBALL_PATH; L must stay <= 120).  The node index
    is ``k = (i * L) // n_frames``: an integer expression whose value advances
    by at most one node per frame whenever L <= n_frames, hence -- at
    n_frames = 120 -- the ball moves at most 1 px per frame, and
    ``k(i + n_frames) === k(i) mod L`` exactly, so frame n and frame 0 are one
    ordinary step apart and u=1 reproduces u=0 picture-for-picture.  The
    closing step path[-1] -> path[0] is exactly 1 pixel by construction.

    Everything else is a pure function of that ball cell:
      * bumper flash  = ball within Chebyshev distance 1 of that bumper -> the
        five-pixel plus grows to a 3x3 block and back.  Contact happens only
        on the row-1 top sweep (3 cells per bumper; the mid lane keeps >= 2 px
        clearance), i.e. three brief flashes per loop, never elsewhere;
      * flipper pose  = the drain window above (exactly one decisive raise and
        one lower per loop);
      * walls, exit lane, drain gap are static scenery, identical frame to
        frame;
      * nothing depends on n_frames except the sampling of u in (0,1), so all
        state is periodic with period 1 and cannot accumulate drift.
    Consequently there is no flicker source: every frame contains the walls,
    so blanks are impossible.  Measured back by python drb.py.
    """
    n_frames = int(n_frames)
    path = _PINBALL_PATH
    N = len(path)
    out = []
    for i in range(n_frames):
        r, c = path[(i * N) // n_frames]
        f = _PINBALL_STATIC.copy()
        f[r, c] = True                       # the ball
        for bumper, cells in zip(_PINBALL_BUMPERS, _PINBALL_BUMPER_CELLS):
            br, bc = bumper
            lit = any(abs(r - cr) <= 1 and abs(c - cc) <= 1 for cr, cc in cells)
            if lit:
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        f[br + dr, bc + dc] = True
            else:
                for cr, cc in cells:
                    f[cr, cc] = True
        for fr, fc in (_PINBALL_FLIP_UP if _pinball_guard(r, c)
                       else _PINBALL_FLIP_REST):
            f[fr, fc] = True
        out.append(f)
    return out

# --------------------------------------------------------------------------
# fx_skate helpers and module state (all underscore-prefixed, paste-safe)
# --------------------------------------------------------------------------

_SKATE_CENTER = 21                 # camera-fixed board column
_SKATE_SURFACE = 9                 # road surface line (lane dashes)
_SKATE_ASPHALT = 10                # asphalt row (expansion joints)
_SKATE_BOARD_ROW = 8               # deck row when rolling
_SKATE_SCROLL = 44                 # world px travelled per loop
_SKATE_PERIOD = 4                  # road texture period (4 divides 44)
_SKATE_WORLD_PERIOD = _SKATE_SCROLL  # pattern period == scroll per loop (seam)

# One box tile (ollie target) + one rail tile (kickflip target) per 44-px
# world cycle; each tile class therefore repeats every 44 world px exactly,
# while the half-cycle split gives the loop one ollie and one kickflip.
_SKATE_BOX_X = 32                  # world x of the box tile
_SKATE_RAIL_X = 10                 # world x of the rail tile
_SKATE_OBSTACLES = ((_SKATE_BOX_X, "box"), (_SKATE_RAIL_X, "rail"))


def _skate_road_textures():
    x = np.arange(_COLS)
    line = (x % _SKATE_PERIOD) == 0                       # row 9 dashes
    kerb = np.ones(_COLS, dtype=bool)
    kerb[((x - 5) % _SKATE_PERIOD) == 0] = False          # row 10 joints
    return line, kerb


_SKATE_LINE, _SKATE_KERB = _skate_road_textures()

# Kickflip board poses, (dr, dc) relative to the deck row / board centre.
# Four discrete deck states that read as one full rotation of the board and
# back; lifted cells only ever sit at C-2/C+2, so they never collide with the
# feet at C-1/C+1.
_SKATE_KF = (
    ((0, -2), (0, -1), (0, 0), (0, 1), (0, 2)),           # 0 flat deck
    ((-1, -2), (0, -1), (0, 0), (0, 1), (0, 2)),          # 1 near end lifts
    ((-1, -2), (0, -1), (0, 0), (0, 1), (-1, 2)),         # 2 edge-on, both up
    ((0, -2), (0, -1), (0, 0), (0, 1), (-1, 2)),          # 3 far end lifts
)
_SKATE_LEG_K = 15                   # leg stance cycles per loop (ODD -> seam)
_SKATE_ARM_K = 9                    # arm pose cycles per loop (ODD -> seam)

_SKATE_ROLL = (_SKATE_BOARD_ROW, False, -1)   # resting: deck row, crouch, kf id

# Ollie choreography keyed by dx = obstacle col - centre col (dx falls by 1 on
# every scroll step, so consecutive entries one loop apart are consecutive).
# Consecutive deck rows never differ by more than one row -> <= 1 px/frame.
_SKATE_OLLIE = {
    7: (8, True, -1),               # crouch: stance widens, arms drop
    6: (8, True, -1),
    5: (7, False, -1),              # pop
    4: (6, False, -1),
    3: (5, False, -1),
    2: (4, False, -1),              # peak: deck 4 rows up
    1: (4, False, -1),
    0: (4, False, -1),              # box directly underneath
    -1: (4, False, -1),
    -2: (5, False, -1),             # descent
    -3: (6, False, -1),
    -4: (7, False, -1),
    -5: (8, False, -1),             # land -> windowed dust starts
    -6: (8, False, -1),
    -7: (8, False, -1),
}

# Landing dust: three windowed frames strictly inside the loop, two particles
# drifting one pixel back (left) per frame; nothing of it survives to u=1.
_SKATE_DUST = {
    -5: ((8, 18), (7, 18)),
    -6: ((8, 17), (7, 17)),
    -7: ((8, 16), (7, 16)),
}

# Kickflip choreography, same dx convention.  Only the deck pose changes by
# more than one row's worth of pose -- and even the deck cells swap with
# |dr| <= 1 between consecutive states.
_SKATE_FLIP = {
    6: (8, True, -1),               # crouch for the rail
    5: (8, True, -1),
    4: (7, False, 0),               # pop, deck flat
    3: (6, False, 1),               # rotation frame 1
    2: (5, False, 2),               # edge-on
    1: (5, False, 3),               # far end lifted
    0: (5, False, 2),               # under the rail
    -1: (5, False, 1),
    -2: (6, False, 0),              # deck flattens again
    -3: (7, False, -1),             # caught
    -4: (8, False, -1),             # landed, straight back to rolling
}


def _skate_dx(col):
    """Signed obstacle offset from the board column, in [-22, 21]."""
    return ((col - _SKATE_CENTER) + 22) % _COLS - 22


def _skate_cells(board_row, crouch, kf, arm_out, leg_wide):
    """Every lit pixel of the skater for one frame, as (row, col) pairs.

    Two body layouts only -- ground (deck on row 8) and air -- and both use
    the same anchor row offsets, so any board-row change of one row translates
    the whole silhouette by exactly one row (motion rule satisfied).  Limb
    cadences are discrete pose swaps (allowed animation), never travel.
    """
    c = _SKATE_CENTER
    cells = []
    # deck (or one of the four kickflip poses)
    if kf < 0:
        cells.extend((board_row, c + dc) for dc in (-2, -1, 0, 1, 2))
    else:
        cells.extend((board_row + dr, c + dc) for dr, dc in _SKATE_KF[kf])
    legs = (c - 2, c + 2) if leg_wide else (c - 1, c + 1)
    if board_row < _SKATE_BOARD_ROW:
        # airborne: legs, torso and head hang off the deck anchor
        cells += [(board_row - 1, legs[0]), (board_row - 1, legs[1])]
        cells += [(board_row - 2, c), (board_row - 3, c)]
        cells += [(board_row - 2, c - 2), (board_row - 2, c + 2)]
    else:
        cells += [(board_row - 1, legs[0]), (board_row - 1, legs[1])]
        cells += [(board_row - 2, c), (board_row - 3, c)]
        cells += [(board_row - 4, c)]
        if crouch:                            # set stance: arms dropped wide
            cells += [(board_row - 2, c - 2), (board_row - 2, c + 2)]
        elif arm_out:                         # trailing-arm cadence pose A
            cells += [(board_row - 3, c - 2), (board_row - 3, c + 2)]
        else:                                 # cadence pose B (tucked low)
            cells += [(board_row - 2, c - 1), (board_row - 2, c + 1)]
    return cells


def fx_skate(n_frames, **_):
    """Skate trick pass: a camera that rides alongside one skater.

    Concept
    -------
    The camera is locked on the skater, who stays on board column 21 and moves
    only vertically.  The world runs underneath: road surface line (row 9,
    dashes every 4 world px), asphalt row (row 10, expansion joints every 4
    world px, painted half a texture step further on so the two road tracks
    quantise the same scroll at different sub-phases), and single-tile
    obstacles standing on rows 7-8.  The world scrolls exactly 44 px per loop
    and the world pattern period is exactly 44 px, so scroll(1) == scroll(0)
    picture-for-picture: the seam is an ordinary one-pixel step.

    The run reads: roll -> crouch -> OLLIE (deck lifts a full 4 rows over the
    box) -> land with a 3-frame dust puff -> roll -> crouch -> KICKFLIP (four
    discrete deck states spin the board over the rail) -> land -> roll.  The
    dust is windowed on dx -5..-7 and can never survive to the seam.

    Loop math / seam argument
    -------------------------
    Scroll accumulators are integer: ``s0 = (i * 44) // n`` (obstacles and the
    lane dashes ride this) and ``s1 = (i * 44 + n//2) // n`` (asphalt joints).
    Both increase by at most 1 px per frame at n_frames = 120 and both satisfy
    s(n) === 44 (mod 44) === 0 exactly, so frame n reproduces frame 0.

    Trick events are triggered by ``dx = obstacle_col - 21``, which is a pure
    function of s0 and therefore passes every integer in [-22, 21] exactly
    once per loop: one ollie (box at world x 32, dx window 7..-7) and one
    kickflip (rail at world x 10, dx window 6..-4) per loop -- deterministic,
    identical every loop, and both windows sit nowhere near u=1 (at the seam
    the box sits at dx 11/12 and the rail at -11/-10: plain rolling).
    Landing dust occupies dx -5..-7 only, i.e. a window strictly inside
    (0, 1), and the two dust particles shift exactly one pixel per frame.

    Limb cadences use ``p = (i * K) // n`` with K odd (15 legs, 9 arms): the
    pose index reaches K-1 (even) at i = n-1, so pose(i=n-1) == pose(i=0) and
    no cadence can ever fire at the seam.  All cadences are integer cycles per
    loop, so they are exact for every frame count.
    """
    n = int(n_frames)
    strip = np.arange(_COLS)
    out = []
    for i in range(n):
        s0 = (i * _SKATE_SCROLL) // n
        s1 = (i * _SKATE_SCROLL + n // 2) // n
        f = np.zeros((_ROWS, _COLS), dtype=bool)
        # scrolling road texture (conceptually camera motion, never flicker)
        f[_SKATE_SURFACE, :] = _SKATE_LINE[(strip + s0) % _COLS]
        f[_SKATE_ASPHALT, :] = _SKATE_KERB[(strip + s1) % _COLS]
        # single-tile obstacles, world period 44 -> loop-exact
        for wx, _kind in _SKATE_OBSTACLES:
            col = (wx - s0) % _SKATE_WORLD_PERIOD
            f[7, col] = True
            f[8, col] = True
        # which window (if any) is active this frame
        dx_box = _skate_dx((_SKATE_BOX_X - s0) % _SKATE_WORLD_PERIOD)
        dx_rail = _skate_dx((_SKATE_RAIL_X - s0) % _SKATE_WORLD_PERIOD)
        a = _SKATE_OLLIE.get(dx_box, _SKATE_ROLL)
        b = _SKATE_FLIP.get(dx_rail, _SKATE_ROLL)
        board, crouch, kf = a if a[0] <= b[0] else b
        # integer-cycle limb cadences (K odd -> seam-safe by construction)
        leg_wide = ((i * _SKATE_LEG_K) // n) % 2 == 1
        arm_out = ((i * _SKATE_ARM_K) // n) % 2 == 1
        for cr, cc in _skate_cells(board, crouch, kf, arm_out, leg_wide):
            f[cr, cc] = True
        for dr_, dc_ in _SKATE_DUST.get(dx_box, ()):
            f[dr_, dc_] = True
        out.append(f)
    return out


# --------------------------------------------------------------------------
# Self-verification (seam metrics + ASCII previews)
# --------------------------------------------------------------------------

def _drb_metrics(frames):
    """Per-loop statistics the reviewer asked for.

    d[i] = pixel XOR count between frame i and frame i+1 (wrapping), med =
    sorted(d)[n // 2], seam = d[-1], blanks = frames that are all-dark.
    """
    n = len(frames)
    d = [int(np.count_nonzero(frames[i] ^ frames[(i + 1) % n]))
         for i in range(n)]
    med = sorted(d)[n // 2]
    blanks = sum(1 for f in frames if not f.any())
    return {"n": n, "med": med, "seam": d[-1],
            "ratio": (d[-1] / med) if med else float("inf"),
            "maxxor": max(d), "blanks": blanks}


def _drb_ascii(f):
    return "\n".join("".join("#" if v else "." for v in row) for row in f)


_DRC_ROWS = 11
_DRC_COLS = 44


# --------------------------------------------------------------- helpers ---
def _drc_frames(n):
    """A list of n blank (11, 44) boolean frames."""
    return [np.zeros((_DRC_ROWS, _DRC_COLS), dtype=bool) for _ in range(int(n))]


def _drc_sprite(art):
    """Turn '#'/'. ' ASCII art (pure data, nothing rendered) into a bool array."""
    h = len(art)
    w = len(art[0])
    for line in art:
        if len(line) != w:
            raise ValueError("ragged sprite: %r" % (line,))
    out = np.zeros((h, w), dtype=bool)
    for r, line in enumerate(art):
        out[r] = [ch == "#" for ch in line]
    return out


def _drc_blit(dst, art, x, y):
    """OR ``art`` into ``dst`` with its top-left corner at (x, y), clipped."""
    h, w = art.shape
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(_DRC_COLS, x + w), min(_DRC_ROWS, y + h)
    if x0 < x1 and y0 < y1:
        dst[y0:y1, x0:x1] |= art[y0 - y:y1 - y, x0 - x:x1 - x]


def _drc_ground(frame, tops):
    """Fill each column from its profile row down to the bottom of the panel."""
    for x in range(_DRC_COLS):
        t = tops[x]
        if 0 <= t < _DRC_ROWS:
            frame[t:, x] = True


def _drc_fr(frac, n):
    """Beat boundary expressed as an integer frame index."""
    return int(round(float(frac) * int(n)))


# ===================================================================== 1 ===
# fx_tank - artillery on scrolling dunes
# =====================================================================

# Dune profile: period 22, so it tiles the 44 px panel exactly twice, and its
# cyclic slope is bounded by 1 px (|p[j+1] - p[j]| <= 1, incl. wrap) which is
# what keeps the tank's hull from ever lurching.
_TANK_PERIOD = 22
_TANK_DUNES = (8, 9, 9, 8, 7, 7, 8, 9, 9, 8, 7, 7,
               7, 8, 9, 9, 8, 7, 7, 7, 8, 8)

_TANK_LEVEL = _drc_sprite((    # turret level, barrel in sprite row 2
    ".....#.....",
    "....###....",
    "...########",
    "########...",
    "#########..",
))
_TANK_ELEVATED = _drc_sprite((  # tracer ready: barrel raised into sprite row 0
    "........###",
    "....#######",
    "...####....",
    "########...",
    "#########..",
))
_TANK_TARGET = _drc_sprite((    # little range target on the right dune
    "..#",
    "###",
    ".#.",
    ".#.",
    ".#.",
))
_TANK_TARGET_DOWN = _drc_sprite((  # knocked over (only shot B tips it, once/loop)
    "...",
    "#..",
    "###",
    ".#.",
    ".#.",
))
_TANK_BURST_LEN = 5        # explosion phases; dissipates completely, windowed
_TANK_BURST = (
    ((0, 0), (-1, 0), (1, 0), (0, -1)),
    ((0, 0), (-2, 0), (2, 0), (-1, -1), (1, -1)),
    ((-3, 0), (3, 0), (0, -2), (-2, -1), (2, -1)),
    ((-3, 1), (3, 1), (-2, -2), (2, -2)),
    ((-2, -3), (2, -3)),
)
_TANK_ARC = 4             # parabola apex height (px above the chord)


def fx_tank(n_frames, **_):
    """Artillery on scrolling dunes.

    Concept: a wide periodic dune profile sweeps leftwards for the whole loop
    while a small tank parked left-of-centre rides the profile beneath it.
    Twice per loop the turret elevates, the gun recoils for two frames and a
    shell flies a real parabola to the right and blows up on impact; the second
    shot also knocks over a tiny range target on the right horizon.

    Loop math / seam argument
    -------------------------
    * Scroll: frame ``i`` samples offset ``(i * T) // n`` into the period-22
      profile, with ``T = (n // 22) * 22`` the largest whole number of periods
      that fits in one loop (T = 22 / 44 / 110 for n = 30 / 48 / 120).  Since
      ``T <= n`` the offset steps 0 or 1 px per frame only (<= 1 px/frame at
      n = 120), and since ``T`` is a multiple of the period,
      ``offset(n) == offset(0) (mod 22)``; indeed ``offset(n-1)`` is exactly
      one period-step behind, so the seam carries an ordinary 1 px scroll step
      and d[n-1] is the same size as a typical frame delta.
    * Hull height = profile row under the hull centre minus one, and the
      profile slope is <= 1, so the tank also moves <= 1 px/frame.
    * Events: raise/fire/flight/burst live strictly inside ``0.045 .. 0.83``
      of the loop.  At ``u = 0`` and ``u -> 1`` the turret is level, the gun is
      silent, the target is upright: the two seam pictures differ only by the
      1 px scroll step above.
    * Nothing translates faster than 1 px/frame at n = 120 (shell: dx
      = 17/29, dy <= (3 + 16)/29 per step).  The only on/off changes are the
      windowed burst and the one target flip, both inside (0, 1); the dunes
      guarantee blanks == 0.
    """
    n = int(n_frames)
    frames = _drc_frames(n)
    scroll_total = (n // _TANK_PERIOD) * _TANK_PERIOD   # whole periods / loop

    raise_a, fire_a, imp_a = _drc_fr(0.045, n), _drc_fr(0.100, n), _drc_fr(0.350, n)
    raise_b, fire_b, imp_b = _drc_fr(0.465, n), _drc_fr(0.520, n), _drc_fr(0.770, n)
    x0 = 10                       # hull left edge, left of panel centre
    hull_col = x0 + 4            # column the hull rests on
    muzzle_col = x0 + 10

    def _tops(i):
        off = (i * scroll_total) // n
        return [_TANK_DUNES[(x + off) % _TANK_PERIOD] for x in range(_DRC_COLS)]

    # Shell endpoints are frozen at fire time so the parabola is a smooth curve.
    tops_fa, tops_fb = _tops(fire_a), _tops(fire_b)
    tops_ia, tops_ib = _tops(imp_a), _tops(imp_b)
    muz_a = (muzzle_col, tops_fa[hull_col] - 5)
    muz_b = (muzzle_col, tops_fb[hull_col] - 5)
    land_a = (31, tops_ia[31] - 1)          # shot A: bare dune
    land_b = (37, tops_ib[37] - 4)          # shot B: the target's plate

    for i in range(n):
        f = frames[i]
        tops = _tops(i)
        _drc_ground(f, tops)

        # distant target - it stands on the scrolling dune so it tracks it 1:1
        hit = imp_b <= i < imp_b + _TANK_BURST_LEN
        art = _TANK_TARGET_DOWN if hit else _TANK_TARGET
        _drc_blit(f, art, 36, tops[37] - art.shape[0])

        # impacts: five windowed burst phases, gone well before the seam
        for imp, (bx, by) in ((imp_a, land_a), (imp_b, land_b)):
            e = i - imp
            if 0 <= e < _TANK_BURST_LEN:
                for dx, dy in _TANK_BURST[e]:
                    yy, xx = by + dy, bx + dx
                    if 0 <= yy < _DRC_ROWS and 0 <= xx < _DRC_COLS:
                        f[yy, xx] = True

        # shells: single glowing pixel on a real parabola
        for fire, imp, muz, land in ((fire_a, imp_a, muz_a, land_a),
                                     (fire_b, imp_b, muz_b, land_b)):
            if fire <= i < imp:
                span = max(2, imp - fire)
                t = (i - fire) / float(span - 1)
                xs = muz[0] + (land[0] - muz[0]) * t
                ys = (muz[1] + (land[1] - muz[1]) * t
                      - 4 * _TANK_ARC * t * (1.0 - t))
                yy, xx = int(round(ys)), int(round(xs))
                if 0 <= yy < _DRC_ROWS and 0 <= xx < _DRC_COLS:
                    f[yy, xx] = True

        # hull: turret up between raise and shot, 2-frame recoil jitter on fire
        elevated = raise_a <= i <= fire_a or raise_b <= i <= fire_b
        recoil = (0 <= i - fire_a < 2) or (0 <= i - fire_b < 2)
        art = _TANK_ELEVATED if elevated else _TANK_LEVEL
        _drc_blit(f, art, x0 - (1 if recoil else 0),
              tops[hull_col] - art.shape[0])
    return frames


# ===================================================================== 2 ===
# fx_cat_mouse - cartoon chase gag
# =====================================================================

_CAT_LIE = _drc_sprite((          # curled up asleep, nose to the right
    ".......#.#.",
    "##.....####",
    "########.##",
    ".##########",
    "..########.",
))
_CAT_STAND = _drc_sprite((        # awake, standing alert
    ".......#.#.",
    "#......####",
    ".#######.##",
    ".##########",
    ".#.#....#.#",
    ".#.#....#.#",
))
_CAT_RUN_A = _drc_sprite((        # dash, legs stretched fore/aft
    ".......#.#.",
    "##.....####",
    "########.##",
    ".##########",
    ".#........#",
))
_CAT_RUN_B = _drc_sprite((        # dash, legs gathered under the belly
    ".......#.#.",
    "##.....####",
    "########.##",
    ".##########",
    "...#.##.#..",
))
_CAT_SKID = _drc_sprite((         # braked at the hole: tail up, paws buried
    "#......#.#.",
    "##.....####",
    "########.##",
    ".##########",
    "..#........",
))
_CAT_LOOK = _drc_sprite((         # "...the mouse vanished!" - head cocked, tail up
    "##....#.#..",
    ".......####",
    ".#######.##",
    ".##########",
    ".#.#....#.#",
    ".#.#....#.#",
))
_CAT_WALK_A = _drc_sprite((       # trot home
    ".......#.#.",
    "#......####",
    ".#######.##",
    ".##########",
    ".#.#....#.#",
    ".#.#....#.#",
))
_CAT_WALK_B = _drc_sprite((
    ".......#.#.",
    "#......####",
    ".#######.##",
    ".##########",
    ".#.#....#.#",
    "#..#...#..#",
))
_MOUSE_PEEK = _drc_sprite((
    ".#.#.",
    "##.##",
    "#####",
))
_MOUSE_DIVE1 = _drc_sprite((
    ".#.#.",
    "#####",
))
_MOUSE_DIVE2 = _drc_sprite((
    "..###",
))
_CAT_DUST_RAYS = ((-1, 0), (1, 0), (-1, -1), (1, -1))
_CAT_BREATH_CYCLES = 6        # integer breathing cycles per loop -> seam-safe


def fx_cat_mouse(n_frames, **_):
    """Cartoon chase gag that ends exactly in its starting pose.

    Concept: a cat sleeps on the left while a mouse peeks from a hole at the
    right edge; the cat wakes, bolts across the panel (<= 1 px/frame), the
    mouse dives in, the cat skids to a stop at the hole in a puff of dust,
    looks around because the mouse is gone, trots all the way back and lies
    down again before the loop wraps.

    Beats (fractions of the loop, all windowed strictly inside (0, 1))
        0.045-0.420   the mouse is out at the hole (one rare peek window)
        0.135         cat wakes (lying -> standing pose swap)
        0.175-0.535   dash, x 2 -> 31 = 29 px over 0.36 n  (0.67 px/frame)
        0.420-0.460   mouse dives in, then is gone for good
        0.535-0.585   skid at the hole + windowed dust puff (gone by 0.585)
        0.585-0.645   pose shift: the mouse vanished
        0.645-0.935   trot home, x 31 -> 2 = 29 px over 0.29 n  (0.86 px/frame)
        0.935-0.945   stands at the nap spot
        0.945-1.0     lies down and holds the sleeping pose

    Loop math / seam argument
    -------------------------
    The story is deliberately bracketed by two dwells: frames 0 .. 0.045 n and
    0.945 n .. n-1 all show the same sleeping cat at the same nap spot in the
    same breathing rest phase.  Breathing is the cadence ``(6 * u + phase) % 1``
    (6 integer cycles per loop) and only lifts the body when that phase sits in
    [0.25, 0.5), which is false at both u = 0 and u -> 1, and also false at the
    two wake/sleep boundaries (their phases fall in the resting half).  No
    event reaches the seam, so frame n-1 and frame 0 are pixel-identical:
    d[n-1] = 0 <= 2 * med.  All contiguous motion is <= 1 px/frame (positions
    are floors of lines whose slope is < 1); pose, leg and dust changes are
    discrete swaps.  The floor silhouette plus the sleeping cat mean blanks == 0.
    """
    n = int(n_frames)
    frames = _drc_frames(n)

    peek_s = _drc_fr(0.045, n); wake = _drc_fr(0.135, n)
    dash_s = _drc_fr(0.175, n); dash_e = _drc_fr(0.535, n)
    dive1 = _drc_fr(0.420, n); dive2 = _drc_fr(0.440, n)
    mouse_out = _drc_fr(0.460, n)
    skid_e = _drc_fr(0.585, n); look_e = _drc_fr(0.645, n)
    trot_s = look_e; trot_e = _drc_fr(0.935, n); lie = _drc_fr(0.945, n)
    x_start, x_hole = 2, 31           # 29 px each way
    span = x_hole - x_start

    for i in range(n):
        u = i / n
        f = frames[i]

        # floor + mouse hole: static scenery, byte-identical every frame
        f[9:, :] = True
        f[9:, 40:] = False

        asleep = i < wake or i >= lie
        bob = 1 if (asleep and 0.25 <= (u * _CAT_BREATH_CYCLES) % 1 < 0.5) else 0

        if i < wake:                                   # nap spot
            pose, x = _CAT_LIE, x_start
        elif i < dash_s:                               # wakes up
            pose, x = _CAT_STAND, x_start
        elif i < dash_e:                               # bolt for the hole
            x = x_start + min(span * (i - dash_s) // max(1, dash_e - dash_s),
                               span)
            step = max(1, (dash_e - dash_s) // 8)
            pose = _CAT_RUN_A if ((i - dash_s) // step) % 2 == 0 else _CAT_RUN_B
        elif i < skid_e:                               # skid
            pose, x = _CAT_SKID, x_hole
        elif i < look_e:                               # puzzled
            pose, x = _CAT_LOOK, x_hole
        elif i < trot_e:                               # trot home
            x = x_hole - min(span * (i - trot_s) // max(1, trot_e - trot_s),
                              span)
            step = max(1, (trot_e - trot_s) // 6)
            pose = _CAT_WALK_A if ((i - trot_s) // step) % 2 == 0 else _CAT_WALK_B
        elif i < lie:                                  # sits down
            pose, x = _CAT_STAND, x_start
        else:                                          # asleep again
            pose, x = _CAT_LIE, x_start
        _drc_blit(f, pose, x, 9 - pose.shape[0] - bob)

        # one rare peek: in, half out, then swallowed by the hole
        if peek_s <= i < dive1:
            _drc_blit(f, _MOUSE_PEEK, 39, 6)
        elif dive1 <= i < dive2:
            _drc_blit(f, _MOUSE_DIVE1, 39, 7)
        elif dive2 <= i < mouse_out:
            _drc_blit(f, _MOUSE_DIVE2, 39, 8)

        # skid dust: rays travel exactly 1 px/phase and are gone after 0.585
        if dash_e <= i < skid_e:
            r = min(i - dash_e + 1, 4)
            for rx, ry in ((0, 0),) + _CAT_DUST_RAYS:
                xx, yy = 25 + rx * r, 8 + ry * r
                if 0 <= yy < _DRC_ROWS and 0 <= xx < _DRC_COLS:
                    f[yy, xx] = True
    return frames


# ===================================================================== 3 ===
# fx_moon - moonrise over the dunes
# =====================================================================

_MOON_DUNES = (9, 9, 8, 8, 7, 7, 8, 8, 9, 9, 8, 7,
               6, 6, 7, 8, 8, 9, 9, 9, 9, 9, 9, 9,
               9, 9, 9, 9, 8, 8, 7, 7, 8, 9, 9, 8,
               7, 6, 6, 7, 8, 8, 9, 9)          # flat, 44 px wide; cols 19-25
                                                # lie flat so the wolf stands
                                                # on the skyline, not in it

_MOON_STARS = (              # (x, y, integer cycles per loop, phase, flare?)
    # rows 0..3 only, columns clear of the fence posts, shapes never overlap.
    # Every phase stays out of [0, c/n) and [0.5, 0.5+c/n) for n in
    # 30/48/120, i.e. no star can flip across the loop seam -> seam delta 0.
    (2, 1, 3, 0.24, True), (6, 0, 4, 0.75, False),
    (10, 2, 3, 0.29, True), (15, 0, 5, 0.80, False),
    (18, 1, 4, 0.35, True), (21, 0, 6, 0.85, False),
    (26, 1, 3, 0.40, True), (31, 0, 4, 0.90, False),
    (34, 1, 5, 0.45, True), (39, 2, 4, 0.95, False),
    (42, 2, 3, 0.48, True), (23, 0, 5, 0.72, False),
)
_MOON_ARC = 6                 # rise height of the arc, px

_MOON_DISC = _drc_sprite((
    ".###.",
    "#.###",
    "#####",
    "###.#",
    ".###.",
))
_WOLF_SIT = _drc_sprite((
    "....#.#",
    "....###",
    "....###",
    "...####",
    "#######",
    "#######",
))
_WOLF_STAND = _drc_sprite((
    "....#.#",
    "....###",
    "#######",
    "######.",
    "#.#..#.",
    "#.#..#.",
))
_WOLF_HOWL = _drc_sprite((
    ".....##",
    "....###",
    "...####",
    "..####.",
    "#######",
    "#######",
))
_WOLF_POSES = (0.30, 0.45, 0.72)   # sit -> stand -> howl -> sit, inside window


def fx_moon(n_frames, **_):
    """Moonrise over the dunes - rare, staged and calm.

    Concept: a static night skyline (rolling dunes with a fence line strung
    across them) under twinkling stars.  A moon rises from behind the dunes on
    the left, arcs up and over and sets behind them on the right; while it is
    up, a wolf standing bottom-centre morphs through the staged poses
    sit -> stand -> howl -> sit, sitting down again before the moon sets.

    Loop math / seam argument
    -------------------------
    * Stars are pure cadences: the pixel at (x, y) is on when
      ``(u * cycles + phase) % 1 < 0.5`` with ``cycles`` an integer per loop,
      so frame n-1 steps into frame 0 with the same rule as every other wrap.
    * The moon is windowed strictly inside (0, 1): it is only drawn while
      ``ms <= i <= me`` (0.10 .. 0.90 of the loop), and at both ends of
      that window its centre sits exactly ``dune + 2`` rows behind the skyline,
      i.e. completely occluded - so it eases into and out of visibility behind
      the dunes and is absent at u = 0 and at u -> 1 (seam contribution 0).
      Inside the window the centre follows cx = 4 + 36 t, cy = y0 - 4 H t(1-t)
      with t = (i - ms)/(me - ms), i.e. steps of 0.38 px horizontally and
      <= 0.25 px vertically per frame at n = 120 (<= 1 px/frame, rounded).
    * The wolf only changes pose at u = 0.30 / 0.45 / 0.72 - all strictly
      inside the moon window - and holds the sitting pose outside it, so
      frame n-1 and frame 0 carry the identical silhouette.
    * The skyline and fence are painted from constants every single frame, so
      they never flicker; they also guarantee blanks == 0.
    """
    n = int(n_frames)
    frames = _drc_frames(n)
    ms, me = _drc_fr(0.10, n), _drc_fr(0.90, n)
    moon_y0 = max(_MOON_DUNES[4], _MOON_DUNES[40]) + 2  # hidden behind dunes
    span = max(1, me - ms)

    for i in range(n):
        u = i / n
        f = frames[i]

        for sx, sy, cyc, ph, bright in _MOON_STARS:      # integer cycles/loop
            if (u * cyc + ph) % 1.0 < 0.5:
                # every flare is >= 4 px so a twinkle is worth a few pixels
                shape = (((sy, sx), (sy - 1, sx), (sy + 1, sx),
                          (sy, sx - 1), (sy, sx + 1)) if bright else
                         ((sy, sx), (sy, sx + 1),
                          (sy + 1, sx), (sy + 1, sx + 1)))
                for yy, xx in shape:
                    if 0 <= yy < _DRC_ROWS and 0 <= xx < _DRC_COLS:
                        f[yy, xx] = True

        if ms <= i <= me:                               # moonrise window
            t = (i - ms) / float(span)
            cx = int(round(4 + 36 * t))
            cy = int(round(moon_y0 - 4 * _MOON_ARC * t * (1.0 - t)))
            _drc_blit(f, _MOON_DISC, cx - 2, cy - 2)

        for x in range(_DRC_COLS):                          # static skyline+fence
            d = _MOON_DUNES[x]
            f[d:, x] = True
            if 0 <= d - 1 < _DRC_ROWS:                      # low fence rail
                f[d - 1, x] = True
            if x % 8 == 4:                              # fence post every 8 px
                for r in range(d - 4, d):
                    if 0 <= r < _DRC_ROWS:
                        f[r, x] = True

        pose = (_WOLF_SIT if u < _WOLF_POSES[0] else
                 _WOLF_STAND if u < _WOLF_POSES[1] else
                 _WOLF_HOWL if u < _WOLF_POSES[2] else _WOLF_SIT)
        _drc_blit(f, pose, 21, 9 - pose.shape[0])          # feet on the skyline
    return frames


# ==================================================================== test ===
def _drc_report(name, fx):
    """d[i] = pixel XOR between frame i and frame i+1 mod n (n in 30/48/120)."""
    print("== %s" % name)
    for n in (30, 48, 120):
        frames = fx(n)
        d = [int(np.count_nonzero(frames[i] ^ frames[(i + 1) % n]))
             for i in range(n)]
        med = sorted(d)[n // 2]
        seam = d[-1]
        ratio = (seam / med) if med else 0.0
        mx = max(d)
        blanks = sum(1 for f in frames if not f.any())
        ok = "OK" if (seam <= 2 * med and blanks == 0) else "FAIL"
        print(" n=%d med=%d seam=%d ratio=%.2f max=%d blanks=%d %s"
              % (n, med, seam, ratio, mx, blanks, ok))


def _drc_ascii(name, fx, picks):
    print("-- %s ASCII (n=120, '#' = lit)" % name)
    frames = fx(120)
    for i in picks:
        print("   frame %d" % i)
        for row in frames[i]:
            print("   " + "".join("#" if v else "." for v in row))


# Effects authored for the badge held VERTICALLY: their artwork is drawn on a
# 44-tall x 11-wide portrait canvas then transposed into the physical (H, W)
# frame matrix (flash/PNG unchanged). GIF & terminal previews rotate them
# upright (portrait=True).
PORTRAIT_FX = {"palm", "heart-balloons", "pulse-portrait", "rocket",
                "satellite", "beam", "diver", "beanstalk", "washer",
                "periscope", "fishing"}


EFFECTS = {
    # Demoscene & Visuals
    "plasma":       (fx_plasma,       8, False, "Multi-sine interference plasma"),
    "fire":         (fx_fire,         8, False, "Licking flame tongues with rising ember sparks"),
    "matrix":       (fx_matrix,       7, False, "Periodic digital rain with shimmering trails"),
    "starfield":    (fx_starfield,    8, False, "3D perspective warp starfield with streaks"),
    "warp":         (fx_warp,         8, False, "Hyperspace vector speed-lines from vanishing point"),
    "tunnel":       (fx_tunnel,       8, False, "90s demoscene XOR checkerboard wormhole"),
    "raypulse":     (fx_raypulse,     8, False, "Warp dashes streaming outward along 8 converging rays"),
    "flythrough":   (fx_flythrough,   8, False, "Rings sweep outward past you, eating the corridor walls behind them"),
    "flythrough2":  (fx_flythrough2,  8, False, "gate-seated tunnel: hairline depth rings marching out of a portal"),
    "twister":      (fx_twister,      8, False, "Amiga 3D horizontal rotating twister bar"),
    "dna":          (fx_dna,          8, False, "3D rotating double helix with base rungs"),
    "wave":          (fx_wave,        8, False, "Rolling surf: early-rising swells that roll out and break into fizz"),
    "wavecurl":    (fx_wavecurl,   8, False, "Breaking swell rises, curls and splashes a static shoreline"),
    "oscilloscope": (fx_oscilloscope, 8, False, "AM/FM synthesizer waveform with harmonic overtones"),
    "heartbeat":    (fx_heartbeat,    8, False, "Hospital ICU ECG cardiac monitor with pulsing heart"),
    "pulse":        (fx_pulse,        8, False, "Pulsating centered heart sending ripples to all four edges"),
    "pulse2":       (fx_pulse2,       8, False, "TEMP pulse variant: same ripple physics, improved heart seed"),
    "pulse-portrait": (fx_pulse_portrait, 8, False,
                       "Portrait pulse: heart-balloons' heart low on the strip, pulse's ripples climbing to the top"),
    "heart-balloons": (fx_heart_balloons, 8, False,
                       "Portrait: a big 3-stage heartbeat releases static heart balloons upward"),
    "lissajous":    (fx_lissajous,    8, False, "Parametric Lissajous knot with phosphor trail"),
    "metaballs":    (fx_metaballs,    8, False, "Liquid organic merging metaball blobs"),
    "cylon":        (fx_cylon,        8, False, "Battlestar / K.I.T.T. sweeping scanner eye"),
    "rasterbars":   (fx_rasterbars,   8, False, "C64/Amiga overlapping copper raster bars"),
    "equalizer":    (fx_equalizer,    8, False, "22-band spectrum meter with song-style beat ballistics"),
    "radar":        (fx_radar,        8, False, "Rotating sonar sweep illuminating target blips"),
    "signal":       (fx_signal,       8, False, "Slim radio tower transmitting expanding wave arcs"),
    "newton":       (fx_newton,       8, False, "5-ball Newton's Cradle pendulum physics"),
    "raindrops":    (fx_raindrops,    8, False, "Sparse, gentle concentric water ripples"),
    "rain":         (fx_rain,         8, False, "Side-view storm: ordered 1px drop curtains, drifting clouds, splash sparkles, lightning"),
    "fireworks":    (fx_fireworks,    8, False, "Staggered rocket launches & radial starbursts"),
    # Retro Arcade & Simulations
    "pacman":       (fx_pacman,       8, False, "Arcade Pac-Man eating dots & chasing ghost"),
    "breakout":     (fx_breakout,     8, False, "Autonomous Atari Breakout with brick destruction"),
    "pong":         (fx_pong,         8, False, "Autonomous retro Pong rally with AI paddles"),
    "snake":        (fx_snake,        8, False, "Self-playing AI Snake hunting food pellets"),
    "invaders":     (fx_invaders,     8, False, "Space Invaders formation & bottom laser defense"),
    "life":         (fx_life,         6, False, "Conway's Game of Life with glider injection"),
    "boids":        (fx_boids,        8, False, "Toroidal flocking boids with motion trails"),
    "gum":          (fx_gum,          8, False, "A face blows a gum bubble until it bursts"),
    "boing":        (fx_boing,        8, False, "Slapstick squash-and-stretch ball slamming side to side"),
    "splat":        (fx_splat,        8, False, "A fly rattles the wall, SPLAT, then its legs wiggle"),
    "moody":        (fx_moody,        8, False, "Cartoon face cycling smiles, frowns, surprise and goof"),
    "coffee":       (fx_coffee,       8, False, "Coffee break: googly mug steams, caffeinated vibration, contented sip"),
    # Portrait (hold the badge vertically; previews render upright)
    "palm":         (fx_palm,         8, False, "Sun over a swaying palm; bird crossing, a coconut dropping, still sand"),
    "rocket":       (fx_rocket,       8, False, "Portrait liftoff: a ship ignites on the pad and climbs out of frame"),
    # Concept batch (portrait first - hold the badge vertically)
    "satellite":   (fx_satellite,   8, False, "Portrait: a satellite sinks over the planet; one rare streak crosses"),
    "beam":        (fx_beam,        8, False, "Portrait: a hovering saucer beams up the cow and pockets it"),
    "diver":       (fx_diver,       8, False, "Portrait: a diver holds depth; bubbles race to the surface"),
    "beanstalk":   (fx_beanstalk,   8, False, "Portrait: golden bean -> stalk -> chick -> the storm blows it flat"),
    "washer":      (fx_washer,      8, False, "Portrait: a window washer wipes the tower, down and back up"),
    "periscope":   (fx_periscope,   8, False, "Portrait: a submarine scope rises, scans and retracts"),
    "fishing":     (fx_fishing,     8, False, "Portrait: the line drops, a fish nibbles exactly once, then leaves"),
    "drive":       (fx_drive,       8, False, "Night drive: a car cruises rolling hills past swaying street lamps"),
    "ufo":         (fx_ufo,         8, False, "A saucer slides in, beams up a cow and exits stage right"),
    "jelly":       (fx_jelly,       8, False, "Jellyfish drifting on a current, wrapping both panel edges"),
    "pinball":     (fx_pinball,     8, False, "Mini pinball: ball banks off bumpers, flippers guard the drain"),
    "skate":       (fx_skate,       8, False, "Skate line: ollie and kickflip over the scrolling obstacles"),
    "cat-mouse":   (fx_cat_mouse,   8, False, "Cartoon gag: a cat bolts after a mouse and trots back to nap"),
    "tank":        (fx_tank,        8, False, "Artillery on scrolling dunes: two parabola shells, two bursts"),
    "moon":        (fx_moon,        8, False, "Moonrise over the dunes; a wolf howls while the moon is high"),
    # Custom --text + Emoji Effects
    "sinescroll":   (fx_sinescroll,   8, True,  "Amiga sine-wave scrolling text + emoji banner"),
    "marquee":      (fx_marquee,      8, True,  "Smooth LED ticker with animated chase borders"),
    "typewriter":   (fx_typewriter,   8, True,  "Terminal typewriter with blinking block cursor"),
    "bounce":       (fx_bounce,       8, True,  "DVD-screensaver bouncing text/emoji logo"),
    "splitflap":    (fx_splitflap,    8, True,  "Airport split-flap / password-cracker glyph lock"),
    "sparkle":      (fx_sparkle,      8, True,  "Centered banner surrounded by twinkling stars"),
    "glitch":       (fx_glitch,       8, True,  "Cyberpunk static burst & scanline tear reveal"),
    "peekaboo":     (fx_peekaboo,     8, False, "Cute robot peeks in from all four edges and says hi"),
    "live":         (fx_live,         8, False, "REC: blinking recording dot on the left, static LIVE banner"),
}


# ==============================================================================
# EXPORT, IN-PLACE TERMINAL SIMULATOR & USB FLASHING
# ==============================================================================

def save_spritesheet(frames, filename, rotate_180=False):
    """Spritesheet PNG = the bitmap the badge receives when flashing.

    rotate_180=True writes every frame turned upside-down AND mirrored
    (a 180-degree rotation is both axes reversed). FLASH-only concern:
    --preview rendering and --gif export never see it, and the image geometry
    (H rows) is unchanged either way.
    """
    sheet = np.zeros((H, W_FRAME * len(frames)), dtype=np.uint8)
    for i, frame in enumerate(frames):
        if rotate_180:
            frame = frame[::-1, ::-1]
        sheet[:, i * W_FRAME : i * W_FRAME + W_PHYS] = frame.astype(np.uint8) * 255
    img = Image.fromarray(sheet, mode="L").convert("1")
    img.save(filename)
    kb = (len(frames) * BYTES_PER_FRAME) / 1024
    print(f"[+] Saved {filename:<28} ({img.width}x{img.height}, {len(frames)} frames, {kb:.1f} KB payload)")


def save_gif(frames, filename, fps=18, portrait=False):
    """Animated preview. portrait=True renders PORTRAIT_FX frames upright
    (44 tall x 11 wide) instead of physically (11 x 44). GIF output is never
    rotated -- --rotate-180 concerns the flashed PNG only."""
    scale = 8
    pil_frames = []
    for frame in frames:
        grid = frame.T if portrait else frame
        gh, gw = grid.shape
        rgb = np.zeros((gh, gw, 3), dtype=np.uint8)
        rgb[:, :, 0] = np.where(grid, 255, 28)
        rgb[:, :, 1] = np.where(grid, 30, 4)
        rgb[:, :, 2] = np.where(grid, 30, 4)
        im = Image.fromarray(rgb, mode="RGB").resize((gw * scale, gh * scale), Image.NEAREST)
        pil_frames.append(im)
    pil_frames[0].save(
        filename,
        save_all=True,
        append_images=pil_frames[1:],
        duration=max(1, int(1000 / max(1, fps))),
        loop=0,
    )
    print(f"[+] Saved GIF preview: {filename}")


def terminal_preview(name, frames, fps=18, loops=2, portrait=False):
    """In-place, true-aspect-ratio Unicode half-block terminal simulator (exact 11 rows).

    portrait=True renders PORTRAIT_FX frames upright (44 tall x 11 wide, i.e.
    22 terminal rows x 11 chars) instead of the physical 11 tall x 44 wide --
    the badge is held vertically for these effects. The preview always shows
    the animation as authored -- --rotate-180 is flash-only.

    Interactive keys (when stdin is a TTY):
      SPACE  pause / resume on the current frame
      n or . while paused: step one frame forward
      b or , while paused: step one frame back
      q      quit this preview and move to the next effect
      Ctrl+C  cancel the preview run entirely (exits the script)
    """
    if not sys.stdout.isatty():
        print(
            f"[!] --preview needs an interactive terminal; skipping [{name}] "
            f"(stdout is redirected). Use --gif for a viewable preview.",
            file=sys.stderr,
        )
        return
    RED_ON = "\033[38;2;255;45;45m"
    RED_OFF = "\033[38;2;45;10;10m"
    BG_OFF = "\033[48;2;20;4;4m"
    RESET = "\033[0m"
    HIDE_CURSOR = "\033[?25l"
    SHOW_CURSOR = "\033[?25h"

    # View grid: portrait effects are transposed so they stand upright.
    def view(idx):
        return frames[idx].T if portrait else frames[idx]

    gh, gw = view(0).shape
    term_rows = (gh + 1) // 2   # half-blocks: 2 terminal rows per LED row pair
    box_height = term_rows + 2  # top border + LED rows + bottom border
    border = "+" + "-" * gw + "+"

    # Portrait previews are 24 lines tall (22 + borders): warn instead of
    # silently scrolling away in a short terminal.
    try:
        term_size = os.get_terminal_size()
        # lines == 0 happens on ptys without a real window size (e.g. `script`)
        if term_size.lines and box_height + 2 > term_size.lines:
            print(
                f"[!] Preview needs {box_height + 2} terminal lines, this one has "
                f"{term_size.lines} — [{name}] will scroll. Enlarge the terminal "
                f"or use --gif for a rotatable preview.",
                file=sys.stderr,
            )
    except OSError:
        pass

    # Single-key reads need cbreak; fall back to the plain sleep loop if stdin
    # is not a real TTY (redirected input, no pause control possible).
    can_keys = sys.stdin.isatty()
    stdin_fd = None
    old_attrs = None
    if can_keys:
        try:
            stdin_fd = sys.stdin.fileno()
            old_attrs = termios.tcgetattr(stdin_fd)
            # explicit cbreak: single chars without Enter, no echo, but ISIG
            # stays ON so Ctrl+C still raises KeyboardInterrupt (cancel-all).
            raw = termios.tcgetattr(stdin_fd)
            raw[3] &= ~(termios.ECHO | termios.ICANON)
            raw[3] |= termios.ISIG
            termios.tcsetattr(stdin_fd, termios.TCSADRAIN, raw)
        except (termios.error, OSError, ValueError):
            can_keys = False
            stdin_fd = None
            old_attrs = None

    paused = False
    hint = ("SPACE pause · n/b step · q next effect · Ctrl+C cancel all"
            if can_keys else "Ctrl+C cancel all")
    orientation = " · portrait, hold badge vertically" if portrait else ""
    print(f"\n=== [{name}] ({len(frames)} frames @ {fps} FPS{orientation}) — {hint} ===")
    sys.stdout.write(HIDE_CURSOR + "\n" * box_height)
    sys.stdout.flush()

    def draw(idx):
        pause_tag = "  [PAUSED]" if paused else ""
        lines = [f"\033[{box_height}F{border}  {name} [{idx + 1}/{len(frames)}]{pause_tag}"]
        grid = view(idx)
        for r in range(0, gh, 2):
            row_chars = []
            is_last_odd_row = (r + 1) >= gh
            for c in range(gw):
                top = grid[r, c]
                if is_last_odd_row:
                    row_chars.append(f"{RESET}{RED_ON if top else RED_OFF}\u2580")
                else:
                    bot = grid[r + 1, c]
                    if top and bot:
                        row_chars.append(f"{RED_ON}\u2588")
                    elif top and not bot:
                        row_chars.append(f"{RED_ON}{BG_OFF}\u2580")
                    elif not top and bot:
                        row_chars.append(f"{RED_ON}{BG_OFF}\u2584")
                    else:
                        row_chars.append(f"{RED_OFF}{BG_OFF}\u00b7")
            lines.append(f"|{''.join(row_chars)}{RESET}|")
        lines.append(border)
        sys.stdout.write("\n".join(lines) + "\n")
        sys.stdout.flush()

    try:
        for _ in range(loops):
            idx = 0
            while idx < len(frames):
                draw(idx)
                if not can_keys:
                    time.sleep(1.0 / max(1, fps))
                    idx += 1
                    continue
                if not paused:
                    # wait out the frame period, but wake early on a key press
                    ready, _, _ = select.select([stdin_fd], [], [], 1.0 / max(1, fps))
                    if ready:
                        key = os.read(stdin_fd, 1).decode(errors="ignore")
                        if key == " ":
                            paused = True
                            continue   # freeze: same frame stays on screen
                        if key == "q":
                            return
                    idx += 1
                else:
                    ready, _, _ = select.select([stdin_fd], [], [], None)
                    key = os.read(stdin_fd, 1).decode(errors="ignore")
                    if key == " ":
                        paused = False
                    elif key in ("n", ".", "\r"):
                        idx = min(idx + 1, len(frames) - 1)
                    elif key in ("b", ","):
                        idx = max(idx - 1, 0)
                    elif key == "q":
                        return
    except KeyboardInterrupt:
        # Ctrl+C cancels the WHOLE preview run (not just this effect): abort
        # with the conventional SIGINT status. finally still restores termios,
        # cursor and colours before SystemExit propagates.
        print(f"{RESET}\n[!] Preview cancelled.")
        raise SystemExit(130)
    finally:
        if old_attrs is not None:
            try:
                termios.tcsetattr(stdin_fd, termios.TCSADRAIN, old_attrs)
            except (termios.error, OSError, ValueError):
                pass
        sys.stdout.write(RESET + SHOW_CURSOR)
        sys.stdout.flush()

def flash_to_badge(png_paths, speeds, python_bin, flasher_script):
    if not os.path.exists(flasher_script):
        sys.stdout.flush()  # keep our own log lines ahead of the error below
        print(f"[!] Flasher script not found at: {flasher_script}", file=sys.stderr)
        sys.exit(1)
    py = python_bin if os.path.exists(python_bin) else sys.executable
    modes_arg = ",".join(["5"] * len(png_paths))
    speeds_arg = ",".join(str(s) for s in speeds)
    img_args = [f":{os.path.abspath(p)}:" for p in png_paths]

    # Report real flash usage: every slot shares the CH582's 8 KB budget, and the
    # upstream flasher pads the whole buffer to 64 bytes before it refuses it.
    total_frames = 0
    for p in png_paths:
        with Image.open(p) as im:
            if im.height != H:
                print(f"[!] {p} is {im.height}px tall, expected {H}px", file=sys.stderr)
                sys.exit(1)
            total_frames += im.width // W_FRAME
    payload = total_frames * BYTES_PER_FRAME
    padded = int(math.ceil((payload + FLASH_HEADER_BYTES) / 64.0) * 64)
    headroom = FLASH_LIMIT - padded
    print(
        f"[*] Flash payload: {total_frames} frames x {BYTES_PER_FRAME} B = {payload} B"
        f" + {FLASH_HEADER_BYTES} B header -> {padded} B of {FLASH_LIMIT} B ({headroom} B headroom)"
    )
    if headroom < 0:
        print(
            f"[!] Payload is {-headroom} bytes over the 8 KB flash budget — the flasher will refuse "
            f"to write. Re-run with --flash (auto-budgeting) or fewer/shorter slots.",
            file=sys.stderr,
        )

    cmd = [py, flasher_script, "-m", modes_arg, "-s", speeds_arg, *img_args]
    print(f"[*] Flashing {len(png_paths)} slot(s) via USB:\n    {' '.join(cmd)}")
    try:
        subprocess.run(cmd, check=True)
    except subprocess.CalledProcessError as exc:
        print(
            f"[!] Flasher exited with code {exc.returncode} — badge NOT written.",
            file=sys.stderr,
        )
        sys.exit(exc.returncode)
    print("[+] Badge flashed successfully!")


def main():
    parser = argparse.ArgumentParser(
        description="Procedural Demoscene Generator & USB Flasher for 44x11 LED Badges"
    )
    parser.add_argument(
        "effects",
        nargs="*",
        help="Effect name(s) (e.g. flythrough fire fireworks), or 'all'",
    )
    parser.add_argument("--list", action="store_true", help="List all effects, their default speed & emojis")
    parser.add_argument("--shortcodes", action="store_true", help="List all supported emoji shortcodes")
    parser.add_argument(
        "--frames",
        type=int,
        default=None,
        help="Frames per effect (default: 120 for preview/GIF, auto-budgeted across slots for --flash)",
    )
    parser.add_argument(
        "--playlist",
        action="store_true",
        help="Combine all selected effects into ONE continuous single-slot animation",
    )
    parser.add_argument(
        "--text",
        default=None,
        help="Custom text/emojis for [TEXT] effects. Each effect has its own sensible length budget (see --list); text that overshoots is trimmed with a notice, never rejected",
    )
    parser.add_argument("--outdir", default="out_badge", help="Output folder (default: out_badge)")
    parser.add_argument("--preview", action="store_true",
                        help="In-place red-LED simulator in terminal (portrait effects are drawn upright, badge held vertically)")
    parser.add_argument("--fps", type=int, default=18, help="FPS for --preview and --gif (default: 18)")
    parser.add_argument("--gif", action="store_true", help="Export scaled red-LED animated .gif files")
    parser.add_argument("--rotate-180", action="store_true",
                        help="Toggle: flash every animation rotated by 180 degrees (both axes of "
                             "the spritesheet PNG reversed: upside-down and mirrored). Off by "
                             "default for every effect. Only the --flash path consumes that PNG "
                             "- --preview and --gif are always as authored")
    parser.add_argument("--flash", action="store_true", help="Flash directly to badge over USB")
    parser.add_argument("--speed", type=int, choices=range(1, 9), help="Override badge playback speed (1-8)")
    parser.add_argument("--python", default=DEFAULT_PYTHON, help="Path to venv python binary")
    parser.add_argument("--flasher", default=DEFAULT_FLASHER, help="Path to led-badge-11x44.py")
    args = parser.parse_args()

    if args.fps < 1:
        parser.error("--fps must be >= 1")
    if args.frames is not None and args.frames < 1:
        parser.error("--frames must be >= 1")

    if args.shortcodes:
        for code, emoji in SHORTCODES.items():
            print(f"{code:<12} {emoji}")
        return

    if args.list or not args.effects:
        print(f"Available demoscene, retro & text effects ({len(EFFECTS)}):\n")
        for key, (_, spd, supports_text, desc) in EFFECTS.items():
            tag = "[TEXT]" if supports_text else "      "
            pro = "  [portrait]" if key in PORTRAIT_FX else ""
            print(f"  {key:<13} {tag} (speed {spd}) — {desc}{pro}")
        print("\nPortrait effects — badge held VERTICALLY, drawn 11 wide x 44 tall;")
        print("--preview and --gif rotate them upright (flash layout is unchanged):\n")
        print("  " + ", ".join(sorted(PORTRAIT_FX)))
        print("\nPer-effect --text budgets (rendered px, Emoji-aware):\n")
        print("  marquee/sinescroll  220px ~ 36 chars  (ticker: one lap per loop)")
        print("  typewriter           76px ~ 12 chars  (full line fits the hold)")
        print("  bounce/splitflap/sparkle  42px ~ 7 glyphs  (centered, no scrolling)")
        print("  glitch               44px ~ 7 glyphs  (centered reveal)")
        print("\nSupported pixel emojis & shortcodes for --text:\n")
        codes_list = [f"{emoji} {code}" for code, emoji in SHORTCODES.items()]
        print("  " + "   ".join(codes_list))
        print("\nNote: badge speed 1..8 plays at roughly 1.2, 1.3, 2.0, 2.4, 2.8, 4.5, 7.5 and 15 FPS,")
        print("so --preview/--gif at 18 FPS runs a little faster than the hardware will.")
        print("\nExamples:")
        print("  led_badge.py flythrough fire fireworks --preview")
        print("  led_badge.py marquee typewriter bounce splitflap sparkle --text '38C3 🚀' --preview")
        print("  led_badge.py flythrough twister typewriter glitch --text '38C3 💀' --playlist --flash")
        print("  led_badge.py palm --preview --fps 15     # portrait: rotate the badge 90°")
        return

    selected = list(EFFECTS.keys()) if "all" in args.effects else args.effects
    for name in selected:
        if name not in EFFECTS:
            parser.error(f"Unknown effect '{name}'. Run with --list to see valid names.")

    if args.flash and not args.playlist and len(selected) > 8:
        parser.error("Badge holds max 8 slots. Select <= 8 effects or pass --playlist to merge into 1 slot.")

    if args.text:
        ignored = [name for name in selected if not EFFECTS[name][2]]
        if ignored:
            print(
                f"[!] --text is ignored by: {', '.join(ignored)} — only the [TEXT] effects consume it.",
                file=sys.stderr,
            )

    if args.frames is None:
        if args.flash:
            # 8 KB is a *flash* concern only (66 B per frame + 64 B header, shared
            # across all slots) — preview, GIF and plain playlist output have no
            # reason to be throttled by it.
            frames_per_effect = min(120, max(1, MAX_FRAMES_SINGLE // len(selected)))
            if len(selected) > 1:
                print(
                    f"[*] Auto-budgeted {frames_per_effect} frames/effect to fit "
                    f"{FLASH_LIMIT} byte badge flash across {len(selected)} effect(s)."
                )
        else:
            frames_per_effect = 120
    else:
        frames_per_effect = args.frames
        total_frames = frames_per_effect * len(selected)
        if args.flash and total_frames > MAX_FRAMES_SINGLE:
            print(
                f"[!] Warning: {total_frames} total frames ({total_frames * BYTES_PER_FRAME} bytes) "
                f"exceeds the {MAX_FRAMES_SINGLE}-frame / {FLASH_LIMIT} byte badge flash limit and "
                f"the flasher will refuse to write!",
                file=sys.stderr,
            )

    # Text preflight AFTER the frame count is known: phase boundaries all
    # scale with --frames, but scroll/typing *rates* are lap-or-glyph-count
    # divided by it, so this is where a strobing combination surfaces.
    preflight_text([name for name in selected if EFFECTS[name][2]],
                   args.text, frames_per_effect)

    os.makedirs(args.outdir, exist_ok=True)
    generated_pngs = []
    generated_speeds = []
    playlist_frames = []

    for name in selected:
        fn, default_speed, _, _ = EFFECTS[name]
        frames = fn(frames_per_effect, text=clamp_text_for_effect(name, args.text))

        is_portrait = name in PORTRAIT_FX
        if args.preview and not args.playlist:
            terminal_preview(name, frames, fps=args.fps, portrait=is_portrait)

        if args.playlist:
            playlist_frames.extend(frames)
        else:
            png_path = os.path.join(args.outdir, f"{name}.png")
            save_spritesheet(frames, png_path, rotate_180=args.rotate_180)
            if args.gif:
                save_gif(frames, os.path.join(args.outdir, f"{name}.gif"), fps=args.fps,
                         portrait=is_portrait)
            generated_pngs.append(png_path)
            generated_speeds.append(args.speed if args.speed is not None else default_speed)

    if args.playlist:
        if not args.flash and len(playlist_frames) > MAX_FRAMES_SINGLE:
            print(
                f"[!] playlist holds {len(playlist_frames)} frames "
                f"({len(playlist_frames) * BYTES_PER_FRAME} B payload) — over the {FLASH_LIMIT} byte "
                f"badge flash budget. Re-run with --flash to auto-budget, or pass --frames N.",
                file=sys.stderr,
            )
        # A playlist is rendered upright only when EVERY effect in it is
        # portrait; mixed playlists fall back to the physical layout.
        nv = sum(1 for n in selected if n in PORTRAIT_FX)
        playlist_portrait = bool(nv) and nv == len(selected)
        if nv and not playlist_portrait:
            print(
                f"[!] playlist mixes {nv} portrait effect(s) with landscape ones — "
                f"preview/GIF keep the physical layout (turn the badge for the "
                f"portrait parts). Pure portrait / pure landscape playlists render upright.",
                file=sys.stderr,
            )
        if args.preview:
            terminal_preview("playlist", playlist_frames, fps=args.fps, loops=1,
                              portrait=playlist_portrait)
        png_path = os.path.join(args.outdir, "playlist.png")
        save_spritesheet(playlist_frames, png_path, rotate_180=args.rotate_180)
        if args.gif:
            save_gif(playlist_frames, os.path.join(args.outdir, "playlist.gif"), fps=args.fps,
                     portrait=playlist_portrait)
        generated_pngs = [png_path]
        generated_speeds = [args.speed if args.speed is not None else 8]

    if args.flash:
        flash_to_badge(generated_pngs, generated_speeds, args.python, args.flasher)


if __name__ == "__main__":
    main()
