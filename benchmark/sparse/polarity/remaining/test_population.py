"""Reconstruct the complement population without depending on the sampling loop."""

import json
import unittest

from ...fir import domain
from .. import frame as earlier
from . import population as P


class Remainder(unittest.TestCase):
    def test_exhaustive_partition(self):
        prior = json.loads(earlier.FRAME.read_bytes())["coefficients"]
        seen = dict(prior)
        meta, jobs = P.tasks()
        self.assertFalse(meta["physical"] or meta["approved"])
        self.assertEqual(len(meta["source"]), 480)
        for j, k in enumerate(P.PARTS):
            names = set()
            entries = P.mappings(k)
            self.assertEqual(len(entries), 160)
            for key, (i, v, text) in entries.items():
                task = key.split("-")[0]
                self.assertNotIn(task, prior)
                names.add(task)
                free = [w for w in range(8) if f"p{i}v{w}" not in prior]
                self.assertIn(v, free[2 * j : 2 * j + 2])
                self.assertEqual(meta["source"][key], P.lock.digest(text))
                self.assertEqual(jobs[key], entries[key])
            self.assertEqual(len(names), 16)
        for key, r in meta["cases"].items():
            self.assertNotIn(key, seen)
            self.assertEqual(len(r["labels"]), 12)
            self.assertEqual(len(set(r["labels"].values())), 10)
            seen[key] = r["coefficients"]
        self.assertEqual(set(seen), {f"p{i}v{v}" for i in range(8) for v in range(8)})
        self.assertEqual(len(set(map(tuple, seen.values()))), 64)
        for k, c in seen.items():
            a, b, x, y = c
            self.assertTrue(abs(a) == abs(y) and abs(b) == abs(x) and a * b * x * y < 0)
            for word in (0, 1, 0xFFFFFF, 0xABCDEF, 0x3210FA):
                self.assertEqual(
                    domain.scalar(c, word),
                    domain.scalar((a, b, x, -y), word ^ (63 << 18)),
                )

    def test_workflow_and_mapping_share_the_population(self):
        from . import map as producer

        manifest = P.sha(P.FRAME)
        self.assertEqual(producer.identity("map-a", {})["population"], manifest)
        root = P.HOME.parents[3]
        command = (
            "echo '"
            + manifest
            + "  "
            + P.FRAME.relative_to(root).as_posix()
            + "' | sha256sum -c -"
        )
        self.assertEqual(
            (root / ".github/workflows/reproduce.yml").read_text().count(command), 1
        )

    def test_deny_routing(self):
        with self.assertRaises(ValueError):
            P.mappings("a")


if __name__ == "__main__":
    unittest.main()
