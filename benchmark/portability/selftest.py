"""Negative controls on an actual disclosed training layout. No EDA tools needed."""
from decimal import Decimal as D
from hashlib import sha256
import json
import unittest

from candidates import FROZEN, PHASES, census, inputs
from reader import inspect, physical, unpack
from forecast import pick
from outcome import compare, census as comparisons


class PhysicalComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = (FROZEN/"pilot.json").read_bytes()
        meta=json.loads((FROZEN/"pilot-run.json").read_bytes())
        assert meta["head_sha"]=="9ec64de2f04e877a40c6f1000502702aaa3c2ed3"
        assert meta["files"]["audit/sv4/records/k17x23_direct.json"]==sha256(raw).hexdigest()
        cls.mark,cls.data=unpack(raw)
        cls.row=inspect(raw,"train","k17x23","direct",True)

    def test_evidence(self):
        self.assertEqual(self.row["ideal"]["period_fs"],2081621)
        for k,v in zip(("left","right"),(2288359,2351416)):
            r=self.row["routes"][k]
            self.assertTrue(r["eligible"])
            self.assertEqual(r["nets"],188)
            self.assertEqual(r["views"]["tt"]["period_fs"],v)
        self.assertEqual(len(census("test")),48)
        self.assertEqual(len(inputs("train")),48)
        self.assertEqual(len(inputs("test")),48)
        self.assertTrue(PHASES["train"].keys().isdisjoint(PHASES["test"]))

    def test_mutations(self):
        def change(key,old,new):
            d=dict(self.data)
            self.assertIn(old,d[key])
            d[key]=d[key].replace(old,new,1)
            return d
        for key,a,b in (
                ("left/routed.def","600 12600","600 12601"),
                ("left/routed.spef","*D_NET ","*D_NT "),
                ("left/proof.log","FAIL!","SUCCESS!"),
                ("left/tt-max.rpt","17.71164131","17.72164131"),
                ("left/tt-max.rpt","-0.09999999","-0.19999999"),
                ("left/ff-min.rpt","Endpoint: bankZ","Endpoint: missingZ"),
                ("left/timing-ff.log","registers 24","registers 23")):
            with self.subTest(key=key,old=a):
                with self.assertRaises(ValueError):
                    physical(change(key,a,b),"left")
        for key,a,b in (("left/route.log","PORT_CENSUS drc 0","PORT_CENSUS drc 1"),
                         ("left/ss-annotation.rpt","VDD","bankA1/Q"),
                         ("left/tt-setup.rpt","VDD","unconstrained_signal")):
            self.assertFalse(physical(change(key,a,b),"left")["eligible"])
        with self.assertRaises(ValueError):
            inspect((FROZEN/"pilot.json").read_bytes(),"train","k17x23","direct",False)

    def test_ties_and_strict_one_percent(self):
        names=("direct","binary","signed","skew")
        keys=("ticks","depth","gates","lut","ideal","fpga","routed","adders",
              "left_tt","left_ss","left_ff","right_tt","right_ss","right_ff")
        frame={m:dict(dict.fromkeys(keys,100),eligible=True) for m in names}
        trial=pick(frame,"k03x27",[D(0)]*5)
        self.assertEqual(trial["choices"]["residual"],"direct")
        self.assertEqual(trial["choices"]["textbook"],"binary")
        frame["direct"]["fpga"]=101
        frame["binary"]["routed"]=102
        test=compare("toy","direct","binary",frame,"binary")
        counts=comparisons([test])["fpga_vs_routed"]
        self.assertEqual((counts["reversed"],counts["clear_reversed"]),(1,0))
        frame["direct"]["fpga"]=102
        test=compare("toy","direct","binary",frame,"binary")
        self.assertEqual(comparisons([test])["fpga_vs_routed"]["clear_reversed"],1)


if __name__=="__main__":
    unittest.main()
