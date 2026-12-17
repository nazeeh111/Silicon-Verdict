"""Reconstruct the three layouts and audit the DRC, device and capacitor evidence."""

import argparse
from decimal import Decimal

from asic.recurrence import archives
from manufacturing import dsp_pex
from manufacturing.panels import extract
from manufacturing.records import digest, formatted, require

from . import audit, model, physical

SOURCE = "933af7828a1eba59a833b7674207a00e5e905c89"
ROOT = model.HERE / "validation"
PINS = {
    "four": "8dcc2e241dcbf30a11f5c414c1a794e24016474fc8fa869e38176d811a53cd69",
    "exchange4": "fcd8a92cb840b224687291fd291d52ba1fccbddef0fca37c98adbac7b82aae82",
    "rim": "fb35f1298be01c283862ba3a0fa215fc3dba61af9ee1df80e2b5186c181b8e15",
}
RETAINED = ("checks.json", "response.json")
SHAPES = ("bare", "filler", "drawing")
EXPECTED = {"flipflop": False, "reference": True, "width": False}
WARNINGS = (
    "WARNING: RLIMIT_NOFILE is above 1024 and Tcl_Version<9 this may cause runtime issues [rlim_cur=65536]",
    "Warning: Calma reading is not undoable!  I hope that's OK.",
    "sg13cmos5l_decap_8: 4 warnings",
    "sg13cmos5l_decap_4: 2 warnings",
    "CIF file read warning: CIF style sg13cmos5l(): units rescaled by factor of 5 / 1",
    "Total of 6 warnings.",
)


def read(case):
    folder = ROOT / case
    receipt_file = physical.STAGE + ".json"
    require(
        {p.name for p in folder.iterdir()} == {receipt_file, *RETAINED}
        and digest((folder / receipt_file).read_bytes()) == PINS[case],
        "unrecognized receipt",
    )
    entries, receipt = archives.read(
        physical.STAGE, RETAINED, prefix=physical.PREFIX, root=folder
    )
    files = (*RETAINED, *(key + ".json" for key in SHAPES))
    manifest = receipt["manifest"]
    require(
        manifest["head_sha"] == SOURCE
        and set(manifest["files"]) == {physical.PREFIX + name for name in files},
        "evidence provenance or coverage",
    )
    return entries["checks.json"], entries["response.json"], receipt


def verdict(case, header, checks, status):
    """Full-deck pass and the very specific M2 shortfall have different witnesses."""
    rules = checks["rules"]
    failures = {}
    if header["M2_nm2"] < model.GOAL:
        failures = {"M2.j": {header["top"]: 1}}
    require(
        rules["checks"] == ["main", "antenna", "density", "sg13cmos5l_maximal"]
        and rules["tool"] == "0.30.14"
        and rules["violations"] == failures
        and (rules["marker_sha256"] == digest(formatted([]))) == (not failures)
        and rules["markers"] == int(case == "four")
        and rules["gds"] == header["streams"]["filler"],
        "marker decision or rule coverage",
    )
    observed = {key: row["match"] for key, row in checks["devices"].items()}
    require(
        formatted(observed) == formatted(EXPECTED)
        and formatted(status)
        == formatted(
            {
                "M2_nm2": header["M2_nm2"],
                "decision": "HOLD",
                "physical": False,
                "integrated": False,
                "reported_rules": failures,
                "device_matches": EXPECTED,
            }
        ),
        "device controls or evidence class",
    )


def networks(data, streams):
    rows = data["networks"]
    numeric = data["numeric"]
    spelling = data["spelling"]
    require(
        set(rows) == set(numeric) == set(streams) == set(SHAPES)
        and set(spelling) == {"filler", "drawing"}
        and len(set(streams.values())) == 3
        and len({r["text_sha256"] for r in rows.values()}) == 3,
        "missing or duplicated stream",
    )
    for name, row in rows.items():
        q = numeric[name]
        require(
            streams[name] == row["gds"]
            and row["diagnostic_messages"] == len(WARNINGS)
            and row["diagnostics_sha256"] == digest(formatted(WARNINGS))
            and row["elements"]["X"] == rows["bare"]["elements"]["X"] > 0
            and row["signs"]["positive"] == q["nonzero"] > 0
            and q["nonzero"] + row["signs"]["zero"]
            == row["capacitors"]
            == row["elements"]["C"]
            and set(row["signs"]) == {"positive", "zero"}
            and q["equal"] is (name == "bare")
            and q["common"] + q["removed"] == rows["bare"]["capacitors"]
            and q["common"] + q["added"] == row["capacitors"]
            and Decimal(q["sum_fF"]).is_finite()
            and Decimal(q["sum_fF"]) > 0,
            "network binding or comparison " + name,
        )
        if name == "bare":
            continue
        for kind in ("values", "terms"):
            r = spelling[name][kind]
            require(
                r["common"] + r["added"] == row["capacitors"]
                and r["common"] + r["removed"] == rows["bare"]["capacitors"]
                and r["same"] is False,
                "unbalanced text counts",
            )


def recount(response, raw):
    observations = {
        name: extract.read_text(raw[physical.PREFIX + name + ".json"], row)
        for name, row in response["networks"].items()
    }
    require(
        formatted(dsp_pex.scores(observations)) == formatted(response["spelling"])
        and formatted(extract.quantify(observations)) == formatted(response["numeric"]),
        "capacitor recount",
    )


def restore(case, raw=False, fetch=False, design=None):
    checks, response, receipt = read(case)
    design, header, streams = audit.selected(case, design=design)
    require(
        response["case"] == case
        and response["study"] == audit.PIN
        and formatted(response["header"]) == formatted(header)
        and {k: digest(v) for k, v in streams.items()} == header["streams"]
        and formatted(physical.confirm(case, header, checks, design.previous))
        == formatted(response["status"]),
        "study or check mismatch",
    )
    verdict(case, header, checks, response["status"])
    networks(response, header["streams"])
    files = None
    if raw or fetch:
        files = archives.raw(receipt, physical.STAGE, fetch)
        recount(response, files)
    return response, receipt, files


def compare(data):
    """Require a repeated bare reference and distinct variants."""
    a, b = data["four"], data["rim"]
    left, right = (item["networks"]["bare"] for item in (a, b))
    require(
        set(left) == set(right)
        and {k for k in left if left[k] != right[k]}
        == {"ext_counts", "extraction_sha256"}
        and left["ext_counts"]["cap"] == 581780
        and right["ext_counts"] == {**left["ext_counts"], "cap": 581788}
        and a["numeric"]["bare"] == b["numeric"]["bare"]
        and len(
            {row["gds"] for copy in data.values() for row in copy["networks"].values()}
        )
        == 8
        and len(
            {
                row["text_sha256"]
                for copy in data.values()
                for row in copy["networks"].values()
            }
        )
        == 8,
        "reference drift or duplicated control",
    )
    print(
        "Repeated bare reference: identical final SPICE, intermediate EXT cap counts",
        left["ext_counts"]["cap"],
        right["ext_counts"]["cap"],
    )
    count = 0
    for case, copy in data.items():
        terms = sum(row["capacitors"] for row in copy["networks"].values())
        count += terms
        q = copy["numeric"]
        delta = Decimal(q["filler"]["sum_fF"]) - Decimal(q["bare"]["sum_fF"])
        print(
            case,
            copy["header"]["edge_nm"],
            "nm",
            copy["status"]["reported_rules"],
            terms,
            "capacitors",
            "change in sum",
            delta,
            "fF",
        )
    return count


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument(
        "--raw", action="store_true", help="use the pinned local Git objects"
    )
    mode.add_argument(
        "--fetch", action="store_true", help="download the pinned public Git objects"
    )
    args = cli.parse_args()
    designs = {}
    data = {}
    for key, (name, _, _) in audit.LAYOUTS.items():
        if name not in designs:
            designs[name] = model.base(name)
        data[key] = restore(key, args.raw, args.fetch, designs[name])[0]
        print("CHECKED", key, data[key]["status"], flush=True)
    require(
        len(
            {
                read(case)[2]["manifest"]["files"][physical.PREFIX + "bare.json"]
                for case in ("four", "rim")
            }
        )
        == 1,
        "different archived bare export",
    )
    count = compare(data)
    mode = "Recounted" if args.raw or args.fetch else "Reports cover"
    print(mode, count, "capacitor entries in 9 networks. HOLD.")
    print(
        "Standalone checks only. No refreshed timing, carrier or physical measurements."
    )


if __name__ == "__main__":
    main()
