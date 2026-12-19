"""Control tests for statement, inputs, closed selection and checker faults."""

import copy
import unittest

from . import fixed as f
from . import functional, hardware, issue, truth
from .experts import baseline


class CutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = issue.read()
        cls.sample = cls.data["draw"]["sample"]
        cls.source = cls.data["screen"]["plus"]

    def test_frames(self):
        sample, pool = f.draw()
        groups = self.data["draw"]
        self.assertEqual([f.task(*z) for z in sample], self.sample)
        self.assertEqual(self.sample[0], "k123x125")
        self.assertTrue(set(groups["stress"]) <= {f.task(*z) for z in pool})
        self.assertFalse(set(groups["stress"]) & set(self.sample))
        self.assertEqual(len(groups["stress"]), 8)
        self.assertEqual(self.data["strict_in_pool"], 9)
        for t in groups["stress"]:
            a, b = (self.data["screen"][t]["covers"][k] for k in ("zero", "quantized"))
            self.assertLess((a["units"] - b["units"]) * (a["depth"] - b["depth"]), 0)

    def test_no_replacement(self):
        frame = self.data["screen"].copy()
        del frame[self.sample[-1]]
        with self.assertRaisesRegex(ValueError, "unaccounted"):
            f.selection(frame)

    def test_closed_search(self):
        self.assertEqual(
            baseline(1, -1, "joint")["search_score"], [1, 1, 8, 0, 1, 0, 1]
        )
        p = baseline(123, 125, "parity")
        self.assertEqual(p["word_addsub"], 4)
        self.assertIn("(a[0] ^ b[0])", p["rtl"])

    def test_shuffled_pins_fail(self):
        s = (
            self.source["aag"]
            .replace("i0 a[0]", "i0 a[1]")
            .replace("i1 a[1]", "i1 a[0]")
        )
        with self.assertRaisesRegex(ValueError, "wrong bit"):
            truth.graph(1, 1, s)

    def test_function_error(self):
        src = copy.deepcopy(self.source)
        w = src["covers"]["zero"]
        w["rtl"] = w["rtl"].replace("^", "&", 1)
        w["source_sha256"] = f.sha(w["rtl"].encode())
        with self.assertRaisesRegex(ValueError, "wrong bit"):
            issue.proof(src)

    def test_cycle(self):
        text = (
            f.HEAD
            + "wire tr_2;\nassign tr_2 = ~tr_2;\n"
            + "".join(f"assign y[{j}] = tr_2;\n" for j in range(8))
            + "endmodule\n"
        )
        with self.assertRaisesRegex(ValueError, "circular"):
            truth.equations(1, -1, text)

    def test_rounding(self):
        import json

        from . import contract as c

        w = json.loads(c.WITNESS.read_bytes())
        c.validate(w)
        rows = w["calculation"]
        self.assertEqual(w["changed_initial_picks"], [68])
        a, b = (rows[k]["values"] for k in ("separate", "fused"))
        self.assertEqual(b["259"]["sum"], b["263"]["sum"])
        self.assertLess(float.fromhex(a["263"]["sum"]), float.fromhex(a["259"]["sum"]))
        rows["separate"]["pick"] = 259
        with self.assertRaisesRegex(ValueError, "wrong choice"):
            c.validate(w)

    def test_alternate_stays_out_of_population(self):
        alt = hardware.diagnostic(self.data)
        t = "k89x105"
        self.assertEqual(len(alt["issued"]), 26)
        self.assertEqual(alt["draw"], self.data["draw"])
        self.assertIsNot(alt["issued"][t], self.data["issued"][t])
        self.assertEqual(
            [
                m
                for m in f.LABELS
                if alt["issued"][t]["sources"][m]
                != self.data["issued"][t]["sources"][m]
            ],
            ["zero"],
        )
        self.assertEqual(
            self.data["issued"][t]["sources"]["zero"]["source_sha256"][:8], "35f41df8"
        )
        self.assertEqual(
            alt["issued"][t]["sources"]["zero"]["source_sha256"][:8], "eca5be40"
        )

    def test_specific_def_checker(self):
        self.assertEqual(hardware.net_check.binding.sha(b"hello"), f.sha(b"hello"))
        self.assertEqual(hardware.net_check.binding.ROOT, f.ROOT)

    def test_context_restoration(self):
        original = hardware.p.flow.wrapper
        with hardware.context(self.data) as p:
            self.assertEqual(len(p.JOBS), 182)
            self.assertIn("8'd255*b", p.reader.wrapper(1, -1)[1])
            self.assertIn("a - b", p.circuits.designs.miter("minus"))
            with self.assertRaisesRegex(ValueError, "simulation required"):
                p.Graph(1, -1, "joint").exhaustive()
        self.assertIs(hardware.p.flow.wrapper, original)
        self.assertNotIn("minus", hardware.p.circuits.designs.TASKS)

    def test_all_labels(self):
        r = self.data["issued"]["minus"]
        sig = functional.signature(r)
        self.assertEqual(sig["checks"], 458752)
        self.assertEqual(
            sig["expected"],
            "3a65bb13c9ac39a926c4635022fb6b1969db468b8bbd1c0ba9265c0625fbb0b2",
        )
        self.assertEqual(functional.bench(r).count(" !== expected)"), 7)


if __name__ == "__main__":
    unittest.main()
