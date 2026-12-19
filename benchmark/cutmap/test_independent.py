"""Mutations that the separate reader must detect without EDA tools."""

import copy
import io
import json
import unittest
from contextlib import redirect_stdout

from . import independent as second


class ProofReader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger = second.source()
        cls.order = json.loads((second.DIR / "predictions.json").read_bytes())
        cls.verdict = json.loads((second.DIR / "verdict.json").read_bytes())
        with redirect_stdout(io.StringIO()):
            cls.report = second.physical(cls.ledger)

    def test_result_mutations(self):
        with redirect_stdout(io.StringIO()):
            second.recount(self.report, self.order, self.verdict)
        for path, inc in (
            ("summary/sample/placements", -1),
            ("summary/sample/int8_minus_zero/tt/mean_difference/percent", -1),
            ("summary/sample/int8_minus_zero/tt/stable_wins_ambiguous_losses/0", 1),
            ("tasks/k93x101/quantized/ideal_fs", -10),
            ("tasks/k93x101/quantized/tt", -10),
            ("summary/sample/int8_minus_zero/tt/box_difference/0/percent", -10),
        ):
            with self.subTest(path=path):
                report = copy.deepcopy(self.verdict)
                keys = [int(k) if k.isdecimal() else k for k in path.split("/")]
                record = report
                for key in keys[:-1]:
                    record = record[key]
                record[keys[-1]] += inc
                with redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
                    second.recount(self.report, self.order, report)

    def test_report_precision(self):
        rows = "".join(
            f"Startpoint: bankA{j} (rising edge-triggered flip-flop clocked by core)\nEndpoint: bankZ{j}\nPath Type: max\n-0.09999999 0 clock uncertainty\n17.999997 slack (MET)\n"
            for j in range(8)
        )
        self.assertEqual(second.endpoint(rows, "max"), [17999997] * 8)
        self.assertRaisesRegex(
            ValueError,
            "uncertainty",
            second.endpoint,
            rows.replace("09999999", "09999900"),
            "max",
        )
        self.assertRaisesRegex(
            ValueError,
            "duplicate",
            second.endpoint,
            rows.replace("bankZ2", "bankZ7"),
            "max",
        )


if __name__ == "__main__":
    unittest.main()
