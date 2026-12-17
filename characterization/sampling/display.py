"""Keep a small, independently reproducible display of both simulated clock channels."""

import argparse
import itertools
import json
from fractions import Fraction as Q

from asic.recurrence import archives
from characterization.transient import integrity, simulator
from characterization.transport import decks as d
from manufacturing.records import digest, formatted, require

from . import phase, signals

SCREEN = signals.ROOT / "display"
# Microvolt readings and integer attoseconds in the display only. The
# experimental results use the full-precision solver files elsewhere.
ERROR = 1000


def compress(points):
    """Drop points only if interpolation on *both* traces stays within one mV."""
    require(
        len(points) > 1 and all(a[0] < b[0] for a, b in itertools.pairwise(points)),
        "time base",
    )
    keep = {0, len(points) - 1}
    todo = [(0, len(points) - 1)]
    while todo:
        a, b = todo.pop()
        x, y, z = points[a]
        t, v, w = points[b]
        dt = t - x
        worst, at = ERROR * dt, None
        for i in range(a + 1, b):
            stamp, first, second = points[i]
            diff = max(
                abs((first - y) * dt - (v - y) * (stamp - x)),
                abs((second - z) * dt - (w - z) * (stamp - x)),
            )
            if diff > worst:
                worst, at = diff, i
        if at is not None:
            keep.add(at)
            todo.extend(((a, at), (at, b)))
    reduced = [points[i] for i in sorted(keep)]
    j = 1
    for time, a, b in points:
        while time > reduced[j][0]:
            j += 1
        left, u, v = reduced[j - 1]
        right, s, t = reduced[j]
        for y, x, z in ((a, u, s), (b, v, t)):
            require(
                abs((y - x) * (right - left) - (z - x) * (time - left))
                <= ERROR * (right - left),
                "unbounded display error",
            )
    return reduced


def record(mode, trial, level, fetch=False):
    raw, _, hashes = signals.origin(mode, trial, level)
    files = archives.raw(raw, d.STAGE, fetch)
    earlier = json.loads(signals.path(mode, trial, level).read_bytes())
    require(earlier["receipt"] == digest(formatted(raw)), "receipt binding")
    result = {}
    for setting in d.SETTINGS:
        name = d.slug(mode, trial, level, setting) + ".json"
        view = earlier["records"][setting]
        require(hashes[name] == view["waveform"], "unrecognized waveform")
        blob = json.loads(files.pop(integrity.PREFIX + name))
        values = signals.compact(
            simulator.unpack(blob["trace"]), blob["columns"], phase.RAILS
        )
        require(
            digest(formatted(values)) == view["slice"], "different raw clock windows"
        )
        converted = [
            [round(Q(t) * 10**18), round(Q(a) * 10**6), round(Q(b) * 10**6)]
            for t, a, b in values
        ]
        reduced = compress(converted)
        result[setting] = {"source": view["slice"], "points": reduced}
        print(name, len(converted), len(reduced), flush=True)
    return result


def path(mode, trial, level):
    return SCREEN / f"{mode}-{trial}-{level}.json"


def check(mode, trial, level, fetch=False, record_first=False):
    body = formatted(record(mode, trial, level, fetch))
    dest = path(mode, trial, level)
    if record_first:
        dest.parent.mkdir(exist_ok=True, parents=True)
        with dest.open("xb") as out:
            out.write(body)
    require(dest.read_bytes() == body, "different display traces")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--layout", choices=d.PROGRAMS)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--record", action="store_true")
    a = cli.parse_args()
    for mode in (a.layout,) if a.layout else d.PROGRAMS:
        for t in d.TRIALS:
            for level in d.POINTS:
                check(mode, t, level, a.fetch, a.record)
