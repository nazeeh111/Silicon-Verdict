"""Use the preparation pulse train in both independent voltage readers."""

import json
import unittest
from decimal import Decimal
from types import SimpleNamespace

from . import decks, independent, predict, prime, simulate
from .simulate import drive


def miniature(prime_width, extra=False):
    trial = json.loads(predict.BASE.read_bytes())["trials"]["conventional"]
    targets = [f"lane_{k}.sampled[7]" for k in trial["lanes"]]
    wires = [*targets, "edges[3]", "lane_1.sampled[1]"]
    columns = (
        ["clk"]
        + [w + "/" + p for w in wires for p in ("Q", "CLK")]
        + [w + "/D" for w in targets]
    )
    meta = {
        "columns": columns,
        "registers": wires,
        "targets": targets,
        "corner": "tt",
        "stimulus": trial["stimulus"],
        "launch_ps": 73000,
        "step_ps": 8,
        "stop_ps": 84000,
        "period_ps": "1800",
    }

    def ramp(t, e):
        return max(0, min(1, (t - e + 25) / 50))

    def trace(t):
        pulses = [(n, 2500) for n in range(3000, 63000, 10000)] + [
            (63000, prime_width),
            (73000, 900),
            (74800, 900),
        ]
        if extra:
            pulses.append((70000, 350))
        return sum(ramp(t, e) - ramp(t, e + w) for e, w in pulses)

    data = []
    for t in range(0, 84001, 8):
        row = [trace(t)]
        local = trace(t - 300)
        for j in range(len(wires)):
            row.extend([ramp(t, 75550) if j >= 2 else 0, local])
        row.extend([ramp(t, d) for d in (75300, 75200, 74800, 74900)])
        data.append([t * 1e-12, *[1.2 * v for v in row]])
    raw = "".join(" ".join(str(x) for x in row) + "\n" for row in data)
    return trial, data, raw, meta


class Prime(unittest.TestCase):
    def test_complete_hires_report_only(self):
        from scripts.archive_run import LIMIT, archive_limit

        for arm in ("aperture", "prime"):
            prefix = "audit-transient-" + arm + "-"
            self.assertEqual(archive_limit(prefix + "a" * 40), 2 * LIMIT)
            for bad in ("a" * 41, "1" * 39, "x" * 40, "", "0" * 40 + ".zip"):
                self.assertEqual(archive_limit(prefix + bad), LIMIT)

    def test_clock_crossings_with_command_and_prime(self):
        for width, extra, ok in [
            (2500, False, False),
            (1000, False, True),
            (1000, True, False),
        ]:
            with self.subTest(high=width, extra=extra):
                trial, data, raw, meta = miniature(width, extra)
                proposed = simulate.review(data, meta)
                _, wrong, bits, _, _ = independent.reduce(raw, meta, trial)
                self.assertEqual(bits, [0, 0, 1, 1])
                self.assertEqual(proposed["bits"], bits)
                self.assertEqual(not wrong, ok)
                self.assertEqual(proposed["state"] == "qualified", ok)
                if not ok:
                    self.assertEqual(len(wrong), 7)
                    self.assertTrue(all(f == "clock" for n, f in wrong))

    def test_restore_exact_commands(self):
        trial = json.loads(predict.BASE.read_bytes())["trials"]["graph"]
        c, stop = simulate.command(trial, 1836.35)
        source = drive(0, "clk", "clock", c["clk"], "1.2", 50)
        fixed = prime.retime(source)
        self.assertEqual(prime.retime(fixed, True), source)
        net = SimpleNamespace(bindings={"clk": "clock"})
        for s, old in ((source, True), (fixed, False)):
            points = decks.ports(s, net)["clk"]
            self.assertEqual(
                prime.shape(points, Decimal("1836.35"), old)["falls"], 2 + old
            )
            with self.assertRaises(ValueError):
                prime.shape(points, Decimal("1836.35"), not old)
        with self.assertRaises(ValueError):
            prime.retime(source + source)
        self.assertGreater(stop, 79000)

    def test_input_study_is_distinct(self):
        old = decks.inputs()
        current = prime.inputs()
        self.assertEqual(len(current), 30)
        for key, v in current.items():
            self.assertTrue(
                all(
                    old[key][name] == v[name]
                    for name in ("period_ps", "columns", "logical_state")
                )
            )
            self.assertTrue(all(v[n] != old[key][n] for n in ("deck", "model")))
        self.assertEqual(len({v["deck"] for v in current.values()}), 30)


if __name__ == "__main__":
    unittest.main()
