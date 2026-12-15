"""Protect the numerical matrix and equality of all other deck bytes."""

import unittest

from scripts.archive_run import LIMIT, archive_limit

from . import protocol as p

DECK = """test
.option reltol=1e-4 abstol=1e-14 vntol=1e-7
VDD rail 0 1.08
.control
tran 8p 83221p 0 8p
.endc
.end
"""


class Refine(unittest.TestCase):
    def test_only_two_changes(self):
        for key in p.NEW:
            self.assertEqual(
                p.convert(DECK, key, 83221),
                DECK.replace("1e-4", p.ALL[key][1]).replace(
                    "8p", str(p.ALL[key][0]) + "p"
                ),
            )
        for wrong in (
            DECK + DECK,
            DECK.replace("1e-4", "1e-5"),
            DECK.replace("83221p", "83222p"),
            DECK + ".option alt=1\n",
        ):
            with self.assertRaises(ValueError):
                p.convert(wrong, "step2tight", 83221)
        for known in p.HISTORICAL:
            with self.assertRaises(ValueError):
                p.convert(DECK, known, 83221)

    def test_scope_and_anchors(self):
        d = p.fixed()
        lock = p.prior.src.check.document(p.prior.FROZEN, p.prior.LOCK)
        self.assertEqual(
            set(p.NEW), {"step2loose", "step2tight", "step4loose", "step8tight"}
        )
        self.assertEqual(len({v["deck"] for v in d["decks"].values()}), 8)
        for sample in ("executed", "stored"):
            original = lock["decks"][sample + "/ss/h175"]
            for key in p.NEW:
                new = d["decks"][sample + "/" + key]
                self.assertEqual(new["development"], original["deck"])
                for field in (
                    "columns",
                    "state",
                    "period_ps",
                    "cells",
                    "calls",
                    "ports",
                    "nodes",
                ):
                    self.assertEqual(new[field], original[field])
                if sample == "executed":
                    self.assertEqual(
                        new["prediction"], [0, 0, int(key != "step8tight"), 1]
                    )
                else:
                    self.assertEqual(new["prediction"], [1, 1, 0, 0])

    def test_size_bound(self):
        prefix = "audit-transient-refine-"
        self.assertEqual(archive_limit(prefix + "c" * 40), 3 * LIMIT)
        for suffix in ("", "c" * 39, "c" * 41, "G" * 40):
            self.assertEqual(archive_limit(prefix + suffix), LIMIT)
        self.assertEqual(
            archive_limit("audit-transient-headroom-" + "a" * 40), 2 * LIMIT
        )


if __name__ == "__main__":
    unittest.main()
