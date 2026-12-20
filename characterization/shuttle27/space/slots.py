"""Resolve drawing axes with the two system projects and publish a schematic."""

import argparse
import csv

from manufacturing.records import require

from . import model as m

CONTROLS = "117d84e55912899cbadd6b7b566086bd94ece5a78a7b67d9f50c809841c46e4e"


def controls():
    data = m.pinned(m.HERE / "controls.csv", CONTROLS).decode("ascii")
    result = {}
    for row in csv.DictReader(data.splitlines()):
        x = m.X.index(int(row["source_x_nm"]))
        y = m.Y.index(int(row["source_y_nm"]))
        result[(x, y)] = (row["control"], int(row["active_mux"]), int(row["block"]))
    require(
        set(result.values()) == {("chip_rom", 0, 0), ("factory_test", 0, 1)},
        "different system addresses",
    )
    return result


def selector(x, y):
    col = 7 - x if x < 8 else x - 8
    row = 11 - y if y < 12 else y - 12
    return m.branch(x, y), 2 * col + row % 2


def resolve(markers):
    axes = []
    for xf in (False, True):
        for yf in (False, True):
            oriented = m.orient(markers, xf, yf)
            if all(selector(*p) == v[1:] for p, v in oriented.items()):
                axes.append((xf, yf))
    require(len(axes) == 1, "absent or ambiguous orientation")
    return axes[0]


def candidates():
    _, draw, _ = m.read()
    marks = controls()
    require(all(draw[p] == "U" for p in marks), "control not located on a held cell")
    axes = resolve(marks)
    sites = m.masks(m.orient(draw, *axes))[0]
    slots = []
    for x, y in sorted(sites):
        mux, block = selector(x, y)
        slots.append((x, y, mux, block, 32 * mux + block))
    require(
        len(slots) == len({t[-1] for t in slots}) == 14 and axes == (False, True),
        "site census",
    )
    return slots


def listing():
    return "logical_x,logical_y,mux,block,selector_for_simulation\n" + "".join(
        ",".join(map(str, s)) + "\n" for s in candidates()
    )


def graphic():
    page, drawing, _ = m.read()
    slots = candidates()
    controls_at = controls()
    left = sum(x < 8 for x, y, *_ in slots)
    right = len(slots) - left
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="860" height="576" viewBox="0 0 860 576" role="img" aria-labelledby="space-title space-desc">',
        '<title id="space-title">One open row on Tiny Tapeout IHP 27a</title>',
        '<desc id="space-desc">December 20, 2026. Fourteen available single tiles occupy the outer row. Six are on one branch and eight on the other. No two-row block fits without reallocation.</desc>',
        '<rect width="860" height="576" fill="#fafbf9"/>',
        '<g font-family="Helvetica,Arial,sans-serif" fill="#192d3c">',
    ]

    def label(x, y, size, text, weight=400, color="#192d3c", anchor="start"):
        lines.append(
            f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{text}</text>'
        )

    def rect(x, y, w, h, color):
        lines.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{color}" rx="1.75"/>'
        )

    green = "#006654"
    shade = {"U": "#617282", "R": "#dce1df", "F": green}
    label(32, 38, 26, "Only the outer row has open tiles", 700)
    label(
        32,
        64,
        15,
        "Tiny Tapeout IHP 27a  /  "
        + page["observed_minute_utc"].replace("T", "  ").replace("Z", " UTC")
        + "  /  schematic, 16 columns by 24 rows",
        400,
        "#445660",
    )
    label(139, 99, 15, "Mux 21", 700, green, "middle")
    label(328, 99, 15, "Mux 23", 700, green, "middle")
    for (x, y), mark in sorted(drawing.items()):
        pos = 52 + x * 22 + (15 if x >= 8 else 0)
        ty = 110 + y * 17 + (y + 1) // 2 * 3
        rect(pos, ty, 19, 14, shade[mark])
        if mark == "F":
            label(pos + 9.5, ty + 11, 12, "+", 700, "white", "middle")
        if (x, y) in controls_at:
            label(
                pos + 9.5,
                ty + 11,
                11,
                str(controls_at[x, y][2]),
                700,
                "white",
                "middle",
            )
    label(43, 122, 13, "23", 600, green, "end")
    label(43, 549, 13, "0", 600, "#445660", "end")
    label(458, 113, 14, "TWO ONE-TILE DESIGNS", 700, green)
    label(458, 158, 35, f"{left} × {right} = {left * right} pairs", 700)
    label(458, 190, 17, "Select one free cell per branch.")
    label(458, 215, 17, "Both designs share the same die.")
    label(458, 271, 14, "ONE TWO-ROW DESIGN", 700, "#984617")
    label(458, 314, 35, "0 positions", 700)
    label(458, 345, 17, "Either orientation of the display leaves")
    label(458, 370, 17, "the outer row beyond a legal row pair.")
    for i, (symbol, what) in enumerate(
        [("F", "Available"), ("R", "Reserved"), ("U", "Other occupied cells")]
    ):
        t = 406 + i * 27
        rect(458, t, 19, 14, shade[symbol])
        if symbol == "F":
            label(467.5, t + 11, 12, "+", 700, "white", "middle")
        label(486, t + 13, 16, what)
    label(458, 509, 15, "0 and 1 mark the ROM and factory test.", 400, "#445660")
    label(458, 544, 15, "Capacity is provisional. No reservation.", 600)
    lines.append("</g></svg>")
    return "\n".join(lines) + "\n"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    for name, body in (("slots.csv", listing()), ("drawing.svg", graphic())):
        dest = m.HERE / name
        if args.record:
            with dest.open("xb") as f:
                f.write(body.encode())
        require(dest.read_bytes() == body.encode(), "different " + name)
    print("14 simulated site addresses, two system controls. HOLD")


if __name__ == "__main__":
    main()
