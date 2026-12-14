"""Adversarial replays for a closed-circuit timing test. No simulation host required."""
import json
import unittest
from . import capture as b
from . import cone,simulator


def response(p,thresholds):
    return dict(observed={str(k):dict(target="wrong" if p<t else "good")
                          for k,t in zip(cone.LANES,thresholds,strict=True)})


class Sweep(unittest.TestCase):
    def test_two_initial_attempts(self):
        sequence=["Note: Starting dynamic gmin stepping","Warning: Dynamic gmin stepping failed",
        "Note: Starting true gmin stepping","Note: True gmin stepping completed",
        "Initial Transient Solution","No. of Data Rows : 3331","SV_TRANSIENT_COMPLETE"]
        self.assertEqual(simulator.startup("\n".join(sequence)),sequence[:4])
        for corrupt in (sequence+["Warning: extra"],sequence[:3]+sequence[4:],sequence[:-1],
                        sequence[::-1],sequence+["Error: wrong"],sequence+sequence):
            self.assertRaises(ValueError,simulator.startup,"\n".join(corrupt))

    def test_integer_search(self):
        for corner in b.BASE:
            row=b.coarse(corner)
            for shift in range(0,row[1]-row[0],7):
                targets=[row[i]+shift for i in (4,5,2,3)]
                result=b.experiment(corner,lambda q,l:{p:response(p,targets) for p in l})
                for k,t in zip(cone.LANES,targets):
                    s=result["verdict"]["lanes"][str(k)]
                    self.assertEqual(s["status"],"resolved")
                    self.assertTrue(s["last_failure_ps"]<t<=s["first_pass_ps"])
                    self.assertLessEqual(s["first_pass_ps"]-s["last_failure_ps"],20)
                for pair in result["verdict"]["pairs"]:
                    self.assertEqual(pair["order"],"skew")
                    self.assertTrue(pair["exceeds_50ps"])

    def test_censoring_interruptions(self):
        get=lambda p:response(p,[800]*4)
        record={v:get(v) for v in [700,790,805,5000]}
        self.assertEqual(b.bracket(record,10),("resolved",790,805))
        self.assertEqual(b.bracket({5000:get(5000)},10),("left_censored",None,5000))
        self.assertEqual(b.bracket({5000:get(0)},10)[0],"bad_guard")
        self.assertEqual(b.bracket({**record,910:get(700)},10)[0],"nonmonotone")
        for s in ["ambiguous","invalid"]:
            fault=get(799)
            fault["observed"]["10"]["target"]=s
            self.assertEqual(b.bracket({**record,799:fault},10)[0],"interrupted")
            trial=b.conclude(record,{790:fault,805:get(805)})
            self.assertEqual(trial["lanes"]["10"]["status"],"tolerance_disagreement")
            self.assertEqual(trial["pairs"][0]["order"],"unresolved")
        self.assertRaises(ValueError,b.conclude,record,{790:get(790)})

    def test_recorded_voltage_error(self):
        case=json.loads((cone.ARCHIVE/"trial.json").read_bytes())
        data=simulator.parse(simulator.unpack(case["trace"]),case["columns"])
        result=cone.result(data,case["columns"],case["network"])
        self.assertEqual(result,case["analysis"])
        for row in data:
            row[case["columns"].index("81_Q")+1]=0
        self.assertRaises(ValueError,cone.result,data,case["columns"],case["network"])

    def test_clock_and_oracle(self):
        for corner in b.BASE:
            for p in b.coarse(corner)+[b.GUARD]:
                inputs,stop=cone.table(250,p)
                self.assertEqual(inputs["clk"][9][0]-inputs["clk"][7][0],p)
                self.assertEqual(stop,cone.FIRST+p+3500)
                self.assertIn("PWL",cone.drive(0,"clk","n1",inputs["clk"],"1.2",250))
        for i in range(3):
            for j in b.ALL+b.SOURCES:
                self.assertEqual(b.expected(j,i),cone.stage.words(205,2,i)[j//8]>>(j%8)&1)


if __name__=="__main__":
    unittest.main()
