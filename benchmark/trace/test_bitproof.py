"""Truth tables, diagram witnesses, grammar and source identity controls."""

import base64
import gzip
import itertools
import json
import tempfile
import unittest
from pathlib import Path

if __package__:
    from . import bitproof as p
    from . import faults
else:
    import bitproof as p
    import faults


def encode(n, a, b, c):
    assignment = c
    for i in reversed(range(n)):
        # Index zero is reserved even in a circuit without a control.
        assignment |= ((a >> i) & 1) << (2 * i + 1)
        assignment |= ((b >> i) & 1) << (2 * i + 2)
    return assignment


class Arithmetic(unittest.TestCase):
    def test_exhaustive(self):
        n = 4
        count = 0
        for op, expr in {
            "add": "a+b",
            "sub": "a-b",
            "addsub": "sub ? a-b : a+b",
            "cin": "a+b+cin",
            "fir3": "a + b + (b << 1)",
            "fir5": "a + b + (b << 2)",
        }.items():
            extra = ", input " + p.CONTROL[op] if op in p.CONTROL else ""
            direct = (
                f"module top(input [3:0] a,b{extra}, output [3:0] y);\n"
                f"assign y = {expr};\nendmodule\n"
            )
            d = p.Diagram()
            truth = p.specification(d, op, n)
            circuit = p.implementation(d, op, n, direct)
            self.assertEqual(circuit, truth)
            controls = range(2) if extra else (0,)
            for a, b, c in itertools.product(range(16), range(16), controls):
                value = faults.arithmetic(op, n, a, b, c)
                self.assertEqual(
                    p.evaluate(d, truth, encode(n, a, b, c)), value, (op, a, b, c)
                )
                count += 1
        self.assertEqual(count, 2048)

    def test_gates_and_sharing(self):
        d = p.Diagram()
        x, y = d.node(0), d.node(1)
        for op, result in (
            ("&", [0, 0, 0, 1]),
            ("|", [0, 1, 1, 1]),
            ("^", [0, 1, 1, 0]),
        ):
            v = d.gate(op, x, y)
            self.assertEqual(v, d.gate(op, y, x))
            self.assertEqual([d.evaluate(v, i) for i in range(4)], result)
            self.assertEqual(d.evaluate(v, d.witness(v)), 1)
        self.assertEqual(d.node(0, y, y), y)
        with self.assertRaisesRegex(ValueError, "variable order"):
            d.node(1, x, 1)
        with self.assertRaisesRegex(ValueError, "witness"):
            d.witness(0)

    def test_reversed_control_and_deep_driver(self):
        for case in ("addsub-71", "sub-67", "fir3-34", "cin-69"):
            rows = list(faults.pairs(case, self.cases[case]))
            n = p.task(case)[1]
            for name, _, _, w in rows:
                if name != "default":
                    self.assertEqual(w["bit"], n - 1)
                elif case == "addsub-71":
                    self.assertEqual(w["control"], 1)
        d = p.Diagram()
        s = self.cases["addsub-23"]["brent"].replace("c[0] = sub;", "c[0] = 1'b0;")
        w = p.difference(
            d, p.specification(d, "addsub", 23), p.implementation(d, "addsub", 23, s)
        )
        self.assertEqual((w["bit"], w["control"]), (0, 1))

    @classmethod
    def setUpClass(cls):
        cls.cases = p.catalog()

    def test_unsupported(self):
        good = self.cases["add-17"]["brent"]
        for old, new in (
            ("[16:0]", "[17:0]"),
            ("z[0] & c[0]", "z[0] & c[99]"),
            ("z[0] & c[0]", "z[0] & c[1]"),
            ("c[1] =", "c[0] ="),
            ("c[1] =", "c[17] ="),
            ("input", "inout"),
            ("endmodule", "assign y = z;\nendmodule"),
            ("z ^ c", "z + c"),
            ("1'b0", "1'bx"),
            ("module top", "module top2"),
            ("wire [16:0] t = b;", "wire [16:0] t = b ^ {16{sub}};"),
        ):
            text = good.replace(old, new, 1)
            self.assertNotEqual(text, good)
            with self.subTest(text=old), self.assertRaises(ValueError):
                p.implementation(p.Diagram(), "add", 17, text)

    def test_tamper(self):
        start = "globalThis.SV_CARRY_SOURCE="
        m = json.loads(p.SOURCE.read_text()[len(start) : -2])
        raw = gzip.decompress(base64.b64decode(m["add-17"]))
        altered = raw.replace(b"a+b", b"a-b")
        self.assertNotEqual(raw, altered)
        with tempfile.TemporaryDirectory() as temp:
            f = Path(temp) / "code.js"
            for src in (
                {"add-17": m["add-17"]},
                {**m, "add-17": base64.b64encode(gzip.compress(altered)).decode()},
                {**m, "add-17": m["cin-21"]},
                {**m, "add-17": base64.b64encode(gzip.compress(raw) + b"x").decode()},
            ):
                f.write_text(start + json.dumps(src) + ";\n")
                with self.assertRaises(ValueError):
                    p.catalog(f)
            f.write_bytes(p.SOURCE.read_bytes() + b"extra\n")
            with self.assertRaises(ValueError):
                p.catalog(f)
            with self.assertRaises(ValueError):
                p.unique([("A", 1), ("A", 2)])

    def test_no_replace(self):
        single = {"add-17": {"brent": self.cases["add-17"]["brent"]}}
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "rtl"
            p.export(folder, single)
            f = folder / "add-17/brent.v"
            self.assertEqual(f.read_bytes(), single["add-17"]["brent"].encode())
            f.write_bytes(b"modified")
            with self.assertRaises(FileExistsError):
                p.export(folder, single)
            self.assertEqual(f.read_bytes(), b"modified")


if __name__ == "__main__":
    unittest.main()
