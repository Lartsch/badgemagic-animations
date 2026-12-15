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
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import led_badge as L  # noqa: E402

BEGIN = "<!-- BEGIN GENERATED: EFFECTS -->"
END = "<!-- END GENERATED: EFFECTS -->"

# The registry carries its own category headers as comment lines; parse them
# from the source so adding an effect (or a group) needs no edit here.
def registry_groups():
    src = open(os.path.join(HERE, "led_badge.py"), encoding="utf-8").read()
    block = src.split("\nEFFECTS = {", 1)[1].split("\n}", 1)[0]
    groups, current = [], ["(effects)", []]
    for line in block.splitlines():
        s = line.strip()
        if s.startswith("#") and not s.startswith("# ==="):
            head = s.lstrip("# ").strip()
            if current[1]:
                groups.append(tuple(current))
            current = [head, []]
        m = re.match(r'"([\w-]+)":\s*\(', s)
        if m:
            current[1].append(m.group(1))
    groups.append(tuple(current))
    groups = [g for g in groups if g[1]]
    # sanity: every group name must exist in the registry
    for _, names in groups:
        for n in names:
            assert n in L.EFFECTS, n
    found = sum(len(n) for _, n in groups)
    assert found == len(L.EFFECTS), f"registry {len(L.EFFECTS)} vs parsed {found}"
    return groups


def gif_dims(name):
    """(width, height) of the saved GIF -- landscape 44x11, portrait flipped."""
    from PIL import Image
    with Image.open(os.path.join(HERE, "previews", f"{name}.gif")) as im:
        return im.size


def dim_attr(name):
    w, h = gif_dims(name)
    if name in L.PORTRAIT_FX:
        # portrait GIFs are 88x352 at scale 8; show them 2x for legibility
        return 'width="176"'
    return f'width="{w}"'


def render_all(names, frames, outdir):
    os.makedirs(outdir, exist_ok=True)
    for i, name in enumerate(names, 1):
        fn, _, _, desc = L.EFFECTS[name]
        print(f"[{i:2d}/{len(names)}] {name:<18}", end=" ", flush=True)
        fr = fn(frames, text=L.clamp_text_for_effect(name, None))
        portrait = name in L.PORTRAIT_FX
        path = os.path.join(outdir, f"{name}.gif")
        L.save_gif(fr, path, portrait=portrait)
    return outdir


def build_gallery(groups, prose=True):
    parts = [BEGIN, ""]
    for head, names in groups:
        parts.append(f"### {head}")
        parts.append("")
        parts.append('<table>')
        row = []
        # keep a table row under GitHub's ~900px README width:
        # 2x352 landscape (704) or 4x176 portrait (704)
        cols = 4 if "Portrait" in head else 2
        for name in names:
            _, _, _, desc = L.EFFECTS[name]
            desc = desc.replace('"', "&quot;")
            row.append(
                f'  <td align="center">'
                f'<img src="previews/{name}.gif" {dim_attr(name)} alt="{desc}">'
                f"<br><code>{name}</code></td>"
            )
            if len(row) == cols:
                parts.append("<tr>" + "".join(row) + "</tr>")
                row = []
        if row:
            parts.append("<tr>" + "".join(row) + "</tr>")
        parts.append("</table>")
        parts.append("")
    parts.append((_NOTE % (len(sum([list(n) for _, n in groups], []))) if prose else ""))
    parts.append(END)
    return "\n".join(parts)


_NOTE = (
    "%d effects — every GIF above is rendered from the current source:\n"
    "run `venv/bin/python gen_previews.py` after a change and the gallery\n"
    "updates itself.\n"
)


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

    groups = registry_groups()
    all_names = [n for _, ns in groups for n in ns]
    todo = args.only or all_names
    unknown = [n for n in todo if n not in L.EFFECTS]
    if unknown:
        sys.exit(f"unknown effects: {', '.join(unknown)}")

    if not args.skip_render:
        render_all(todo, args.frames, args.outdir)
    missing = [n for n in all_names
               if not os.path.exists(os.path.join(args.outdir, f"{n}.gif"))]
    if missing:
        sys.exit(f"missing GIFs (run without --skip-render): {', '.join(missing)}")

    gallery = build_gallery(groups)
    if os.path.exists(args.readme):
        sync_readme(args.readme, gallery)


if __name__ == "__main__":
    main()