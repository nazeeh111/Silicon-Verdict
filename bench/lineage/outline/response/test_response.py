"""Regression and fault controls for geometry, parasitics and timing evidence."""

import copy
import json
import unittest
from decimal import Decimal

from . import compare, network, run
from . import inputs as p

DEF = b"""VERSION 5.8 ;
UNITS DISTANCE MICRONS 1000 ;
DIEAREA ( 0 0 ) ( 419520 313740 ) ;
COMPONENTS 10564 ;
END COMPONENTS
NETS 3157 ;
END NETS
END DESIGN
"""
SPEF = b"""*DATE "time"
*C_UNIT 1 PF
*R_UNIT 1 OHM
*D_NET *46 0.100
*CONN
*I *12845:D I *D sg13cmos5l_dfrbpq_1
*CAP
1 *12845:D 0.03
2 *12845:D *12189:Y 7e-2
*RES
1 *12189:Y *12845:D 0.25
*END
"""


class Response(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.boxes = p.boxes()
        cls.filled = p.fill(DEF, cls.boxes)

    def test_followup(self):
        self.assertEqual(run.script(None), run.EXTRACT.read_bytes())
        setter = run.script("setter")
        self.assertIn(b"set_extraction_rules_file $::env(RCX_FILE)", setter)
        self.assertNotIn(b"-ext_model_file", setter)
        self.assertEqual(
            run.script("lef"),
            setter.replace(b"extract_parasitics", b"extract_parasitics -lef_res"),
        )
        self.assertEqual(
            run.script("via"),
            run.script("lef").replace(b"-lef_res", b"-lef_res -no_merge_via_res"),
        )
        with self.assertRaises(ValueError):
            run.script("trial")

    def test_real_shapes(self):
        result = p.compare(
            {"bare": DEF, "filler": self.filled, "repeat": DEF}, self.boxes
        )
        self.assertEqual(result["shape_count"], 5974)
        self.assertEqual(result["layer_counts"]["TopMetal1"], 428)
        self.assertEqual(p.parse(self.filled)[0], DEF)

    def test_omitted_or_shifted(self):
        for f in (
            DEF,
            self.filled.replace(b"425 425", b"430 425", 1),
            self.filled.replace(b"FILLS 5974", b"FILLS 5973"),
            self.filled.replace(b"LAYER Metal3", b"LAYER Metal4", 1),
            self.filled.replace(b"VERSION 5.8", b"VERSION 5.7"),
        ):
            with self.assertRaises(ValueError):
                p.compare({"bare": DEF, "filler": f, "repeat": DEF}, self.boxes)
        altered = copy.deepcopy(self.boxes)
        altered["M2"][0][0] += 1
        with self.assertRaises(ValueError):
            p.fill(DEF, altered)

    def test_raw_digest(self):
        package = run.pack({"a": self.filled, "b": SPEF})
        self.assertEqual(run.unpack(package), {"a": self.filled, "b": SPEF})
        package["a"]["bytes"] += 1
        with self.assertRaises(ValueError):
            run.unpack(package)

    def test_scaled_control(self):
        original = network.inspect_spef(SPEF)
        translated = network.inspect_spef(network.inspect_spef(SPEF, control=True))
        self.assertEqual(original["shape"], translated["shape"])
        self.assertEqual(
            original["shape"], {"D_NET": 1, "ground": 1, "coupling": 1, "resistance": 1}
        )
        for k, t in original["sums_as_printed"].items():
            self.assertEqual(
                Decimal(t) * Decimal("1.25"), Decimal(translated["sums_as_printed"][k])
            )
        self.assertNotEqual(original["stable_sha256"], translated["stable_sha256"])
        self.assertEqual(
            network.stable(SPEF), network.stable(SPEF.replace(b"time", b"later"))
        )
        self.assertNotEqual(
            network.stable(SPEF), network.stable(SPEF.replace(b"0.25", b"0.23"))
        )

    def test_incomplete_network(self):
        for x in (
            SPEF.replace(b"*END", b""),
            SPEF.replace(b"0.03", b"-0.03"),
            SPEF + SPEF,
            SPEF.replace(b"1 OHM", b"1 KOHM"),
            SPEF.replace(b"0.25", b"NaN"),
        ):
            with self.assertRaises(ValueError):
                network.inspect_spef(x)

    def test_annotation_and_movement(self):
        data = dict.fromkeys(compare.TEXT, b"")
        data["annotation.rpt"] = (
            b"Found 1 unannotated drivers.\n clkload1/X\nFound 0 partially unannotated drivers.\n"
        )
        example = p.HERE / "records/resistance/pulses.json"
        data["pulse.rpt"] = json.loads(example.read_bytes())["nominal/ff"].encode()
        self.assertEqual(
            compare.delta({"x": (0, [])}, {"x": (1, [])})["changed_pass"], 1
        )
        self.assertEqual(
            compare.delta({"x": (0, [])}, {"x": (-1, [])})["changed_pass"], 0
        )
        self.assertEqual(compare.conditions(data, {"clkload1/X"})["flagged"], [])
        self.assertIn("annotation.rpt", compare.conditions(data, set())["flagged"])
        data["limits.rpt"] = b"bad"
        self.assertIn("limits.rpt", compare.conditions(data, {"clkload1/X"})["flagged"])
        out = compare.delta({"X": (-3, ["B"])}, {"X": (1, ["A"])})
        self.assertEqual(out["changed_pass"], 1)
        self.assertEqual(out["changed_paths"], 1)
        self.assertEqual(out["maximum_abs_fs"], "4")
        with self.assertRaises(ValueError):
            compare.read_paths(b'{"checks":[]}', {}, "min")


if __name__ == "__main__":
    unittest.main()
