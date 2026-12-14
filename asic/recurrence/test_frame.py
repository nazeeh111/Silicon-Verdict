"""Controls for inverse reachability, changing operands and frozen SV4 selection."""
import json
import unittest

from asic.accumulator.stage import verilog
from manufacturing.records import digest,formatted
from . import paths, select, stage


class FeedbackDesign(unittest.TestCase):
    def test_unchanged_macro_and_bound_dsp(self):
        old=json.loads((stage.BASE.parent/"accumulator/area/design.json").read_bytes())
        self.assertEqual(old["rtl_sha256"],digest(verilog().encode()))
        self.assertEqual((stage.BASE/"forecast.json").read_bytes(),formatted(stage.forecast()))
        self.assertEqual(stage.programs()[2:6],
                         ["k03x27_direct","k03x27_skew","k03x27_skew","k03x27_direct"])
        first,second=stage.project("one"),stage.project("two")
        self.assertEqual([k for k in first if first[k]!=second[k]],["info.yaml"])
        self.assertEqual(first["src/project.v"].count("reg [7:0] q"),15)

    def test_forward_exhaustion(self):
        # Construct transitions forwards, without the modular inverse.
        for x,y in sorted(set(paths.OLD.values())|set(stage.COEFFICIENTS.values())):
            result,states,launch=paths.census(x,y)
            seen=set()
            first=bytearray()
            second=bytearray()
            histogram=[0]*8
            for b in range(256):
                for a in range(256):
                    c=(x*a+y*b)&255
                    d=(x*a+y*c)&255
                    seen.add((b,c))
                    first.append(c)
                    second.append(d)
                    if (b^c).bit_count()==1:
                        i=(b^c).bit_length()-1
                        histogram[i]+=1
                        self.assertEqual(paths.stimulus(x,y,b,c),a)
                        self.assertTrue((launch[i]>>(a+256*b))&1)
                        self.assertNotEqual(c,d)
            self.assertEqual(len(seen),65536)
            self.assertEqual(histogram,[256]*8)
            self.assertEqual((digest(first),digest(second)),
                (result["first_sha256"],result["second_sha256"]))
            self.assertEqual((result["one_bit"],result["unchanged"]),(2048,256))
        self.assertRaises(ValueError,paths.stimulus,2,25,3,4)
        self.assertRaises(ValueError,paths.census,3,2)
        self.assertRaises(ValueError,paths.stimulus,3,25,256,1)

    def test_feedback_words(self):
        for a,b in [(21,1),(255,0),(0,0),(3,12)]:
            for edges in (1,2,3):
                row=stage.words(a,b,edges)
                self.assertEqual(row[15],(160,161,163,167)[edges])
                self.assertEqual(row[0],a)
                self.assertEqual(row[14],b if edges==2 else a^b)
                for _,x,y,_,_,lanes in stage.ROSTER.values():
                    # Closed form, different from the recurrence controller.
                    z=(b*y**edges+a*x*sum(y**i for i in range(edges)))&255
                    self.assertEqual([row[k] for k in lanes],[z]*4)

    def test_boundaries(self):
        for winner,sign in (("first",1),("second",-1)):
            self.assertEqual(select.classifier([sign*50001]*6,50001)["joint"],winner)
            self.assertEqual(select.classifier([sign*50000]*6,50001)["joint"],"unresolved")
            self.assertEqual(select.classifier([sign*50001]*6,50000)["joint"],"unresolved")
        self.assertEqual(select.classifier([100000,-100000]*3,100000)["pair"],"conflicting")
        self.assertEqual(select.classifier([0]*6,1,0)["joint"],"unresolved")

    def test_held_pin_protocol(self):
        test=paths.Feedback(3,27)
        self.assertEqual(test.assignment("uio_in[4]",3),(0,0))
        self.assertEqual(test.assignment("uio_in[5]",3),(paths.FULL,paths.FULL))
        self.assertEqual(test.assignment("q3[5]",3),test.assignment("lane_3.b[5]",3))
        self.assertRaises(ValueError,test.assignment,"q3[5]",4)
        self.assertEqual(test.assignment("ui_in[5]",3)[0],test.assignment("ui_in[5]",3)[1])

    def test_class_selection(self):
        base=dict(score_fs=100,winner=0,ab=[255,0],target=4)
        varied=[dict(base,score_fs=99),dict(base,winner=1),dict(base,target=5),dict(base,ab=[0,1])]
        self.assertTrue(all(paths.edge_key(r)>paths.edge_key(base) for r in varied))


if __name__=="__main__":
    unittest.main()
