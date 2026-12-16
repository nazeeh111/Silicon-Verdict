"""Standalone archive verifier. Requires only Python's standard library."""

import argparse
import json
import re
import zipfile
import zlib
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
from pathlib import Path, PurePosixPath
from struct import pack, unpack_from

TOP = "tt_um_silicon_verdict"
MATCHED = ("mixed", "swapped")
MODES = ("base", "exchange", "mask", *MATCHED)
LAYER = {"M2": 10, "M3": 30, "M4": 50, "TM1": 126}
PINNED = {
    "mixed": "bfd10ab99efa62409664466aa0a339d8aa9ca66cf2f96e9ffc6b7b7be07cfa2c",
    "swapped": "fc4c5b2a7bd9d1bb0e272993efc3a445e584681885e8e600b3031cc03c4c01fe",
    "exchange": "f12c3cb164a9a7971e12b7d8664be07a7e1f48fbc01c07e7b0c2da121226b0f9",
    "base": "9c852cadb32ac474acfb24b54032343489686fe4e17b8ec930c81efbe0fd71b1",
    "mask": "ad66e70c9aa925c714dc533a800194a67a34750592d2dd6624e2ee042727c767",
}


def check(value, msg):
    if not value:
        raise ValueError(msg)


def h(data):
    return sha256(data).hexdigest()


def name(s):
    p = PurePosixPath(s)
    check(
        str(p) == s
        and not p.is_absolute()
        and p.parts
        and all(
            re.fullmatch(r"[A-Za-z0-9_.-]+", n) and n not in ("..", ".")
            for n in p.parts
        ),
        "invalid report name",
    )
    return s


def unzip(blob):
    with zipfile.ZipFile(BytesIO(blob)) as src:
        check(
            len(src.namelist()) == len(set(src.namelist()))
            and sum(i.file_size for i in src.infolist()) < 128 * 1024**2,
            "invalid ZIP inventory",
        )
        return {k: src.read(k) for k in src.namelist()}


def identity(parts):
    record = json.loads(parts["review.json"])
    key = record["layout"]
    check(
        key in MODES
        and record["variant"] == "registered_" + key
        and record["top"] == TOP
        and record["tiles"] == "1x2"
        and record["evidence"] == "pre_silicon"
        and record["decision"] == "HOLD"
        and type(record["physical_observations"]) is int
        and record["physical_observations"] == 0
        and record["diagnostic_fabrication_eligible"] is False
        and record["diagnostic_block_drc_markers"] == 0
        and record["approved_for_submission"] is record["operator_authorized"] is False
        and record["approval_required"] is True,
        "approval or evidence mismatch",
    )
    pins = json.loads(parts["anchors.json"])
    check(
        h(parts["anchors.json"]) == PINNED[key]
        and all(h(parts[name(k)]) == v for k, v in pins.items()),
        "pinned reference mismatch",
    )
    return key, record


def restore(parts, key):
    archive = unzip(parts["signoff/records.zip"])
    check(all(h(v) == k for k, v in archive.items()), "reports differ")
    used = set()
    result = {}
    for k, z in [(key, "tt_submission.zip"), (key + "-repeat", "repeat.zip")]:
        report = json.loads(parts["signoff/" + k + ".json"])
        manifest = json.loads(parts["signoff/" + k + "-manifest.json"])
        packet = parts["original/" + z]
        content = unzip(packet)
        check(
            report["kit_sha256"] == h(packet)
            and report["stage"] == k
            and report["run_receipt"]["manifest_sha256"]
            == h(parts["signoff/" + k + "-manifest.json"])
            and report["commit"] == manifest["head_sha"]
            and report["run"] == manifest["html_url"]
            and report["approved_for_submission"] is report["physical"] is False
            and report["forecast"]
            == h(
                parts[
                    "experiment/plan.md"
                    if key in MATCHED or key in ("four", "exchange4")
                    else "experiment/forecast.json"
                ]
            )
            and manifest["conclusion"] == "success"
            and manifest["run_attempt"] == 1
            and len(manifest["files"]) == 96,
            "build identity",
        )
        members = {}
        for path, digest in manifest["files"].items():
            name(path)
            if path.startswith("submission/"):
                data = content["tt_" + path]
            else:
                data = archive[digest]
                used.add(digest)
            check(h(data) == digest, "different file " + path)
            members[path] = data
        for src in (
            "src/project.v",
            "src/config.json",
            "info.yaml",
            "docs/info.md",
            "LICENSE",
        ):
            check(parts["source/" + src] == content[src], "staged source changed")
        check(
            h(members["submission/" + TOP + ".gds"]) == report["gds_sha256"]
            and h(members["submission/" + TOP + ".nom.spef"]) == report["spef_sha256"]
            and members["submission/" + TOP + ".v"] == parts["models/routed.v"]
            and h(content["src/project.v"]) == report["rtl_sha256"],
            "design identity",
        )
        gate = (
            "PASS trials=788 checks=100864 guards=37"
            if key in ("four", "exchange4")
            else "PASS trials=848 checks=54272 guards=18"
            if key in MATCHED
            else "PASS trials=288 checks=18432 guards=18"
            if key == "mask"
            else "PASS trials=260 checks=12480 guards=37"
        )
        check(gate.encode() in members["gatelevel/results.xml"], "gate signature")
        result[k] = members
    check(used == archive.keys(), "unrecognized retained report")
    return result


def normalized(gds):
    pos = 0
    buf = bytearray(gds)
    dates = 0
    while pos < len(gds):
        n, tag = unpack_from(">HH", gds, pos)
        check(n >= 4 and pos + n <= len(gds) and not n % 2, "incomplete GDS")
        if tag in (0x102, 0x502):
            check(n == 28, "date length")
            buf[pos + 4 : pos + n] = bytes(24)
            dates += 1
        pos += n
    check(dates >= 2 and tag == 0x400, "missing structures")
    return h(buf), dates


def diagnostic(parts, gds, review):
    info = json.loads(parts["diagnostic/density.json"])
    copy = info["copy"]
    check(
        info["decision"] == "HOLD"
        and copy["original"] == info["gds"] == h(gds)
        and copy["diagnostic_only"]
        and copy["operational"] is copy["approved"] is False,
        "mixed diagnostic and original",
    )
    token = json.loads(parts["diagnostic/rectangles.json"])
    check(
        token["codec"] == "zlib+base64" and 0 < token["bytes"] < 1024 * 1024,
        "unknown encoding",
    )
    obj = zlib.decompressobj()
    data = obj.decompress(
        b64decode(token["payload"], validate=True), token["bytes"] + 1
    )
    check(
        obj.eof
        and not obj.unused_data
        and len(data) == token["bytes"]
        and h(data) == token["sha256"],
        "rectangle archive",
    )
    layers = json.loads(data)
    check(layers.keys() == LAYER.keys(), "layer selection")
    buf = bytearray()
    for level, index in LAYER.items():
        check(len(layers[level]) == copy["layers"][level]["count"], "polygon count")
        for x, y, u, v in layers[level]:
            h_limit = 154980 if review.get("tiles") == "1x1" else 313740
            check(
                0 <= x < u <= 202080 and 0 <= y < v <= h_limit, "polygon outside tile"
            )
            buf.extend(
                pack(
                    ">10H10i2H",
                    4,
                    0x800,
                    6,
                    0xD02,
                    index,
                    6,
                    0xE02,
                    22,
                    44,
                    0x1003,
                    x,
                    y,
                    x,
                    v,
                    u,
                    v,
                    u,
                    y,
                    x,
                    y,
                    4,
                    0x1100,
                )
            )
    signed = copy["insert"]
    pos = signed["position"]
    check(
        len(buf) == signed["length"]
        and h(buf) == signed["sha256"]
        and gds[pos : pos + 4] == b"\0\4\7\0",
        "different insert",
    )
    other = gds[:pos] + buf + gds[pos:]
    rules = copy["rules"]
    check(
        h(other)
        == rules["gds"]
        == copy["diagnostic"]
        == review["diagnostic_gds_sha256"]
        and other != gds
        and other[:pos] + other[pos + len(buf) :] == gds
        and rules["decision"] == "HOLD"
        and rules["markers"] == 0
        and not rules["violations"]
        and rules["runner_exit"] == 0,
        "diagnostic stream or decision",
    )
    return other


def audit(parts):
    key, review = identity(parts)
    sets = restore(parts, key)
    a, b = sets.values()
    gds = a["submission/" + TOP + ".gds"]
    report = json.loads(parts["signoff/comparison.json"])
    check(
        a.keys() == b.keys()
        and sorted(k for k in a if a[k] != b[k]) == report["metadata_differences"]
        and report["submitted"] is False
        and report["powered_devices"] == 0
        and normalized(gds)
        == normalized(b["submission/" + TOP + ".gds"])
        == (report["gds_normalized_sha256"], report["gds_date_records"]),
        "different rebuild",
    )
    original = json.loads(parts["checks/drc.json"])
    inventory = json.loads(parts["checks/inventory.json"])
    devices = json.loads(parts["checks/deep.json"])
    check(
        original["gds"] == h(gds) == inventory["gds_sha256"] == review["gds_sha256"]
        and original["decision"] == "HOLD"
        and original["markers"] == review["block_drc_markers"] == 4
        and original["runner_exit"] == 1
        and set(original["violations"]) == {"M2.j", "M3.j", "M4.j", "TM1.c"}
        and h(parts["checks/inventory.json"]) == devices["inventory_sha256"]
        and json.loads(parts["diagnostic/comparisons.json"]) == devices["results"]
        and {k: v["match"] for k, v in devices["results"].items()}
        == {"reference": True, "width": False, "flipflop": False},
        "unrecognized block result",
    )
    program = "mixed" if key in MATCHED else "panels"
    menu = json.loads(parts[f"operator/bench/{program}/catalog.json"])[key]
    source = json.loads(parts["signoff/" + key + ".json"])
    check(
        source["commit"] == review["git_source"]
        and source["run"] == review["pdk_build"]
        and source["process"] == review["process"]
        and source["forecast"] == review["forecast_sha256"]
        and all(source[k] == review[k] for k in ("gate_checks", "gate_trials"))
        and menu["gds"] == review["gds_sha256"]
        and h(parts["models/routed.v"]) == menu["netlist"]
        and review["rtl_sha256"] == h(parts["source/src/project.v"])
        and len(menu["vectors"])
        == review["vectors"]
        == (306 if key in MATCHED else 548 if key == "mask" else 27)
        and h(parts["original/tt_submission.zip"]) == review["original_kit_sha256"],
        "wrong associated controller",
    )
    if key in MATCHED:
        check_dual(parts, source, menu, key)
    return sets, diagnostic(parts, gds, review)


def check_dual(parts, source, menu, key):
    """Verify coverage and keep reconstruction, hold status and timing evidence distinct."""
    import gzip

    catalog = "operator/bench/mixed/"
    scans = catalog + "readback/" + key + "/"
    record = json.loads(parts[scans + "result.json"])
    raw = gzip.decompress(parts[scans + "scans.txt.gz"])
    control = json.loads(parts["diagnostic/response.json"])
    extraction = json.loads(parts["diagnostic/dsp-extract.json"])
    order = json.loads(parts["experiment/orders/records/result.json"])
    check(
        h(parts["experiment/inputs.json"]) == source["source_lock"] == menu["original"]
        and parts["experiment/inputs.json"] == parts["operator/asic/mixed/inputs.json"]
        and source["gate_trials"] == 848
        and source["gate_checks"] == 54272
        and source["guard_checks"] == 18
        and control["design"] == key
        and control["decision"] == "HOLD"
        and control["physical"] is control["approved"] is False
        and control["diagnostic_manifest"] == h(parts["diagnostic/manifest.json"])
        and extraction["manifest"]["files"]["audit/pex/dsp/reports/response.json"]
        == h(parts["diagnostic/response.json"])
        and h(gzip.decompress(parts["experiment/orders/sealed.json.gz"]))
        == menu["registration"]
        == order["registration"]
        and order["physical"] is order["approved"] is False
        and order["table"] == h(parts["experiment/orders/records/orders.csv"])
        and h(parts["experiment/orders/records/feedback-orders.json"])
        == order["responses"]
        and sum(arm["family"] == "product" for arm in menu["vectors"].values()) == 137
        and sum(arm["family"] == "filter" for arm in menu["vectors"].values()) == 169,
        "wrong full-chip inputs or diagnostic",
    )
    check(
        record["physical"] is record["approved"] is False
        and record["layout"] == key
        and record["evidence"] == "logic_simulation"
        and record["source"] == source["rtl_sha256"]
        and record["netlist"] == source["netlist"] == menu["netlist"]
        and record["driver"] == h(parts["operator/firmware/stopped.py"])
        and record["model"] == h(parts[catalog + "model.py"])
        and record["transport"] == h(parts["operator/firmware/mixed.py"])
        and record["catalog"] == h(parts[catalog + "catalog.json"])
        and record["bench"] == h(parts[catalog + "wires.sv"])
        and record["readback"] == {"source": h(raw), "routed": h(raw)}
        and record["tests"] == 1268
        and record["read_bytes"] == 324608
        and raw.endswith(b"DONE 1268 376596 324608 50720\n"),
        "unrecognized bus test",
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--recover", type=Path)
    cli.add_argument("--diagnostic", type=Path)
    cli.add_argument(
        "--gate",
        action="store_true",
        help="Return exit status 2 while approval is withheld",
    )
    args = cli.parse_args()
    home = Path(__file__).resolve().parent
    parts = {}
    for line in (home / "SHA256SUMS").read_text().splitlines():
        value, rel = line.split("  ", 1)
        path = home / name(rel)
        check(
            rel not in parts
            and path.is_file()
            and not path.is_symlink()
            and path.resolve().is_relative_to(home),
            "invalid inventory",
        )
        parts[rel] = path.read_bytes()
        check(h(parts[rel]) == value, "changed " + rel)
    sets, copy = audit(parts)
    if args.diagnostic:
        check(
            args.diagnostic.suffix == ".gds" and "diagnostic" in args.diagnostic.name,
            "identify the separate stream in the filename",
        )
        check(
            not args.diagnostic.exists() and not args.diagnostic.is_symlink(),
            "use a fresh diagnostic filename",
        )
    if args.recover:
        args.recover.mkdir(parents=True, exist_ok=False)
        for key, files in sets.items():
            for k, v in files.items():
                path = args.recover / key / name(k)
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as out:
                    out.write(v)
    if args.diagnostic:
        with args.diagnostic.open("xb") as out:
            out.write(copy)
    print("Verified 192 reports. Original has four density markers. HOLD.")
    print("Separate diagnostic only", h(copy))
    if args.gate:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
