"""Exercise simulated probe sampling, clamps and the published input inventory."""

import unittest

from . import forecast as f
from . import run, taps


def synthetic(level, force):
    # Deliberate test fixture only. Each edge has a known half-rail crossing.
    case = {
        "corner": "tt",
        "level": level,
        "set": "clamp" if force else "natural",
        "q": (1 - level if force else level) << 29,
    }
    names = list(f.PINS) if force else list(f.PINS)[:-1]
    raw, columns = [], []

    def value(t, d, up):
        frac = max(0.0, min(1.0, (t - d + 30) / 60))
        return 1.2 * (frac if up else 1 - frac)

    for t in range(0, 15001, 4):
        stamp = f"{t * 1e-12:.10e}"
        vals = [
            1.2 * level,
            0,
            value(t, 5301, 1),
            1.2,
            0,
            value(t, 5401, 0),
            0,
            value(t, 5405, 0),
            value(t, 5503, 1),
        ]
        if force:
            vals.append(1.2 * (1 - level))
        columns.append(stamp + " " + " ".join(f"{x:.10e}" for x in vals))
        raw.append(stamp + " 0")
    return (
        "\n".join(raw),
        "\n".join(columns),
        {"case": case, "taps": names},
        {"rows": len(raw), "endpoints": {"29": {"crossings_fs": [5504000]}}},
    )


class Probes(unittest.TestCase):
    def test_direction(self):
        for level in (0, 1):
            for force in (False, True):
                result = taps.read(*synthetic(level, force))
                self.assertEqual(
                    result["edges"]["B1"], [[5301000, 1, 5300000, 5304000]]
                )
                self.assertEqual(
                    result["segment_fs"],
                    {"B1_Y": 100000, "wire_Y": 4000, "nor": 98000, "wire_D": 1000},
                )

    def test_edits(self):
        raw, columns, settings, summary = synthetic(0, True)
        for change in ("time", "rail", "destination", "original_pin", "missing"):
            lines = columns.splitlines()
            point = lines[0].split()
            if change == "time":
                point[0] = "4e-12"
            if change == "rail":
                point[2] = "1.2"
            if change == "destination":
                point[6] = "0"
            if change == "original_pin":
                point[-1] = "0"
            if change == "missing":
                point.pop()
            lines[0] = " ".join(point)
            with self.subTest(change=change), self.assertRaises(ValueError):
                taps.read(raw, "\n".join(lines), settings, summary)

    def test_schedule(self):
        self.assertEqual(
            len({h for name in f.JOBS for h in run.request(name)["decks"].values()}), 40
        )
        for group in f.JOBS:
            cases = list(f.entries(group).values())
            for a, b in zip(cases[::2], cases[1::2], strict=True):
                self.assertEqual((a["level"], b["level"]), (0, 1))
                for k in ("class", "corner", "grid", "set", "ones"):
                    self.assertEqual(a[k], b[k])


if __name__ == "__main__":
    unittest.main()
