"""Controlled parser fixtures. Nothing here is a device observation."""
from pathlib import Path
import tempfile
import unittest

from . import phase, toggle
from .test_phase import profile, record
from .model import digest, dumps, expected, loads, sha


class InputProbe(unittest.TestCase):
    def setUp(self):
        base=Path("build/toggle-fixtures")
        base.mkdir(parents=True,exist_ok=True)
        tmp=tempfile.TemporaryDirectory(dir=base,ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir=Path(tmp.name)
        self.sop=self.dir/"procedure.txt"
        self.sop.write_text("Synthetic parser exercise only.")
        data=dict(profile(),lab_id="fixture",lot_id="none",device_id="artificial",
                  grid_ps=[-100,-20,60,140],late_ps=260)
        self.settings={k:data[k] for k in toggle.SETTINGS.split()}
        self.f=toggle.bind(self.settings,self.sop.read_bytes(),fixture=True)
        self.lock=self.dir/"freeze.json"
        self.lock.write_text(dumps(self.f)+"\n")
        self.published=sha(self.lock)
        self.raw=self.dir/"raw.jsonl"

    def make(self, change=None):
        header=toggle.header(self.f,self.published)
        rows=[header]
        for e in phase.grid_schedule(self.f):
            r=record(self.f,e)
            kind,i,_,target=e
            if kind=="sample":
                a,b,c,d=self.f["vectors"][i]
                old=expected(a,b,7)
                new=expected(c,d,7)
                for k in [2,7,8,13]:
                    if target<100:
                        new[k]=old[k]
                for k in [3,6,4,5,9,12,10,11]:
                    if target < -60:
                        new[k]=old[k]
                r["dut"].update(after=new,again=new.copy())
            if change:
                change(r)
            rows.append(r)
        self.raw.write_text("".join(dumps(r)+"\n" for r in rows))
        return toggle.replay(self.lock,self.raw,self.published,self.sop)

    def test_interval_and_transfer(self):
        result=self.make()
        self.assertEqual(result["evidence"],"toggle_fixture")
        self.assertEqual(result["events"],50)
        self.assertFalse(result["operator_identity_verified"])
        self.assertEqual([v["status"] for v in result["comparisons"].values()],
                         ["agrees","agrees","agrees","reverses"])
        for v in result["comparisons"]["fir_search"]["excess_lead_ps"]:
            self.assertGreater(v[0],0)
            self.assertGreater(v[1],v[0])
        commands=list(toggle.commands(self.lock))
        self.assertEqual(len(commands),result["events"])
        self.assertEqual(commands[1]["operations"][0],["verify_low"])
        self.assertIn(["capture",255,0,1,-200],commands[1]["operations"])

    def test_wrong_bit_word_and_control(self):
        def perturb(lane,bit):
            def change(r):
                if r["event"]==["sample",0,0,140]:
                    for key in ("after","again"):
                        r["dut"][key][lane]^=1<<bit
            return change
        result=self.make(perturb(3,0))
        lane=result["comparisons"]["add_draw"]["lanes"][3]
        self.assertEqual(lane["target"][0],"bracketed")
        self.assertEqual(lane["word"][0],"nonmonotonic")
        result=self.make(perturb(3,3))
        self.assertEqual(result["comparisons"]["add_draw"]["status"],"unresolved")
        with self.assertRaisesRegex(ValueError,"failed sample control"):
            self.make(perturb(14,1))
        with self.assertRaisesRegex(ValueError,"count"):
            self.make(perturb(15,2))

    def test_bindings(self):
        self.make()
        raw=self.raw.read_text()
        head,other=raw.split("\n",1)
        altered=dict(loads(head),evidence="declared_device_capture")
        self.raw.write_text(dumps(altered)+"\n"+other)
        with self.assertRaisesRegex(ValueError,"evidence"):
            toggle.replay(self.lock,self.raw,self.published,self.sop)
        self.raw.write_text(raw[:-1])
        with self.assertRaisesRegex(ValueError,"truncated"):
            toggle.replay(self.lock,self.raw,self.published,self.sop)
        with self.assertRaisesRegex(ValueError,"published digest"):
            toggle.replay(self.lock,self.raw,"1"*64,self.sop)
        self.sop.write_text("changed")
        with self.assertRaisesRegex(ValueError,"procedure"):
            toggle.replay(self.lock,self.raw,self.published,self.sop)
        self.f["vectors"][0][0]^=2
        with self.assertRaisesRegex(ValueError,"prediction"):
            toggle.check(self.f)

    def test_divergent_and_censored(self):
        def flip(r):
            if r["event"][0]=="sample":
                i=r["event"][1]
                a,b,c,d=self.f["vectors"][i]
                for key in ("after","again"):
                    row=r["dut"][key]
                    row[7], row[6] = row[6],row[7]
                    row[5]=expected(c,d,7)[5]
        out=self.make(flip)["comparisons"]
        self.assertEqual(out["add_draw"]["status"],"copy_disagreement")
        self.assertEqual(out["add_search"]["status"],"unresolved")
        self.assertEqual(out["add_search"]["lanes"][5]["target"][0],"left_censored")

    def test_touching_intervals_do_not_rank(self):
        self.assertEqual(toggle.classify(["bracketed",0,10],["bracketed",10,20]),"overlap")
        self.assertEqual(toggle.classify(["unresolved",None,None],["bracketed",1,2]),"unresolved")

    def test_environment_and_sampling(self):
        def stale(r):
            r["utc"]="2035-01-01T00:00:00Z"
        with self.assertRaisesRegex(ValueError,"calibration period"):
            self.make(stale)
        def high(r):
            if "temperature_c" in r:
                r["temperature_c"] = 900
        with self.assertRaisesRegex(ValueError,"environment"):
            self.make(high)
        def missing(r):
            r["samples"].pop(1)
        with self.assertRaisesRegex(ValueError,"simultaneous"):
            self.make(missing)


if __name__=="__main__":
    unittest.main()
