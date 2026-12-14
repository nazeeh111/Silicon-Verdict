"""Fault tests on the published feedback layout and timing reports."""

import copy
import json
import unittest
from decimal import Decimal

from . import confirm, history, witness


class Directions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.layout, cls.arms, cls.views = history.inputs()
        cls.net = witness.Network(cls.raw)
        text = cls.views["tt"]["reports"]["held_max.json"]
        rows = json.loads(text, parse_float=Decimal)["checks"]
        cls.row = next(
            x
            for x in rows
            if cls.net.registers[x["endpoint"][:-2]][0] // 8 in range(2, 14)
        )

    def test_pin_polarity(self):
        row = copy.deepcopy(self.row)
        witness.wiring(self.net, row)
        point = row["source_path"][1]
        point["sv_transition"] = "^" if point["sv_transition"] == "v" else "v"
        with self.assertRaisesRegex(ValueError, "discontinuity"):
            witness.wiring(self.net, row)
        with self.assertRaisesRegex(ValueError, "discontinuity"):
            row = copy.deepcopy(self.row)
            row["source_path"][1]["net"] = "incorrect"
            witness.wiring(self.net, row)

    def test_clock_identity(self):
        row = copy.deepcopy(self.row)
        period = 20_000_000 - witness.as_fs(row["slack"])
        witness.budget(self.net, row, period)
        with self.assertRaisesRegex(ValueError, "decomposition"):
            witness.budget(self.net, row, period + 250_000)
        row["source_clock_path"][-1]["pin"] = row["startpoint"][:-2] + "/D"
        with self.assertRaisesRegex(ValueError, "clock origin"):
            witness.budget(self.net, row, period)

    def test_placement(self):
        placed = witness.position(self.layout, self.net)
        self.assertEqual(len(placed), 124)
        tag = next(iter(placed))
        with self.assertRaisesRegex(ValueError, "locations"):
            witness.position(
                self.layout.replace(f"- {tag} ".encode(), b"- removed "), self.net
            )

    def test_serialized_order(self):
        rows = json.loads((history.FOLDER / "paths.json").read_bytes())["rows"]
        ref = next(
            q
            for q in rows
            if q["settled_sides"]["count"] and len(q["path"]["side"]) > 1
        )
        original = confirm.model(self.raw, [ref])
        ref["path"]["side"] = dict(reversed(list(ref["path"]["side"].items())))
        self.assertEqual(confirm.model(self.raw, [ref]), original)
        ref["path"]["side"].popitem()
        with self.assertRaisesRegex(ValueError, "side pin inventory"):
            confirm.model(self.raw, [ref])

    def test_independent_net_alias(self):
        member = json.loads((history.FOLDER / "paths.json").read_bytes())["rows"][0]
        _, scope = confirm.model(self.raw, [member])
        self.assertEqual(scope["tested"], 1)
        self.assertEqual(scope["first_witness"]["settled_sides"], 1)
        member["path"]["path"][0][-1] = member["path"]["capture_d"]
        with self.assertRaisesRegex(ValueError, "wire mismatch"):
            confirm.model(self.raw, [member])


if __name__ == "__main__":
    unittest.main()
