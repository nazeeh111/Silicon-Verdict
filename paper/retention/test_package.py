"""Re-read the uploaded paper inputs, including controls for false positives."""

import hashlib
import json
import re
import struct
import subprocess
import tarfile
import unittest
import zlib
from fractions import Fraction
from unittest.mock import patch

from . import build
from . import numbers as n


class Submission(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.receipt = json.loads(build.STATE.read_bytes())
        with tarfile.open(build.SOURCE, "r:gz") as tar:
            cls.names = tar.getnames()
            cls.files = {p.name: tar.extractfile(p).read() for p in tar if p.isfile()}

    def test_only_public_sources_and_offline_bibliography(self):
        self.assertEqual(self.names, ["main.tex", "values.tex"])
        self.assertEqual(self.files["main.tex"], (build.HERE / "main.tex").read_bytes())
        self.assertEqual(self.files["values.tex"], n.generate())
        for key, body in self.files.items():
            self.assertEqual(
                hashlib.sha256(body).hexdigest(), self.receipt["files"][key]
            )
            body.decode("ascii")
            self.assertNotRegex(
                body, rb"\\(?:write18|includegraphics|include|bibliography)\b"
            )
        doc = self.files["main.tex"].decode("ascii")
        self.assertEqual(re.findall(r"\\input\{(.*?)\}", doc), ["values"])
        self.assertEqual(set(re.findall(r"\\bibitem\{(.*?)\}", doc)), set(n.REFS))
        self.assertEqual(len(n.REFS), 9)
        self.assertEqual(self.receipt["measurements"], 0)
        self.assertIs(self.receipt["fabrication_approval"], False)

    def test_manifest_checksum(self):
        inputs = self.receipt["inputs"]
        self.assertEqual(len(inputs), 77)
        for name, checksum in inputs.items():
            data = (build.ROOT / name).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), checksum, name)
        digest = hashlib.sha256(
            json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        self.assertEqual(digest, self.receipt["inputs_sha256"])
        self.assertIn(digest[:16].encode(), self.files["values.tex"])

    def test_budget_table_by_conditioning(self):
        # Compute coverage by taking the probability of each possible
        # carry length. No closed-form bound is used in this check.
        for lanes in range(1, 5):
            minimum = []
            for cap in (lanes, 32):
                for width in range(33):
                    passed = sum(
                        Fraction(
                            1,
                            2
                            ** (
                                min(k + 1, 32)
                                + min(cap, max(0, min(k + 1, 32) - width))
                            ),
                        )
                        for k in range(33)
                    )
                    if passed >= Fraction(199, 200):
                        minimum.append(lanes * width)
                        break
            label = f"{lanes} & {minimum[0]} & {minimum[1]} & ".encode("ascii")
            self.assertIn(label, self.files["values.tex"])

    def test_bitwise_and_joint_counterexample(self):
        # Skip the reference group. In each 66-class panel use carry 1
        # at length 8, then walk the four arms in original transaction order.
        trace = zlib.decompress(
            (n.DATA / "pins/carryfliptile-8/mapped.bin.z").read_bytes()
        )
        for panel in range(3):
            for arm in range(4):
                start = 324 * ((256 + 66 * panel + 33 + 8) * 4 + arm)
                row = trace[start : start + 324]
                self.assertEqual(struct.unpack_from("<II", row), (0, 255))
                self.assertEqual(row[20], 0xA5)
                self.assertEqual(row[21], 0x1B + 128 * (arm % 2) + 64 * (arm // 2))
                if arm in (0, 2):
                    target = 255 if arm == 0 else 256
                    self.assertEqual(
                        struct.unpack_from("<II", row, 54), (target, target)
                    )
                diffs = [
                    int.from_bytes(row[i : i + 27], "little")
                    ^ int.from_bytes(row[54:81], "little")
                    for i in (108, 216)
                ]
                self.assertEqual(diffs, [1 << 5, 0] if arm < 2 else [0, 1 << 40])
                self.assertEqual(row[162:216], row[54:108])
                self.assertEqual(row[270:324], row[54:108])

    def test_archive_member_injection(self):
        extra = {**self.files, "other.tex": b"ignored?"}
        with self.assertRaisesRegex(ValueError, "inventory"):
            build.latex.read(build.latex.bundle(extra, build.STAMP))


class PDFConversion(unittest.TestCase):
    """Poppler is installed in the independent paper workflow."""

    def test_sign_loss_cannot_pass_conversion(self):
        data = subprocess.check_output(
            ["pdftotext", "-layout", str(build.PDF), "-"], text=True
        )
        bad, count = re.subn(r"[-\u2212\u2013]\s*231\.131", "231.131", data)
        self.assertEqual(count, 1)
        with (
            patch.object(build.subprocess, "check_output", return_value=bad),
            self.assertRaisesRegex(ValueError, "SensitivityRows"),
        ):
            build.compare(build.PDF)


if __name__ == "__main__":
    unittest.main()
