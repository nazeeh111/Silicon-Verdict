from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from entry import compile_graph, decode, score, exhaustive
from propose import make


class Submission(unittest.TestCase):
    def setUp(self):
        self.x=make("fir35",Path("benchmark/example/reply.json").read_bytes(),
                    "example","model","Codex","GPT-6")

    def test_checks(self):
        self.assertIn("module dut",compile_graph(self.x))
        for nodes in [[["add",0,2]], [["shl",0,8]], [["sub",True,0]], [["include",0,1]],
                      [["add",0,1],["xor",0,1]], [["add",0,1]]*65]:
            with self.assertRaises(ValueError):
                compile_graph(dict(self.x,nodes=nodes))
        with self.assertRaisesRegex(ValueError,"counterexample"):
            exhaustive(dict(self.x,nodes=[["add",0,1]]))

    def test_json(self):
        for payload in (b'{"x":1,"x":2}', b"x"*16385):
            with self.assertRaises(ValueError):
                decode(payload)
        with self.assertRaises(ValueError):
            compile_graph(dict(self.x,id="../overwrite"))
        with self.assertRaises(ValueError):
            compile_graph(dict(self.x,forecast=dict(self.x["forecast"],period_ps=True)))

    def test_evidence(self):
        with self.assertRaises(ValueError):
            score(self.x["forecast"],"die_pair",100,130)
        self.assertIsNone(score(self.x["forecast"],"ice40_route",100,100)["brier"])
        self.assertAlmostEqual(score(self.x["forecast"],"ice40_route",100,130)["decision_regret"],0.3)
