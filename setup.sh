#!/usr/bin/env bash
# One-shot setup for badgemagic-animations.
#
#   git clone https://github.com/Lartsch/badgemagic-animations.git
#   cd badgemagic-animations
#   chmod +x setup.sh
#   ./setup.sh
#
# What it does (do it manually if you prefer -- every step is here, and
# led_badge.py just discovery-searches these locations):
#   1. create ./venv with python3
#   2. pip install -r requirements.txt   (numpy, Pillow AND the flash tool's
#      pyusb/pyserial) + optional pyhidapi
#   3. git clone the FOSSASIA flash tool into ./led-name-badge-ls32/
#   4. verify: led_badge.py imports and resolves the flasher script
#   5. optionally install the udev rule (passwordless flashing on Linux)
#
# led_badge.py finds both artefacts because it searches, first hit wins:
#   --python/--flasher -> $LED_BADGE_PYTHON/$LED_BADGE_FLASHER
#   -> ./venv & ./led-name-badge-ls32 (next to led_badge.py)
#   -> ../venv & ../led-name-badge-ls32 (the classic sibling workspace)
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
FLASHER_URL="https://github.com/fossasia/led-name-badge-ls32"
FLASHER_DIR="led-name-badge-ls32"

say()  { printf '\033[1;32m[setup]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[setup!]\033[0m %s\n' "$*" >&2; }

# --- 0. prerequisites --------------------------------------------------------
command -v git >/dev/null 2>&1 || { echo "git is required (e.g. sudo apt install git)"; exit 1; }
"$PY" -V >/dev/null 2>&1 || { echo "$PY not found (set PYTHON=/path/to/python3)"; exit 1; }
"$PY" -c 'import venv' >/dev/null 2>&1 || {
    echo "python3-venv is missing (on Debian/Ubuntu: sudo apt install python3-venv)"; exit 1; }

# --- 1. venv (reuse ./venv if it already exists) ----------------------------
if [ -x venv/bin/python ]; then
    say "venv/ already present, reusing it"
else
    say "creating ./venv with $PY"
    "$PY" -m venv venv
fi
V=venv/bin/python

# --- 2. dependencies: engine + flash tool ------------------------------------
say "installing requirements (numpy, Pillow, pyusb, pyserial)"
"$V" -m pip install --quiet --upgrade pip || warn "pip upgrade skipped"
"$V" -m pip install --quiet -r requirements.txt

say "trying optional pyhidapi (extra flash method)"
"$V" -m pip install --quiet pyhidapi \
    || warn "pyhidapi not installable here -- fine, pyusb/pyserial cover flashing"

# --- 3. flash tool ----------------------------------------------------------
if [ -f "$FLASHER_DIR/led-badge-11x44.py" ]; then
    say "flash tool already present in ./$FLASHER_DIR"
else
    say "cloning $FLASHER_URL"
    git clone --depth 1 "$FLASHER_URL" "$FLASHER_DIR"
fi

# --- 4. verification: defaults resolve to REAL files -------------------------
say "verifying..."
"$V" - <<'EOF'
import os, sys
sys.path.insert(0, os.getcwd())
import led_badge as L
for label, path in (("python", L.DEFAULT_PYTHON), ("flasher", L.DEFAULT_FLASHER)):
    ok = os.path.exists(path)
    print(f"    {label:<7} -> {path}   [{'ok' if ok else 'MISSING'}]")
    if label == "flasher" and not ok:
        sys.exit("discovery failed -- check the candidates in led_badge.py")
n = len(L.EFFECTS)
print(f"    effects registered: {n}")
EOF
"$V" led_badge.py --list >/dev/null && say "led_badge.py --list runs"

# --- 5. udev rule (Linux, interactive) --------------------------------------
RULES="$FLASHER_DIR/99-led-badge-44x11.rules"
if [ "$(uname)" = "Linux" ] && [ -f "$RULES" ]; then
    if [ -e /dev/led-badge ] && grep -q led-badge /etc/udev/rules.d/* 2>/dev/null; then
        say "udev rule already installed"
    elif [ -t 0 ]; then
        printf 'Install the udev rule (needs sudo, allows passwordless flashing)? [y/N] '
        read -r REPLY
        if [ "$REPLY" = "y" ] || [ "$REPLY" = "Y" ]; then
            sudo cp "$RULES" /etc/udev/rules.d/ \
                && sudo udevadm control --reload && sudo udevadm trigger \
                && say "udev rule installed" \
                || warn "udev install failed -- see ${FLASHER_URL#*/}/README for manual steps"
        else
            say "skipped -- flashing will need sudo or manual rule install later"
        fi
    else
        say "non-interactive shell: to allow passwordless flashing later:"
        say "  sudo cp $RULES /etc/udev/rules.d/ && sudo udevadm control --reload"
    fi
fi

say "DONE. Try:"
say "  venv/bin/python led_badge.py --list"
say "  venv/bin/python led_badge.py plasma --preview"
say "  venv/bin/python led_badge.py starfield --gif --frames 120 --outdir out"
say "If flashing misbehaves afterwards, check ${FLASHER_URL} (README + issues) first."