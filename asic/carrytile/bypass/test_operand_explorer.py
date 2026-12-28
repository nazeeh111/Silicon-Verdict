"""Check the published JavaScript against the earlier ranking and raw timing slots."""

import csv
import json
import subprocess
import unittest
import zlib
from collections import defaultdict
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from . import operand_explorer as explorer

RECORDS = Path(__file__).resolve().parent / "records"
DIRECTIONS = RECORDS / "directions"


def published():
    # Exercise the browser and CommonJS exports separately with Node's built-ins.
    script = """
const fs = require("node:fs");
const target = {window: {}};
require("node:vm").runInNewContext(fs.readFileSync("data.js", "utf8"), target);
const browser = JSON.stringify(target.window.SV_INPUTS);
require("node:assert/strict").equal(browser, JSON.stringify(require("./data.js")));
process.stdout.write(browser);
"""
    return json.loads(
        subprocess.check_output(["node", "-e", script], cwd=explorer.ROOT)
    )


class InputExplorer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = published()
        cls.study = json.loads((DIRECTIONS / "population.json").read_bytes())

    def test_sources_and_generated_file(self):
        self.assertEqual(explorer.build(), (explorer.ROOT / "data.js").read_bytes())
        self.assertEqual(
            self.data["revision"], "b34beafb28a3c2cde8bf45d03a707391469a0489"
        )
        self.assertEqual(self.data["inputs"], str(2**65))
        self.assertEqual(self.data["decision"], "HOLD")
        self.assertIs(self.data["approved"], False)
        self.assertIs(self.data["physical"], False)
        self.assertEqual(self.data["evidence"], "endpoint_direction_model")
        for key in ("plan", "run"):
            self.assertEqual(self.data[key], self.study[key])
        for name in ("population.json", "classes.csv"):
            actual = sha256((DIRECTIONS / name).read_bytes()).hexdigest()
            self.assertEqual(self.data["sources"][name], actual)

    def test_reject_changed_source_bytes(self):
        read = Path.read_bytes
        for name in ("population.json", "classes.csv"):

            def changed(path, source=DIRECTIONS / name):
                return read(path) + (b" " if path == source else b"")

            with (
                patch.object(Path, "read_bytes", changed),
                self.assertRaisesRegex(ValueError, name),
            ):
                explorer.build()

    def test_every_selected_bit_and_previous_gap(self):
        # Replay a concrete operand pair for each carry class. This also covers
        # k=31 and k=32, which have equal mass but different initial sum bits.
        slots = defaultdict(list)
        raw = zlib.decompress((DIRECTIONS / "slots.csv.z").read_bytes())
        for s in csv.DictReader(raw.decode("ascii").splitlines()):
            if s["mask"] == "0":
                key = s["layout"], s["corner"], int(s["carry"]), int(s["lane"])
                slots[key].append(
                    (int(s["period_fs"]), int(s["bit"]), int(s["initial"]))
                )
        with (RECORDS / "population/classes.csv").open(newline="") as f:
            old = list(csv.DictReader(f))
        self.assertEqual(len(old), 792)
        for prior in old:
            name, corner = prior["layout"], prior["corner"]
            c, k = int(prior["carry"]), int(prior["k"])
            row = self.data["layouts"][name][corner]["rows"][33 * c + k]
            self.assertEqual((row["carry"], row["k"]), (c, k))
            q = 0xB59DEC61
            a = q ^ (2**k - 1)
            before, after = a + q + c, a + q + 1 - c
            chosen = []
            for lane in (0, 1):
                pick = max(
                    (fs, bit, initial)
                    for fs, bit, initial in slots[name, corner, c, lane]
                    if ((before ^ after) >> bit) & 1
                    and ((before >> bit) & 1) == initial
                )
                self.assertEqual(
                    pick,
                    (row[f"period{lane}_fs"], row[f"bit{lane}"], row[f"start{lane}"]),
                )
                chosen.append(pick)
            sign = -1 if "flip" in name else 1
            self.assertEqual(row["gap_fs"], sign * (chosen[0][0] - chosen[1][0]))
            previous = None
            if prior["period0_fs"] and prior["period1_fs"]:
                previous = sign * (int(prior["period0_fs"]) - int(prior["period1_fs"]))
            self.assertEqual(row["old_gap_fs"], previous)
            self.assertEqual(row["old_visible"], prior["visible"])
            selector = sum((p[2] ^ c) << lane for lane, p in enumerate(chosen))
            total = 2**32 if k == 32 else 2 ** (63 - k)
            visible = total // 2 ** len({p[1] for p in chosen})
            joint = visible if not selector or name.endswith("matched") else 0
            self.assertEqual(row["selector"], selector)
            self.assertEqual(row["total"], str(total))
            self.assertEqual(row["visible"], str(visible))
            self.assertEqual(row["joint"], str(joint))

    def test_exact_population_and_baseline(self):
        layouts = self.data["layouts"]
        self.assertEqual(len(layouts), 4)
        for name, corners in layouts.items():
            self.assertEqual(set(corners), {"ff", "tt", "ss"})
            for corner, panel in corners.items():
                summary = self.study["layouts"][name][corner]
                rows = panel["rows"]
                self.assertEqual(len(rows), 66)
                common = [r for r in rows if r["old_gap_fs"] is not None]
                extra = [r for r in rows if r["old_gap_fs"] is None]
                self.assertEqual(
                    len(extra), int(summary["counts"]["recovered_classes"])
                )
                for group, subset, field in (
                    ("old", common, "old_gap_fs"),
                    ("same", common, "gap_fs"),
                    ("recovered", extra, "gap_fs"),
                    ("exact", rows, "gap_fs"),
                ):
                    n = sum(int(r["total"]) for r in subset)
                    weighted = sum(int(r["total"]) * r[field] for r in subset)
                    expected = summary["groups"][group]
                    self.assertEqual(str(n), expected["weight"])
                    self.assertEqual(
                        Fraction(weighted, n), Fraction(expected["mean_gap_fs"])
                    )
                peaks = [max(r[f"period{i}_fs"] for r in rows) for i in (0, 1)]
                if "flip" in name:
                    peaks.reverse()
                self.assertEqual(panel["unconditional_gap_fs"], peaks[0] - peaks[1])


if __name__ == "__main__":
    unittest.main()
