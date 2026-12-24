"""Controls on tree validity, isolation, impossible readings and erased responses."""

import json
import unittest

from . import audit, replay, study
from . import controller as c


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = c.Library()
        cls.reader = replay.Reader()

    def test_canonical(self):
        raw = (c.HERE / "choices.txt").read_bytes()
        self.assertEqual(c.serialize(c.parse(raw)), raw)
        self.assertEqual(self.lib.policies, self.reader.orders)
        for broken in (
            raw.replace(b"1942", b"1943", 1),
            raw.replace(b"END\n", b"", 1),
            raw + raw,
        ):
            with self.assertRaises(ValueError):
                c.parse(broken)
        for bad in (b"", c.from_disk()[1:], c.from_disk()[::-1]):
            with self.assertRaisesRegex(ValueError, "address map"):
                c.read_map(bad)
        with self.assertRaises(ValueError):
            audit.normalized(raw[:-5])

    def test_witness_mutations(self):
        root = c.initial("joint")
        tree = self.lib.policies["joint"].copy()
        tree.pop(root)
        with self.assertRaisesRegex(ValueError, "missing decision"):
            self.reader.run("joint", tree)
        tree = self.lib.policies["joint"].copy()
        child = next(s for s in self.lib.answers(root, 79).values() if not c.ready(s))
        tree[child] = tree[root]
        with self.assertRaisesRegex(ValueError, "reused address"):
            self.reader.run("joint", tree)
        tree = self.lib.policies["joint"].copy()
        self.assertNotIn((0, 1, 2, 3, 4, 5, 6), tree)
        tree[(0, 1, 2, 3, 4, 5, 6)] = 89
        with self.assertRaisesRegex(ValueError, "unreachable choice"):
            self.reader.run("joint", tree)

    def test_healthy(self):
        for name, expect in (("joint", [79, 57, 107, 28]), ("healthy", [79, 83, 94])):
            s = self.lib.session(name)
            for x in expect:
                self.assertEqual(s.query(), x)
                s.consume(x, bytes([(21 * x + 25 * (x // 256)) % 256]) * 8)
            self.assertTrue(s.decided)
            self.assertIsNone(s.query())
            for mode in c.MODES:
                self.assertIn((0, 0), s.finish(mode))
            for lost in range(len(expect)):
                other = study.replay(self.lib, name, 0, lost)
                self.assertEqual(other.state, s.state)
                self.assertEqual(len(other.spent), len(set(other.spent)))
                self.assertEqual(len(other.spent), 1 + len(expect))

    def test_wrong_image(self):
        root = c.initial("joint")
        word = next(
            key
            for key, group in self.lib.answers(root, 79).items()
            if len(group) == 1 and group[0] < 486
        )
        s = self.lib.session()
        s.consume(79, word)
        self.assertTrue(s.finish("four"))
        with self.assertRaisesRegex(ValueError, "impossible on this image"):
            s.finish("exchange4")

    def test_shared_history(self):
        root = c.initial("joint")
        word = next(
            key
            for key, group in self.lib.answers(root, 79).items()
            if sum(i < 486 for i in group) == 1 and sum(i >= 486 for i in group) > 1
        )
        s = self.lib.session()
        s.consume(79, word)
        self.assertFalse(s.decided)
        self.assertIsNotNone(s.query())
        with self.assertRaisesRegex(ValueError, "unresolved"):
            s.finish("four")

    def test_fail_closed(self):
        for x, symbol in (
            (79, b"\x01"),
            (True, b"\x00" * 8),
            (78, b"\x00" * 8),
            (79, bytes(range(8))),
            (79, bytearray(8)),
        ):
            s = self.lib.session()
            with self.assertRaises(ValueError):
                s.consume(x, symbol)
            with self.assertRaisesRegex(ValueError, "abstain"):
                s.query()
            with self.assertRaises(ValueError):
                s.finish("four")
        s = self.lib.session()
        s.consume(79, None)
        with self.assertRaisesRegex(ValueError, "second erasure"):
            s.consume(s.query(), None)
        with self.assertRaises(ValueError):
            s.finish("four")

    def test_fixed_exhaustion(self):
        for n in ("short", "order"):
            s = next(
                sess
                for j in range(5)
                if j < len(study.replay(self.lib, n, 0).spent)
                and not (sess := study.replay(self.lib, n, 0, j)).decided
            )
            self.assertEqual(len(s.spent), 5)
            self.assertIsNone(s.query())
            with self.assertRaisesRegex(ValueError, "unresolved"):
                s.finish("four")

    def test_local_backup(self):
        s = next(s for s, x in self.lib.policies["joint"].items() if x == 0)
        self.assertEqual(len(self.lib.addresses[0]), 1)
        self.assertEqual(self.lib.substitute(s, 0), 1)
        self.assertNotEqual(self.lib.ids[0], self.lib.ids[1])
        self.assertEqual(self.reader.branch(s, 0), self.reader.branch(s, 1))

    def test_wrong_symbol(self):
        example = study.silent(self.lib)
        self.assertEqual(len(example["wrong_labels"]), 72)
        self.assertEqual(example["accepted_instead"], "00" * 8)
        self.reader.adverse()

    def test_direct_arithmetic(self):
        # The stated healthy equality holds everywhere including nonzero Q.
        golden = bytes((21 * (x % 256) + 25 * (x // 256)) % 256 for x in range(65536))
        for i in (0, 486):
            self.assertEqual(self.lib.classes[i], (golden,) * 8)
        study.baseline()

    def test_costs(self):
        rows = json.loads((c.HERE / "study.json").read_bytes())["methods"]
        self.assertEqual(sum(r["loss_trials"] for r in rows.values()), 15615)
        for k, opt in (
            ("joint", 1942),
            ("healthy", 1944),
            ("original", 1026),
            ("exchange", 881),
        ):
            data = rows[k]["all"]
            self.assertEqual(opt, sum(map(len, self.lib.policies[k])))
            self.assertEqual(data["clean"]["classes"]["sum"], opt)
            self.assertEqual(
                data["one_loss"]["classes"]["sum"], opt + len(c.initial(k))
            )
