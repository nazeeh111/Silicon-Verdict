"""Count geometric options without reallocating any cell of the public drawing."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from itertools import combinations
from math import prod

from bench.lineage.outline import templates
from manufacturing.records import digest, formatted, require

from . import sources as s

ROOT = s.HERE
SCREEN = ROOT / "screen.json"
ANCHORS = ROOT / "anchors.csv"
MAP = "36d6e34d1faef79726515b7db875ae236efaee8fefd6f932d4896d4b465aa812"
META = "b74f450a867b961bf256d24ebb0fb987a2e14a8e49e8d9f1da33825edf2ae5f8"
SCOPE = "7a67011d99e9aa203fa48be5162d6372a6e61e591b7d8b0672d210bfb2db68cf"
GRID = {(x, y) for x in range(20) for y in range(28)}
INACTIVE = {2, 5, 10, 12}
SYSTEM = {(9, 13), (9, 12)}
TYPES = ("1x1", "1x2", "2x1", "2x2")
X = [490080 + 217440 * i + 86400 * (i >= 10) for i in range(20)]
Y = [451140 + 396900 * (j // 2) + 238140 * (j % 2) for j in range(28)]


def verified():
    s.snapshot()
    for filename, key in (
        ("map.csv", MAP),
        ("page.json", META),
        ("question.md", SCOPE),
    ):
        require(digest((ROOT / filename).read_bytes()) == key, "altered " + filename)
    page = json.loads((ROOT / "page.json").read_bytes())
    require(
        page["revision"] == s.CARRIER
        and page["decision"] == "HOLD"
        and all(
            page[k] is False
            for k in ("assigned", "physical", "reserved", "approved", "quotation")
        ),
        "wrong evidence status",
    )
    for count, area, pcbs, delivery, total, _ in page["prices_eur"]:
        require(
            80 * count == area
            and pcbs == 900
            and delivery == 45
            and total == area + pcbs + delivery,
            "price arithmetic",
        )
    return page


def selector(p):
    x, y = p
    require(p in GRID, "grid bounds")
    row = min(abs(y - 13), abs(y - 14))
    col = min(abs(x - 9), abs(x - 10))
    return 4 * (row // 2) + 2 * (x >= 10) + (y >= 14), 2 * col + row % 2


def address(p):
    m, b = selector(p)
    require(m not in INACTIVE, "no multiplexer")
    return m * 32 + b


def orient(markers):
    possibilities = []
    for fx in (False, True):
        for fy in (False, True):

            def transform(x, y, fx=fx, fy=fy):
                return (19 - x if fx else x, 27 - y if fy else y)

            if all(
                selector(transform(X.index(r["x"]), Y.index(r["y"])))
                == tuple(r["selector"])
                for r in markers
            ):
                possibilities.append((fx, fy))
    require(possibilities == [(False, True)], "control orientation")
    return possibilities[0]


def grid(rows, page):
    orient(page["fixed_controls"])
    result = {}
    shapes = Counter()
    for a, b, c, d, code in rows:
        x, y = X.index(int(a)), Y.index(int(b))
        w = {202080: 1, 419520: 2, 854400: 4, 1289280: 6}[int(c)]
        h = {154980: 1, 313740: 2}[int(d)]
        require(code in {"F", "R", "U"} and (w * h == 1 or code == "U"), "unknown mark")
        require(
            x + w <= 20
            and y + h <= 28
            and x // 10 == (x + w - 1) // 10
            and (h == 1 or y % 2 == 1),
            "invalid outline",
        )
        for i in range(x, x + w):
            for j in range(y, y + h):
                p = i, 27 - j
                require(p not in result, "overlap")
                result[p] = code
        shapes[f"{w}x{h}"] += 1
    require(set(result) == GRID and sum(shapes.values()) == 526, "incomplete map")
    require(Counter(result.values()) == {"F": 186, "R": 248, "U": 126}, "availability")
    require(
        page["total"] == len(result)
        and page["available"] == 186
        and page["allocated"] == 374,
        "page totals",
    )
    require(all(result[p] == "U" for p in SYSTEM), "system tile reallocated")
    require(len({selector(p) for p in GRID}) == 560, "selector aliases")
    return result


def read():
    page = verified()
    with (ROOT / "map.csv").open() as f:
        next(f)
        raw = grid(csv.reader(f), page)
    return page, raw


def footprint(p, kind):
    w, h = map(int, kind.split("x"))
    x, y = p
    return frozenset(
        (x + (-1 if x >= 10 else 1) * i, y + (1 if y % 2 else -1) * j)
        for i in range(w)
        for j in range(h)
    )


def fits(sites, kind):
    require(kind in TYPES and sites <= GRID, "scope")
    out = {}
    for p in sorted(sites):
        if selector(p)[0] in INACTIVE or p in SYSTEM:
            continue
        shape = footprint(p, kind)
        if shape <= sites - SYSTEM and len({x // 10 for x, _ in shape}) == 1:
            out[p] = shape
    return out


def reflected(sites):
    return [
        (p, (19 - p[0], p[1]))
        for p in sorted(sites, key=address)
        if p[0] < 10 and (19 - p[0], p[1]) in sites
    ]


def count(anchors):
    groups = defaultdict(set)
    for p, box in anchors.items():
        groups[box].add(selector(p)[0])
    pair_area = sum(
        not a & b and len(groups[a] | groups[b]) > 1 for a, b in combinations(groups, 2)
    )
    pairs = sum(
        selector(a)[0] != selector(b)[0] and not (anchors[a] & anchors[b])
        for a, b in combinations(anchors, 2)
    )
    mirror = reflected(anchors)
    require(
        all(
            selector(a)[1] == selector(b)[1] and selector(a)[0] + 2 == selector(b)[0]
            for a, b in mirror
        ),
        "not mirrored",
    )
    return {
        "footprints": len(groups),
        "anchors": len(anchors),
        "pairs": pair_area,
        "anchor_pairs": pairs,
        "mirrored_anchors": len(mirror),
        "mirrored_pairs": len({anchors[a] for a, b in mirror}),
    }


def pack(singles, squares):
    """Count unordered triples of distinct mirrored branch pairs with no cells in common."""
    pool = reflected(singles)

    def choose(forbid, occupied):
        grouped = defaultdict(list)
        for a, b in pool:
            if not (forbid & {selector(a)[0], selector(b)[0]}) and not (
                occupied & {a, b}
            ):
                grouped[selector(a)[0]].append([address(a), address(b)])
        keys = sorted(grouped)
        ways = sum(
            prod(len(grouped[m]) for m in group) for group in combinations(keys, 3)
        )
        return ways, [grouped[k][0] for k in keys[:3]] if ways else []

    full, alone = choose(set(), set())
    total = 0
    witness = None
    for a, b in reflected(squares):
        n, example = choose({selector(a)[0], selector(b)[0]}, squares[a] | squares[b])
        total += n
        if n and witness is None:
            witness = {"large": [address(a), address(b)], "small": example}
    return {
        "six_anchors": full,
        "six_example": alone,
        "combined_anchors": total,
        "combined_example": witness,
    }


def verify_example(anchors, assignments):
    branches = set()
    used = set()
    for name, pair in assignments:
        members = {address(p): p for p in anchors[name]}
        a, b = (members[i] for i in pair)
        require(b == (19 - a[0], a[1]) and a[0] < 10, "mirror")
        for p in (a, b):
            box = anchors[name][p]
            m, _ = selector(p)
            require(not box & used and m not in branches, "overlap or repeated branch")
            used.update(box)
            branches.add(m)
    return len(used)


def estimate():
    page, g = read()
    free = {p for p, k in g.items() if k == "F"}
    anchors = {k: fits(free, k) for k in TYPES}
    available = templates.verify() | {"1x1"}
    summary = {
        k: {**count(a), "digital_template": k in available} for k, a in anchors.items()
    }
    combo = pack(anchors["1x1"], anchors["2x2"])
    witness = combo["combined_example"]
    require(
        verify_example(anchors, [("1x1", row) for row in combo["six_example"]]) == 6,
        "six",
    )
    require(
        verify_example(
            anchors,
            [("1x1", row) for row in witness["small"]] + [("2x2", witness["large"])],
        )
        == 14,
        "combined",
    )
    branch = Counter(selector(p)[0] for p in free)
    require(not INACTIVE & set(branch) and len(branch) == 10, "open branch set")
    require(
        summary["1x1"]["pairs"]
        == (len(free) ** 2 - sum(x * x for x in branch.values())) // 2,
        "pair formula",
    )
    lines = ["footprint,x,y,mux,block,address\n"]
    for name, places in anchors.items():
        for site in sorted(places, key=address):
            x, y = site
            m, b = selector(site)
            lines.append(f"{name},{x},{y},{m},{b},{address(site)}\n")
    text = "".join(lines).encode()
    return text, {
        "capture": page,
        "open_by_branch": {str(m): n for m, n in branch.items()},
        "occupancy": MAP,
        "anchors": digest(text),
        "grid": s.PIN,
        "sizes": summary,
        "mirrors": combo,
        "active_selectors": sum(selector(p)[0] not in INACTIVE for p in GRID),
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    table, summary = estimate()
    outputs = {SCREEN: formatted(summary), ANCHORS: table}
    if args.record:
        for path, data in outputs.items():
            with path.open("xb") as f:
                f.write(data)
    for path, body in outputs.items():
        require(path.read_bytes() == body, "changed footprint results")
    print(summary["sizes"])
    print(summary["mirrors"])
    print(digest(formatted(summary)), "HOLD")


if __name__ == "__main__":
    main()
