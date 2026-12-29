"""In-memory negative controls. Never unpack or run a downloaded project."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import sys
import unittest
import zipfile

from distribute import DUAL, EXPORTS, PANELS, ROOT, SINGLE, TESTS, TOP, files, kit, validate


def inventory(items):
    return "".join(
        f"{sha256(v).hexdigest()}  {k}\n"
        for k, v in sorted(items.items())
        if k != "SHA256SUMS"
    ).encode()


def example():
    raw = BytesIO()
    src = {
        "src/project.v": b"module demo; endmodule",
        "src/config.json": b"{}",
        "info.yaml": b"demo",
        "LICENSE": b"example",
    }
    with zipfile.ZipFile(raw, "w") as archive:
        for ext in (".gds", ".oas", ".v", ".nom.spef", ".lef"):
            archive.writestr("tt_submission/" + TOP + ext, ext.encode())
        for k, v in src.items():
            archive.writestr(k, v)
    result = {
        "review.json": json.dumps(
            dict(
                approved_for_submission=False,
                physical_observations=0,
                gds_sha256=sha256(b".gds").hexdigest(),
                kit_sha256=sha256(raw.getvalue()).hexdigest(),
            )
        ).encode(),
        "original/tt_submission.zip": raw.getvalue(),
        **{"source/" + k: v for k, v in src.items()},
    }
    result["SHA256SUMS"] = inventory(result)
    return result


class Distribution(unittest.TestCase):
    def test_simulation_images_and_dual_reviews(self):
        self.assertEqual(len([k for k in EXPORTS if k.endswith(".bin")]),18)
        self.assertEqual(set(SINGLE), {"four", "exchange4"})
        self.assertEqual(len(TESTS), 16)
        for mode in SINGLE:
            source = EXPORTS[f"silicon-verdict-stopped-{mode}-linux-x64.bin"]
            image = ROOT / source
            book = json.loads((image.parent / "summary.json").read_bytes())
            self.assertEqual(book["schema"],"sv-stopped-2")
            self.assertEqual(book["layout"],mode)
            self.assertEqual(book["controls"],16)
            self.assertIs(book["device_tested"],False)
            self.assertEqual(book["files"][image.name],sha256(image.read_bytes()).hexdigest())
            tag = f"fourway-{mode}-review"
            self.assertEqual(TESTS[tag], 100864)
            self.assertEqual(PANELS[f"silicon-verdict-{tag}.zip"], mode)
            for host in ("linux-x64", "darwin-arm64"):
                image = "silicon-verdict-fourway.bin"
                parent = f"fpga/four-evidence/{host}/{mode}"
                source = EXPORTS[f"silicon-verdict-fourway-{mode}-{host}.bin"]
                self.assertEqual(source, f"{parent}/{image}")
                doc = json.loads((ROOT / parent / "summary.json").read_bytes())
                self.assertEqual(doc["layout"], mode)
                self.assertEqual(doc["count"], 52)
                self.assertIs(doc["device_tested"], False)
                self.assertEqual(doc["files"][image], sha256((ROOT / source).read_bytes()).hexdigest())
        self.assertEqual(len(set(EXPORTS.values())),len(EXPORTS))
        for mode in DUAL:
            tag="panel-"+mode+"-review"
            self.assertEqual(TESTS[tag],54272)
            self.assertEqual(PANELS["silicon-verdict-"+tag+".zip"],mode)
            for host in ("linux-x64","darwin-arm64"):
                source=EXPORTS[f"silicon-verdict-paired-{mode}-{host}.bin"]
                self.assertIn("/"+host+"/"+mode+"/",source)
                self.assertTrue((ROOT/source).is_file())

    def test_manuscripts_and_replication(self):
        papers = {p.name for p in (ROOT / "output/pdf").glob("*.pdf")}
        self.assertTrue({"cut-transfer.pdf", "signed-fill.pdf", "workload-boundaries.pdf"} <= papers)
        for study, title in (
            ("mixture", "workload-boundaries"),
            ("preload", "stopped-clock"),
            ("sites", "shared-logic"),
            ("screen", "stopping-costs"),
            ("selection", "timing-transfer"),
            ("scenarios", "paired-timing-errors"),
            ("controls", "adder-rankings"),
            ("periods", "clock-coverage"),
            ("retention", "capture-visibility"),
            ("visibility", "joint-observation"),
            ("orders", "paired-adders"),
        ):
            proof = json.loads((ROOT / "paper" / study / "publication.json").read_bytes())
            for filename, key in ((f"{title}.pdf", "published_pdf_sha256"),
                                  (f"{title}-source.tar.gz", "source_sha256")):
                target = ROOT / EXPORTS[filename]
                self.assertEqual(sha256(target.read_bytes()).hexdigest(), proof[key])
        self.assertEqual({k for k in EXPORTS if k.endswith(".pdf")}, papers)
        for k in papers:
            basename = k.removesuffix(".pdf")
            self.assertTrue(any(
                key in EXPORTS for key in (basename + "-source.tar.gz", basename + ".tar.gz")
            ), k)
        from carry_package import TARGET, archive, compare, projection

        self.assertEqual(ROOT / EXPORTS[TARGET.name], TARGET)
        compare(TARGET, archive(projection()))

    def test_routed_download(self):
        issued = json.loads((ROOT / "asic/carrytile/bypass/paired_views/portable/issued.json").read_bytes())
        name = "silicon-verdict-e-routed.zip"
        self.assertEqual(issued["name"], name)
        self.assertEqual(issued["decision"], "HOLD")
        self.assertIs(issued["fabrication_approval"], False)
        self.assertIs(issued["integrated"], False)
        self.assertEqual(issued["measurements"], 0)
        source = ROOT / EXPORTS[name]
        digest = sha256(source.read_bytes()).hexdigest()
        self.assertEqual(digest, issued["archive_sha256"])
        self.assertIn(digest, (ROOT / "docs/downloads.md").read_text())
        with zipfile.ZipFile(source) as z:
            self.assertEqual(len(z.infolist()), issued["members"])
            for file, field in (("inventory.json", "inventory_sha256"), ("review.py", "reader_sha256")):
                self.assertEqual(sha256(z.read(source.stem + "/" + file)).hexdigest(), issued[field])

    def test_offline_downloads(self):
        # Compare the allowlists with every member without extracting anything.
        # The controller ZIP may have been deflated by a different zlib.
        from unittest.mock import patch

        with patch.object(sys, "path", [str(ROOT), *sys.path]):
            from asic.carrytile.bypass.pair import package
            from benchmark.preview import starter

            items = ((starter.OUTPUT, starter.members()), (package.ARCHIVE, package.payload()))
        guide = (ROOT / "docs/downloads.md").read_text()
        for path, members in items:
            self.assertEqual(ROOT / EXPORTS[path.name], path)
            self.assertIn(sha256(path.read_bytes()).hexdigest(), guide)
            with zipfile.ZipFile(path) as archive:
                names = [path.stem + "/" + name for name in sorted(members)]
                self.assertEqual(archive.namelist(), names)
                for name, expected in members.items():
                    file = archive.getinfo(path.stem + "/" + name)
                    self.assertEqual(file.external_attr, 0o100644 << 16)
                    self.assertEqual(file.file_size, len(expected))
                    self.assertEqual(archive.read(file), expected, name)

    def test_four_controller_replication(self):
        filename = "silicon-verdict-e-series.zip"
        self.assertEqual(EXPORTS[filename], "output/replication/" + filename)
        # Verify bytes against the repository sources before distribution.
        # The builder never executes code from the supplied zip.
        run = subprocess.run(
            [sys.executable, "-B", "-m", "fpga.dualpol.kit"],
            cwd=ROOT, check=True, capture_output=True, text=True,
        )
        self.assertEqual(
            run.stdout.split()[-1], sha256((ROOT / EXPORTS[filename]).read_bytes()).hexdigest()
        )

    def test_example(self):
        parts = example()
        self.assertEqual(validate(parts), sha256(b".gds").hexdigest())
        (ROOT / "build").mkdir(exist_ok=True)
        with TemporaryDirectory(dir=ROOT / "build", ignore_cleanup_errors=True) as tmp:
            path = Path(tmp) / "kit.zip"
            with zipfile.ZipFile(path, "w") as archive:
                for k, v in parts.items():
                    archive.writestr(k, v)
            self.assertEqual(kit(path)[0], parts)

    def test_review(self):
        for k, v in (
            ("approved_for_submission", True),
            ("physical_observations", 1),
            ("gds_sha256", "0" * 64),
            ("kit_sha256", "0" * 64),
        ):
            parts = example()
            parts["review.json"] = json.dumps(
                {**json.loads(parts["review.json"]), k: v}
            ).encode()
            parts["SHA256SUMS"] = inventory(parts)
            with self.subTest(k=k), self.assertRaises(ValueError):
                validate(parts)

    def test_unsafe_name(self):
        for k in (
            "../../src/project.v",
            "./project.v",
            "/report",
            "reports//comparison",
            "reports/../foo",
            "Source/src/project.v",
            "a\\b",
            "report\n",
        ):
            parts = {**example(), k: b"X"}
            parts["SHA256SUMS"] = inventory(parts)
            with self.subTest(k=k), self.assertRaises(ValueError):
                validate(parts)

    def test_source(self):
        parts = {**example(), "source/src/project.v": b"other"}
        with self.assertRaisesRegex(ValueError, "member hash"):
            validate(parts)
        parts["SHA256SUMS"] = inventory(parts)
        with self.assertRaisesRegex(ValueError, "source"):
            validate(parts)

    def test_manifest(self):
        (ROOT / "build").mkdir(exist_ok=True)
        with TemporaryDirectory(dir=ROOT / "build", ignore_cleanup_errors=True) as tmp:
            folder = Path(tmp)
            one = {"one.zip": b"hello"}
            (folder / "one.zip").write_bytes(one["one.zip"])
            path = folder / "SHA256SUMS"
            path.write_bytes(inventory(one))
            files(folder, one)
            with self.assertRaises(ValueError):
                files(folder, {"extra.bin", *one})
            path.write_bytes(inventory(one) * 2)
            with self.assertRaises(ValueError):
                files(folder, one)
            path.write_bytes(inventory(one))
            (folder / "one.zip").write_bytes(b"other")
            with self.assertRaises(ValueError):
                files(folder, one)


if __name__ == "__main__":
    unittest.main()
