"""Offline one-tile experiment verifier. A valid package still returns HOLD."""

import argparse
import json
from pathlib import Path

if __package__:
    from .panels import verify_kit as shared
else:
    import report_checks as shared

PINS = {
    "four": "f6bf1c8950eb0c9449544286c6265b4b5f300b09334e03c4e11f5ab36eedcd2c",
    "exchange4": "3f38a2208cc1530f97a6556884b2d48d54520b6734846b1ba5d1bb66775ae86b",
}
TOP = shared.TOP
check = shared.check
h = shared.h


def audit(contents):
    data = contents["anchors.json"]
    info = json.loads(contents["review.json"])
    key = info["layout"]
    locked = json.loads(data)
    check(
        key in PINS
        and h(data) == PINS[key]
        and set(contents) == set(locked) | {"verify.py", "anchors.json", "SHA256SUMS"}
        and all(h(contents[shared.name(k)]) == v for k, v in locked.items()),
        "package does not match the trusted commitments",
    )
    check(
        info["tiles"] == "1x1"
        and info["decision"] == "HOLD"
        and info["approved_for_submission"]
        is info["diagnostic_fabrication_eligible"]
        is False
        and info["physical_observations"] == 0
        and info["approval_required"] is True,
        "approval or scope",
    )
    sets = shared.restore(contents, key)
    first, second = sets.values()
    gds = first["submission/" + TOP + ".gds"]
    compare = json.loads(contents["signoff/comparison.json"])
    check(
        first.keys() == second.keys()
        and sorted(k for k in first if first[k] != second[k])
        == compare["metadata_differences"]
        and not compare["submitted"]
        and compare["powered_devices"] == 0
        and shared.normalized(gds)
        == shared.normalized(second["submission/" + TOP + ".gds"])
        == (compare["gds_normalized_sha256"], compare["gds_date_records"]),
        "repeat build",
    )
    base = json.loads(contents["signoff/" + key + ".json"])
    design = json.loads(contents["operator/bench/fourway/catalog.json"])
    check(
        base["tiles"] == info["tiles"]
        and base["gds_sha256"]
        == info["gds_sha256"]
        == h(gds)
        == design["layouts"][key]["gds"]
        and base["netlist"] == design["layouts"][key]["netlist"]
        and base["gate_trials"] == 788
        and base["gate_checks"] == 100864
        and len(design["vectors"]) == 851
        and base["source_lock"] == h(contents["experiment/inputs.json"]),
        "wrong image or command set",
    )
    source = json.loads(contents["checks/drc.json"])
    device = json.loads(contents["checks/deep.json"])
    check(
        source["gds"] == h(gds)
        and source["markers"] == 4
        and source["runner_exit"] == 1
        and set(source["violations"]) == {"M2.j", "M3.j", "M4.j", "TM1.c"}
        and source["decision"] == "HOLD"
        and device["inventory_sha256"] == h(contents["checks/inventory.json"])
        and {k: x["match"] for k, x in device["results"].items()}
        == {"reference": True, "width": False, "flipflop": False},
        "primary controls",
    )
    new = shared.diagnostic(contents, gds, info)
    test = json.loads(contents["diagnostic/comparisons.json"])
    checks = json.loads(contents["diagnostic/response.json"])
    check(
        {k: x["match"] for k, x in test.items()}
        == {"reference": True, "width": False, "flipflop": False}
        and checks["records"]["filler"]["gds"]
        == h(new)
        != h(gds)
        == checks["records"]["bare"]["gds"]
        and checks["decision"] == "HOLD"
        and checks["approved"] is checks["physical"] is False,
        "wrong diagnostic SPICE",
    )
    coverage = json.loads(contents["diagnostic/density.json"])["copy"]["layers"]["M2"]
    check(
        coverage.get("edge_nm", 420)
        == info["boundary_allowance_nm"]
        == (210 if key == "four" else 420),
        "missing neighbor condition",
    )
    board = "operator/fpga/four-evidence/linux-x64/" + key + "/"
    check(
        h(contents[board + "silicon-verdict-fourway.bin"])
        == info["fpga_bin_sha256"]
        == json.loads(contents[board + "summary.json"])["files"][
            "silicon-verdict-fourway.bin"
        ],
        "wrong companion firmware",
    )
    return sets, new


def read(home):
    listing = (home / "SHA256SUMS").read_bytes()
    content = {"SHA256SUMS": listing}
    for line in listing.decode().splitlines():
        digest, rel = line.split("  ", 1)
        file = home / shared.name(rel)
        check(
            file.is_file()
            and not file.is_symlink()
            and file.resolve().is_relative_to(home)
            and rel not in content,
            "unsafe or duplicate path",
        )
        content[rel] = file.read_bytes()
        check(h(content[rel]) == digest, "changed file " + rel)
    return content


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--gate", action="store_true", help="Exit 2 for an engineering hold."
    )
    p.add_argument("--recover", type=Path)
    p.add_argument("--diagnostic", type=Path)
    args = p.parse_args()
    items = read(Path(__file__).resolve().parent)
    stores, experiment = audit(items)
    if args.recover:
        args.recover.mkdir(parents=True, exist_ok=False)
        for label, group in stores.items():
            for name, value in group.items():
                file = args.recover / label / shared.name(name)
                file.parent.mkdir(parents=True, exist_ok=True)
                with file.open("xb") as f:
                    f.write(value)
    if args.diagnostic:
        path = args.diagnostic
        check(
            path.suffix == ".gds"
            and "diagnostic" in path.name
            and not path.is_symlink(),
            "use a distinct diagnostic GDS name",
        )
        with path.open("xb") as f:
            f.write(experiment)
    print(
        "Verified 192 reports. Both original assignments have standalone density flags. HOLD."
    )
    if args.gate:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
