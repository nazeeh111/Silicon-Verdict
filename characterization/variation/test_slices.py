"""No device observations. Synthetic counterexamples and structural pack checks."""

from unittest import TestCase

from characterization.transient import simulator

from . import cohort as c
from . import readout


def synthetic():
    def ramp(t, center):
        return 1.2 * min(1, max(0, (t - center + 25) / 50))

    data = []
    for t in range(0, 4201, 5):
        test = ramp(t, 425) - ramp(t, 1475)
        a = 1.2 - ramp(t, 625) + ramp(t, 1675)
        data.append(
            [t * 1e-12, test, a, a]
            + [v for j in range(8) for v in (ramp(t, 600), ramp(t, 1000 + j * 5))]
        )
    cols = [
        "pattern",
        "check0",
        "check1",
        *(k + str(i) for i in c.LANES for k in ("q", "d")),
    ]
    meta = {
        "columns": cols,
        "lanes": [{"lane": j, "q_before": 0, "d_before": 0} for j in c.LANES],
    }
    return (
        data,
        meta,
        {"quality": "base", "card": "global"},
        {"labels": cols, "wave": simulator.pack("artificial")},
    )


class Check(TestCase):
    def test_schedule(self):
        source = c.select()
        self.assertEqual(source[0]["opposite_at_every_corner"], 248)
        self.assertEqual(len(c.path_draws()), 24)
        self.assertEqual(len(list(c.tags())), 102)
        for level, row in source[2].items():
            b, q, r = row["states"]
            self.assertEqual((b ^ q).bit_count(), 1)
            self.assertEqual(q, (21 * row["a"] + 25 * b) % 256)
            self.assertEqual(r, (21 * row["a"] + 25 * q) % 256)
            for m in c.LAYOUTS:
                for path in c.paths(m, level):
                    self.assertEqual(path["path"][0][1], int(bool(b & (b ^ q))))
                    self.assertEqual(path["path"][-1][1], (q >> row["bit"]) & 1)
                    self.assertNotEqual(path["path"][-1][1], (r >> row["bit"]) & 1)

    def test_clean_ramp(self):
        sample, meta, job, receipt = synthetic()
        result = readout.read(sample, meta, job, receipt)
        self.assertTrue(result["qualified"])
        self.assertEqual(
            [z[2] for z in result["lanes_fs"]], [400000 + 5000 * i for i in range(8)]
        )
        self.assertFalse(
            readout.read(sample, meta, {**job, "card": "local"}, receipt)["qualified"]
        )
        self.assertEqual(result["checks_fs"], [[200000, 200000], [200000, 200000]])

    def test_corrupt(self):
        for kind in (
            "clock",
            "veto",
            "polarity",
            "short",
            "duplicate",
            "extra",
            "alignment",
            "gap",
        ):
            sample, meta, job, receipt = synthetic()
            if kind == "clock":
                sample[40][1] = 1.2
            if kind == "veto":
                sample[28][3] = 0
            if kind == "polarity":
                meta["lanes"][1]["d_before"] = 1
            if kind == "short":
                sample.pop()
            if kind == "duplicate":
                sample[201][5] = 0.6
            if kind == "extra":
                sample[48][5] = 1.2
            if kind == "alignment":
                sample[120][4] = 0.5
            if kind == "gap":
                del sample[15]
            with self.subTest(effect=kind), self.assertRaises(ValueError):
                readout.read(sample, meta, job, receipt)

    def test_repeat(self):
        sample = readout.read(*synthetic())
        table = {
            (m, i, q): dict(sample, wave_hash=f"{m}-{seed}-{q}")
            for m, i, seed, q in c.tags()
        }
        records = readout.merge(table)
        self.assertEqual(len(records), 49)
        table["local", 24, "base"]["wave_hash"] = "corrupt"
        with self.assertRaisesRegex(ValueError, "repeated seed"):
            readout.merge(table)
