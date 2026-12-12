"""Control-only bus interlocks, evidence binding and hostile signed sweeps."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from firmware import control_only
from . import demo, gates, rig
from ..model import dumps, expected, loads, sha


class Controller(unittest.TestCase):
    def test_address_allowlist(self):
        class Tracer(rig.Script):
            def read(self,k):
                if self.fired and k not in (0,1,14,15):
                    raise AssertionError("arithmetic leak")
                return super().read(k)
        for v in ([30,1,31,1],[59,16,58,16]):
            adapter = Tracer(v[1])
            result,_ = control_only.run(adapter,v,200)
            self.assertEqual(rig.observe_control(result,v),set())
            self.assertEqual(adapter.actions[-9:], [["read",i] for i in (0,1,14,15)]*2+[["isolate"]])
            self.assertEqual(adapter.actions[1:4],[["slow",False,0,0],["slow",True,31,v[1]],
                                                    ["slow",True,48,v[0]]])

    def test_unsafe_preload_and_status(self):
        for target,value in ((0,0),(1,255),(14,0),(15,160),(15,163),(15,167)):
            a = rig.Script(1)
            old = a.read
            a.read = lambda k: value if a.fired and k==target else old(k)
            with self.assertRaisesRegex(RuntimeError,"control"):
                control_only.run(a,[30,1,31,1],200)
            self.assertEqual(a.actions[-1],["isolate"])
        a = rig.Script(1)
        a.read = lambda k: 0
        with self.assertRaisesRegex(RuntimeError,"preload"):
            control_only.run(a,[30,1,31,1],200)
        self.assertFalse(a.fired)
        self.assertEqual(a.actions[-1],["isolate"])
        a = rig.Script(1)
        a.isolate = lambda: "unknown"
        with self.assertRaisesRegex(RuntimeError,"isolation"):
            control_only.run(a,[30,1,31,1],200)

    def test_actual_simulation_corruption(self):
        obj = loads(gates.RECORD.read_bytes())
        data = bytearray.fromhex(obj["gate_hex"])
        gates.decode(obj["cases"],data)
        for pos in (0,15,16,17,18,19,20,21,22,23):
            broken = data.copy()
            broken[pos] ^= 16
            with self.assertRaises(ValueError):
                gates.decode(obj["cases"],broken)

    def test_masked_pilot_error(self):
        f = dict(repeats=2,pilot=[[1,30,60]],branches=[{"60":[91,200]}])
        g = {(0,1):[(0,2,{0,1}),(0,2,{1})],(0,30):[(29,31,{0}),(29,31,{0})],
             (0,60):[(59,61,set()),(59,61,set())]}
        # An XOR held the aggregate in failure even when the echo passed.
        with self.assertRaisesRegex(ValueError, "monotonicity"):
            rig.select(f,g)
        g[0,1][1] = (0,2,{0,1})
        self.assertEqual(rig.select(f,g)["score_ps"], [[91,200]])
        g[0,60][1] = (59,61,{0})
        with self.assertRaisesRegex(ValueError,"suffix"):
            rig.select(f,g)

    def test_other_bit_and_copy_conflict(self):
        f = dict(arms={"add":dict(vector=0,lanes=[2,7,3,6],bit=4,shorter="direct")},
                 vectors=[[30,1,31,1]],repeats=2)
        qs = [900,1050,1150,1300,1450,1550]
        pilot = dict(score_ps=[qs])

        def decision(thresholds):
            observations = {}
            for q in qs:
                row = expected(31,1,161)
                for k,t in zip((2,7,3,6),thresholds):
                    if q<t:
                        row[k] ^= 1<<4
                # Only a companion bit remains late on the first two lanes.
                if q<1500:
                    row[2] ^= 1
                    row[7] ^= 1
                wrong = {i for i,x in enumerate(row) if x!=expected(31,1,161)[i]}
                observations[0,q] = [(q-2,q+2,wrong,row)]*2
            return rig.decisions(f,pilot,observations)["add"]

        good = decision([1035,1035,1235,1235])
        self.assertEqual(good["status"],"agrees")
        self.assertEqual(good["lanes"]["2"]["target"],["bracketed",898,1052])
        self.assertEqual(good["lanes"]["2"]["word"],["bracketed",1448,1552])
        self.assertEqual(decision([1035,1235,1235,1035])["status"],"copy_disagreement")
        reverse = decision([1235,1235,1035,1035])
        self.assertEqual(reverse["status"],"reverses")
        self.assertEqual(reverse["excess_lead_ps"][0],[96,404])
        self.assertEqual(decision([130,1035,1235,1235])["status"],"unresolved")
        self.assertEqual(decision([1035]*4)["by_copy"],["overlap"]*2)


class Timeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = Path("build/scout-tests")
        base.mkdir(parents=True,exist_ok=True)
        t = TemporaryDirectory(dir=base,ignore_cleanup_errors=True)
        cls.addClassCleanup(t.cleanup)
        cls.folder = Path(t.name)
        # Only materialize the first few rows to exercise early aborts.
        cls.f = rig.bind(demo.config("hostile"), b"exercise",True)
        cls.parent = cls.folder/"plan.json"
        cls.parent.write_text(dumps(cls.f)+"\n")
        cls.procedure = cls.folder/"procedure.txt"
        cls.procedure.write_bytes(b"exercise")
        cls.h = sha(cls.parent)
        cls.marks = dict(score_ps=[[500,700]]*3,raw_sha256="0"*64,
                         end_utc="2000-01-01T12:00:00Z")
        cls.first = []
        for event in rig.schedule(cls.f):
            _,i,_,q,sign = event
            wave = demo.waveform(q)
            if sign=="fall":
                wave = [[t,900-v,c] for t,v,c in wave]
            row = dict(event=event,utc=cls.marks["end_utc"],samples=wave)
            if i!=-1:
                v = cls.f["vectors"][i]
                dut,_ = control_only.run(rig.Script(v[1]),v,q)
                row.update(dut=dut,voltage_mv=1000,temperature_c=0)
            cls.first.append(row)
            if len(cls.first)==3:
                break

    def rejected(self, header, rows, reason, pilot=None):
        source = self.folder/"modified.jsonl"
        source.write_text("".join(dumps(r)+"\n" for r in [header,*rows]))
        with self.assertRaisesRegex(ValueError,reason):
            rig.scan(self.f,self.h,source,pilot)

    def test_separation(self):
        h = rig.header(self.f,self.h)
        self.rejected(dict(h,evidence="declared_device_capture"),[],"tier")
        h2 = rig.header(self.f,self.h,self.marks)
        self.rejected(dict(h2,pilot_sha256="1"*64),[],"binding",self.marks)
        self.rejected(h2,[], "binding",dict(self.marks,score_ps=[[501,601]]*3))
        self.rejected(h2,self.first,"must precede",self.marks)
        self.rejected(h,self.first[1::-1],"event order")
        self.rejected(h,self.first[:1],"truncated")
        rig.open_plan(self.parent,self.procedure,self.h)
        with self.assertRaisesRegex(ValueError,"published"):
            rig.open_plan(self.parent,self.procedure,"f"*64)
        alternate = self.folder/"invalid.txt"
        alternate.write_bytes(b"changed a procedure")
        with self.assertRaisesRegex(ValueError,"procedure"):
            rig.open_plan(self.parent,alternate,self.h)

    def test_observable_vetoes(self):
        h = rig.header(self.f,self.h)
        for name in ("extra","count","unstable"):
            lines = deepcopy(self.first)
            r = lines[2]["dut"]
            if name=="extra":
                r["after"].append(44)
            elif name=="count":
                r["after"][3] = r["again"][3] = 163
            else:
                r["again"][0] ^= 1
            self.rejected(h,lines,"pilot readback")
        lines = deepcopy(self.first)
        lines[2]["temperature_c"]=8
        self.rejected(h,lines,"environment")
        lines = deepcopy(self.first)
        lines[0]["samples"] = lines[1]["samples"]
        self.rejected(h,lines,"select")
        lines = deepcopy(self.first)
        lines[2]["samples"] = lines[1]["samples"] if lines[2]["event"][-1]=="rise" else lines[0]["samples"]
        self.rejected(h,lines,"delivery")


if __name__=="__main__":
    unittest.main()
