"""Offline practice kit verification. Read archived reports as bytes only."""

import argparse
import hashlib
import io
import json
import re
import struct
import zipfile
from pathlib import Path, PurePosixPath

TOP = "tt_um_silicon_verdict"
LOCKS = {
    "layout": ("b3dc069f22254ab5516398c457063ab67386562481e05c486f52afaa243d61b8", 96),
    "timing": ("6c7636b58d9ef382a131b44b281ee2553f05ab36c07f6aae5653c2219c81f2e0", 30),
    "devices": ("09de987447ad23d33730db08642fed53e17bb28eb960dbd2b63a406a40492941", 7),
}
INPUTS = {
    "plan.md": "4407c785aeb9a05961360325f3c1813a67f0eaa83941e095b99f0f07b3354527",
    "probes.json": "7a7e29e3a08e3217b714aa40455591fe749f784d6a2258f5c5b12c4c00dfbfb9",
    "result.json": "32e0b0221be1c91359c646efc7a8162e820d32b15532b67bb36cc3b9e465fd84",
    "layout.json": "23e47ff5223e0c4cc1e19be80d59fd1519d83ad3d8437780a79ef0493b8059fe",
    "run.json": "db7706bff6032d0b1c9f3eb52d8e340c7ace0d758fd6ba12a0f2aaf2ad71c7c5",
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def unpack(b):
    with zipfile.ZipFile(io.BytesIO(b)) as f:
        names = f.namelist()
        require(
            names
            and len(names) == len(set(names))
            and sum(x.file_size for x in f.infolist()) <= 128 * 1024**2,
            "archive scope",
        )
        return {k: f.read(k) for k in names}


def safe(name):
    p = PurePosixPath(name)
    require(
        not p.is_absolute()
        and str(p) == name
        and ".." not in p.parts
        and p.parts
        and re.fullmatch(r"[\w./+-]+", name, re.ASCII),
        "invalid name",
    )
    return p


def check_copy(raw, rectangles, report):
    """Independently serialize every boundary and recompute the diagnostic hash in RAM."""
    copy = report["diagnostic"]
    item = copy["insert"]
    pos = item["position"]
    require(
        digest(raw) == copy["original"]
        and raw[pos:] == bytes.fromhex("0004070000040400")
        and copy["rules"]["markers"] == 0
        and copy["lvs"]["identical"] is True
        and copy["physical"] is False
        and copy["approved"] is False,
        "wrong source or diagnostic scope",
    )
    layers = {"M2": 10, "M3": 30, "M4": 50, "TM1": 126}
    require(rectangles.keys() == layers.keys(), "layer list")
    data = bytearray()
    for name, level in layers.items():
        require(
            copy["layers"][name]["count"] == len(rectangles[name])
            and copy["layers"][name]["policy"]
            == ("top" if name == "TM1" else "strict"),
            "wrong population or spacing",
        )
        for x, y, u, v in rectangles[name]:
            require(0 <= x < u <= 419520 and 0 <= y < v <= 313740, "outside outline")
            data.extend(bytes.fromhex("0004080000060d02"))
            data.extend(struct.pack(">H", level))
            data.extend(bytes.fromhex("00060e020016002c1003"))
            for corner in [(x, y), (x, v), (u, v), (u, y), (x, y)]:
                data.extend(struct.pack(">ii", *corner))
            data.extend(bytes.fromhex("00041100"))
    require(
        len(data) == item["length"] == 5974 * 64
        and digest(data) == item["sha256"]
        and digest(raw[:pos] + data + raw[pos:]) == copy["diagnostic"],
        "different inserted boundaries",
    )
    return copy["diagnostic"]


def inventory(parts):
    require(
        len(parts) == len({str(safe(k)).casefold() for k in parts}),
        "ambiguous package",
    )
    return "".join(
        f"{digest(v)}  {k}\n" for k, v in sorted(parts.items()) if k != "SHA256SUMS"
    ).encode()


def restore(parts):
    blobs = unpack(parts["reports.zip"])
    require(all(digest(v) == k for k, v in blobs.items()), "wrong report digest")
    records = {}
    requested = set()
    for label, (pin, count) in LOCKS.items():
        index = parts["checks/" + label + "-manifest.json"]
        require(digest(index) == pin, "manifest " + label)
        notice = json.loads(index)
        names = notice["files"]
        require(
            len(names) == count
            and notice["conclusion"] == "success"
            and sum(v["selected"] for v in notice["artifacts"]) == count,
            "partial receipt",
        )
        for key, h in names.items():
            name = label + "/" + str(safe(key))
            require(h in blobs, "missing report " + key)
            records[name] = blobs[h]
            requested.add(h)
    require(
        requested == set(blobs) and len({n.casefold() for n in records}) == 133,
        "wrong set of restored reports",
    )
    return records


def describe(data, filled):
    return {
        "schema": "sv-outline-review-1",
        "tiles": "2x2",
        "role": "practice",
        "kit_sha256": data["kit_sha256"],
        "gds_sha256": data["gds_sha256"],
        "diagnostic_sha256": filled,
        "gate_checks": 16717,
        "clock_monitor": "johnson",
        "bare_global_density_markers": 4,
        "diagnostic_rectangles": 5974,
        "postfill_timing": False,
        "physical_observations": 0,
        "physical": False,
        "decision": "HOLD",
        "submission_allowed": False,
        "approved_for_submission": False,
    }


def checked(parts):
    require(parts["SHA256SUMS"] == inventory(parts), "inventory")
    for name, pin in INPUTS.items():
        require(digest(parts["checks/" + name]) == pin, "changed " + name)

    def read(k):
        return json.loads(parts["checks/" + k + ".json"])

    recipe = read("probes")["designs"]["2x2"]
    design = read("layout")
    for name, pin in recipe["checks"].items():
        require(digest(parts["source/" + name]) == pin, "wrong source " + name)
    names = {
        "SHA256SUMS",
        "review.json",
        "README.md",
        "verify.py",
        "reports.zip",
        "source/trials.py",
        "original/tt_submission.zip",
    }
    names.update("checks/" + k for k in INPUTS)
    names.update("checks/" + k + "-manifest.json" for k in LOCKS)
    names.update("source/" + k for k in recipe["checks"])
    require(parts.keys() == names, "unexpected package content")
    kit = parts["original/tt_submission.zip"]
    require(digest(kit) == design["kit_sha256"], "foreign original")
    archive = unpack(kit)
    for name in ("src/project.v", "src/config.json", "info.yaml", "LICENSE"):
        require(archive[name] == parts["source/" + name], "unmatched input " + name)
    files = restore(parts)
    for n, v in archive.items():
        if n.startswith("tt_submission/"):
            require(
                files["layout/submission/" + n.split("/", 1)[1]] == v,
                "kit/report mismatch",
            )
    raw = archive["tt_submission/" + TOP + ".gds"]

    def device(k):
        return json.loads(files["devices/audit/outline_2x2/" + k + ".json"])

    require(
        digest(raw) == design["gds_sha256"] == device("drc")["gds"]
        and device("drc")["markers"] == 4
        and design["gate_checks"] == 16717,
        "wrong bare results",
    )
    filled = check_copy(raw, device("rectangles"), device("density"))
    expected = (
        json.dumps(describe(design, filled), indent=2, sort_keys=True) + "\n"
    ).encode()
    require(parts["review.json"] == expected, "different gate")
    return files


def read_parts(base):
    names = (base / "SHA256SUMS").read_text().splitlines()
    paths = [str(safe(s.split("  ", 1)[1])) for s in names] + ["SHA256SUMS"]
    require(len(set(paths)) == len(paths), "nonunique inventory")
    assets = {}
    for name in paths:
        f = base / name
        require(
            f.resolve() == f and f.is_file() and f.stat().st_size < 128 * 1024**2,
            "bad member",
        )
        assets[name] = f.read_bytes()
    return assets


def recover(files, destination):
    destination.mkdir(exist_ok=False, parents=True)
    for name, body in files.items():
        path = destination / safe(name)
        path.parent.mkdir(exist_ok=True, parents=True)
        with path.open("xb") as f:
            f.write(body)
        require(path.read_bytes() == body, "restore changed bytes")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--recover", type=Path)
    cli.add_argument("--gate", action="store_true")
    args = cli.parse_args()
    result = checked(read_parts(Path(__file__).resolve().parent))
    if args.recover:
        recover(result, args.recover)
    print(
        "Verified 133 reports, all 5,974 diagnostic rectangles and original kit. HOLD."
    )
    if args.gate:
        raise SystemExit(2)
