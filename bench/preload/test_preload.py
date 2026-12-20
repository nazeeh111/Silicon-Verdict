"""Detect malformed prices, plausible-looking subcycles and readout faults."""

import unittest

from . import baselines, oracle, program
from . import verify as v


class Witness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.blob = (v.HERE / "cycle.bin").read_bytes()
        cls.path, cls.proof = v.audit()

    def test_uniform(self):
        row = self.proof["uniform"]
        self.assertEqual(row["lower_bound"], 98739)
        self.assertEqual(row["lower_bound"], row["data_writes"])
        self.assertEqual(row["gap"], 0)
        self.assertEqual(
            row["forecast"],
            {"mean_at_most_0_70": False, "save_40_percent": False, "exact_proof": True},
        )
        self.assertEqual(row["data_write_histogram"], [16, 32301, 33219, 0])
        self.assertEqual(baselines.price(self.path)["cyclic_edges"], 295347)
        self.assertEqual(v.package(self.proof), (v.HERE / "costs.json").read_bytes())

    def test_high_edges(self):
        for base in (2, 4, 8, 16):
            n = base**2
            for i in range(n):
                dst = v.post(i, base)
                self.assertEqual(
                    v.constraints(dst, base),
                    {j for j in range(n) if v.score(dst, j, base) >= 2},
                )
        for i in range(65536):
            self.assertEqual(v.post(i), baselines.outputs(i))

    def test_reject_subtours(self):
        # Swapping the two outgoing arcs in a cycle leaves every indegree one.
        t = bytearray(self.blob)
        k = 3 * self.path[25]
        t[:2], t[k : k + 2] = t[k : k + 2], t[:2]
        with self.assertRaisesRegex(ValueError, "early cycle"):
            v.check(t)
        with self.assertRaisesRegex(ValueError, "size"):
            v.check(self.blob[:-1])
        t = bytearray(self.blob)
        last = self.path[-1] * 3
        t[last : last + 2] = self.path[2].to_bytes(2, "little")
        with self.assertRaisesRegex(ValueError, "unclosed"):
            v.check(t)

    def test_reject_prices_without_hash(self):
        t = bytearray(self.blob)
        t[2] = 255
        with self.assertRaisesRegex(ValueError, "integer price"):
            v.check(t)
        t[2::3] = bytes(v.N)
        with self.assertRaisesRegex(ValueError, "uncovered"):
            v.check(t)
        t = bytearray(self.blob)
        i = next(k for k in range(2, len(t), 3) if t[k] == 0)
        t[i] = 1
        with self.assertRaisesRegex(ValueError, "do not meet"):
            v.check(t)

    def test_grouped(self):
        rows = self.proof["contiguous"]
        self.assertEqual(
            {r["repeated_word"] for r in rows}, {None, 4794, 23709, 6558, 65357}
        )
        for row in rows:

            def code(label, item=row):
                return "/".join(
                    map(
                        str,
                        [
                            item["assignment"],
                            item["shared_ppm"],
                            item["separate_ppm"],
                            label,
                        ],
                    )
                )

            word = row["repeated_word"]
            if word is None:
                with self.assertRaises(ValueError):
                    program.selected(self.path, self.proof, code("last_guarantee"))
            else:
                before = row["last_guarantee"]
                after = row["first_possible"]
                self.assertEqual(before["cyclic_edges"] + 6, after["cyclic_edges"])
                self.assertEqual(before["data_writes"] + 3, after["data_writes"])
                order, budget = program.selected(
                    self.path, self.proof, code("first_possible")
                )
                n = after["extra"]
                self.assertEqual(order.count(word), n + 1)
                j = order.index(word)
                self.assertEqual(order[:j] + order[j + n :], self.path)
                self.assertEqual(budget["data_writes"], 98739 + 3 * n)

    def test_command_mutations(self):
        order = self.path[:12]
        cmd, ans = program.compile_cycle(order)
        self.assertEqual(oracle.run(cmd, order, ans)["read_bytes"], len(ans))
        for k in [1, 2, 16, 23, 64, 79, len(ans) - 1]:
            changed = bytearray(ans)
            changed[k] ^= 1
            with self.assertRaises(ValueError):
                oracle.run(cmd, order, changed)
            with self.assertRaises(ValueError):
                program.readback_verdict(cmd, changed)
        for k in [0, 49, 99, 144, 145, 146, 147, 276, len(cmd) - 1]:
            bad = bytearray(cmd)
            bad[k] ^= 1
            with self.assertRaises(ValueError):
                oracle.run(bad, order)
        for bad in [cmd[:-4], cmd + cmd[-4:], cmd[:144] + cmd[148:]]:
            with self.assertRaises(ValueError):
                oracle.run(bad, order)
        with self.assertRaises(ValueError):
            oracle.run(cmd, order, ans + b"\0")
        with self.assertRaises(ValueError):
            oracle.run(cmd, order[1:] + order[:1], ans)

    def test_repeat_hold(self):
        for word in (4794, 6558, 23709, 65357):
            order = [0, word, word, word, 65535]
            cmd, ans = program.compile_cycle(order)
            report = oracle.run(cmd, order, ans)
            self.assertEqual(report["read_bytes"], 5 * 64 + 32)
            self.assertEqual(ans[64:128], ans[128:192])
            self.assertEqual(ans[64:128], ans[192:256])


if __name__ == "__main__":
    unittest.main()
