import json
import unittest

from manufacturing.records import formatted

from ..encoded.layout import device
from . import delivery, process


class Geometry(unittest.TestCase):
    def test_roundtrip(self):
        # Exercise the format with actual placement, process and netlist bytes.
        bundle, files = process.project("carrytile-b112")
        sample = {
            "comparison": formatted(bundle[0]),
            "selection": formatted(bundle[0]["placement"]),
            "bare-checks": files["precheck/results.xml"],
            "filler-checks": files["gatelevel/results.xml"],
            "bare": bundle[1],
            "filler": bundle[2],
            "drawing": bundle[3],
        }
        raw = process.compact(sample)
        self.assertEqual(device.recover(raw), sample)
        with self.assertRaises(ValueError):
            device.recover(raw + b"x")
        with self.assertRaises(ValueError):
            process.compact({"bare": sample["bare"]})

    def test_study(self):
        view = process.context()
        self.assertEqual(set(view.stage.MODES), set(delivery.RUNS))
        for mode in delivery.RUNS:
            doc = json.loads((delivery.STORE / mode / "delivery.json").read_bytes())
            bundle, _ = view.inspect(mode)
            self.assertEqual(bundle[0]["pin"], doc["run_data"])
            self.assertEqual(
                bundle[0]["registers"]["direct_bypass_stage"], int(mode[-3:])
            )
        with self.assertRaises(ValueError):
            process.project("carrytile-f8")


if __name__ == "__main__":
    unittest.main()
