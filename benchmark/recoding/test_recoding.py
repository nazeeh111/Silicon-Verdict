"""No inference or EDA installation is required for these controls."""
import unittest
from infer import METHODS, prompts, summarize, frame, previous
from circuits import Graph, TASKS, digits


class Recodings(unittest.TestCase):
    def test_coding(self):
        for c in range(1, 256):
            for signed in (False, True):
                d = list(digits(c,signed))
                self.assertEqual(sum(n*(1<<k) for n,k in d), c)
                if signed:
                    self.assertTrue(all(b-a >= 2 for (_,a),(_,b) in zip(d,d[1:])))

    def test_exhaustive(self):
        self.assertEqual(TASKS, frame())
        self.assertFalse(set(TASKS.values())&set(previous().values()))
        self.assertEqual(len(TASKS),12)
        for x, y in TASKS.values():
            for method in METHODS:
                g = Graph(x,y,method)
                g.exhaustive()
                self.assertIn("assign y =",g.render())
        graph = Graph(7,15,"signed")
        graph.ops[-1] = ("+",0,1)
        with self.assertRaisesRegex(ValueError,"arithmetic mismatch"):
            graph.exhaustive()

    def test_position_control(self):
        # Synthetic scores with a constant 100-point bias for A.
        replies = []
        for _,_,order,_ in prompts():
            scores = [(100 if i==0 else 0)+int(m=="binary") for i,m in enumerate(order)]
            replies.append("24"+"".join(f" {32+i} {s}" for i,s in enumerate(scores)))
        obj = summarize("\n".join(replies))
        for r in obj["tasks"].values():
            self.assertEqual(r["chosen"], "binary")
            self.assertFalse(r["stable"])
            self.assertEqual([o["top_letter"] for o in r["replies"]], ["A"]*4)
        for damaged in (replies[1:], replies + [replies[1]], [line.replace("32 ","10 ") for line in replies]):
            with self.assertRaises(ValueError):
                summarize("\n".join(damaged))


if __name__ == "__main__":
    unittest.main()
