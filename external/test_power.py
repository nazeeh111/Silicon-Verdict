"""Publication and negative controls. Raw spreadsheet verification is opt-in."""
import json
from decimal import Decimal
from pathlib import Path
import unittest

import power


class Historical(unittest.TestCase):
    def test_integrity(self):
        with self.assertRaisesRegex(ValueError, "digest"):
            power.read(b"different input")
        obj=json.loads((Path(__file__).with_name("power.json")).read_text())
        self.assertEqual(obj["sha256"],power.SHA)
        self.assertIs(obj["silicon_verdict_device"],False)
        self.assertEqual(obj["boards"],23)
        for key,d in obj["study"].items():
            self.assertEqual(set(d),set(power.FIELDS))
            for method,row in d.items():
                self.assertEqual(row["pairs"],253 if key=="all" else 250)
                self.assertEqual(row["pairs"],row["strict"]+row["unresolved"])
                self.assertTrue(0<=row["reversed"]<=row["strict"])
                self.assertLessEqual(row["mean_excess_uw"],row["worst_excess_uw"])
            for metric in ("reversed","mean_excess_uw","worst_excess_uw"):
                self.assertEqual(d["scale25"][metric],d["bias"][metric])

    def test_no_dependence_on_heldout_target(self):
        def sample(k):
            p=Decimal(k)
            return power.Board(k,k,(p,p*3,p*13),p*12,p*14)
        predict=power.fit([sample(1),sample(3),sample(5)])
        a=sample(4)
        b=power.Board(4,4,(*a.power[:2],Decimal("2500")),a.low,a.high)
        self.assertEqual(predict(a),predict(b))

    def test_constant_input_column(self):
        x=power.Board(0,0,(Decimal(2),Decimal(5),Decimal(22)),Decimal(20),Decimal(24))
        self.assertEqual(power.fit([x,x])(x),(20,20,20,22,22))


if __name__=="__main__":
    unittest.main()
