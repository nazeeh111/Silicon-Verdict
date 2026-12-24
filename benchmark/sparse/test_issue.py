"""Static cross-checks of the two real inference records and the resulting job lists."""

import unittest
from itertools import product

from . import identity, issue, lock, population, rtl, vectors
from .program import MODES, bits


class Trial(unittest.TestCase):
    def test_both_records(self):
        data = issue.replay()
        self.assertIs(data["record_identical"], False)
        self.assertEqual(data["first_changed"], 32)
        self.assertEqual(data["first"]["methods"], data["replay"]["methods"])
        for k in MODES:
            stats = data["first"]["methods"][k]
            self.assertEqual(
                stats["per_family"], [8 if k == "contract" else 0, 8, 8, 8]
            )
        trials = [issue.read(run) for run in ("first", "replay")]
        (a, _), (b, _) = trials
        for left, right in zip(
            a["programs.json"]["groups"], b["programs.json"]["groups"], strict=True
        ):
            self.assertEqual(left["visits"], right["visits"])
            for x, y in zip(left["cases"], right["cases"], strict=True):
                self.assertEqual(x["calls"], y["calls"])
                self.assertEqual(
                    [v["charge"] for v in x["programs"]],
                    [v["charge"] for v in y["programs"]],
                )
        a, b = [z[1] for z in trials]
        drift = identity.compare(a, b)
        self.assertEqual(drift["sparse"]["permutation"], 6)
        self.assertEqual(drift["dense"]["permutation"], 8)
        self.assertEqual(drift["shift"]["permutation"], 6)
        self.assertEqual(drift["shift"]["instruction_order"], 4)
        self.assertEqual(drift["contract"]["other"], 8)
        for k, x in a.items():
            if x is not None:
                identity.form(x, tuple(range(k[0] + 3)))
                identity.form(b[k], tuple(range(k[0] + 3)))

    def test_preserved_tasks(self):
        for p, m in product(range(4), range(8)):
            names = identity.renamings(p, m)
            self.assertEqual(len(set(names)), len(names))
            for perm in names:
                for row in range(8 << p):
                    shuffled = sum(((row >> k) & 1) << j for j, k in enumerate(perm))
                    self.assertEqual(bits(p, m, row), bits(p, m, shuffled))

    def test_frames(self):
        frame = lock.check()
        self.assertEqual(frame["jobs"], 198)
        jobs = population.jobs()
        self.assertEqual(
            [sum(q == p for q, _, _ in jobs.values()) for p in range(4)],
            [42, 50, 58, 66],
        )
        touched = set()
        for run in ("first", "replay"):
            _, chosen = issue.read(run)
            links = population.candidates(run)
            self.assertEqual(len(links), 256)
            self.assertEqual(sum(v is None for v in links.values()), 24)
            for task in product(range(4), range(8), lock.METHODS):
                record = links[lock.label(*task)]
                if task in chosen and chosen[task] is None:
                    self.assertIsNone(record)
                    continue
                text = rtl.source(*task, chosen.get(task))
                self.assertEqual(jobs[record["job"]], (*task[:2], text))
                self.assertEqual(lock.digest(text), record["source"])
                touched.add(record["job"])
        self.assertEqual(touched, set(jobs))

    def test_mixed_inputs(self):
        for p, m in product(range(4), range(8)):
            rows = vectors.rows(p)
            self.assertEqual(len(rows), 65536)
            for i, row in enumerate(rows[: 8 << p]):
                self.assertEqual(vectors.total(p, m, row), 255 * bits(p, m, i))
            for i in (0, 63, 64, 117, 499, 1759, 4095):
                row = rows[i]
                value = int.from_bytes(row, "little")
                scalar = sum(
                    bits(p, m, sum(((b >> h) & 1) << j for j, b in enumerate(row))) << h
                    for h in range(8)
                )
                self.assertEqual(vectors.total(p, m, row), scalar)
                self.assertEqual(
                    int(vectors.hex_file(p, m).splitlines()[i], 16),
                    (scalar << rtl.width(p)) | value,
                )
