import gzip
import json
import unittest

from . import local, partitions


class LocalProof(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        doc = json.loads(gzip.decompress((local.ROOT / "mixed.json.gz").read_bytes()))
        cls.log = doc["sat"]["logs"]["word2"]["transcript"]

    def test_solved(self):
        for mode in ("mixed", "swapped"):
            summary = local.read(mode, False)
            self.assertEqual((summary["proofs"], summary["faults"]), (70, 11))

    def test_counterfeits(self):
        claim = r"Import proof-constraint: \word2"
        assumptions = r"Import set-constraint: \prior"
        for mutated in (
            self.log.replace(claim, r"Import proof-constraint: \word1", 1),
            self.log.replace(assumptions, assumptions + "\n" + assumptions, 1),
            self.log.replace("[39:36] = 4'1111", "[39:36] = 4'1110", 1),
            self.log.replace(partitions.DONE, partitions.BAD, 1),
        ):
            self.assertNotEqual(mutated, self.log)
            self.assertRaises(ValueError, partitions.validate, "word2", mutated)
