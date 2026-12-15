#!/usr/bin/env python3
"""Render a GIF preview for EVERY effect and sync the README gallery.

    python gen_previews.py                 # render all + rewrite README block
    python gen_previews.py --skip-render   # only rebuild the README markup
    python gen_previews.py --only plasma   # re-render one effect (repeatable)

Output goes to previews/<effect>.gif (portrait effects render upright, the
same way the terminal preview shows them).  The README embeds every GIF from
the marker block

    <!-- BEGIN GENERATED: EFFECTS -->
    ...generated <table> markup...
    <!-- END GENERATED: EFFECTS -->

so the gallery can never drift from the EFFECTS registry: re-run this script
after adding an effect and commit GIFs + README together.
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import led_badge as L  # noqa: E402

BEGIN = "<!-- BEGIN GENERATED: EFFECTS -->"
END = "<!-- END GENERATED: EFFECTS -->"

# Gallery = exactly TWO categories (review): landscape vs portrait,
# PORTRAIT_FX is the single source of truth for the split -- no finer
# categories inside.  3 landscape / 6 portrait per README row:
# Cell totals must stay under what GitHub's README column fits (review:
# 3x280 already clipped the right column, 6x140 dropped the 6th portrait)
# -> 3 x 230 landscape; portrait 7 ACROSS and smaller: 7 x 90 = 630px.
GALLERY = [
    ("Landscape", lambda n: n not in L.PORTRAIT_FX, 3, 230),
    ("Portrait", lambda n: n in L.PORTRAIT_FX, 7, 90),
]


def gallery_groups():
    names = list(L.EFFECTS)
    groups = [(head, [n for n in names if keep(n)], cols, width)
              for head, keep, cols, width in GALLERY]
    seen = sum(len(g[1]) for g in groups)
    assert seen == len(L.EFFECTS), f"registry {len(L.EFFECTS)} vs gallery {seen}"
    return groups


def render_all(names, frames, outdir):
    """GIF per effect -> previews/<name>.gif (upright for portrait), plus the
    PNG spritesheet -> previews/png/<name>.png (review: the exact bitmap the
    badge receives, in its own subdirectory so GIFs stay at the top level)."""
    os.makedirs(outdir, exist_ok=True)
    pngdir = os.path.join(outdir, "png")
    os.makedirs(pngdir, exist_ok=True)
    for i, name in enumerate(names, 1):
        fn, _, _, desc = L.EFFECTS[name]
        print(f"[{i:2d}/{len(names)}] {name:<18}", end=" ", flush=True)
        fr = fn(frames, text=L.clamp_text_for_effect(name, None))
        portrait = name in L.PORTRAIT_FX
        path = os.path.join(outdir, f"{name}.gif")
        L.save_gif(fr, path, portrait=portrait)
        L.save_spritesheet(fr, os.path.join(pngdir, f"{name}.png"))
    return outdir


def build_gallery(groups, prose=True):
    parts = [BEGIN, ""]
    total = 0
    for head, names, cols, width in groups:
        total += len(names)
        parts.append(f"### {head}")
        parts.append("")
        parts.append("<table>")
        row = []
        for name in names:
            desc = L.EFFECTS[name][3].replace('"', "&quot;")
            row.append(
                f'  <td align="center">'
                f'<img src="previews/{name}.gif" width="{width}" alt="{desc}">'
                f"<br><code>{name}</code></td>"
            )
            if len(row) == cols:
                parts.append("<tr>" + "".join(row) + "</tr>")
                row = []
        if row:
            parts.append("<tr>" + "".join(row) + "</tr>")
        parts.append("</table>")
        parts.append("")
    if prose:
        parts.append(
            f"{total} effects \u2014 every GIF above is rendered from the current source:\n"
            "run `venv/bin/python gen_previews.py` after a change and the gallery\n"
            "updates itself."
        )
    parts.append(END)
    return "\n".join(parts)


def sync_readme(readme, gallery):
    text = open(readme, encoding="utf-8").read()
    if BEGIN not in text or END not in text:
        sys.exit(f"{readme}: markers {BEGIN!r} / {END!r} missing")
    head, rest = text.split(BEGIN, 1)
    _, tail = rest.split(END, 1)
    open(readme, "w", encoding="utf-8").write(head + gallery + tail)
    print(f"[+] README gallery synced: {readme}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--frames", type=int, default=120, help="frames per GIF")
    ap.add_argument("--outdir", default=os.path.join(HERE, "previews"))
    ap.add_argument("--readme", default=os.path.join(HERE, "README.md"))
    ap.add_argument("--only", action="append", default=None,
                    help="render just this effect (repeatable)")
    ap.add_argument("--skip-render", action="store_true",
                    help="rebuild the README block without rendering")
    args = ap.parse_args()

    groups = gallery_groups()
    all_names = [n for _, ns, _, _ in groups for n in ns]
    todo = args.only or all_names
    unknown = [n for n in todo if n not in L.EFFECTS]
    if unknown:
        sys.exit(f"unknown effects: {', '.join(unknown)}")

    if not args.skip_render:
        render_all(todo, args.frames, args.outdir)
    missing = [n for n in all_names
               if not (os.path.exists(os.path.join(args.outdir, f"{n}.gif"))
                       and os.path.exists(os.path.join(args.outdir, "png",
                                                       f"{n}.png")))]
    if missing:
        sys.exit(f"missing GIF/PNG art (run without --skip-render): {', '.join(missing)}")

    gallery = build_gallery(groups)
    if os.path.exists(args.readme):
        sync_readme(args.readme, gallery)


if __name__ == "__main__":
    main()