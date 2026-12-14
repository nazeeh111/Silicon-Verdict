"""Package both original practice outputs and their complete report inventories."""

from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import zipfile

from . import calibration, calibration_devices, practice_kit
from .records import HERE, digest, formatted, from_zip, require, tree
from .kit import archive

NAME = "silicon-verdict-calibration-practice.zip"
GUIDE = """# Calibration vehicle review

**HOLD. Internal practice only.** Both original archives are unmodified. The initial
stream passed the ten macro prechecks. The complete block deck flagged M2, M3,
M4 and TM1 density. The transistor check matched and detected both schematic
errors. The timing controls can disqualify both task comparisons. Integrated
rules, port checks, re-extraction, timing, measured clock quality and physical
observations remain open. No modified diagnostic stream is included.

Check the outer SHA-256 against the independent release. From an unpacked copy
use Python 3.12+, GNU Make and Icarus Verilog to run the offline checks.

```sh
shasum -a 256 -c SHA256SUMS
python3 verify.py --recover reports
cd source
python3 chip_score.py self-test
make -C test
python3 -m bench.rtl
```

The recovered first and second folders hold 96 reports each and the analysis
folder holds 28. They are data. Use the implementation manifest to locate
original workflow runs. Reproduction ignores only the named metadata fields
in records.py. The comparison preserves the exact GDS and SPEF digests for
each build separately. No cost, order, device access or operator approval is
implied. Keep all reports associated with their exact build.
"""


def fixed():
    report = calibration.REPORTS
    first = json.loads(calibration.PUBLIC.read_bytes())
    data = {
        "checks/" + k + ".json": (report / (k + ".json")).read_bytes()
        for k in (*practice_kit.MANIFESTS, "implementation", "screen")
    }
    for k in calibration_devices.FILES:
        name = k + ".json"
        data["checks/devices/" + name] = (
            calibration_devices.SOURCE / name
        ).read_bytes()
    for f in (calibration.BASE / "roster").glob("*.json"):
        data["checks/roster/" + f.name] = f.read_bytes()
    data.update(
        {
            "review.json": formatted(
                dict(
                    schema="sv-calibration-review-v1",
                    role="practice",
                    approved_for_submission=False,
                    submission_allowed=False,
                    physical_observations=0,
                    gds_sha256=first["gds_sha256"],
                    kit_sha256=first["kit_sha256"],
                    decision="HOLD",
                    diagnostic_included=False,
                    standalone_density_markers=4,
                )
            ),
            "README.md": GUIDE.encode(),
            "records.py": (HERE / "records.py").read_bytes(),
            "verify.py": (HERE / "practice_kit.py").read_bytes(),
        }
    )
    return data


def verify_package(parts):
    base = fixed()
    expected = set(base) | {"SHA256SUMS", "reports.zip", "source/vehicle.json"}
    expected.update("source/" + k for k in calibration.verify_sources()["checks"])
    for stage, (_, _, filename, _) in practice_kit.PINS.items():
        expected.update(("checks/" + stage + "-manifest.json", "original/" + filename))
    require(
        set(parts) == expected and all(parts[k] == v for k, v in base.items()),
        "different kit members",
    )
    require(
        parts["SHA256SUMS"]
        == "".join(
            f"{digest(b)}  {k}\n" for k, b in sorted(parts.items()) if k != "SHA256SUMS"
        ).encode(),
        "different checksums",
    )
    calibration_devices.validate()
    files = practice_kit.checked(parts)
    from bench.lineage.endpoints import recount
    from bench.lineage.physical import original

    row = recount(
        json.loads(calibration.PUBLIC.read_bytes()),
        files["first"],
        files["analysis"],
        "audit/experiments/practice_calibration/",
    )
    require(row == original("calibration"), "different control report")
    return files


def make_kit(out, fetch=False):
    data = fixed()
    blobs = {}
    for key, (_, _, name, _) in practice_kit.PINS.items():
        _, files, raw = calibration.inspect(fetch, key)
        data["original/" + name] = raw
        data["checks/" + key + "-manifest.json"] = files["manifest.json"]
        for path, h in json.loads(files["manifest.json"])["files"].items():
            blobs[h] = files[path]
    reports = tree(practice_kit.ANALYSIS, fetch)
    require(
        reports["manifest.json"] == data["checks/analysis-receipt.json"],
        "wrong timing archive",
    )
    for path, h in json.loads(reports["manifest.json"])["files"].items():
        blobs[h] = reports[path]
    ledger = BytesIO()
    with zipfile.ZipFile(ledger, "w") as z:
        for h, body in sorted(blobs.items()):
            require(digest(body) == h, "changed content")
            z.writestr(
                zipfile.ZipInfo(h),
                body,
                compress_type=zipfile.ZIP_BZIP2,
                compresslevel=9,
            )
    data["reports.zip"] = ledger.getvalue()
    calibration.WORK.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=calibration.WORK, ignore_cleanup_errors=True) as tmp:
        project = calibration.materialize(Path(tmp))
        for name in (*calibration.verify_sources()["checks"], "vehicle.json"):
            data["source/" + name] = (project / name).read_bytes()
    data["SHA256SUMS"] = "".join(
        f"{digest(v)}  {n}\n" for n, v in sorted(data.items())
    ).encode()
    verify_package(data)
    raw = archive(data)
    require(data == from_zip(raw), "failed round trip")
    out.mkdir(exist_ok=True, parents=True)
    path = out / NAME
    if path.exists():
        require(path.read_bytes() == raw, "choose another folder")
    else:
        with path.open("xb") as f:
            f.write(raw)
    print(digest(raw), NAME)
