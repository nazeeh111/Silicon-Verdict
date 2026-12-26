"""Exercise archive integrity separately from arithmetic and code generation."""

import io
import unittest
import warnings
import zipfile
from copy import deepcopy

from manufacturing.records import digest, formatted

from . import archive as a


def wrap(pairs):
    raw = io.BytesIO()
    with warnings.catch_warnings(), zipfile.ZipFile(raw, "w") as archive:
        warnings.simplefilter("ignore", UserWarning)
        for key, data in pairs:
            archive.writestr(key, data)
    return raw.getvalue()


class Artifacts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = a.simulate.assemblies()
        cls.streams = a.expected_streams()
        cls.manifest, cls.files = a.manifest(cls.streams, cls.inputs)

    def test_terminal_times(self):
        for files in self.files.values():

            def end(case, log):
                return files["only_" + case + "/" + log + ".log"].splitlines()[-1]

            for case, reference, retained in (
                ("upper_route", 84001400000, 4448256900000),
                ("new_lower_route", 84049400000, 4448231500000),
                ("preferred", 84078000000, 4448256900000),
            ):
                self.assertTrue(
                    end(case, "reference-0").endswith(f"at {reference} (1ps)".encode())
                )
                self.assertTrue(
                    end(case, "relocated-0").endswith(f"at {retained} (1ps)".encode())
                )
                for phase, count in (("reference", 4), ("relocated", 3)):
                    for index in range(1, count + 1):
                        key = f"{phase}-{index}"
                        base = end("preferred", key)
                        self.assertEqual(base, end("upper_route", key))
                        fault = end("new_lower_route", key)
                        self.assertEqual(
                            int(base.split()[1]) - int(fault.split()[1]), 12700000
                        )

    def test_blobs(self):
        self.assertEqual(formatted(self.manifest), a.SUMMARY.read_bytes())
        self.assertEqual(sum(map(len, self.files.values())), 129)
        for model, files in self.files.items():
            self.assertFalse(self.manifest["physical"])
            self.assertEqual(files["inputs.json"], a.prepare.CONFIG.read_bytes())
            for name in a.prepare.CASES:
                self.assertEqual(
                    files[name + "/observed.bin"], self.streams["observed.bin"]
                )
                self.assertEqual(
                    files[name + "/preload.bin"], self.streams["preload.bin"]
                )
                self.assertEqual(files[name + "/build.log"], b"")
                self.assertEqual(
                    len(
                        [
                            f
                            for f in files
                            if f.startswith(name + "/") and f.endswith(".log")
                        ]
                    ),
                    10,
                )
            blob = wrap(files.items())
            self.assertEqual(a.compare(blob, files, len(blob), digest(blob)), 43)
            with self.assertRaisesRegex(ValueError, "identity"):
                a.compare(blob, files, *a.ARCHIVES[model][2:])

    def test_missing_extra_and_duplicate(self):
        entries = {"trial": b"abc", "empty": b""}
        for pairs in (
            [("trial", b"abc")],
            [*entries.items(), ("extra", b"")],
            [*entries.items(), ("trial", b"abc")],
            [("trial", b"xyc"), ("empty", b"")],
        ):
            buf = wrap(pairs)
            with self.assertRaises(ValueError):
                a.compare(buf, entries, len(buf), digest(buf))

    def test_wrong_case_or_observation(self):
        staged = deepcopy(self.inputs)
        case = next(iter(staged["cases"].values()))
        case["sites"][0] += 1
        with self.assertRaises(ValueError):
            a.recover("cells", staged, self.streams)
        data = bytearray(self.streams["preload.bin"])
        data[-1] ^= 1
        with self.assertRaises(ValueError):
            a.recover(
                "routed", self.inputs, {**self.streams, "preload.bin": bytes(data)}
            )
