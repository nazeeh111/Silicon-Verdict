"""Exercise failure modes with previous single-site samples plus explicit synthetic pairs."""

import copy
import json
import unittest

from .. import storage
from . import archive as a
from . import oracle, public, transfer
from . import simulate as s


def fixture():
    root = s.HERE.parent / "inversions"
    cols = storage.restore((root / a.STORE).read_bytes())
    original = json.loads((root / "index.json").read_bytes())["table"]["four"]
    ids = {}

    def add(i, pool):
        return [*s.CASES[i], *(ids.setdefault(b, len(ids)) for b in pool)]

    rows = [add(i, [cols[k] for k in u]) for i, u in enumerate(original)]
    gold = [cols[k] for k in original[0]]
    single = [cols[k] for k in original[1]]
    for j in range(43, len(s.CASES)):
        words = gold.copy()
        if j in (43, 44):
            # A hidden error off all four earlier probes, once per response type.
            if j == 44:
                words = single.copy()
            b = bytearray(words[0])
            b[12345] ^= 1
            words[0] = bytes(b)
        if j == 45:
            # Explicit synthetic unanimous failure with passing echo controls.
            b = bytearray(words[0])
            b[12345] ^= 2
            words[:8] = [bytes(b)] * 8
        rows.append(add(j, words))
    return list(ids), rows


class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cols, cls.rows = fixture()

    def test_synthetic_alias(self):
        obj, table = transfer.score("four", self.cols, self.rows)
        self.assertEqual(
            obj["pairs_by_equivalence"], {"healthy": 817, "single": 0, "new": 3}
        )
        self.assertEqual(obj["pairs"]["alias_healthy"], 2)
        self.assertEqual(obj["pairs"]["alias_single"], 1)
        self.assertEqual(obj["arithmetic_classes"]["unresolved_pairs"], 4)
        self.assertEqual(obj["pairs"]["missed"], 2)
        self.assertEqual(obj["exposures"]["both_miss"], 1)
        self.assertEqual(obj["witnesses"]["both_miss"]["input"], 12345)
        self.assertEqual(obj["witnesses"]["alias_single"]["input"], 12345)
        self.assertEqual(len(table.splitlines()), 821)

    def test_lossless_columns_and_corruption(self):
        pack = a.compress(self.cols)
        n = len(self.cols)
        self.assertEqual(a.expand(pack, n), self.cols)
        for buf, expected in (
            (pack, n + 1),
            (pack, n - 1),
            (pack[:-1], n),
            (pack + b"\0", n),
            (a.compress([*self.cols, self.cols[0]]), n + 1),
        ):
            with self.assertRaises(ValueError):
                a.expand(buf, expected)

    def test_case_order(self):
        for test in (
            "repeated",
            "swapped",
            "missing",
            "extra",
            "noninteger",
            "index",
            "truncated",
        ):
            row = copy.deepcopy(self.rows)
            if test == "repeated":
                row[50] = row[51]
            if test == "swapped":
                row[40], row[41] = row[41], row[40]
            if test == "missing":
                row.pop()
            if test == "extra":
                row.append(row[-1])
            if test == "noninteger":
                row[-1][-1] = False
            if test == "index":
                row[-1][-1] = len(self.cols)
            if test == "truncated":
                row[-1].pop()
            with self.subTest(test=test), self.assertRaises(ValueError):
                a.serial_order(self.cols, row)

    def test_original_notices(self):
        data = public.TRANSCRIPT.read_bytes()
        linux = public.verify(data)
        for m, obs in linux.items():
            altered = copy.deepcopy(obs)
            altered["outputs"]["compile.log"] = "a" * 64
            altered["tools"]["compiled_test"] = "b" * 64
            public.comparison(altered, obs)
            altered["outputs"]["samples.bin"] = "c" * 64
            with self.assertRaisesRegex(ValueError, "different output"):
                public.comparison(altered, obs)
            for kind in ("reused", "skipped", "changed"):
                item = json.loads(data)
                if kind == "reused":
                    item[m] = item["exchange4" if m == "four" else "four"]
                if kind == "skipped":
                    item[m]["steps"][0]["conclusion"] = "skipped"
                if kind == "changed":
                    msg = item[m]["notice"]["message"]
                    item[m]["notice"]["message"] = msg.replace(
                        obs["outputs"]["samples.bin"], "0" * 64
                    )
                with self.assertRaises(ValueError):
                    public.verify(public.formatted(item))

    def test_missing_repeat_or_misassigned_jobs(self):
        one = public.TRANSCRIPT.read_bytes()
        two = public.OTHER.read_bytes()
        self.assertEqual(public.sha(two), public.OTHER_PIN)
        with self.assertRaisesRegex(ValueError, "wrong job"):
            public.verify(one, public.REPEAT)
        with self.assertRaisesRegex(ValueError, "wrong job"):
            public.verify(two)
        for m, obs in public.verify(two, public.REPEAT).items():
            primary = public.verify(one)[m]
            public.comparison(primary, obs)
            self.assertEqual(primary["tools"], obs["tools"])

    def test_disabled_output(self):
        samples = a.controls("four")
        with self.assertRaisesRegex(ValueError, "expected"):
            oracle.check_pair(samples[0], samples[1], 1)
        with self.assertRaisesRegex(ValueError, "short"):
            oracle.check_pair(samples[1][1:], samples[1], 1)

    def test_latest_single_reference(self):
        for mode in s.MODES:
            old = a.controls(mode)
            self.assertEqual(len(old), 43)
            self.assertTrue(all(len(sample) == 655360 for sample in old))
            self.assertEqual(old[0][0] ^ old[42][0], 1)
            self.assertEqual(old[0][1:10], old[42][1:10])
            src = s.inputs(mode)["input.sv"]
            self.assertEqual(src.count(b"second_site == 6'd"), 42)
            self.assertEqual(len(s.CASES), 863)
            self.assertEqual(s.CASES[-1], (40, 41))
