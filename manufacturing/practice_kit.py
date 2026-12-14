"""Check the two stored calibration builds and recover 220 inert reports."""

from argparse import ArgumentParser
import json
from pathlib import Path, PurePosixPath

if __package__:
    from . import records as r
else:
    import records as r


PINS = {
    "first": (
        "0ddebca1f9c89f7c5d55529cf037d1fd67e11859",
        "49249651693",
        "tt_submission.zip",
        "61fc671d2d7c6a5fd5f561564dc47a395a2b37585a2541afef7c3a929e88de35",
    ),
    "second": (
        "cb2c027e4d5c6311cefc96a32aa3a7c65e92a37e",
        "49249656955",
        "repeat.zip",
        "d46a3afe72b12fb16c2ea2fe28bffb7dcc4593fd7461e741040048ab0d25850b",
    ),
}
ANALYSIS = "25647c4536ba9de31e003222b268547bdb3793c3"
MANIFESTS = {
    "first": "ba2ef92be53c84693decb72703d51eff3c259fa71c5a42a735cacfc1ca392b25",
    "second": "8ede6ff6c2fd97b5bbe871476620a6e67afe310a668ddfc7909e7ca65762c6ac",
    "analysis-receipt": "3b835aa8eae8277781a2e6b7fd63cacacd1b15fb4655a065acdc13643c076a62",
    "devices-receipt": "ae0cc07e1e0e1d533c234b20718108c0d34de87d5f2f500534d96034ffb54e0d",
    "reproduction": "03d843ab8f91bc731d41be356ee4738cf2b8b7b8818b6975766f9302506fb93c",
}
VEHICLE = "99ca23e9d3989f0e2ea76a659bdef68320d1afde299765a67a4c13eb2815fed5"


def checked(parts):
    require = r.require
    meta = json.loads(parts["review.json"])
    require(
        meta["role"] == "practice"
        and meta["decision"] == "HOLD"
        and meta["physical_observations"] == 0
        and meta["approved_for_submission"] is meta["submission_allowed"] is False,
        "ineligible design",
    )
    locked = {}
    for key, h in MANIFESTS.items():
        raw = parts["checks/" + key + ".json"]
        require(r.digest(raw) == h, "different " + key)
        locked[key] = json.loads(raw)
    vehicle = parts["source/vehicle.json"]
    require(
        r.digest(vehicle) == VEHICLE and json.loads(vehicle)["role"] == "practice",
        "wrong vehicle",
    )
    for name, h in json.loads(vehicle)["checks"].items():
        require(r.digest(parts["source/" + name]) == h, "wrong source " + name)
    blobs = r.from_zip(parts["reports.zip"])
    require(all(k == r.digest(v) for k, v in blobs.items()), "stored report digest")
    restored = {}
    pairs = []
    for stage, (commit, run, archive, h) in PINS.items():
        pin = locked[stage]
        raw = parts["checks/" + stage + "-manifest.json"]
        require(
            r.digest(raw) == pin["manifest_sha256"] and commit == pin["evidence"],
            "different report index",
        )
        doc = json.loads(raw)
        require(
            doc["head_sha"] == pin["revision"]
            and doc["conclusion"] == "success"
            and doc["html_url"] == r.REPOSITORY + "/actions/runs/" + run
            and doc["path"] == ".github/workflows/calibration-layout.yml",
            "different build",
        )
        original = parts["original/" + archive]
        require(r.digest(original) == h, "different manufacturing archive")
        actual = r.from_zip(original)
        for name in (
            "src/project.v",
            "src/config.json",
            "LICENSE",
            "info.yaml",
            "docs/info.md",
        ):
            require(actual[name] == parts["source/" + name], "different archived input")
        files = {k: blobs[v] for k, v in doc["files"].items()}
        require(len(files) == 96, "partial implementation")
        for name, body in files.items():
            if name.startswith("submission/"):
                require(actual["tt_" + name] == body, "kit report differs")
        restored[stage] = files
        pairs.append((doc, files))
    outcome = r.compare(pairs)
    require(outcome == locked["reproduction"], "different repeat")
    analysis = locked["analysis-receipt"]
    restored["analysis"] = {k: blobs[h] for k, h in analysis["files"].items()}
    record = restored["analysis"][
        "audit/paired-calibration/reports/implementation.json"
    ]
    result = json.loads(record)
    require(
        record == parts["checks/implementation.json"]
        and len(analysis["files"]) == 28
        and all(result[k] == v for k, v in outcome["builds"][0].items())
        and result["gds_sha256"] == meta["gds_sha256"]
        and result["kit_sha256"] == meta["kit_sha256"] == PINS["first"][3]
        and result["transition"]["registers"] == 392
        and result["physical"] is False,
        "different routed results",
    )
    devices = locked["devices-receipt"]
    require(
        all(
            r.digest(parts["checks/devices/" + Path(k).name]) == h
            for k, h in devices["files"].items()
        ),
        "changed transistor record",
    )
    rules = json.loads(parts["checks/devices/drc.json"])
    compare = json.loads(parts["checks/devices/deep.json"])
    require(
        rules["gds"] == result["gds_sha256"]
        and rules["runner_exit"] == 1
        and rules["markers"] == 4
        and sorted(rules["violations"]) == ["M2.j", "M3.j", "M4.j", "TM1.c"]
        and {k: v["match"] for k, v in compare["results"].items()}
        == {"reference": True, "width": False, "flipflop": False},
        "incorrect signoff status",
    )
    require(
        set(blobs)
        == {r.digest(v) for stage in restored.values() for v in stage.values()},
        "unrelated stored input",
    )
    return restored


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--recover", type=Path, help="restore to a new directory")
    args = cli.parse_args()
    root = Path(__file__).resolve().parent
    parts = {}
    for entry in (root / "SHA256SUMS").read_text().splitlines():
        digest, name = entry.split("  ", 1)
        key = PurePosixPath(name)
        require = r.require
        require(
            not key.is_absolute() and ".." not in key.parts and name not in parts,
            "unexpected member",
        )
        f = root / name
        require(
            not f.is_symlink() and f.resolve().is_relative_to(root), "unexpected member"
        )
        data = f.read_bytes()
        require(r.digest(data) == digest, "changed member " + name)
        parts[name] = data
    restored = checked(parts)
    if args.recover:
        args.recover.mkdir(parents=True, exist_ok=False)
        for stage, files in restored.items():
            for name, data in files.items():
                key = PurePosixPath(name)
                require(
                    not key.is_absolute() and ".." not in key.parts, "bad report path"
                )
                path = args.recover / stage / key
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as out:
                    out.write(data)
    print(
        "Verified both original ZIPs and 220 reports. Four block density violations. HOLD."
    )


if __name__ == "__main__":
    main()
