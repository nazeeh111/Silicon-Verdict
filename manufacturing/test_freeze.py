import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from bench.model import check_prediction, loads, screened_lanes
from bench.test_phase import profile
from .freeze import verify, bind
from .records import digest, formatted


class Locks(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.verified=verify()
        cls.raw=cls.verified["workload.json"]
        cls.vectors=loads(cls.raw)

    def setUp(self):
        d=Path("build/tests")
        d.mkdir(parents=True,exist_ok=True)
        tmp=TemporaryDirectory(dir=d,ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.plan=Path(tmp.name)/"fixture-plan"
        self.procedure=Path(tmp.name)/"fixture-doc"
        self.procedure.write_bytes(b"synthetic document for a software-only test")

    def test_no_hardware_admission(self):
        self.assertEqual(len(self.vectors),383)
        self.assertNotIn("phase_four-select.json", self.verified)
        with self.assertRaises(ValueError):
            check_prediction(loads(self.verified["dual-held.json"]),"asic_silicon")

    def test_bind_held(self):
        # Arbitrary values to exercise schema handling only.
        plan=dict(schema="sv-plan-v1",condition_id="fixture",voltage_mv=1,temperature_c=0,
                  tolerance_mv=1,tolerance_c=1,vectors=self.vectors,sweep_ps=[1,2],guard_ps=3,
                  repeats=2,seed=0,energy_lanes=[])
        self.plan.write_bytes(formatted(plan))
        params=[self.verified["dual-held.json"],"held","fixture",[self.plan],self.procedure,self.raw]
        v=bind(*params)
        self.assertEqual(v["plans"],[digest(self.plan.read_bytes())])
        self.assertFalse(v["authorized_for_testing"])
        self.assertEqual(screened_lanes(v),{2,4,5,10})
        with self.assertRaises(ValueError):
            bind(*params[:-1],self.raw+b"\n")
        plan["vectors"]=plan["vectors"][:-1]
        self.plan.write_bytes(formatted(plan))
        with self.assertRaises(ValueError):
            bind(*params)

    def test_phase_is_separate(self):
        base=profile()
        for k in ("run_id","schema","evidence","endpoint","vectors","predicted_phase_ps",
                  "lanes","procedure_sha256","gds_sha256"):
            del base[k]
        self.plan.write_bytes(formatted(base))
        args=["select","fixture",[self.plan],self.procedure,self.raw]
        result=bind(self.verified["dual-select.json"],*args)
        self.assertEqual(result["endpoint"],"ui0_select_to_capture")
        with self.assertRaises(ValueError):
            bind(self.verified["dual-held.json"],*args)
        self.plan.write_bytes(formatted(dict(base,lanes={})))
        with self.assertRaises(ValueError):
            bind(self.verified["dual-select.json"],*args)
