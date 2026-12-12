"""Protocol and rejection tests. No file downloads."""
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import experiment
import report


class HistoricalStudy(unittest.TestCase):
    def test_coverage(self):
        grid=experiment.targets()
        self.assertEqual(len(grid),354)
        self.assertTrue(set(experiment.ANCHORS).isdisjoint(grid))
        self.assertTrue(all(sum(t[0]==v and kind=="biased" for t,kind in grid.items())==20
                            for v in range(72,89)))
        self.assertEqual(experiment.index("-1.990000000000001"),-199)
        with self.assertRaises(ValueError):
            experiment.index("0.721")

    def test_extraction(self):
        raw=",vdd,vbbn,vbbp,frequency,vdd_current,jitter,status\n"
        raw+="1,0.8,0,0,100,2,2,[]\n2,0.72,0,0,99,2,1,bad\n"
        raw+="3,0.88,0,0,redacted,0,0,[]\n4,0.8,-1,0,NaN,1,1,[]\n"
        with TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            p=Path(tmp)/"sample"
            p.write_text(raw)
            n,values=experiment.sample(p,set(experiment.ANCHORS))
            self.assertEqual(n,4)
            self.assertEqual([x[2] for x in values],["flagged","invalid","ok","absent","invalid"])
            # A held-out value is not a calibration row.
            changed=raw+"5,0.79,-0.2,0,arbitrary,1,1,[]\n"
            p.write_text(changed)
            self.assertEqual(experiment.sample(p,set(experiment.ANCHORS))[1],values)
            p.write_text(changed+"6,0.8,0,0,90,1,1,[]\n")
            with self.assertRaisesRegex(ValueError,"duplicate"):
                experiment.sample(p,set(experiment.ANCHORS))

    def test_split(self):
        with self.assertRaisesRegex(ValueError,"leaked"):
            experiment.load(experiment.PUBLISHED/"test.csv","fit")
        with self.assertRaisesRegex(ValueError,"leaked"):
            experiment.load(experiment.PUBLISHED/"fit.csv","test")

    def test_forecast_tie_and_exclusion(self):
        panel=experiment.targets()
        predictions={(i,t):[Decimal(1)]*4 for i in experiment.HELD for t in panel}
        test={(i,t):Decimal(2*i) for i in experiment.HELD for t in panel}
        first=next(iter(panel))
        test[6,first]=None
        rows=report.compare(test,predictions)
        stats=report.stats(rows,"central")
        self.assertEqual(stats["excluded"],4)
        self.assertEqual(stats["strict"],0)
        self.assertEqual(stats["prediction_ties"],3536)
        self.assertEqual(stats["reversals"],0)
        self.assertGreater(stats["mean_regret_pct"],0)
        self.assertEqual(rows[-1]["central"]["pick"],9)


if __name__=="__main__":
    unittest.main()
