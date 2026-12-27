"""Recompute both tables independently using integer addition and explicit register bits."""

import csv
import hashlib
import json
import unittest
import zlib
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

from . import direction_stats as stats

BASE = Path(__file__).resolve().parent / "records"
ROOT = BASE / "directions"
N = 2**65


def read(path):
    v = path.read_bytes()
    if path.name.endswith(".z"):
        v = zlib.decompress(v)
    return list(csv.DictReader(v.decode().splitlines()))


def words():
    for j in range(4096):
        raw = hashlib.sha256(
            b"sv-visible-reference-v1/" + str(j).encode("ascii")
        ).digest()
        yield int(raw[:4].hex(), 16), int(raw[4:8].hex(), 16), raw[8] % 2


def maxima(lanes, a, q, c):
    start = a + q + c
    finish = a + q + (1 - c)
    changed = (start ^ finish) & 0xFFFFFFFF
    picks = []
    for lane in lanes:
        options = []
        for bit in range(changed.bit_length()):
            initial = (start >> bit) & 1
            if changed & (1 << bit) and (bit, initial) in lane:
                options.append((lane[bit, initial], bit, initial))
        if not options:
            return None
        picks.append(max(options))
    return picks


class Population(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = defaultdict(lambda: [{}, {}])
        cls.new = defaultdict(lambda: [{}, {}])
        for x in read(BASE / "timing/endpoints.csv.z"):
            if x["query"] == "arithmetic-0":
                data = cls.old[x["mode"], x["corner"], int(x["launch"] == "fall")]
                data[int(x["lane"])][int(x["bit"]), int(x["end_initial"])] = int(
                    x["period_fs"]
                )
        for x in read(ROOT / "slots.csv.z"):
            if x["mask"] == "0":
                data = cls.new[x["layout"], x["corner"], int(x["carry"])]
                data[int(x["lane"])][int(x["bit"]), int(x["initial"])] = int(
                    x["period_fs"]
                )
        cls.rows = read(ROOT / "classes.csv")
        cls.meta = json.loads((ROOT / "population.json").read_bytes())
        cls.samples = list(words())

    def test_direct_adding_reproduces_changes(self):
        self.assertEqual(len(self.rows), 792)
        totals = defaultdict(lambda: [0] * 10)
        for row in self.rows:
            m, t = row["layout"], row["corner"]
            c, k = int(row["carry"]), int(row["k"])
            # Q is not all zeros. Above the stop bit the two operands may overlap.
            q = 0x5A6955AA
            a = q ^ ((1 << k) - 1)
            key = m, t, c
            orig = maxima(self.old[key], a, q, c)
            new = maxima(self.new[key], a, q, c)
            x, y = new
            for j, (fs, bit, initial) in enumerate(new):
                self.assertEqual(
                    (fs, bit, initial),
                    tuple(
                        int(row[q]) for q in (f"period{j}_fs", f"bit{j}", f"start{j}")
                    ),
                )
                if orig:
                    self.assertGreaterEqual(fs, orig[j][0])

            def diff(pair, m=m):
                v = pair[0][0] - pair[1][0]
                return -v if "flip" in m else v

            delta = diff(new)
            self.assertEqual(int(row["gap_fs"]), delta)
            self.assertEqual(row["old_gap_fs"], str(diff(orig)) if orig else "")
            positions = {x[1], y[1]}
            wanted = {b: ((a + q + 1 - c) >> b) & 1 for b in positions}
            count = 2 ** (64 - k) if k == 32 else 2 ** (63 - k)
            visible = count // 2 ** len(positions)
            jointly = m.endswith("-matched") or set(wanted.values()) == {1 - c}
            self.assertEqual(
                (count, visible, visible * jointly),
                tuple(int(row[k]) for k in ["total", "visible", "joint"]),
            )
            z = totals[m, t]
            z[0] += count
            z[1] += count * delta
            z[2] += visible
            z[3] += visible * delta
            if orig:
                z[4] += count
                z[5] += count * diff(orig)
                z[6] += count * delta
                if (
                    abs(diff(orig)) > 50000
                    and abs(delta) > 50000
                    and delta * diff(orig) < 0
                ):
                    z[9] += count
            else:
                z[7] += count
                z[8] += count * delta
        self.assertEqual(len(totals), 12)
        for (m, t), z in totals.items():
            row = self.meta["layouts"][m][t]
            self.assertEqual(z[0], N)
            self.assertEqual(z[4] + z[7], N)
            for label, i, j in (
                ("exact", 1, 0),
                ("exact_visible", 3, 2),
                ("same", 6, 4),
                ("old", 5, 4),
                ("recovered", 8, 7),
            ):
                got = row["groups"][label]
                self.assertEqual(int(got["weight"]), z[j])
                self.assertEqual(Fraction(got["mean_gap_fs"]), Fraction(z[i], z[j]))
            self.assertEqual(
                Fraction(row["strict_fraction_on_old"]), Fraction(z[9], z[4])
            )
            changes = row["change_fs"]
            self.assertEqual(
                Fraction(changes["rescoring"]), Fraction(z[6] - z[5], z[4])
            )
            self.assertEqual(
                Fraction(changes["recovered_inputs"]),
                Fraction(z[1], N) - Fraction(z[6], z[4]),
            )
            self.assertEqual(
                Fraction(changes["total"]), Fraction(z[1], N) - Fraction(z[5], z[4])
            )

    def test_all_49152_unscreened_scores(self):
        for m, by_corner in self.meta["layouts"].items():
            for t, entry in by_corner.items():
                sums = defaultdict(lambda: [0, 0, 0])
                for a, q, c in self.samples:
                    x, y = maxima(self.new[m, t, c], a, q, c)
                    if "flip" in m:
                        x, y = y, x
                    gap = x[0] - y[0]
                    loss = max(0, -gap if entry["unconditional_gap_fs"] > 0 else gap)
                    post = a + q + 1 - c
                    pos = {x[1], y[1]}
                    for key, w in [
                        ("sample", 1),
                        ("sample_visible", 1),
                        ("sample_weighted", 2 ** len(pos)),
                        ("sample_joint", 1),
                    ]:
                        if key != "sample" and any(
                            not ((post ^ q) & (1 << b)) for b in pos
                        ):
                            continue
                        if (
                            key == "sample_joint"
                            and m.endswith("-tagged")
                            and any(((post >> b) & 1) != (1 - c) for b in pos)
                        ):
                            continue
                        sums[key][0] += w
                        sums[key][1] += w * gap
                        sums[key][2] += w * loss
                self.assertEqual(len(sums), 4)
                for key, (n, g, v) in sums.items():
                    obs = entry["groups"][key]
                    self.assertEqual(n, int(obs["weight"]))
                    self.assertEqual(Fraction(g, n), Fraction(obs["mean_gap_fs"]))
                    self.assertEqual(Fraction(v, n), Fraction(obs["mean_excess_fs"]))

    def test_exact_replay(self):
        report, buffer = stats.generate()
        self.assertEqual(report, self.meta)
        self.assertEqual(buffer, (ROOT / "classes.csv").read_bytes())
        for data in report["layouts"].values():
            for view in data.values():
                self.assertEqual(
                    view["groups"]["exact_weighted"], view["groups"]["exact"]
                )


if __name__ == "__main__":
    unittest.main()
