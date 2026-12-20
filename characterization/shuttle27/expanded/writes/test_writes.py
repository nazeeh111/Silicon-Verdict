"""Mutate the archived commands, observations, certificate and execution identity."""

import base64
import copy
import json
import unittest
import zlib

from manufacturing.records import formatted

from . import archive as a
from . import certify, run
from . import design as d
from . import operations as op


class WriteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = a.offline()
        cls.sample = cls.raw["routed"]["captures.bin"]
        cls.plan = certify.verify_matrix()
        cls.states = d.cases()

    def test_every_membership_and_minimum(self):
        _, schedule = d.series()
        self.assertEqual({k: tuple(v) for k, v in schedule.items()}, self.plan)
        self.assertEqual(sum(map(len, self.plan.values())), 192)
        _, observed, _, hidden = certify.support()
        loss = set(hidden)
        self.assertEqual(len(observed), 2240)
        self.assertEqual(
            {(addr, 128 + src) for addr, src, k in loss if k == src},
            {(355, c) for c in (0x84, 0x8A, 0x8C, 0x94, 0x9A)},
        )
        for r in self.states:
            for dest in self.plan.get((r.address, r.trial), ()):
                pair = (r.address, r.src, dest)
                self.assertNotIn(pair, observed)
                self.assertNotEqual(r.value, r.prior[dest])
                self.assertEqual(r.final({r.src} ^ {dest}), r.truth)
                self.assertNotEqual(
                    r.before({r.src} ^ {dest})[dest], r.before({r.src})[dest]
                )
                loss.remove(pair)
        self.assertFalse(loss)

    def test_any_one_query_matters(self):
        # Omitting any one of the 192 required queries invalidates the witness.
        blob = (certify.BASE / "membership.csv").read_bytes()
        count = 0
        for row in blob.splitlines()[1:]:
            fields = row.split(b",")
            if not fields[4]:
                continue
            fields[4] = b""
            bad = blob.replace(row, b",".join(fields), 1)
            with self.assertRaisesRegex(ValueError, "membership"):
                certify.verify_matrix(bad)
            count += 1
        self.assertEqual(count, 192)

    def test_predictions_against_observations(self):
        _, calls, summary = op.programs()
        self.assertEqual(summary, (certify.BASE / "predictions.json").read_bytes())
        self.assertEqual(self.sample, b"".join(calls[k] for k in op.PASSES))
        report = certify.inspect(self.sample)
        self.assertEqual(report[0][2], {"291": (0, 8), "355": (0, 0)})
        self.assertEqual(report[3][2], {"291": (8, 8), "355": (8, 0)})
        self.assertEqual(report[4][2], {"291": (0, 8), "355": (4, 0)})
        self.assertEqual(len({r["captures.bin"] for r in self.raw.values()}), 1)

    def test_upper_bound_excludes_unchanged_alias(self):
        healthy = [r for r in self.states if r.address == 355]
        post = b"".join(r.final({r.swapped}) for r in healthy)
        self.assertEqual(post, b"".join(r.truth for r in healthy))
        projected = []
        for r in healthy:
            for dest in self.plan.get((355, r.trial), ()):
                if r.before({r.swapped})[dest] != r.before({r.src})[dest]:
                    projected.append((r.trial, dest))
        self.assertEqual(projected, [(13, 4), (13, 10), (15, 4), (15, 10)])

    def test_pin_guard_and_both_passes(self):
        # Each fault can also have altered final output. The receiver and
        # query tests must fail even when the archived final scans are intact.
        for where, why in (
            (0, "receiver"),
            (1, "receiver"),
            (2, "complete"),
            (89, "unstable"),
            (8642, "pre-capture"),
            (85440 - 8832 + 5604, "pre-capture"),
        ):
            b = bytearray(self.sample)
            b[where] ^= 1
            with self.subTest(offset=where), self.assertRaisesRegex(ValueError, why):
                certify.inspect(bytes(b))
        with self.assertRaisesRegex(ValueError, "trailing"):
            certify.inspect(self.sample + b"\0")

    def test_model_substitution_no_longer_works(self):
        data = self.raw["ideal"]
        wrong = {**json.loads(data["receipt.json"]), "kind": "routed"}
        with self.assertRaisesRegex(ValueError, "model inputs"):
            a.check_files(
                "routed", {**data, "receipt.json": formatted(wrong)}, historical=False
            )
        bad = {**self.raw["cells"]}
        doc = json.loads(bad["receipt.json"])
        doc["compile"].remove("-DFUNCTIONAL")
        bad["receipt.json"] = formatted(doc)
        with self.assertRaisesRegex(ValueError, "model inputs"):
            a.check_files("cells", bad, historical=False)

    def test_changed_image_and_unwarranted_release(self):
        for key in ("identity", "physical"):
            data = copy.deepcopy(self.raw["routed"])
            meta = json.loads(data["receipt.json"])
            if key == "identity":
                meta[key]["compiled_sha256"] = "0" * 64
            else:
                meta[key] = True
            data["receipt.json"] = formatted(meta)
            with self.assertRaisesRegex(ValueError, "original build|changed receipt"):
                a.check_files("routed", data)

    def test_download_damage(self):
        files = self.raw["cells"]
        raw = b"".join(
            len(files[k]).to_bytes(4, "big") + files[k] for k in run.OBSERVATIONS
        )
        blob = base64.b64encode(zlib.compress(raw, 9)).decode()
        parts = [blob[i : i + 2700] for i in range(0, len(blob), 2700)]
        cache = [
            {
                "title": f"WriteCapture {i + 1} of {len(parts)}",
                "message": p,
                "annotation_level": "notice",
            }
            for i, p in enumerate(parts)
        ]
        self.assertEqual(a.unpack(cache[::-1]), files)
        for broken in (cache[1:], cache + cache[:1], []):
            with self.assertRaises(ValueError):
                a.unpack(broken)
