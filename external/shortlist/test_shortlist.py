"""Synthetic controls and reader checks using only previously reported data."""

import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from fractions import Fraction as Q
from pathlib import Path
from unittest.mock import call, patch

from . import data as d
from . import experiment, score
from . import policy as p


def fixture(menus=None):
    rows = [d.old.HEADER]
    for u, settings in d.labels(menus).items():
        for v, x, y in settings:
            a = 70000000 + v * 10831 + x * 6820 - y * 17384 + u * 85123 + u * y * 110
            z = (
                1023801
                + u * 1873
                - v * 453
                - x * 132
                - y * 621
                + ((19 * x + 7 * y) * u % 61) * 312
            )
            values = ("", "", "flagged") if u == 3 else (str(a), f"{z}e-9", "ok")
            rows.append([u, v, x, y, *values])
    return d.encode(rows)


class Protocol(unittest.TestCase):
    def setUp(self):
        # Keep simulated readouts and receipts out of production job logs.
        self.enterContext(redirect_stdout(io.StringIO()))

    @classmethod
    def setUpClass(cls):
        cls.blob = fixture()
        cls.locked = p.issue(cls.blob)
        cls.menus = [m for _, _, _, m, _ in cls.locked[1]]
        cls.target = fixture(cls.menus)
        cls.scored = score.grade(cls.locked, cls.target)

    def test_allocation(self):
        self.assertEqual(
            d.digest(d.pretty(d.allocation())),
            "3ca6e66b58cebc3415002adf2f8b0daba882f26266a08604f86ea53fb598d532",
        )
        one = d.prior(d.ARCHIVE / "data/fit.csv")
        two = d.prior(d.SPLIT / "records/fit.csv")
        self.assertEqual(len(one | two), 590)
        self.assertTrue(set(d.labels()[1]).isdisjoint(one | two))
        self.assertEqual(len(d.labels()[1]), 1364)
        for u in d.HELD:
            self.assertEqual(set(d.labels()[u]), set(d.CAL))
            self.assertEqual(len(d.labels(self.menus)[u]), 544)
        for v in d.VOLTAGES:
            chunk = [x for x in self.locked[1] if x[0] == v]
            ordered = [
                t for _, panel, _, g, _ in chunk if panel == "reference" for t in g
            ]
            self.assertEqual(tuple(ordered), d.allocation()[v][:16])
            self.assertEqual(sum(panel == "disagreement" for _, panel, *_ in chunk), 4)

    def test_explicit_eligibility_and_denominators(self):
        receipt = json.loads(self.locked[0]["issue.json"])
        self.assertEqual(receipt["excluded_development"], [3])
        self.assertEqual(receipt["device_menus"], 680)
        result = json.loads(self.scored["scores.json"])
        self.assertFalse(result["fabrication_authorized"])
        self.assertEqual(result["silicon_verdict_measurements"], 0)
        for table in result["panels"].values():
            self.assertEqual(len(table["rules"]), 14)
            self.assertEqual(len(table["residual_minus_ridge"]["dut"]), 5)
            self.assertEqual(
                sum(table["orders_against_proxy"]["center"].values()), 2040
            )
            for method in table["rules"].values():
                delta = method["versus_ridge"]
                self.assertEqual(delta["n"], 340)
                self.assertEqual(
                    sum(delta[k] for k in ("better", "equal", "worse")), 340
                )

    def test_no_target_passes_as_fit(self):
        raw = self.target.splitlines(keepends=True)
        for bad in [
            self.blob + raw[1],
            self.target,
            self.blob[:-1],
            self.blob.replace(b",ok\n", b",flagged\n", 1),
        ]:
            with self.assertRaises(ValueError):
                d.load_table(bad)
        for bad in [
            self.target + raw[1],
            self.target.replace(raw[2], raw[1], 1),
            self.target.replace(raw[2], b"", 1),
            self.target.replace(b",ok\n", b",invalid\n", 1),
        ]:
            with self.assertRaises(ValueError):
                score.grade(self.locked, bad)
        self.assertEqual(self.locked[0], p.issue(self.blob)[0])

    def test_absent_and_current_sign(self):
        rows = list(csv.reader(io.StringIO(self.target.decode())))
        for new in [
            ("", "", "absent"),
            ("", "", "invalid"),
            ("", "", "flagged"),
            ("1", "-1", "ok"),
        ]:
            rows[1][4:] = new
            with self.assertRaises(ValueError):
                score.grade(self.locked, d.encode(rows))
        fit = d.load_table(self.blob)
        for u in (2, 4):
            fit[u][d.CAL[0]] = None
        with self.assertRaises(ValueError):
            d.devices(fit)

    def test_reject_unpublished_issue_before_acquiring(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp)
            (store / "seal.json").write_bytes(experiment.seal())
            (store / "fit.csv").write_bytes(self.blob)
            for name, raw in self.locked[0].items():
                (store / name).write_bytes(raw)
            (store / "choices.csv").write_bytes(b"bad")
            with (
                patch.object(d, "RECORDS", store),
                patch.object(experiment, "committed"),
                patch.object(d, "acquire") as spy,
            ):
                with self.assertRaisesRegex(ValueError, "choices.csv"):
                    experiment.run("assess")
                spy.assert_not_called()
                with self.assertRaisesRegex(ValueError, "overwrite"):
                    experiment.run("issue", True)

    def test_assessment_manifest_and_extraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp)
            (store / "seal.json").write_bytes(experiment.seal())
            (store / "fit.csv").write_bytes(self.blob)
            with (
                patch.object(d, "RECORDS", store),
                patch.object(experiment, "committed") as committed,
                patch.object(d, "acquire", side_effect=[self.blob, self.target]) as spy,
                patch.object(d, "export") as writer,
            ):
                experiment.run("issue", True)
                ticket = experiment.receipt("a" * 40, 1234, self.blob, self.locked[0])
                (store / "collection.json").write_bytes(ticket)
                experiment.run("assess", original=d.digest(ticket))
                self.assertEqual(spy.call_args_list, [call(), call(self.menus)])
                writer.assert_called_once_with(self.target, self.menus)
                self.assertEqual(committed.call_count, 2)
                self.assertIn(
                    "external/shortlist/records/choices.csv",
                    committed.call_args.args[0],
                )

    def test_reject_substituted_collection_before_acquisition(self):
        # Simulate a coherent, reissued fit on the same menus. A shared
        # gain can change the extract without changing the merits of a rule.
        rows = list(csv.reader(io.StringIO(self.blob.decode())))
        rows[1][5] = "2.82e-3"
        changed = d.encode(rows)
        new = p.issue(changed)
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(d, "RECORDS", Path(tmp)),
            patch.object(experiment, "committed"),
            patch.object(d, "acquire") as spy,
            patch.object(experiment, "issue", return_value=new),
        ):
            card = experiment.receipt("a" * 40, 91, self.blob, self.locked[0])
            store = Path(tmp)
            for f, raw in {
                "fit.csv": changed,
                **new[0],
                "seal.json": experiment.seal(),
                "collection.json": card,
            }.items():
                (store / f).write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "collection differs"):
                experiment.run("assess", original=d.digest(card))
            forged = experiment.receipt("a" * 40, 91, changed, new[0])
            (store / "collection.json").write_bytes(forged)
            with self.assertRaisesRegex(ValueError, "original run required"):
                experiment.run("assess", original=d.digest(card))
            spy.assert_not_called()
            spy.return_value = self.blob
            with self.assertRaisesRegex(ValueError, "re-extraction mismatch"):
                experiment.run("assess", original=d.digest(forged))
            spy.assert_called_once_with()

    def test_partial_sample_survives_late_failure(self):
        fields = list(csv.reader(io.StringIO(self.blob.decode())))[1:]
        spec = json.loads((d.ARCHIVE / "data/files.json").read_bytes())

        def available(u):
            if u == 10:
                raise ValueError("test input missing")
            x = Path(f"dut-5-{u:02d}")
            return x, spec[x.name]

        def selected(file, keys):
            i = int(file.name[-2:])
            data = {
                tuple(map(int, row[1:4])): tuple(row[4:])
                for row in fields
                if int(row[0]) == i
            }
            return 680000, data

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(d, "EXPORT", Path(tmp)),
            patch("external.darus.source.fetch", side_effect=available),
            patch.object(d.old, "sample", side_effect=selected),
        ):
            with self.assertRaisesRegex(ValueError, "test input missing"):
                d.acquire()
            partial = sorted(Path(tmp).glob("partial/fit/*.csv"))
            self.assertEqual(len(partial), 9)
            self.assertFalse((Path(tmp) / "fit.csv").exists())
            merged = d.encode(
                [d.old.HEADER] + [row for row in fields if row[0] != "10"]
            )
            self.assertEqual(
                merged,
                d.encode(
                    [d.old.HEADER]
                    + [
                        r
                        for f in partial
                        for r in list(csv.reader(f.read_text().splitlines()))[1:]
                    ]
                ),
            )

    def test_reviewed_earlier_readings(self):
        # Previously published frequencies and currents exercise scaling and order.
        with (d.SPLIT / "records/fit.csv").open() as f:
            rows = [line for line in csv.DictReader(f) if line["dut"] == "1"][:4]
        raw = [(Q(row["frequency"]), Q(row["vdd_current"])) for row in rows]
        self.assertEqual(len(raw), 4)
        price = [p.cost(x) for x in raw]
        self.assertEqual(p.feature(price), p.feature([x * 7 for x in price]))
        self.assertEqual(p.order(p.feature(price)), p.order(price))
        for k in p.PAIRS:
            penalty, miss = p.penalties(price, k)
            self.assertEqual(miss, int(p.order(price)[0] not in k))
            self.assertGreaterEqual(penalty, 0)


class Decisions(unittest.TestCase):
    def test_weights_fit_primal_normal_equations(self):
        x = [(1, 0, 2, 4), (1, 1, 1, 1), (2, 3, 1, 3), (4, 5, 3, 1)]
        q = (7, 6, 1, 4)
        w = p.weights(x, q)
        self.assertEqual(sum(w), 1)
        centered = [p.minus(row, p.mean(x)) for row in x]
        v = [wi - Q(1, 4) for wi in w]
        residual = p.minus(p.minus(q, p.mean(x)), p.weighted(v, centered))
        penalty = sum(sum(c * c for c in row) for row in centered) / 24
        self.assertEqual(
            [p.dot(row, residual) for row in centered], [wi * penalty for wi in v]
        )
        self.assertEqual(p.weights([x[0]] * 3, q), (Q(1, 3),) * 3)

    def test_joint_residual_hedge_and_exact_tie(self):
        self.assertEqual(p.reserve([0, 0, 0, 0], [[0, 0, 0, 0]], 2), (0, 1))
        scores = [0, 2, 3, 4]
        errors = [(5, 5, -10, 0), (0, 0, 2, -1)]
        self.assertEqual(p.reserve(scores, errors, 2), (0, 2))
        self.assertEqual(p.reserve(scores, errors, 1), (2,))
        self.assertEqual(
            p.penalties([2000000000, 2000000001, 3000000000, 4000000000], (1,)), (0, 1)
        )
        self.assertEqual(
            p.penalties([2000000000, 2000000003, 3000000000, 4000000000], (1,)), (2, 1)
        )

    def test_strict_reversal_and_ties(self):
        c = score.compare([1, 2, 3, 3], [3, 1, 1, 1])
        self.assertEqual(c["reversed"], 3)
        self.assertEqual(c["both_tie"], 1)
        self.assertEqual(c["target_tie"], 2)
        self.assertEqual(sum(c.values()), 6)

    def test_symmetric_zero_and_rank_tie(self):
        self.assertEqual(p.feature([3, 3, 3, 3]), (0, 0, 0, 0))
        self.assertEqual(p.order([2, 1, 1, 1]), [1, 2, 3, 0])
        self.assertEqual(p.penalties([1, 2, 1, 2], (2, 3)), (0, 0))
        with self.assertRaises(ValueError):
            p.feature([1, 2, 0, 3])


if __name__ == "__main__":
    unittest.main()
