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
#   centered boards (splitflap, sparkle, glitch) -> text must FIT the panel;
#                                    scrolling destroys the centered look
#   bounce manages its own 42px crop with a richer message -> deliberately absent
TEXT_PX_LIMITS = {
    "marquee":     5 * W_PHYS,          # 220px ~ 36 ASCII chars
    "sinescroll":  5 * W_PHYS,          # 220px ~ 36 ASCII chars
    "typewriter":  2 * (W_PHYS - 6),    # 76px = two terminal screens ~ 12 chars
    "splitflap":   W_PHYS - 2,          # 42px ~ 7 glyphs, the board fits the panel
    "sparkle":     W_PHYS - 2,          # 42px, keeps the star halo margin
    "glitch":      W_PHYS,              # 44px, reveal may span full width
}


def clamp_text_for_effect(name, text):
    """Trim `text` to this effect's rendered-pixel budget (None passes through).

    Mirror of the existing 'bounce' behaviour: never a hard error (one --text
    feeds every selected effect), just a fades-to-the-part-that-fits crop plus
    a one-line headsup on stderr.
    """
    limit = TEXT_PX_LIMITS.get(name)
    if not text or limit is None:
        return text
    bmp, cropped = fit_text(text, limit)
    if cropped != text:
        full_w = render_pixel_text(text).shape[1]
        print(
            f"[!] --text renders {full_w}px but {name} tops out at {limit}px; "
            f"showing {cropped!r} there — marquee/sinescroll take long banners.",
            file=sys.stderr,
        )
    return cropped


def blit_tiled(grid, bmp, dst_row, frame_idx, n_frames):
    """Scroll bmp horizontally into grid[dst_row:], wrapping modulo its width.

    Tiles (rather than panning once end-to-end), so the animation loops without
    a visible jump when the text is wider than the 44 LED panel.
    """
    bh, bw = bmp.shape
    scroll = int(round((frame_idx / max(1, n_frames)) * bw))
    for col in range(W_PHYS):
        src = (scroll + col) % bw
        grid[dst_row : dst_row + bh, col] = bmp[:, src]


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


def fx_wave3d(n_frames, **_):
    """3D perspective terrain plane with advancing wave ridges & horizon convergence."""
    n_slices = 4
    frames = []
    for f in range(n_frames):
        t = 2 * math.pi * f / n_frames
        step = (f / n_frames) * 2.0  # Integer multiple -> zero-seam loop
        frac = step % 1.0
        shift_id = int(step)
        grid = np.zeros((H, W_PHYS), dtype=bool)

        # Perspective terrain side boundaries & distant horizon line at y=1
        draw_line(grid, 13, 1, 0, 10)
        draw_line(grid, 30, 1, 43, 10)
        grid[1, 13:31] = True

        occluded_above = np.full(W_PHYS, H, dtype=int)

        # Render front-to-back so foreground wave crests hide valleys behind them
        for i in range(n_slices):
            z = 1.0 + (i + (1.0 - frac)) * 0.65
            half_w = 21.5 / z
            x_left = max(0, int(round(21.5 - half_w)))
            x_right = min(W_PHYS - 1, int(round(21.5 + half_w)))
            base_y = 1.0 + 9.2 / z
            amp = 2.4 / z
            ridge_id = i - shift_id

            for x in range(x_left, x_right + 1):
                nx = (x - 21.5) / max(1.0, half_w)
                h = math.sin(nx * math.pi * 2.0 + ridge_id * 1.4) * math.cos(t - ridge_id * 0.8)
                py = int(round(base_y - amp * h))
                if py < occluded_above[x]:
                    if 1 <= py < H:
                        grid[py, x] = True
                    occluded_above[x] = min(occluded_above[x], py)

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
        eyebrow = -1 if strain else 0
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
            sx_, sy_ = 0.5, 0.5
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
        dx = -1 if back else 1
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
    trapped with only a few pixels of travel and appear frozen.
    """
    msg = text if text else "38C3 🚀"
    bmp, cropped = fit_text(msg, W_PHYS - 2)
    if cropped != msg:
        print(
            f"[!] --text renders {render_pixel_text(msg).shape[1]}px wide but 'bounce' only has "
            f"{W_PHYS - 2}px of room on the {W_PHYS}px panel; showing {cropped!r} instead — "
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
            blit_tiled(grid, bmp, 2, f, n_frames)

        if f < lock_end and f % 2 == 0:
            grid[5, ::2] = False
        frames.append(grid)
    return frames


def fx_sparkle(n_frames, text=None, **_):
    """[TEXT] Centered banner surrounded by twinkling stars & shooting sparks."""
    rng = random.Random(909)
    msg = text if text else "38C3 ⭐"
    bmp = render_pixel_text(msg)
    bh, bw = bmp.shape

    stars = [
        (rng.randint(0, W_PHYS - 1), rng.randint(0, H - 1), rng.random(), rng.choice([2, 3, 4]))
        for _ in range(26)
    ]
    frames = []
    for f in range(n_frames):
        u = f / n_frames
        grid = np.zeros((H, W_PHYS), dtype=bool)
        for sx, sy, p0, cycles in stars:
            phase = (u * cycles + p0) % 1.0
            if phase < 0.25:
                grid[sy, sx] = True
                if phase < 0.08:
                    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        if 0 <= sy + dr < H and 0 <= sx + dc < W_PHYS:
                            grid[sy + dr, sx + dc] = True

        if bw <= W_PHYS:
            c0 = (W_PHYS - bw) // 2
            grid[max(0, 1) : min(H, 3 + bh), max(0, c0 - 1) : min(W_PHYS, c0 + bw + 1)] = False
            grid[2 : 2 + bh, c0 : c0 + bw] = bmp
        else:
            grid[1 : 3 + bh, :] = False
            blit_tiled(grid, bmp, 2, f, n_frames)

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
            blit_tiled(base, label, r0, f, n_frames)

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
    "twister":      (fx_twister,      8, False, "Amiga 3D horizontal rotating twister bar"),
    "dna":          (fx_dna,          8, False, "3D rotating double helix with base rungs"),
    "wave3d":       (fx_wave3d,       8, False, "3D perspective terrain waves converging to horizon"),
    "wave":          (fx_wave,        8, False, "Rolling surf: early-rising swells that roll out and break into fizz"),
    "wavecurl":    (fx_wavecurl,   8, False, "Breaking swell rises, curls and splashes a static shoreline"),
    "oscilloscope": (fx_oscilloscope, 8, False, "AM/FM synthesizer waveform with harmonic overtones"),
    "heartbeat":    (fx_heartbeat,    8, False, "Hospital ICU ECG cardiac monitor with pulsing heart"),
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
    # Custom --text + Emoji Effects
    "sinescroll":   (fx_sinescroll,   8, True,  "Amiga sine-wave scrolling text + emoji banner"),
    "marquee":      (fx_marquee,      8, True,  "Smooth LED ticker with animated chase borders"),
    "typewriter":   (fx_typewriter,   8, True,  "Terminal typewriter with blinking block cursor"),
    "bounce":       (fx_bounce,       8, True,  "DVD-screensaver bouncing text/emoji logo"),
    "splitflap":    (fx_splitflap,    8, True,  "Airport split-flap / password-cracker glyph lock"),
    "sparkle":      (fx_sparkle,      8, True,  "Centered banner surrounded by twinkling stars"),
    "glitch":       (fx_glitch,       8, True,  "Cyberpunk static burst & scanline tear reveal"),
}


# ==============================================================================
# EXPORT, IN-PLACE TERMINAL SIMULATOR & USB FLASHING
# ==============================================================================

def save_spritesheet(frames, filename):
    sheet = np.zeros((H, W_FRAME * len(frames)), dtype=np.uint8)
    for i, frame in enumerate(frames):
        sheet[:, i * W_FRAME : i * W_FRAME + W_PHYS] = frame.astype(np.uint8) * 255
    img = Image.fromarray(sheet, mode="L").convert("1")
    img.save(filename)
    kb = (len(frames) * BYTES_PER_FRAME) / 1024
    print(f"[+] Saved {filename:<28} ({img.width}x{img.height}, {len(frames)} frames, {kb:.1f} KB payload)")


def save_gif(frames, filename, fps=18):
    scale = 8
    pil_frames = []
    for frame in frames:
        rgb = np.zeros((H, W_PHYS, 3), dtype=np.uint8)
        rgb[:, :, 0] = np.where(frame, 255, 28)
        rgb[:, :, 1] = np.where(frame, 30, 4)
        rgb[:, :, 2] = np.where(frame, 30, 4)
        im = Image.fromarray(rgb, mode="RGB").resize((W_PHYS * scale, H * scale), Image.NEAREST)
        pil_frames.append(im)
    pil_frames[0].save(
        filename,
        save_all=True,
        append_images=pil_frames[1:],
        duration=max(1, int(1000 / max(1, fps))),
        loop=0,
    )
    print(f"[+] Saved GIF preview: {filename}")


def terminal_preview(name, frames, fps=18, loops=2):
    """In-place, true-aspect-ratio Unicode half-block terminal simulator (exact 11 rows).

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

    term_rows = (H + 1) // 2   # 6 terminal rows represent 11 LED rows
    box_height = term_rows + 2  # top border + 6 LED rows + bottom border
    border = "+" + "-" * W_PHYS + "+"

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
    print(f"\n=== [{name}] ({len(frames)} frames @ {fps} FPS) — {hint} ===")
    sys.stdout.write(HIDE_CURSOR + "\n" * box_height)
    sys.stdout.flush()

    def draw(idx):
        pause_tag = "  [PAUSED]" if paused else ""
        lines = [f"\033[{box_height}F{border}  {name} [{idx + 1}/{len(frames)}]{pause_tag}"]
        for r in range(0, H, 2):
            row_chars = []
            is_last_odd_row = (r + 1) >= H
            for c in range(W_PHYS):
                top = frames[idx][r, c]
                if is_last_odd_row:
                    row_chars.append(f"{RESET}{RED_ON if top else RED_OFF}\u2580")
                else:
                    bot = frames[idx][r + 1, c]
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
    parser.add_argument("--preview", action="store_true", help="In-place red-LED simulator in terminal")
    parser.add_argument("--fps", type=int, default=18, help="FPS for --preview and --gif (default: 18)")
    parser.add_argument("--gif", action="store_true", help="Export scaled red-LED animated .gif files")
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
            print(f"  {key:<13} {tag} (speed {spd}) — {desc}")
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

    os.makedirs(args.outdir, exist_ok=True)
    generated_pngs = []
    generated_speeds = []
    playlist_frames = []

    for name in selected:
        fn, default_speed, _, _ = EFFECTS[name]
        frames = fn(frames_per_effect, text=clamp_text_for_effect(name, args.text))

        if args.preview and not args.playlist:
            terminal_preview(name, frames, fps=args.fps)

        if args.playlist:
            playlist_frames.extend(frames)
        else:
            png_path = os.path.join(args.outdir, f"{name}.png")
            save_spritesheet(frames, png_path)
            if args.gif:
                save_gif(frames, os.path.join(args.outdir, f"{name}.gif"), fps=args.fps)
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
        if args.preview:
            terminal_preview("playlist", playlist_frames, fps=args.fps, loops=1)
        png_path = os.path.join(args.outdir, "playlist.png")
        save_spritesheet(playlist_frames, png_path)
        if args.gif:
            save_gif(playlist_frames, os.path.join(args.outdir, "playlist.gif"), fps=args.fps)
        generated_pngs = [png_path]
        generated_speeds = [args.speed if args.speed is not None else 8]

    if args.flash:
        flash_to_badge(generated_pngs, generated_speeds, args.python, args.flasher)


if __name__ == "__main__":
    main()
