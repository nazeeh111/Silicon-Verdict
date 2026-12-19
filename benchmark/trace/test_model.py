"""Independent arithmetic and serialization controls for the public pilot."""

import json
import unittest

from manufacturing.records import digest

from . import blocks, inspect_run, model


def evaluate(n, op, plan, a, b, c):
    add = c if op == "cin" else int(op == "sub" or (op == "addsub" and c))
    if op in ("fir3", "fir5"):
        b *= int(op[-1])
    if op == "sub" or (op == "addsub" and c):
        b = ~b
    # Evaluate each interval as an unsigned block and an earlier carry.
    carry = [add]
    y = 0
    for j in range(n):
        y |= (((a >> j) ^ (b >> j) ^ carry[j]) & 1) << j
        step = plan[j] or 1
        offset = j + 1 - step
        mask = (1 << step) - 1
        total = ((a >> offset) & mask) + ((b >> offset) & mask) + carry[offset]
        carry.append(total >> step)
    return y


class Trace(unittest.TestCase):
    def test_known(self):
        model.locked()
        info = json.loads((model.UP / "frozen.json").read_bytes())
        self.assertEqual(info["weights"], model.WEIGHT)
        for n, op, k, p in info["jobs"]:
            if k == "default":
                continue
            for role in blocks.OPERATIONS:
                for a, b, flag in (
                    (-1, 1, 0),
                    (57, 2, 1),
                    (0, 0, 1),
                    (1 << (n - 1), -3, 0),
                ):
                    self.assertEqual(
                        evaluate(n, role, p, a, b, flag),
                        blocks.mathematical(n, role, a, b, flag),
                    )

    def test_ripple_and_controls(self):
        for op in blocks.OPERATIONS:
            plans = (model.fixed(8, "ripple"), blocks.sparse(8), model.fixed(8, "ks"))
            for p in plans:
                for a in range(0, 256, 13):
                    for b in range(0, 256, 7):
                        for c in (0, 1):
                            self.assertEqual(
                                evaluate(8, op, p, a, b, c),
                                blocks.mathematical(8, op, a, b, c),
                            )
        with self.assertRaisesRegex(ValueError, "stride"):
            model.construct(8, "cin", [0, 4, 1, 1, 1, 1, 1, 1])
        with self.assertRaisesRegex(ValueError, "training"):
            model.select(20, "cin")
        with self.assertRaisesRegex(ValueError, "unknown"):
            blocks.plan(24, "add", "typo")

    def test_training_and_evaluation(self):
        model.locked()
        for dataset in ("train", "test", "audit"):
            for row in map(
                json.loads, (model.UP / (dataset + ".jsonl")).read_bytes().splitlines()
            ):
                self.assertEqual(
                    digest(model.construct(row["n"], row["op"], row["p"]).encode()),
                    row["sha"],
                )
                self.assertEqual(row["n"] in model.TRAIN, dataset == "train")

    def test_port_order(self):
        for n, op in ((68, "addsub"), (32, "cin"), (20, "fir3")):
            for registered in (True, False):
                oracle = blocks.oracle(n, op, registered)
                control = blocks.spec(n, op)
                ports = (["clk", "rstn"] if registered else []) + ["a", "b"]
                if control:
                    ports.append(control)
                expected = ",".join(f".{k}({k})" for k in ports + ["y"])
                self.assertIn(f"candidate({expected});", oracle)

    def test_changes_rejected(self):
        good = "SAT proof finished - no model found: SUCCESS!"
        bad = "SAT proof finished - model found: FAIL!"
        inspect_run.controls(good + "\n" + bad)
        with self.assertRaisesRegex(ValueError, "port size"):
            inspect_run.controls(
                "Warning: Resizing cell port check.candidate.b\n" + good + "\n" + bad
            )
        for example in (good, bad, bad + "\n" + good, good + "\n" + bad + "\n" + bad):
            with self.assertRaisesRegex(ValueError, "proof"):
                inspect_run.controls(example)
        with self.assertRaisesRegex(ValueError, "endpoint count"):
            inspect_run.view("", 8, "min", "")
        with self.assertRaisesRegex(ValueError, "floorplan"):
            inspect_run.geometry("PINS 42 ;", 32, "cin", "left")
