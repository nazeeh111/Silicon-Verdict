"""Require a different run, the original three exported files and visible EXT drift."""

from pathlib import Path

from asic.recurrence import archives
from manufacturing.records import digest, require

from . import network

ROOT = Path(__file__).resolve().parent
PIN = "734420b5613f837e81f9f1a51172aa25ace6956f80913d8ac3850851953de534"
PLAN = "e5ba9607685655e26b4b6b4ebee830df5aead979035774ad6c99fdd3ee89a516"


def audit(raw=False, fetch=False):
    earlier, first = network.receipt()
    second = ROOT / "second"
    require(
        digest((second / "dsp-extract.json").read_bytes()) == PIN
        and digest((ROOT / "repeat.md").read_bytes()) == PLAN,
        "changed extraction repeat",
    )
    data, later = archives.read(
        "dsp-extract", ["response.json"], root=second, prefix=network.PREFIX
    )
    require(
        first["pin"]["run"] != later["pin"]["run"]
        and first["pin"]["commit"] != later["pin"]["commit"]
        and later["manifest"]["head_sha"] == "e8c42c1c3f6d7d43ca92406867340406a735bce3",
        "not the registered second execution",
    )
    report = data["response.json"]
    require(
        {k: v for k, v in earlier.items() if k != "records"}
        == {k: v for k, v in report.items() if k != "records"},
        "process, extraction or score changed",
    )
    originals = {}
    if raw:
        originals = archives.raw(first, "dsp-extract", fetch)
        recovered = archives.raw(later, "dsp-extract", fetch)
    changes = {}
    for k in network.CASES:
        path = network.PREFIX + k + ".json"
        left, right = earlier["records"][k], report["records"][k]
        require(
            first["manifest"]["files"][path] == later["manifest"]["files"][path]
            and (not raw or originals[path] == recovered[path]),
            "different SPICE file " + k,
        )
        require(
            set(left) == set(right)
            and {n for n, v in left.items() if v != right[n]}
            == {"ext_counts", "extraction_sha256"}
            and {
                n for n, v in left["ext_counts"].items() if v != right["ext_counts"][n]
            }
            == {"cap"},
            "EXT or final result changed",
        )
        changes[k] = right["ext_counts"]["cap"] - left["ext_counts"]["cap"]
    print(
        "Both exports identical for each of three cases. Intermediate EXT cap changes",
        changes,
    )
    return changes
