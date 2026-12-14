"""Fault controls on the complete transaction and clock readout."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from firmware import feedback
from . import acquire as run, protocol as p


class Archive(unittest.TestCase):
    def test_rehearsal(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp)/"test"
            result=run.example(d)
            lock=d/"plan.json"
            pin=p.sha(lock)
            args=(lock,d/"exercise.txt",pin,d/"raw")
            self.assertEqual(result,p.replay(*args))
            self.assertEqual(result["evidence"],"synthetic_fixture")
            self.assertIs(result["origin_verified"],False)
            self.assertEqual(len(result["events"]),53)
            self.assertEqual(result["events"][2]["integrated_rail_pj"],[.98,1.08])
            self.assertEqual({k:v["status"] for k,v in result["summary"].items()},
                    dict(binary="copy_disagreement",model="agrees",reference="reverses"))
            commands=[json.loads(x) for x in (d/"commands.jsonl").read_text().splitlines()]
            self.assertEqual(sum(x["actions"][0][0]=="calibrate" for x in commands),2)
            for cmd in commands[1:-1]:
                actions=cmd["actions"]
                self.assertEqual(sum(a[0]=="pair" for a in actions),1)
                self.assertEqual(actions[-1],["isolate"])
                self.assertEqual(sum(a[0]=="read" for a in actions),112)
            self.assertRaises(ValueError,p.replay,lock,d/"exercise.txt","0"*64,d/"raw")
            events=d/"raw/events.jsonl"
            rows=events.read_text().splitlines()
            events.write_text("\n".join(rows[:-1])+"\n")
            self.assertRaises(ValueError,p.replay,*args)
            events.write_text("\n".join(rows+[rows[-1]])+"\n")
            self.assertRaises(ValueError,p.replay,*args)
            events.write_text("\n".join(rows)+"\n")
            trace=d/"raw/3.csv"
            trace.write_text(trace.read_text().replace(",200\n",",201\n"))
            self.assertRaises(ValueError,p.replay,*args)

    def test_extra_pulse_with_passing_readback(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            f=p.bind(run.settings(energy=False),b"fixture")
            lock=d/"plan"
            doc=d/"doc"
            doc.write_bytes(b"fixture")
            lock.write_text(p.dumps(f))
            rig=run.Fixture(f,third=True)
            with self.assertRaisesRegex(ValueError,"two clock pulses"):
                run.collect(rig,lock,doc,p.sha(lock),d/"raw")
            self.assertTrue(rig.isolated())
            # Final bytes alone would certify a regular capture.
            data=p.loads((d/"raw/events.jsonl").read_text().splitlines()[-1])
            self.assertEqual(data["data"]["after"][15],163)
            self.assertTrue((d/"raw/1.csv").is_file())
            self.assertRaises(ValueError,p.replay,lock,doc,p.sha(lock),d/"raw")

    def test_no_pulse_after_failed_preflight(self):
        class WrongRead(run.Recorder):
            def read(self,k):
                return super().read(k)^(1 if self.cycles==1 and k==7 else 0)
        r=WrongRead("dsp")
        self.assertRaises(RuntimeError,feedback.run,r,"dsp",205,2,900)
        self.assertFalse(any(a[0]=="pair" for a in r.actions))
        self.assertEqual(r.actions[-1],["isolate"])

    def test_every_layout_and_firmware_oracle(self):
        for name in ("area","area1","area2","area3","clock35","two"):
            f=p.bind(run.settings(name),b"fixture")
            panel=f["profile"]["panel"]
            for k,v in f["profile"]["arms"].items():
                a,b=v["operands"]
                for i in range(4):
                    self.assertEqual(feedback.expected(panel,a,b,i),p.expected(panel,a,b,i))
                self.assertEqual(v["states"],[p.expected(panel,a,b,i)[v["lanes"][0]] for i in range(3)])
                adj=run.Recorder(panel)
                dut,_=feedback.run(adj,panel,a,b,1000)
                guard=["guard",k,0,1000]
                self.assertEqual(p.measure(dut,f,guard),([],[]))
                for key in ("preflight","before","after","again"):
                    q=deepcopy(dut)
                    (q[key][2] if key=="preflight" else q[key])[15]^=4
                    self.assertRaises(ValueError,p.measure,q,f,guard)
            f["profile"]["arms"][next(iter(f["profile"]["arms"]))]["winner"]^=1
            self.assertRaises(ValueError,p.validate,f)

    def test_mixed_and_censored(self):
        bad=(50,70,[3])
        good=(52,65,[])
        self.assertEqual(p.bracket([[bad,good]],3)[0],"mixed_repeats")
        self.assertEqual(p.bracket([[(40,45,[]),bad]],3)[0],"nonmonotonic")
        self.assertEqual(p.bracket([[bad],[good]],3)[0],"overlapping_levels")
        self.assertEqual(p.bracket([[good]],3),["left_censored",None,65])
        self.assertEqual(p.bracket([[bad]],3),["right_censored",50,None])
        self.assertEqual(p.bracket([[bad],[(80,91,[])]],3),["bracketed",50,91])

    def test_wrong_source_and_condition(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            spec=run.settings("area")
            bad=deepcopy(spec)
            bad["calibration"]["min_period_ps"]=2000
            self.assertRaises(ValueError,p.bind,bad,b"test")
            x=dict(zip(p.BINDING.split(),["1"*64,"2"*64,"3"*64]))
            f=p.bind(spec,b"test",x)
            self.assertEqual(f["evidence"],"sv5_operator_plan")
            q=deepcopy(f)
            q["integration"]["integrated_gds_sha256"]=f["profile"]["gds"]
            self.assertRaises(ValueError,p.validate,q)
            lock=d/"plan"
            doc=d/"doc"
            lock.write_text(p.dumps(f))
            doc.write_bytes(b"test")
            self.assertRaises(ValueError,run.collect,run.Fixture(f),lock,doc,p.sha(lock),d/"out")
            self.assertFalse((d/"out").exists())


if __name__=="__main__":
    unittest.main()
