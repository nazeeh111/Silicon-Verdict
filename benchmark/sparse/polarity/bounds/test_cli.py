"""Exercise the standalone file interface, including an attaining interior point."""

import json
import unittest
from fractions import Fraction as Q

from . import cases, cli, example, reference


class Portable(unittest.TestCase):
    def setUp(self):
        self.input = (cases.ROOT / "crossing.json").read_bytes()
        self.report = (cases.ROOT / "crossing.proof.json").read_bytes()

    def test_independent_example(self):
        self.assertEqual(cli.create(self.input), self.report)
        self.assertEqual(cli.confirm(self.input, self.report), (8, Q(17, 2)))
        self.assertEqual(json.loads(self.report)["forward"]["offset_fs"]["x"], "1/2")

    def test_stored_task(self):
        case = (cases.ROOT / "p4v3.json").read_bytes()
        self.assertEqual(case, example.render())
        self.assertEqual(cli.confirm(case, cli.create(case)), (88501, 88501))

    def test_scope_and_input(self):
        with self.assertRaisesRegex(ValueError, "input"):
            cli.confirm(self.input + b" ", self.report)
        for fld in ("approved", "physical", "input_sha256"):
            doc = json.loads(self.report)
            doc[fld] = True
            with self.assertRaisesRegex(ValueError, "evidence"):
                cli.confirm(self.input, json.dumps(doc))
        doc = json.loads(self.report)
        doc["bounds_fs"][1] = "8"
        with self.assertRaisesRegex(ValueError, "interval"):
            cli.confirm(self.input, json.dumps(doc))

    def test_invalid_witnesses(self):
        for change in ("weak", "absent", "duplicate", "nonoptimal", "fraction"):
            d = json.loads(self.report)
            f = d["forward"]
            if change == "weak":
                for item in f["walks"]:
                    item[2] = ["x", "x"]
            elif change == "absent":
                f["walks"].pop()
            elif change == "duplicate":
                f["walks"].append(f["walks"][0])
            elif change == "nonoptimal":
                f["offset_fs"]["x"] = "1"
            else:
                f["offset_fs"]["x"] = "2/4"
            with self.assertRaises(ValueError):
                cli.confirm(self.input, json.dumps(d))

    def test_invalid_datasets(self):
        for wrong in (
            self.input.replace(b'"first":', b'"first":"b","first":'),
            self.input.replace(b'"x": [0, 1]', b'"x": [1, 0]'),
            self.input.replace(b'"x": [0, 1]', b'"x": [false, 1]'),
            self.input.replace(b"12, 12", b"12, 12.5"),
            self.input.replace(b"12, 12", b"12"),
        ):
            with self.assertRaises(ValueError):
                cli.create(wrong)

    def test_reference_rejects_mutated_threshold(self):
        data = cases.load()["combined"]["pooled"]
        report = json.loads((cases.ROOT / "summary.json").read_bytes())
        model = report["cohorts"]["combined"]["pooled"]["models"]["cell"]
        model["tie_radius_fs"] = "1"
        with self.assertRaises(ValueError):
            reference.check_product(data, "cell", model)


if __name__ == "__main__":
    unittest.main()
