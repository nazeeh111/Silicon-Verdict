"""Recheck the registered cases offline and reject superficially correct controls."""

import json
import unittest
import zlib
from collections import Counter
from copy import deepcopy
from decimal import Decimal

from benchmark.trace.bitproof import Diagram
from manufacturing.records import digest, formatted

from . import check_cover, corpus, design, project, verify

ROOT = design.HERE / "records"


class Control(unittest.TestCase):
    def test_manifest(self):
        self.assertEqual(project.manifest(), project.LOCK.read_bytes())
        for layout in project.MODES:
            files = project.files(layout)
            for key in ("test/xunit.py", "docs/info.md", "src/project.v"):
                self.assertIn(key, files)
            self.assertIn(project.SIGNATURE, files["test/xunit.py"])
            self.assertIn("4'he,invalid", files["src/project.v"])
            self.assertIn("E4", files["docs/info.md"])
        with self.assertRaisesRegex(ValueError, "unregistered"):
            project.split("carrybase")

    def test_target_census(self):
        totals = corpus.census()
        self.assertEqual(
            [sum(totals[g, j] for g in ("six", "transfer")) for j in range(4)],
            [174, 483, 594, 3285],
        )
        self.assertEqual(totals["one_polarity"], 3459)
        self.assertEqual(totals["unchanged"], 174)

    def test_swapped_and_legacy(self):
        t, group = next((t, g) for t, g in corpus.cases() if t.setting == 1)
        data = b"".join(map(corpus.scans, group))
        self.assertEqual(len(data), 432)
        self.assertEqual({len(u.steps()) for u in group}, {124})
        self.assertEqual({sum(s.edge for s in u.steps()) for u in group}, {16})
        self.assertEqual(group[0].control ^ group[2].control, 128)
        self.assertEqual(group[0].control ^ group[1].control, 64)
        corpus.evaluate(t, group, data)
        # Make forward and reverse reads agree on the wrong legacy tag.
        old = bytearray(data)
        old[26] = old[27] = 0xD1
        with self.assertRaisesRegex(ValueError, "register bank"):
            corpus.evaluate(t, group, bytes(old))
        wrong = corpus.four(group[0].a, group[0].q, t.initial, 2)
        with self.assertRaisesRegex(ValueError, "operands or mode"):
            corpus.evaluate(t, wrong, b"".join(map(corpus.scans, wrong)))
        with self.assertRaisesRegex(ValueError, "register bank"):
            corpus.evaluate(t, group, data[:216] + data[324:] + data[216:324])

    def test_address_restriction(self):
        # Early reference code erroneously forced reply bits four and five
        # on every address. Prove all other responses are exactly preserved.
        d = Diagram()
        pins, old = verify.variables(d)
        versions = [
            verify.reference(d, "carryfliptile", pins, old, v) for v in design.VARIANTS
        ]
        self.assertEqual(versions[0][0], versions[1][0])
        self.assertEqual(versions[1][1], versions[2][1])
        diff = [
            d.gate("^", u, v)
            for u, v in zip(versions[0][1], versions[1][1], strict=True)
        ]
        for on in (0, 1):
            for cmd in range(256):
                word = sum(
                    d.evaluate(b, on << 2 | cmd << 3) << i for i, b in enumerate(diff)
                )
                self.assertEqual(word, 0x30 if cmd == 26 and on else 0)

    def test_frozen_schedules(self):
        doc = json.loads((ROOT / "schedules.json").read_bytes())
        check = check_cover.verify(doc)
        self.assertEqual(
            check["fitted"],
            {"commands": 4464, "units": 279, "ordered_checks": 4536, "empty_rows": 3},
        )
        self.assertEqual(
            check["portable"],
            {"commands": 11424, "units": 714, "ordered_checks": 74784},
        )
        v = deepcopy(doc)
        v["fitted"][0] = []
        with self.assertRaisesRegex(ValueError, "unused label"):
            check_cover.verify(v)
        v = deepcopy(doc)
        v["portable"][1] = v["portable"][1][1:]
        with self.assertRaisesRegex(ValueError, "missing portable"):
            check_cover.verify(v)
        v = deepcopy(doc)
        v["physical"] = True
        with self.assertRaisesRegex(ValueError, "scope"):
            check_cover.verify(v)

    def test_area_receipts(self):
        base = ROOT / "maps"
        report = json.loads((base / "proof.json").read_bytes())
        self.assertIs(report["complete"], True)
        self.assertIs(report["physical"], False)
        self.assertEqual(len(report["rows"]), 18)
        tested = Counter()
        for mode in design.MODES:
            area = {}
            for variant in design.VARIANTS:
                item = report["rows"][mode + "/" + variant]
                record = (base / mode / (variant + ".json")).read_bytes()
                net = zlib.decompress((base / mode / (variant + ".v.z")).read_bytes())
                mapped = json.loads(record)
                self.assertEqual(record, formatted(mapped))
                self.assertEqual(item["receipt"], digest(record))
                self.assertEqual(item["net"], digest(net))
                self.assertEqual(item["area_um2"], mapped["area_um2"])
                self.assertEqual(
                    mapped["source"], digest(design.rtl(mode, variant).encode())
                )
                self.assertEqual(mapped["variant"], variant)
                self.assertEqual(mapped["mode"], mode)
                self.assertEqual(mapped["experiment"], design.FREEZE)
                self.assertIs(mapped["physical"], False)
                self.assertIs(mapped["approved"], False)
                self.assertEqual(mapped["decision"], "HOLD")
                area[variant] = Decimal(item["area_um2"])
                proof = item["proof"]
                self.assertEqual(
                    [
                        proof[k]
                        for k in (
                            "independent_bits",
                            "state_functions",
                            "output_functions",
                        )
                    ],
                    [161, 142, 24],
                )
                tested[variant] += len(proof["counterexamples"])
            delta = area["matched"] - area["tagged"]
            change = report["comparison"][mode]
            self.assertEqual(Decimal(change["delta_um2"]), delta)
            self.assertEqual(
                change["at_most_three_percent"], delta * 100 <= 3 * area["tagged"]
            )
        self.assertEqual(tested, {"published": 12, "tagged": 18, "matched": 36})
