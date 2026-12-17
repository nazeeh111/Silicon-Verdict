"""Fit a bounded time offset for each reported voltage bin using guards only."""

from dataclasses import dataclass
from fractions import Fraction as Q
from itertools import pairwise
from math import ceil, floor

from manufacturing.records import require

from . import collect

BINS = range(20, 80)
PAD = 2000
TIME = 2000
TOLERANCE = 25000
RATE = (16, 32, 64)
LOW, HIGH = 19, 80


@dataclass(frozen=True)
class Wave:
    start: Q
    stop: Q
    # Each edge is indexed by *increasing voltage* even when time decreases.
    rows: tuple

    @classmethod
    def restore(cls, obs):
        wave = cls(
            Q(obs["start_fs"]),
            Q(obs["stop_fs"]),
            tuple(tuple(map(Q, row)) for row in obs["edges_fs"]),
        )
        require(
            len(wave.rows) == 4 and all(len(row) == 63 for row in wave.rows),
            "wave dimensions",
        )
        sequence = [wave.start]
        for i, edge in enumerate(wave.rows):
            sequence.extend(edge if i % 2 == 0 else reversed(edge))
        sequence.append(wave.stop)
        require(all(a < b for a, b in pairwise(sequence)), "interleaved edges")
        return wave

    @property
    def period(self):
        return self.rows[2][31] - self.rows[0][31]

    @property
    def plateaus(self):
        a, b, c, d = self.rows
        return (
            (self.start, a[0]),
            (a[-1], b[-1]),
            (b[0], c[0]),
            (c[-1], d[-1]),
            (d[0], self.stop),
        )


def offsets(edge, j):
    """For an observed voltage in [j,j+1), true voltage is in [j-1,j+2)."""
    require(j in BINS, "outside central bins")
    a, b = edge[j - 20], edge[j - 17]
    return min(a, b) - edge[31], max(a, b) - edge[31]


def train(data):
    """Exclude all short records from every stage of calibration."""
    curves = {channel: {"rise": [], "fall": []} for channel in collect.phase.RAILS}
    used = set()
    for key, item in data.items():
        mode, stimulus, level, quality, channel = key
        if level != "d":
            continue
        require(
            "veto" not in item and item["target_fs"] == 5000000,
            "invalid calibration trace",
        )
        used.add(f"{mode}/{stimulus}/{level}/{quality}")
        for k, row in zip(collect.DIRECTIONS, Wave.restore(item).rows, strict=True):
            curves[channel][k].append(row)
    table = {}
    require(len(used) == 8, "missing guard")
    for ch, group in curves.items():
        table[ch] = {}
        for k, examples in group.items():
            require(len(examples) == 16, "wrong guard pulse count")
            result = {}
            for j in BINS:
                values = [offsets(row, j) for row in examples]
                result[str(j)] = [
                    floor(min(x[0] for x in values)) - PAD,
                    ceil(max(x[1] for x in values)) + PAD,
                ]
            table[ch][k] = result
    return {
        "schema": "sv-simulated-offsets-1",
        "training": sorted(used),
        "margin_fs": PAD,
        "error_percentage_points": 1,
        "physical": False,
        "approved": False,
        "plan": collect.PLAN,
        "offsets_fs": table,
    }


def validate(wave, table):
    """Check every admissible time for every bin, including unsampled voltages."""
    worst = (0, 0, 0)
    misses = []
    for i, edge in enumerate(wave.rows):
        for j in BINS:
            x, y = offsets(edge, j)
            low, high = table[collect.DIRECTIONS[i]][str(j)]
            needed = max(0, ceil(low + PAD - x), ceil(y - (high - PAD)))
            if needed > worst[0]:
                worst = (needed, i, j)
            if needed > PAD:
                misses.append([i, j])
    return {
        "needed_fs": worst[0],
        "limiting_edge_bin": list(worst[1:]) if worst[0] else None,
        "uncovered": misses,
        "covered": not misses,
    }
