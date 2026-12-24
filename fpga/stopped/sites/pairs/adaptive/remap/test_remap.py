"""Controls on graph transfer, command proofs, support and the fifth input."""

import gzip
import json
import unittest

from . import audit, formal, guards, record, score


class Controls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = record.BASE
        cls.programs = score.graphs()

    def test_original_costs(self):
        score.development()

    def test_address_range(self):
        # Input number, not merely the operand, selects a response.
        g, fix = self.programs
        data = guards.read("exchange4", self.base / "exchange4")
        a = dict(data)[0, 0]
        b = dict(data)[22, 0]
        self.assertEqual(tuple(x[:256] for x in a[:8]), tuple(x[:256] for x in b[:8]))
        self.assertNotEqual(guards.at(a, 256)[:8], guards.at(b, 256)[:8])
        for x in (*guards.FIRST, *fix["protected"]):
            self.assertEqual(guards.at(a, x)[:8], guards.at(b, x)[:8])
        self.assertEqual(
            score.path("exchange4", a[:8], g["joint"], None),
            score.path("exchange4", b[:8], g["joint"], None),
        )

    def test_signal_only(self):
        graph = self.programs[0]["joint"]
        data = dict(guards.read("four", self.base / "four"))
        good, pair, off = (data[k] for k in ((0, 0), (9, 11), (30, 0)))
        for x in guards.FIRST:
            self.assertEqual(guards.at(good, x), guards.at(pair, x))
        self.assertNotEqual(guards.at(good, 10), guards.at(pair, 10))
        hist, flags = score.path("four", off[:8], graph, None)
        self.assertEqual(flags, ["unsupported"] * 5)
        self.assertEqual(len(hist[-1]), 1)

    def test_budget_accounting(self):
        for mode in ("four", "exchange4"):
            audit.verify(mode, self.base / mode)
            report = json.loads((self.base / mode / "score.json").read_bytes())
            q = report["strategies"]["joint"]["at_budget"][-1]["classes"]
            self.assertEqual(
                (q["singleton"], q["collision"], q["unsupported"]),
                {"four": (166, 98, 189), "exchange4": (135, 98, 164)}[mode],
            )

    def test_unsupported_mode(self):
        raw = [bytes(65536)] * 8
        toy = [{"x": 3, "next": {"00" * 8: [500]}}]
        trace, flags = score.path("four", raw, toy, None)
        self.assertEqual(flags, ["other_image"] * 5)
        self.assertEqual(len(trace[-1]), 1)
        with self.assertRaisesRegex(ValueError, "non-forward"):
            score.path("four", raw, [{"x": 12, "next": {"00" * 8: 0}}], None)
        with self.assertRaisesRegex(ValueError, "repeated"):
            score.path("four", raw, None, [2, 2])

    def test_command_proofs(self):
        for mode in ("four", "exchange4"):
            data = record.read((self.base / mode / "experiment.tar.gz").read_bytes())
            for altered in (True, False):
                log = data["inverted.log" if altered else "unaltered.log"].decode(
                    "ascii"
                )
                formal.verify_result(log, altered)
                with self.assertRaisesRegex(ValueError, "outcome"):
                    formal.verify_result(log, not altered)
                with self.assertRaisesRegex(ValueError, "outcome"):
                    formal.verify_result(
                        log.replace("No constraints for initial state found.", ""),
                        altered,
                    )

    def test_container(self):
        data = (self.base / "four/experiment.tar.gz").read_bytes()
        for blob in (data + data, data[:-1], gzip.compress(b"x" * 8_000_004)):
            with self.assertRaisesRegex(ValueError, "package size"):
                record.read(blob)
        bad = record.read(data)
        bad["route.json"] = b'{"private":"/Users/fixture/cache"}'
        with self.assertRaisesRegex(ValueError, "local path"):
            record.archive(bad)
        with self.assertRaisesRegex(ValueError, "unregistered file"):
            record.archive({**bad, "other": b"no"})

    def test_cover(self):
        masks = [bytes([1, 0, 1, 0]), bytes([0, 1, 0, 1])]
        self.assertEqual(guards.minimum(masks, ())["witness"], [0, 1])
        self.assertEqual(guards.minimum(masks, (0,))["witness"], [1, 2])
        self.assertEqual(guards.minimum([], ())["minimum"], 0)
        with self.assertRaisesRegex(ValueError, "unobservable"):
            guards.minimum(masks, (0, 2))

    def test_guards(self):
        expected = guards.OUTPUT.read_bytes()
        self.assertEqual(expected, guards.generate())
        doc = json.loads(expected)
        # Direct finite-domain evaluation independent of masks and solver.
        feasible = set(range(65536)) - set(guards.FIRST)
        total = 0
        for mode, result in doc["images"].items():
            raw = dict(guards.read(mode, self.base / mode))
            healthy = raw[0, 0]
            for probe in result["challengers"]:
                total += 1
                target = raw[tuple(probe["pair"])]
                feasible = {
                    x
                    for x in feasible
                    if any(
                        u[x] != v[x]
                        for u, v in zip(healthy[:8], target[:8], strict=True)
                    )
                }
        self.assertGreater(total, 0)
        if feasible:
            self.assertEqual(doc["supplement"]["witness"], [min(feasible)])
        else:
            self.assertGreaterEqual(doc["supplement"]["minimum"], 2)
        self.assertEqual(doc["supplement"]["successful_singles"], len(feasible))
