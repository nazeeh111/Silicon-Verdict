"""Measurement logic tests only. No hardware outcomes are supplied."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from bench.study import (BANKS, LANES, aggregate, apply, compare, train,
                         validate_freeze, load_campaign, evaluate)
from bench.model import digest
from bench import fixture


def design(key,role):
    f=dict(schema="sv-physical-v1",evidence="asic_prediction",run_id=key,endpoint="two_edge_period",
           process="fixture_process",role=role,gds_sha256=digest(key.encode()),task={},features={},
           design_sha256={},lanes={},periods_ps={},plans=["a"*64])
    for b,bank in enumerate(BANKS):
        for i,pair in enumerate(bank):
            for lane in pair:
                k=str(lane)
                f["task"][k]=f"{key}{b}"
                tag=f"{key}{b}_{i}"
                f["lanes"][k]=tag
                f["design_sha256"][k]=digest(tag.encode())
                f["periods_ps"][k]=2000+i*100
                f["features"][k]=dict(logic_stages=i+3,wire_fraction=0.2,fanout=3,clock_skew_ps=0)
    return f


class Paired(unittest.TestCase):
    def setUp(self):
        self.pred={2:100,7:100,3:110,6:110}
        self.observed={2:(112,118),7:(110,115),3:(88,90),6:(90,100)}

    def comparison(self):
        return compare(self.pred,self.observed,(2,7),(3,6))

    def test_replica(self):
        c=self.comparison()
        self.assertEqual(c["status"],"reversal")
        self.assertGreater(c["regret"][0],0)
        self.observed[7]=(70,75)
        self.assertEqual(self.comparison()["status"],"replica_discordant")
        self.observed[7]=(80,90)
        self.assertEqual(self.comparison()["status"],"overlap")
        self.observed[7]=None
        self.assertEqual(self.comparison()["status"],"missing_or_censored")
        self.assertIsNone(self.comparison()["regret"])

    def test_prediction(self):
        self.pred[7]=120
        self.assertEqual(self.comparison()["status"],"prediction_discordant")
        self.pred[7]=110
        self.assertEqual(self.comparison()["status"],"prediction_tie")

    def test_cluster(self):
        rows=[dict(status="reversal" if i==1 else "agrees",die_id=str(i)) for i in range(6)]
        self.assertIsNone(aggregate(rows[:4])["bootstrap"])
        a=aggregate(rows*2,1000)
        self.assertEqual(a["devices"],6)
        self.assertEqual(a["leave_one_out"]["1"],0)
        self.assertEqual(a["bootstrap"],aggregate(rows,1000)["bootstrap"])

    def test_interval_selector(self):
        a=validate_freeze(design("before","calibration"))
        # These in-memory test values cannot be passed through the archive reader.
        sample=[dict(die_id=f"d{i}",condition="fixture",lab="test",status={k:"bracketed" for k in LANES},run_sha256=str(i),
                     observed={k:(2500,2800) for k in LANES}) for i in range(3)]
        model=train(a,sample)
        old=deepcopy(a)
        old["role"]="prospective"
        with self.assertRaises(ValueError): apply(model,old)
        target=validate_freeze(design("after","prospective"))
        pred=apply(model,target)
        self.assertTrue(all(pred["corrected_ps"][i]>p for i,p in target["periods_ps"].items()))
        self.assertEqual(len(evaluate(pred,sample)),8)
        target["task"]=a["task"]
        with self.assertRaises(ValueError): apply(model,target)
        sample[-1]["observed"]={k:None for k in LANES}
        with self.assertRaises(ValueError): train(a,sample)

    def test_fixture_never_enters_campaign(self):
        base=Path("build/test_study")
        base.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=base,ignore_cleanup_errors=True) as t:
            root=Path(t)
            fixture.example(root)
            with self.assertRaises(ValueError):
                load_campaign(root/"prediction.json",[root/"run"])
