"""Replay SV1 directly from the submission ZIP without KLayout.

Check the real GDS parser in the regular offline audit. An optional complete
sweep consumes an independent x-strip decomposition of the M2 union.
"""

import argparse
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from manufacturing.records import BASE, TOP, digest, formatted, from_zip, require

from .audit import audit
from .compute import BUILD, apply, compile_grid
from .stream import boxes

ORIGINAL = "4576b0a3acbf62ea0f13b730fd260581a8aa654726e986c719c9c36a54786d70"


def strips(rectangles):
    edges = defaultdict(Counter)
    for left, low, right, high in rectangles:
        require(left < right and low < high, "empty rectangle")
        edges[left][low, high] += 1
        edges[right][low, high] -= 1
    active = Counter()
    open_strips = {}
    for x, changes in sorted(edges.items()):
        for bounds, count in changes.items():
            active[bounds] += count
            require(active[bounds] >= 0, "negative depth")
            if not active[bounds]:
                del active[bounds]
        intervals = []
        for low, high in sorted(active):
            if intervals and intervals[-1][1] >= low:
                intervals[-1] = (intervals[-1][0], max(high, intervals[-1][1]))
            else:
                intervals.append((low, high))
        new = {k: open_strips.pop(k, x) for k in intervals}
        for (lo, hi), a in open_strips.items():
            yield a, lo, x, hi
        open_strips = new
    require(not active and not open_strips, "unfinished sweep")


def replay(recompute=False):
    pinned = audit()["sv1"]
    blob = (BASE / "tt_submission.zip").read_bytes()
    require(digest(blob) == ORIGINAL, "ZIP mismatch")
    data = from_zip(blob)["tt_submission/" + TOP + ".gds"]
    require(digest(data) == pinned["gds"], "different GDS")
    raw = sorted(boxes(data))
    require(
        len(raw) == pinned["rectangles"] == 42279
        and digest(formatted(raw)) == pinned["geometry_sha256"],
        "unrecognized metal",
    )
    rect = list(strips(raw))
    w, h = pinned["width_nm"], pinned["height_nm"]
    require(
        all(0 <= x < u <= w and 0 <= y < v <= h for x, y, u, v in rect),
        "outside layout",
    )
    drawn = sum((u - x) * (v - y) for x, y, u, v in rect)
    require(
        drawn == pinned["drawn_nm2"] == 11541434675 and len(rect) == 41320,
        "different union",
    )
    print(len(raw), "raw rectangles,", len(rect), "disjoint pieces,", drawn, "nm^2")
    if recompute:
        BUILD.mkdir(exist_ok=True, parents=True)
        with TemporaryDirectory(dir=BUILD, ignore_cleanup_errors=True) as path:
            observed = apply(compile_grid(Path(path)), w, h, rect)
            require(
                all(pinned[k] == v for k, v in observed.items()),
                "different grid result",
            )
            print("Independent decomposition matches", observed)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sweep", action="store_true")
    replay(p.parse_args().sweep)
