"""Corrupt copies of real receipts, including the proof and the late audit."""

import copy
import sys
import unittest
from fractions import Fraction as Q
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import primitive
import readback as rd


class Receipts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.freeze = rd.public_file("frozen.json")["freeze"]
        cls.selection = rd.public_file("choices.json.z")
        cls.extra = rd.public_file("audit.json.z")

    def test_separation(self):
        # Selection must not even read the future archive.
        load = rd.public_file

        def stop_at_selection(name):
            self.assertNotIn("audit", name)
            return load(name)

        with mock.patch.object(rd, "public_file", stop_at_selection):
            earlier, partial = rd.public()
        after, full = rd.public(True)
        self.assertEqual([d["first_stage"] for d in earlier.values()], [7, 5, 5])
        for label, record in earlier.items():
            self.assertEqual(after[label]["winners"], [record["chosen"]])
            self.assertGreater(Q(record["first_margin_ps"]), 0)
            self.assertEqual(len(record["minimal_witness"]), 5)
            self.assertEqual(
                sum(map(len, partial[label].values())), record["first_stage"]
            )
            self.assertEqual(sum(map(len, full[label].values())), 9)
            for name, seed in record["minimal_witness"]:
                part = copy.deepcopy(partial[label])
                for design, line in part.items():
                    for s in list(line):
                        if [design, s] not in record["minimal_witness"]:
                            del line[s]
                self.assertTrue(rd.safe(part, record["chosen"], 3))
                del part[name][seed]
                self.assertFalse(rd.safe(part, record["chosen"], 3))

    def test_tampering(self):
        for lab in self.selection:
            for mode in (
                "drop",
                "reorder",
                "decision",
                "settings",
                "job",
                "foreign",
                "menu",
                "seed",
                "audit",
                "late",
                "prior",
                "winner",
                "bounds",
                "counter",
            ):
                with self.subTest(family=lab, defect=mode):
                    source, before, later = copy.deepcopy(
                        [d[lab] for d in (self.freeze, self.selection, self.extra)]
                    )
                    listing = before["reports"]
                    record = before["declaration"]
                    if mode == "drop":
                        listing.pop()
                    elif mode == "reorder":
                        listing[0], listing[1] = listing[1], listing[0]
                    elif mode == "decision":
                        record["decision"]["choice"] = "Foreign"
                    elif mode == "settings":
                        source["plan"]["limit_ppm"] = False
                    elif mode == "job":
                        listing[1]["request"]["map_sha256"] = "0" * 64
                    elif mode == "foreign":
                        listing[0]["answer"] = listing[1]["answer"]
                    elif mode == "menu":
                        record["decision"]["menu"] += "\nforged,s17,1,1\n"
                    elif mode == "seed":
                        listing[0]["request"]["seed"] += 1
                    elif mode == "audit":
                        later["reports"].pop()
                    elif mode == "late":
                        listing.append(later["reports"][0])
                    elif mode == "prior":
                        later["reports"][0]["request"]["prior_sha256"] = "f" * 64
                    elif mode == "counter":
                        record["measurements"] = 1
                    elif mode == "winner":
                        later["declaration"]["original_choice"] = "Unknown"
                    elif mode == "bounds":
                        record["events"][1]["before_high"] += 1
                    with self.assertRaises(ValueError):
                        rd.examine(source, before, later)

    def test_timing(self):
        answer = self.selection["complex"]["reports"][0]["answer"]
        for key in ("start", "end", "period", "sha256"):
            with self.subTest(field=key), self.assertRaises(ValueError):
                rd.period({**answer, key: "x"})
        raw = answer["text"].replace("34.299434661865234", "32.299434661865234")
        self.assertNotEqual(raw, answer["text"])
        with self.assertRaisesRegex(ValueError, "path total"):
            rd.period({**answer, "text": raw, "sha256": rd.sha(raw.encode())})
        with self.assertRaises(ValueError):
            rd.load('{"clock":1,"clock":2}')

    def test_published_stage_digests(self):
        for name in rd.DIGEST:
            raw = (HERE / name).read_bytes()
            with (
                mock.patch.object(Path, "read_bytes", return_value=raw + b"\x00"),
                self.assertRaisesRegex(ValueError, "public reports"),
            ):
                rd.public_file(name)

    def test_cell_mismatch(self):
        _, pack = primitive.load()
        graph = pack["mask"]["Loop"]["graph"]
        expected = primitive.reference("mask")
        primitive.verify(graph, "mask", expected)
        changed = copy.deepcopy(graph)
        changed["nets"]["y"][0] = "0"
        with self.assertRaisesRegex(ValueError, "wrong bit 0"):
            primitive.verify(changed, "mask", expected)
        for cell in graph["cells"]:
            if cell[0] == "SB_LUT4":
                cell[0] = "unexpected"
                break
        with self.assertRaisesRegex(ValueError, "LUT"):
            primitive.verify(graph, "mask", expected)


if __name__ == "__main__":
    unittest.main()
