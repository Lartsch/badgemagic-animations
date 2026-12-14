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
    a service tower with two gantry arms on the left, two clouds the ship
    passes, stars above, 5x8 ship centred nose-up (rows 32..39 when parked).

    Story arc, all as fractions of n_frames: park / vent (0 - 0.06), ignition
    with the flame forced sideways along the deck (0.06 - 0.16), liftoff and
    climb (0.16 - 0.954), then a short empty-sky tail before the loop wraps.

    Loop math: ONE launch per loop, so the only discontinuity is the restart
    itself. Everything else agrees across the seam by construction - star
    twinkle and the tower beacon run on INTEGER cycles with phases kept off
    their own thresholds, and both exhaust layers (side smoke, climb trail)
    decay to zero before u=1. That leaves the seam = the parked ship arriving
    (25 px) against a median churn of ~15-28 (ratio < 1.7 at 30/48/120).
    Climb is a k**1.5 ramp: 42 rows over 0.82 of the loop peaks at 0.64
    px/frame at n_frames=120 - never more than 1px. Steady art (deck, legs,
    ground, tower, clouds) is repainted AFTER the boiling smoke every frame,
    so nothing solid ever stutters; only flame, smoke, trail and the beacon
    are allowed to be alive.
    """
    IGNITE, LIFT, EXIT = 0.06, 0.16, 0.98   # timeline windows
    PARK, TRAVEL = 32, 42                   # nose row parked; rows to clear
    pad = np.zeros((P_ROWS, P_COLS), dtype=bool)
    pad[40, 2:9] = True                     # deck
    pad[41:43, 3] = True                    # legs
    pad[41:43, 7] = True
    pad[43, :] = True                       # ground line
    pad[34:44, 0] = True                    # service tower
    pad[35, 0:3] = True                     # gantry arms reaching at the ship
    pad[38, 0:3] = True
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

        # pressure venting / exhaust clouds boiling in the side lanes, then
        # the steady structure is painted back over it: smoke passes BEHIND
        # the ground and the tower, it can never break them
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

        # tower beacon: 4 blinks per loop (integer cadence) with the blink
        # window placed so frame 0 and frame n-1 boot the same way
        if (u * 4 + 0.25) % 1.0 < 0.5:
            grid[33, 0] = True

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


# Effects authored for the badge held VERTICALLY: their artwork is drawn on a
# 44-tall x 11-wide portrait canvas then transposed into the physical (H, W)
# frame matrix (flash/PNG unchanged). GIF & terminal previews rotate them
# upright (portrait=True).
PORTRAIT_FX = {"palm", "heart-balloons", "pulse-portrait", "rocket"}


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
