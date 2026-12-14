"""Controls for the independent electrical trace checker."""

import json
import unittest

from . import decks, predict, simulate
from . import independent as audit


class SecondReader(unittest.TestCase):
    def test_edges(self):
        self.assertEqual(
            audit.crossings([1, 2, 3, 4, 5, 6, 7], [0, 1, 1, 2, 1, 0, 2], 1, 0),
            [(True, 2), (False, 5), (True, 6.5)],
        )
        self.assertEqual(audit.crossings([1, 2, 3], [0, 0, 0], 1, 0), [])

    def test_prepared_values(self):
        for trial in json.loads(predict.BASE.read_bytes())["trials"].values():
            pair = trial["stimulus"]
            for state in (False, True):
                x = audit.expected(pair[:2], pair[2:], state)
                for pin, bit in x.items():
                    self.assertEqual(bit, simulate.expected(pin, pair, state))

    def test_inventory(self):
        self.assertEqual(len(decks.inputs()), 30)

    def test_incomplete(self):
        for raw in ("0 1\n12e-12 0", "0 1\n0 1\n8e-12 0"):
            with self.assertRaises(ValueError):
                audit.samples(raw, ["clk"], 8, 8)

    def test_stored_bits(self):
        trial = json.loads(predict.BASE.read_bytes())["trials"]["conventional"]
        p = trial["stimulus"]
        target = [f"lane_{n}.sampled[7]" for n in trial["lanes"]]
        wires = [*target, "edges[3]", "lane_1.sampled[1]"]
        cols = (
            ["clk"]
            + [w + "/" + pin for w in wires for pin in ["Q", "CLK"]]
            + [w + "/D" for w in target]
        )
        meta = {
            "columns": cols,
            "registers": wires,
            "targets": target,
            "corner": "tt",
            "stimulus": p,
            "launch_ps": 73000,
            "step_ps": 8,
            "stop_ps": 84000,
            "period_ps": "1800",
        }

        def edge(t, r):
            return min(1, max(0, (t - r + 20) / 40))

        def pulse(t):
            return sum(edge(t, r) - edge(t, r + 900) for r in (73000, 74800))

        points = []
        for t in range(0, 84001, 8):
            q = [pulse(t)]
            for j, w in enumerate(wires):
                q.extend([edge(t, 75100) if j >= 2 else 0, pulse(t - 200)])
            q += [edge(t, 75170), edge(t, 75190), edge(t, 74850), edge(t, 74840)]
            points.append([t * 1e-12, *[1.2 * k for k in q]])

        def classify():
            raw = "".join(" ".join(map(str, r)) + "\n" for r in points)
            return audit.reduce(raw, meta, trial)

        n, issues, bits, delta, _details = classify()
        self.assertEqual((n, issues, bits), (len(points), [], [0, 0, 1, 1]))
        self.assertEqual(bits, simulate.review(points, meta)["bits"])
        self.assertEqual([round(v) for v in delta], [170, 190, -150, -160])
        points[-1][cols.index("edges[3]/Q") + 1] = 0
        self.assertIn(("edges[3]", "final"), classify()[1])


if __name__ == "__main__":
    unittest.main()
