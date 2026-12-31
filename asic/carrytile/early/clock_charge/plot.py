"""Render the unique minimum set from the DEF coordinates, in one SVG."""

import argparse
import json
from itertools import combinations

from .bounds import HERE, require, sha
from .routes import SIZE, design

ART = HERE / "clock-map.svg"
ID = "carrytile-b112"
INK = "#173631"
FINE = "#516660"
LEAF = "#09735a"
SOURCE = "#a74525"


def selected():
    record = json.loads((HERE / "observers.json").read_bytes())["results"][
        ID + "/initial-bare"
    ]
    routes, stamp = design(ID)
    require(
        len(routes) == 44 and record["unique"] and record["minimum"] == 8,
        "wrong selection",
    )
    order = sorted(
        record["example"],
        key=lambda k: tuple(int(x) for x in k.split("_") if x.isdecimal()),
    )
    weights = dict(zip(record["example"], record["multipliers_scaled"], strict=True))
    signs = []
    for j, name in enumerate(order, 1):
        row = routes[name]
        # Label the midpoint of a long real segment, within the die border.
        longest = max(
            row["lines"], key=lambda v: (abs(v[1] - v[3]) + abs(v[2] - v[4]), v[2])
        )
        _, a, b, c, d = longest
        x, y = (a + c) // 2, (b + d) // 2
        if name == "clk":
            _, a, b, c, d = max(row["lines"], key=lambda v: abs(v[2] - v[4]))
            x, y = (a + c) // 2, (b + d) // 2
        require(
            5000 < x < SIZE[0] - 5000 and 5000 < y < SIZE[1] - 5000, "label off die"
        )
        w = weights[name]
        require(
            w % 100000 == 0 and record["scale"] == 100000000,
            "unrepresentable example multiplier",
        )
        signs.append((j, name, x, y, f"{w // 100000000}.{(w // 100000) % 1000:03}"))
    require(
        all(
            (x - u) ** 2 + (y - v) ** 2 > 11000**2
            for (_, _, x, y, _), (_, _, u, v, _) in combinations(signs, 2)
        ),
        "overlapping labels",
    )
    return routes, signs, stamp


def render():
    routes, markers, identity = selected()
    selected_names = {name for _, name, *_ in markers}
    body = []

    def line(x, y, u, v, color, width=1):
        body.append(
            f'<path d="M{x} {y}L{u} {v}" fill="none" stroke="{color}" stroke-width="{width}"/>'
        )

    def label(x, y, value, size=17, color=INK, align="start", bold=False, mono=False):
        face = "Menlo,Consolas,monospace" if mono else "Arial,Helvetica,sans-serif"
        weight = 600 if bold else 400
        body.append(
            f'<text x="{x}" y="{y}" text-anchor="{align}" fill="{color}" font-family="{face}" font-size="{size}" font-weight="{weight}">{value}</text>'
        )

    def badge(x, y, num, color, r=14):
        body.append(
            f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}" stroke="#fff" stroke-width="2"/>'
        )
        label(x, y + 5, num, 15, "#fff", "middle", True)

    def coords(x, y):
        return round(40 + x * 674 / SIZE[0], 2), round(
            106 + (SIZE[1] - y) * 674 / SIZE[0], 2
        )

    def paths(keys, color, w):
        elements = []
        for key in sorted(keys):
            for _, x, y, u, v in routes[key]["lines"]:
                m, n = coords(x, y)
                p, q = coords(u, v)
                elements.append(f"M{m} {n}" + (f"H{p}" if n == q else f"V{q}"))
        body.append(
            f'<path d="{"".join(elements)}" fill="none" stroke="{color}" stroke-width="{w}" stroke-linejoin="round" stroke-linecap="round"/>'
        )

    body.extend(
        [
            '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="712" viewBox="0 0 1200 712" role="img" aria-labelledby="title desc">',
            '<title id="title">Eight ideal observations on a routed 32-bit adder comparison</title>',
            '<desc id="desc">The clock input and seven internal wires form the only minimum set in the Direct-first stage 112 model. Numbers mark nets, not proposed probe coordinates. Other clock nets are gray.</desc>',
            f"<metadata>DEF SHA-256 {identity}</metadata>",
            '<rect width="1200" height="712" rx="16" fill="#f6f7f2"/>',
            '<rect x="40" y="106" width="674" height="517" fill="#fff" stroke="#bdccc4" stroke-width="1.5"/>',
        ]
    )
    label(40, 52, "Which clock wires resolve the sign?", 32, INK, bold=True)
    label(
        40,
        81,
        "Direct first   /   stage 112   /   fill minus bare   /   isolated capacitor model",
        18,
        FINE,
    )
    label(1160, 50, "Silicon Verdict", 20, INK, "end", True)
    label(1160, 78, "No measurements", 16, SOURCE, "end")
    paths(routes.keys() - selected_names, "#bacbc4", 1.7)
    paths(selected_names, "#fff", 6.5)
    paths(selected_names - {"clk"}, LEAF, 3.8)
    paths(["clk"], SOURCE, 3.8)
    for num, name, x, y, _ in markers:
        badge(*coords(x, y), num, SOURCE if name == "clk" else LEAF)
    label(754, 134, "One qualifying set out of 177,232,627", 21, INK, bold=True)
    label(754, 164, "All eight readings are fixed at their reference values.", 15, FINE)
    line(754, 184, 1160, 184, "#b8cac0")
    label(800, 210, "Routed net", 15, FINE)
    label(1080, 210, "Sinks", 15, FINE, "end")
    label(1160, 210, "Weight", 15, FINE, "end")
    for num, name, _, _, weight in markers:
        y = 246 + 42 * (num - 1)
        badge(770, y - 6, num, SOURCE if name == "clk" else LEAF)
        label(800, y, name, 16, INK, mono=True)
        label(1080, y, routes[name]["sinks"], 16, INK, "end", mono=True)
        label(1160, y, weight, 16, INK, "end", mono=True)
        line(754, y + 14, 1160, y + 14, "#dae1da")
    label(754, 590, "Sinks count directly attached registers.", 16, FINE)
    label(754, 616, "Weights certify the sign in this model only.", 16, FINE)
    line(40, 650, 106.7, 650, INK, 2)
    line(40, 645, 40, 655, INK, 2)
    line(106.7, 645, 106.7, 655, INK, 2)
    label(120, 655, "20 µm", 15, FINE)
    label(714, 655, "202.08 × 154.98 µm  ·  44 clock nets", 15, FINE, "end")
    label(
        40,
        687,
        "Lines follow routed centerlines. Numbers identify wires. The design includes no added probes.",
        16,
        INK,
    )
    body.append("</svg>")
    return ("\n".join(body) + "\n").encode()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--save", action="store_true")
    args = p.parse_args()
    data = render()
    if args.save:
        with ART.open("xb") as stream:
            stream.write(data)
    require(ART.read_bytes() == data, "different map")
    print(len(data), "SVG bytes", sha(data))


if __name__ == "__main__":
    main()
