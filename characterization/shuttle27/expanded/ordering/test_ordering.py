"""Damage both schedules and the actual carrier outputs. Check optimality independently."""

import copy
import json
import subprocess
import sys
import unittest

from manufacturing.records import formatted

from . import archive as a
from . import carrier, contrast, image, minimum, project, reader, rebuilds, search


class Reorder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.selected = project.selection()
        cls.raw = a.offline()

    def test_default_entry_reads_only_the_three_model_directories(self):
        result = subprocess.check_output(
            [sys.executable, "-B", str(reader.ROOT / "reader.py")],
            text=True,
            timeout=180,
        )
        rows = [" ".join(line.split()[:2]) for line in result.splitlines()[:-1]]
        self.assertEqual(
            rows,
            [
                f"{model} {study}"
                for model in ("ideal", "cells", "routed")
                for study in ("panel", "strips")
            ],
        )

    def test_label_comparison_is_bijective_and_keeps_text(self):
        one = (
            b'S_0x12345678 .scope module, "x v0xdeadbeef ";\n'
            b"L_0x76543210 .functor BUFZ 1, v0x12345678_0, C4<0>;\n"
            b"    %delay 120, 0;\n"
            b"    %fwrite &A<v0x76543210, v0x12345678_0 >;\n"
        )
        two = one.replace(b"12345678", b"ca0012300").replace(b"76543210", b"fe0000ba")
        ok = image.compare(one, two)
        self.assertEqual((ok["ids"], ok["occurrences"]), (2, 5))
        for broken in (
            two.replace(b"fe0000ba", b"ca0012300"),
            two.replace(b"ca0012300_", b"db000000_"),
            two.replace(b"deadbeef", b"12345679"),
            two.replace(b"120,", b"130,"),
            two.replace(b"C4<0>", b"C4<1>"),
            two.replace(b"L_", b"P_"),
            two.replace(b"\n", b"\r\n"),
            two.replace(b"L_", b"foreign_"),
            two + b' "ADDR0"',
            two + b' "unfinished',
        ):
            with self.subTest(broken=broken), self.assertRaises(ValueError):
                image.compare(one, broken)

    def test_separate_receipts(self):
        distinct = {
            json.loads(files["receipt.json"])["image"]["compiled_sha256"]
            for models in self.raw.values()
            for files in models.values()
        }
        for run in rebuilds.RUNS:
            raw = (rebuilds.NOTICE_DIR / (run + ".json")).read_bytes()
            data = rebuilds.decode(run, raw)
            for model, studies in data.items():
                for study, attempt in studies.items():
                    old = self.raw[model][study]
                    for key in ("captures.bin", "run.log"):
                        self.assertEqual(old[key], attempt[key])
                    detail = rebuilds.compare(
                        old["receipt.json"], attempt["receipt.json"]
                    )
                    self.assertFalse(detail["same_image"])
                    distinct.add(detail["image"])
            for failure in (
                "missing",
                "duplicate",
                "invalid",
                "foreign",
                "unsuccessful",
                "wrong_id",
            ):
                row = json.loads(raw)
                job = row["routed"]
                notes = job["notices"]
                if failure == "missing":
                    notes.pop()
                elif failure == "duplicate":
                    notes.append(notes[-1])
                elif failure == "invalid":
                    notes[0]["annotation_level"] = "warning"
                elif failure == "foreign":
                    notes[0]["title"] = "WriteCapture 1 of 6"
                elif failure == "unsuccessful":
                    job["steps"][0]["conclusion"] = "skipped"
                else:
                    job["id"] += 1
                with (
                    self.subTest(run=run, failure=failure),
                    self.assertRaises(ValueError),
                ):
                    rebuilds.decode(run, formatted(row))
        self.assertEqual(len(distinct), 18)

    def test_optimum(self):
        self.assertEqual(minimum.check(self.selected), 20)
        base, spots = minimum.support()
        self.assertEqual(sum(map(len, minimum.blind(base, spots))), 192)
        self.assertEqual(len(self.selected["lower_bound"]["deficient_codes"]), 12)
        self.assertEqual(len(self.selected["lower_bound"]["singleton_trials"]), 8)
        self.assertEqual(self.selected["random"]["complete"], 0)
        self.assertEqual(self.selected["random"]["best"]["blind"], 48)
        self.assertEqual(self.selected["greedy"]["edits"], 24)
        self.assertEqual(self.selected["greedy"]["blind"], 0)
        self.assertEqual(search.summary(base), self.selected["initial"])

    def test_mutate_bound_and_solution(self):
        trial = copy.deepcopy(self.selected)
        trial["solution"]["index"][1] = trial["solution"]["index"][0]
        with self.assertRaisesRegex(ValueError, "frequencies"):
            minimum.check(trial)
        trial = copy.deepcopy(self.selected)
        trial["lower_bound"]["singleton_trials"].pop()
        with self.assertRaisesRegex(ValueError, "incorrect bound"):
            minimum.check(trial)
        trial = copy.deepcopy(self.selected)
        trial["solution"] = trial["greedy"]
        with self.assertRaisesRegex(ValueError, "unproved minimum"):
            minimum.check(trial)

    def test_only_address_edit(self):
        for study, counts in (("panel", [16] * 6 + [20, 20]), ("strips", [20, 20])):
            shots, expected, _ = project.derive(study)
            self.assertEqual(expected, self.raw["routed"][study]["captures.bin"])
            rows = contrast.compare(study, shots)
            self.assertEqual([n for name, _, n in rows if name == "selected"], counts)
            raw = shots.splitlines()
            # Modify data, retain opcode and timing.
            bad = raw[7].split()
            bad[-1] = str(int(bad[-1]) ^ 1).encode()
            raw[7] = b" ".join(bad)
            with self.assertRaisesRegex(ValueError, "private data"):
                contrast.compare(study, b"\n".join(raw))
            raw = shots.splitlines()
            raw[8] = raw[7]
            with self.assertRaisesRegex(ValueError, "unexpected timing"):
                contrast.compare(study, b"\n".join(raw))

    def test_physical_dimensions(self):
        self.assertEqual(project.strip_sites(), {(9, 19), (9, 20), (10, 19), (10, 20)})
        self.assertEqual(project.ADDRESS, (289, 353))
        with self.assertRaises(ValueError):
            carrier.names("third")
        self.assertEqual(project.report(), project.PREDICTIONS.read_bytes())

    def test_both_carriers(self):
        for model in a.JOBS:
            original = self.raw[model]
            f = reader.inspect("panel", original["panel"]["captures.bin"])
            self.assertEqual(f["selected_swap"]["changed_bytes"], {"291": 8, "355": 8})
            self.assertEqual(sum(f["selected"]["missed"].values()), 0)
            pair = reader.inspect("strips", original["strips"]["captures.bin"])
            self.assertEqual(pair["initial"]["missed"], pair["selected"]["missed"])
            self.assertEqual(pair["selected"]["missed"], {"289": 0, "353": 0})
            self.assertEqual(
                pair["initial_swap"]["changed_bytes"], {"289": 12, "353": 12}
            )
            self.assertEqual(
                pair["selected_swap"]["changed_bytes"], {"289": 20, "353": 20}
            )

    def test_corrupt_both_halves(self):
        for study in ("panel", "strips"):
            raw = self.raw["ideal"][study]["captures.bin"]
            for ix, reason in (
                (0, "receiver"),
                (1, "guard"),
                (4, "unstable"),
                (57, "unstable"),
            ):
                changed = bytearray(raw)
                changed[ix] ^= 1
                with (
                    self.subTest(study=study, offset=ix),
                    self.assertRaisesRegex(ValueError, reason),
                ):
                    reader.inspect(study, bytes(changed))
            changed = bytearray(raw)
            changed[4] ^= 1
            changed[4 + 27] ^= 1
            with self.assertRaisesRegex(ValueError, "loaded word"):
                reader.inspect(study, bytes(changed))
            with self.assertRaisesRegex(ValueError, "unexpected length"):
                reader.inspect(study, raw + b"\0")

    def test_aliased_run_or_mode(self):
        original = copy.deepcopy(self.raw["cells"]["strips"])
        for bad in ("routed", "ideal"):
            x = {**json.loads(original["receipt.json"]), "model": bad}
            with self.assertRaisesRegex(ValueError, "identity"):
                a.validate(
                    "strips", bad, {**original, "receipt.json": formatted(x)}, False
                )
        with self.assertRaisesRegex(ValueError, "identity"):
            a.validate("panel", "cells", original)
        other = json.loads(original["receipt.json"])
        other["image"]["compiled_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "registered build"):
            a.validate(
                "strips", "cells", {**original, "receipt.json": formatted(other)}
            )

    def test_absolute_byte_comparison(self):
        old = (a.old.ROOT / "routed" / "observed.bin").read_bytes()
        revised = self.raw["routed"]["panel"]["captures.bin"]
        offset = 0
        recovered = bytearray()
        for size in [54] * 288 + [86] * 96:
            recovered.extend(revised[offset + 4 : offset + 4 + size])
            offset += size + 4
        self.assertEqual(offset, 25344)
        self.assertEqual(sum(x != y for x, y in zip(old, recovered, strict=True)), 388)
