"""Exercise the real interruption receipts and guard against optimistic retries."""

import json
import unittest

from asic.recurrence import archives
from manufacturing.records import formatted

from . import decks, restart, run


class Interrupted(unittest.TestCase):
    def test_disjoint(self):
        groups = json.loads((decks.ROOT / "interruptions.json").read_bytes())
        for group, row in groups.items():
            with self.subTest(group=group):
                ask = restart.request(group)
                self.assertTrue(ask["serial"])
                self.assertEqual(ask["initial"], row["receipt"]["pin"])
                remaining = ask["decks"]
                self.assertTrue(remaining)
                for name, code in run.expected(group).items():
                    reports = row["receipt"]["manifest"]["files"]
                    found = {
                        ext
                        for ext in (*restart.KINDS, "-failure.json")
                        if restart.integrity.PREFIX + name + ext in reports
                    }
                    if name in remaining:
                        self.assertEqual(found, {"-failure.json"})
                        self.assertEqual(remaining[name], code)
                        self.assertTrue(name.endswith("-half"))
                    else:
                        self.assertEqual(found, set(restart.KINDS))
                with self.assertRaises(ValueError):
                    archives.check(row["receipt"], "transient-operand-resolve-" + group)
        with self.assertRaises(ValueError):
            restart.request("undeclared")

    def test_condition(self):
        # Only the observed ngspice output allocation failure qualifies.
        tag = "trial"

        def item(line):
            log = (
                " Reference value :  2.40178e-08\n"
                "Error: memory required (343891904 Bytes)\n"
                "       is more than memory available (342122496 Bytes)!\n"
                "Setting the output memory is not possible.\n\n"
                "ERROR: fatal error in ngspice, exit(1)\n"
            )
            return formatted(
                {
                    **restart.evidence.FLAGS,
                    "deck": "abc",
                    "name": tag,
                    "message": "Error: memory required",
                    "failure": "ValueError",
                    "files": {"log": restart.simulator.pack(line(log))},
                }
            )

        self.assertEqual(
            restart.diagnostic(tag, item(str), "abc")["required_bytes"], 343891904
        )
        for change in (
            lambda l: "SV_TRANSIENT_COMPLETE\n" + l,
            lambda l: l.replace("342122496", "444000000"),
            lambda l: l.replace("memory required", "singular matrix"),
            lambda l: l[:-100],
        ):
            with self.assertRaises(ValueError):
                restart.diagnostic(tag, item(change), "abc")
        with self.assertRaises(ValueError):
            restart.diagnostic(tag, item(str), "xyz")


if __name__ == "__main__":
    unittest.main()
