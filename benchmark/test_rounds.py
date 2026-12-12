"""Round and pull-request regression tests. No fixtures enter the public table."""
import copy
import hashlib
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))

import check_pr
from entry import sha
from rounds import summarize, compare, dump, result_rows, inventory, render, STAGE


class Scores(unittest.TestCase):
    def setUp(self):
        self.lock=inventory([Path("benchmark/example/entry.json")],True)
        self.obj=self.lock["entries"][0]
        timing=dict(sat="pass",seed_11_ps=123,seed_29_ps=112,seed_47_ps=111,route_ps=112)
        self.candidate=dict(timing,entry="example",stage=STAGE,evidence="fpga_route_estimate",
                            checked_inputs=65536,rtl_sha256=self.obj["rtl_sha256"],
                            payload_sha256=self.obj["payload_sha256"])
        self.base=dict(timing,method="direct",task="fir35",rtl_sha256=sha(render("fir35","direct").encode()),
                       seed_11_ps=121,seed_29_ps=119,seed_47_ps=122,route_ps=121)

    def test_tie_and_stability(self):
        x=compare(self.obj,self.candidate,self.base)
        self.assertFalse(x["stable"])
        self.assertEqual(x["status"],"win")
        self.assertAlmostEqual(x["brier"],.4225)
        baseline=dict(self.base,seed_11_ps=112,seed_29_ps=112,route_ps=112)
        y=compare(self.obj,self.candidate,baseline)
        self.assertIsNone(y["brier"])
        self.assertEqual(y["decision_regret"],0)
        self.assertEqual(summarize([(self.obj,y)])["ranking"],[])

    def test_mixed_stage_and_tampering(self):
        for updates in (dict(stage="ihp_extracted"),dict(payload_sha256="0"*64),dict(route_ps=113),
                        dict(seed_11_ps=0),dict(seed_29_ps=True),dict(sat="missing"),
                        dict(evidence="asic_silicon"),dict(checked_inputs=65535)):
            with self.assertRaises(ValueError):
                compare(self.obj,dict(self.candidate,**updates),self.base)
        with self.assertRaises(ValueError):
            compare(self.obj,self.candidate,dict(self.base,task="sub"))

    def test_only_common_tasks(self):
        x=compare(self.obj,self.candidate,self.base)
        b=dict(self.obj,creator="second")
        rows=[(self.obj,x),(b,dict(x,brier=.1)),(dict(b,task="add"),x)]
        board=summarize(rows)
        self.assertEqual(board["common_tasks"],["fir35"])
        self.assertEqual(board["ranking"][0]["creator"],"second")
        self.assertEqual(summarize(rows+[(dict(b,creator="third",task="sub"),x)])["ranking"],[])
        with self.assertRaises(ValueError):
            summarize(rows+[(b,x)])

    def test_exclusions(self):
        report=dict(lock_sha256=sha(dump(self.lock)),direct={"fir35":self.base},
                    implementations=[self.candidate])
        data,rows=result_rows(self.lock,report)
        self.assertEqual((data["ranking"],rows),([],[]))
        with self.assertRaises(ValueError):
            result_rows(self.lock,dict(report,implementations=[]))
        copy_lock=copy.deepcopy(self.lock)
        copy_lock["entries"][0]["forecast"]["stage"]="die_pair"
        other=dict(lock_sha256=sha(dump(copy_lock)),implementations=[])
        data,rows=result_rows(copy_lock,other)
        self.assertEqual(len(data["postponed"]),1)
        self.assertEqual(len(rows),0)

    def test_diff_exactly_one_regular_entry(self):
        data=b"trial\n"
        one=dict(filename="entries/test.json",status="added",
                 sha=hashlib.sha1(b"blob 6\0"+data).hexdigest())
        check_pr.validate_diff([one],"test.json",data)
        for v in ([],[one,one],[dict(one,status="modified")],[dict(one,filename="README.md")],
                  [dict(one,sha="0"*40)]):
            with self.assertRaises(ValueError):
                check_pr.validate_diff(v,"test.json",data)


if __name__=="__main__":
    unittest.main()
