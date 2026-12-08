#!/usr/bin/env python3
"""SVG flame graph from the call tree of bench/telemetry/calltree.py.

  python3 bench/telemetry/flamegraph.py calltree.json --out flame.svg [--title ...]

Root at the top, callees below their callers (icicle layout). The width of a box is the
inclusive share of event-loop samples. Boxes are coloured by the category of the
function (bench/perf_classify.py): the seven largest categories by self time get the
categorical palette in fixed order, everything else is grey. Hovering a box shows the
function, its library, and its inclusive and exclusive shares.
"""
import argparse
import collections
import html
import json

PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2"]
GREY = "#b8b8b8"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("calltree")
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default="Call tree of the event loop")
    ap.add_argument("--width", type=int, default=1600)
    ap.add_argument("--min-px", type=float, default=0.6)
    a = ap.parse_args()
    with open(a.calltree) as f:
        d = json.load(f)
    tree = d["tree"]
    total = float(tree["value"]) or 1.0
    self_by_cat = collections.Counter()

    def walk(n):
        self_by_cat[n.get("category") or ""] += n.get("self", 0)
        for c in n.get("children", []):
            walk(c)
    walk(tree)
    top = [c for c, _ in self_by_cat.most_common() if c][:len(PALETTE)]
    color = {c: PALETTE[i] for i, c in enumerate(top)}
    W, H, pad, legend_h = a.width, 17, 10, 22 * ((len(top) + 3) // 4) + 10
    boxes = []
    maxdepth = [0]

    def lay(n, x, depth):
        w = n["value"] / total * (W - 2 * pad)
        if w < a.min_px:
            return
        maxdepth[0] = max(maxdepth[0], depth)
        boxes.append((x, depth, w, n))
        cx = x
        for c in n.get("children", []):
            lay(c, cx, depth + 1)
            cx += c["value"] / total * (W - 2 * pad)
    lay(tree, pad, 0)
    top_y = 46
    height = top_y + (maxdepth[0] + 1) * H + legend_h + 30
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" '
           'font-family="Helvetica, Arial, sans-serif" font-size="11">' % (W, height, W, height),
           '<rect width="100%" height="100%" fill="#ffffff"/>',
           '<text x="%d" y="20" font-size="15" fill="#191919">%s</text>' % (pad, html.escape(a.title)),
           '<text x="%d" y="37" fill="#666666">%s samples in the event loop, %.1f%% of them with a complete stack. '
           'Width: inclusive share. Hover for details.</text>'
           % (pad, format(d["samples_in_event_loop"], ","), 100 * d["anchored_share"])]
    for x, depth, w, n in boxes:
        y = top_y + depth * H
        fill = color.get(n.get("category") or "", GREY)
        tip = "%s\n%s\ninclusive %.2f%%, exclusive %.2f%%%s" % (
            n["name"], n.get("dso", ""), 100 * n["value"] / total, 100 * n.get("self", 0) / total,
            ("\n" + n["category"]) if n.get("category") else "")
        out.append('<g><title>%s</title><rect x="%.2f" y="%d" width="%.2f" height="%d" rx="2" fill="%s" '
                   'stroke="#ffffff" stroke-width="1"/>' % (html.escape(tip), x, y, w, H - 1, fill))
        chars = int((w - 6) / 6.2)
        if chars >= 4:
            label = n["name"] if len(n["name"]) <= chars else n["name"][:chars - 2] + ".."
            out.append('<text x="%.2f" y="%d" fill="#191919">%s</text>' % (x + 3, y + H - 5, html.escape(label)))
        out.append("</g>")
    ly = top_y + (maxdepth[0] + 1) * H + 20
    items = [(c, color[c]) for c in top] + [("other categories", GREY)]
    for i, (c, col) in enumerate(items):
        lx = pad + (i % 4) * 360
        yy = ly + (i // 4) * 22
        out.append('<rect x="%d" y="%d" width="12" height="12" rx="2" fill="%s"/>' % (lx, yy, col))
        out.append('<text x="%d" y="%d" fill="#191919">%s</text>' % (lx + 18, yy + 10, html.escape(c)))
    out.append("</svg>")
    with open(a.out, "w") as f:
        f.write("\n".join(out))
    print("wrote %s: %d boxes, depth %d" % (a.out, len(boxes), maxdepth[0]))


if __name__ == "__main__":
    main()
