"""Check the registered workload, missing layouts and readout proof sensitivity."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from . import margin_gates as logic
from . import margin_read as audit


def driver(incorrect):
    # An ideal read mux with a planted dependence on one control or result bit.
    def frame(_graph, d, q, reset, address, zero):
        assert reset == 1 and sum(zero) == 0
        a = sum(v << i for i, v in enumerate(address))
        values = [0] * 8
        if a < 8:
            values = q[8 * a : 8 * a + 8]
        elif 16 <= a < 20:
            values = q[64 + (a - 16) * 8 : 64 + (a - 15) * 8]
        elif a == 20:
            values = [q[96], q[97], 1, 0, 0, 1, 0, 1]
        elif 21 <= a < 26:
            j = 98 + (a - 21) * 8
            values = q[j : j + 8]
        elif a == 26:
            values = [*q[-4:], 1, 0, 1, 1]
        if a == incorrect:
            values[4] = d.gate("^", values[4], d.gate("&", q[21], q[133]))

        def port(name):
            return values[int(name[-2])] if name.startswith("uo_out") else 0

        port.cache_clear = lambda: None
        return port

    return frame


class GateRecords(unittest.TestCase):
    def test_read_identity(self):
        with patch.object(logic.gates, "drive", driver(None)):
            self.assertEqual(logic.scan_proof(None)["output_identities"], 648)
        for a in (0, 9, 22, 26):
            with (
                patch.object(logic.gates, "drive", driver(a)),
                self.assertRaisesRegex(ValueError, "readout identity"),
            ):
                logic.scan_proof(None)

    def test_workload(self):
        result = audit.verify(audit.ROOT / "margin_gates")
        self.assertEqual(result["layouts"], 8)
        self.assertEqual(result["output_identities"], 5184)
        self.assertEqual(result["total_read_bytes"], 16091136)
        self.assertEqual(result["per_layout"]["distinct"], 9312)
        self.assertEqual(result["per_layout"]["active"], 4656)
        self.assertEqual(result["per_layout"]["observable_lane_pairs_active"], 1383644)
        self.assertIs(result["physical"], False)

    def test_reject_false_receipt(self):
        path = audit.ROOT / "margin_gates"
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            trial = Path(tmp)
            for entry in path.glob("*.json"):
                (trial / entry.name).write_bytes(entry.read_bytes())
            fake = trial / "six-carrybase.json"
            raw = json.loads(fake.read_bytes())
            raw["physical"] = True
            fake.write_text(json.dumps(raw))
            with self.assertRaisesRegex(ValueError, "different receipt"):
                audit.verify(trial)
            fake.unlink()
            with self.assertRaisesRegex(ValueError, "incomplete"):
                audit.verify(trial)
