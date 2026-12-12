"""Control overlap, strict gaps and crossed assignments must not produce wins."""
from copy import deepcopy
import json
from pathlib import Path
import struct
import unittest

from .comparison import CORNERS, ARMS, MATRIX, threshold, eligible, fs, one_corner, rank
from .records import normalize_gds, norm, BASE, metadata, PINS


class Rules(unittest.TestCase):
    def test_timing_margin(self):
        case={k:dict(gaps_fs=[100000,200000],control_gap_fs=50000) for k in CORNERS}
        v=threshold(case)
        self.assertTrue(eligible(v,24))
        self.assertFalse(eligible(v,25))
        self.assertEqual(v["radius_limit_ps"],25)
        case["ff"]["control_gap_fs"]=0
        self.assertFalse(eligible(threshold(case),0))
        case["ff"]["control_gap_fs"]=200000
        case["ss"]["gaps_fs"][0]=-1
        self.assertIn("discordant_or_tied",threshold(case)["reasons"])
        case["ss"]["gaps_fs"][1]=-1
        self.assertFalse(eligible(threshold(case),0))
        with self.assertRaises(ValueError):
            threshold({"tt":case["tt"]})
        with self.assertRaises(ValueError):
            fs(0.0001)

    def test_exact_pairing(self):
        x={"paths_ps":{f"capture_{n:02}":{"max":1000 if n in (0,1,14) else 2000+n} for n in range(15)},
           "control_ps":1000,"limiting":"capture_14","possible_veto":[],
           "comparisons":{"3/6":{"challenger_minus_direct_ps":[1,-1],
                                 "strict_same_order":False,"any_veto":False}}}
        self.assertEqual(one_corner(x,ARMS["add_draw"])["gaps_fs"],[1000,-1000])
        x["comparisons"]["3/6"]["strict_same_order"]=True
        with self.assertRaises(ValueError):
            one_corner(x,ARMS["add_draw"])

    def test_electrical_fault_and_tie_break(self):
        def case(p,s):
            def mode(n):
                return dict(qualified_counts={"25":n},minimum_control_gap_ps=300)
            return dict(strategy="area",tiles="1x2",modes=dict(held=mode(p),select=mode(s)),
                        logic_cells=1,electrical_exceptions={})
        a={key:case(1,0) for key in MATRIX}
        a["dual"]=case(2,2)
        a["ring"]=case(3,0)
        self.assertEqual(rank(a)[0],["ring"])
        a["ring"]["electrical_exceptions"]={"max_fanout":1}
        self.assertEqual(rank(a),[["dual"],["plain","phase_two"]])
        a["plain"]["tiles"]="2x2"
        with self.assertRaises(ValueError):
            rank(a)

    def test_metadata_and_geometry(self):
        def rec(code,data=b""):
            return struct.pack(">HH",len(data)+4,code)+data
        def gds(day,cell):
            return rec(0x0102,bytes([day])*24)+rec(0x0502,bytes([day])*24)+rec(0x0606,cell)+rec(0x0400)
        x=gds(1,b"C1")
        self.assertEqual(normalize_gds(x),normalize_gds(gds(2,b"C1")))
        self.assertNotEqual(normalize_gds(x),normalize_gds(gds(1,b"C2")))
        with self.assertRaises(ValueError):
            normalize_gds(x[:-4])
        self.assertNotEqual(norm("x.spef",b'*DATE "t0"\nR 1 2 0.1'),
                            norm("x.spef",b'*DATE "t1"\nR 1 2 0.2'))
        raw=(BASE/(PINS[0][0]+".json")).read_bytes()
        metadata(0,raw)
        with self.assertRaises(ValueError):
            metadata(0,raw+b"\n")


if __name__=="__main__":
    unittest.main()
