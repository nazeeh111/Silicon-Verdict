"""The public record must identify its model and retain all returns."""

import unittest
import zlib

from manufacturing.records import formatted

from . import responses as r


class Streams(unittest.TestCase):
    def test_registry(self):
        for g, k in (("matched", 24), ("fpga", 30), ("transfer", 8), ("six", 24)):
            names = [name for mode in r.inventory(g)[0] for _, name in r.pairs(g, mode)]
            self.assertEqual(len(set(names)), k)
            self.assertTrue(all(n.endswith((".bin", ".json")) for n in names))
            self.assertRaisesRegex(ValueError, "missing", r.overview, g, {})
        self.assertRaisesRegex(ValueError, "simulation group", r.inventory, "silicon")

    def test_invalid_inputs(self):
        # These short strings are deliberately not valid circuit responses.
        # An inventory alone must never be admitted as a verified capture.
        files = {}
        for mode in r.inventory("transfer")[0]:
            for k, n in r.pairs("transfer", mode):
                if k.endswith(".json"):
                    files[n] = formatted(
                        {"approved": False, "physical": False, "decision": "HOLD"}
                    )
                else:
                    files[n] = zlib.compress(b"wrong")
        receipt = r.overview("transfer", files)
        with self.assertRaises((KeyError, ValueError)):
            r.replay("transfer", {**files, "summary.json": formatted(receipt)})
        key = next(k for k in files if k.endswith(".bin"))
        with self.assertRaisesRegex(ValueError, "damaged"):
            r.overview("transfer", {**files, key: files[key] + b"!"})
        key = next(k for k in files if k.endswith(".json"))
        with self.assertRaisesRegex(ValueError, "classification"):
            r.overview(
                "transfer",
                {
                    **files,
                    key: formatted(
                        {"physical": True, "approved": False, "decision": "HOLD"}
                    ),
                },
            )


if __name__ == "__main__":
    unittest.main()
