"""Rename declarations, never instances, on the two pinned E builds."""

import argparse
import json
import subprocess
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from manufacturing.records import REPOSITORY, TOP, digest, formatted, require

from .. import directional
from ..pair import package
from ..pair.replay import OLD, SLOTS, TOPS
from ..release_check import audit
from . import gds

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PLAN = "c709603367a868950877fc4a263cd5f1b57ba68796a19e0e9dd2a995614374f3"
PINS = "5f0044b02ba913853cc5eb91bde104c501c7d734ea864983202594f42af726e2"
RECOVER = (
    "41cf1906b3eac355d55d6281226f6762345e5b5a",
    "9c583444d88328019df02d22392274fd27f13c00",
)
CORNERS = ("nom_fast_1p32V_m40C", "nom_typ_1p20V_25C", "nom_slow_1p08V_125C")
REPORT = HERE / "identity.json"

# Literal anchors are intentionally specific to these archived files.
# Internal tie cells named like the top are left in every instance namespace.
FIELDS = {
    "verilog": ("module {} (clk,",),
    "sdc": ("current_design {}\n",),
    "spef": ('*DESIGN "{}"\n',),
    "lef": ("MACRO {}\n", "FOREIGN {} ;", "END {}\n"),
    "def": ("DESIGN {} ;",),
    "sdf": ('(DESIGN "{}")', '(CELLTYPE "{}")'),
    "lib": ("library ({})", 'cell ("{}")'),
    "spice": (".subckt {} VGND VPWR ",),
    "header": ('"{}": {{', '"hdlname": "{}"'),
}


def views(top):
    files = {
        f"submission/{top}.gds": "gds",
        f"submission/{top}.lef": "lef",
        f"submission/{top}.nom.spef": "spef",
        f"submission/{top}.v": "verilog",
        f"final/def/{top}.def": "def",
        f"final/nl/{top}.nl.v": "verilog",
        f"final/pnl/{top}.pnl.v": "verilog",
        f"final/json_h/{top}.h.json": "header",
        f"final/sdc/{top}.sdc": "sdc",
        f"final/spice/{top}.spice": "spice",
    }
    for corner in CORNERS:
        for ext in ("lib", "sdf"):
            files[f"final/{ext}/{corner}/{top}__{corner}.{ext}"] = ext
    return files


def change(raw, kind, old, new):
    if kind == "gds":
        return gds.rename(raw, old, new)
    for marker in FIELDS[kind]:
        before = marker.format(old).encode("ascii")
        after = marker.format(new).encode("ascii")
        require(raw.count(before) == 1 and after not in raw, kind + " declaration")
        raw = raw.replace(before, after, 1)
    return raw


def inventory():
    raw = (HERE.parent / "pins.json").read_bytes()
    require(
        digest(raw) == PINS and digest((HERE / "plan.md").read_bytes()) == PLAN,
        "changed inputs",
    )
    pins = json.loads(raw)
    require(
        TOP == OLD
        and TOPS == ("tt_um_sv_e_dn", "tt_um_sv_e_nd")
        and tuple(pins[s]["evidence"] for s in SLOTS) == RECOVER,
        "slot identities",
    )
    return [pins[s] for s in SLOTS]


@contextmanager
def repository(fetch):
    """An explicit fetch uses a disposable bare repo, never the user's remotes."""
    if not fetch:
        yield ROOT
        return
    with TemporaryDirectory() as tmp:
        subprocess.run(["git", "init", "-q", "--bare", tmp], check=True)
        subprocess.run(
            ["git", "-C", tmp, "fetch", "--no-tags", REPOSITORY + ".git", *RECOVER],
            check=True,
            timeout=360,
        )
        yield Path(tmp)


def blobs(repo, rev, paths):
    """Read only selected blobs, never check out code from the two archives."""
    spec = "".join(f"{rev}:{p}\n" for p in paths).encode("ascii")
    out = subprocess.check_output(
        ["git", "-C", str(repo), "cat-file", "--batch"],
        input=spec,
        timeout=90,
    )
    result = {}
    pos = 0
    for name in paths:
        nl = out.index(b"\n", pos)
        parts = out[pos:nl].split()
        require(
            len(parts) == 3 and parts[1] == b"blob",
            "missing view " + name + " (use --fetch for uncached evidence)",
        )
        end = nl + 1 + int(parts[2])
        require(
            0 < int(parts[2]) <= 4_000_000 and out[end : end + 1] == b"\n", "blob size"
        )
        result[name] = out[nl + 1 : end]
        pos = end + 1
    require(pos == len(out), "blob count")
    return result


def sources(repo, pin):
    extras = (f"submission/{TOP}.oas", f"final/odb/{TOP}.odb")
    files = blobs(repo, pin["evidence"], ["manifest.json", *views(TOP), *extras])
    header = files.pop("manifest.json")
    require(digest(header) == pin["manifest_sha256"], "archive identity")
    doc = json.loads(header)
    require(
        doc["conclusion"] == "success"
        and doc["head_sha"] == pin["revision"]
        and doc["html_url"] == REPOSITORY + "/actions/runs/" + pin["run"]
        and doc["path"] == ".github/workflows/recurrence.yaml",
        "source run",
    )
    for path, data in files.items():
        require(digest(data) == doc["files"][path], "source drift " + path)
    require(
        files["submission/" + TOP + ".v"] == files[f"final/nl/{TOP}.nl.v"],
        "two issued netlists",
    )
    return files


def alias(slot, pin, data):
    mode, top = SLOTS[slot], TOPS[slot]
    _, parent = package.stage(slot)
    old = parent["historical_only"]
    doc, net, clock, spef = directional.package(mode)
    require(
        pin == doc["pin"] and parent["top"] == top and old["isolated_markers"] == 4,
        "crossed or cleared macro",
    )
    require(
        data["submission/" + TOP + ".v"] == net
        and data["submission/" + TOP + ".nom.spef"] == spef
        and data[f"final/sdc/{TOP}.sdc"] == clock
        and digest(data["submission/" + TOP + ".gds"]) == old["gds_sha256"]
        and digest(data[f"final/pnl/{TOP}.pnl.v"]) == old["power_netlist_sha256"],
        "different geometry, power or timing inputs",
    )
    renamed, records = {}, {}
    for src, kind in views(TOP).items():
        target = src.replace(TOP, top)
        raw = data[src]
        require(top.encode() not in raw, "preexisting alias")
        new = change(raw, kind, TOP, top)
        require(change(new, kind, top, TOP) == raw, "irreversible " + kind)
        if kind != "gds":
            require(
                new.count(TOP.encode()) == raw.count(TOP.encode()) - len(FIELDS[kind]),
                "instance name changed",
            )
        renamed[top + "/" + target] = new
        records[target] = {"source": src, "before": digest(raw), "after": digest(new)}
    require(set(records) == views(top).keys(), "missing renamed views")
    return renamed, {
        "name": top,
        "parent": parent,
        "original_manifest_sha256": pin["manifest_sha256"],
        "evidence_commit": pin["evidence"],
        "original_only": {p: digest(v) for p, v in data.items() if p not in views(TOP)},
        "views": records,
    }


def assemble(repo):
    audit.common_inputs()
    slots, items, originals = [], {}, []
    for i, pin in enumerate(inventory()):
        source = sources(repo, pin)
        named, record = alias(i, pin, source)
        items.update(named)
        slots.append(record)
        originals.append(source)
    library, summary = gds.merge([items[f"{k}/submission/{k}.gds"] for k in TOPS], TOPS)
    items["both.gds"] = library
    summary["sha256"] = digest(library)
    return (
        items,
        originals,
        {
            "schema": "sv-e-declarations-1",
            "evidence": "archived_isolated_views",
            "plan": PLAN,
            "slots": slots,
            "unplaced_library": summary,
            "decision": "HOLD",
            "integrated": False,
            "measurements": 0,
            "fabrication_approval": False,
        },
    )


def write_copy(root, items, identity):
    require(
        not root.exists() and root.absolute() == root.resolve(),
        "use a fresh directory without symlinks",
    )
    root.mkdir(parents=True)
    files = {**items, "identity.json": formatted(identity)}
    for name, data in files.items():
        out = root / name
        out.parent.mkdir(exist_ok=True, parents=True)
        with out.open("xb") as f:
            f.write(data)
    compare(root, items, identity)


def compare(root, items, identity):
    expected = {**items, "identity.json": formatted(identity)}
    require(root.absolute() == root.resolve() and root.is_dir(), "invalid copy")
    names = set()
    for f in root.rglob("*"):
        require(not f.is_symlink(), "linked file")
        if f.is_dir():
            continue
        key = f.relative_to(root).as_posix()
        require(
            f.is_file()
            and key in expected
            and f.stat().st_size == len(expected[key])
            and f.read_bytes() == expected[key],
            "different copy " + key,
        )
        names.add(key)
    require(names == expected.keys(), "incomplete copy")


def checked(repo):
    items, parents, record = assemble(repo)
    require(REPORT.read_bytes() == formatted(record), "different identity report")
    return items, parents, record


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fetch", action="store_true")
    a = p.add_mutually_exclusive_group()
    a.add_argument("--out", type=Path)
    a.add_argument("--verify", type=Path)
    a.add_argument(
        "--record", action="store_true", help="write the initial evidence record once"
    )
    opts = p.parse_args()
    with repository(opts.fetch) as repo:
        items, _, record = assemble(repo)
    if opts.record:
        with REPORT.open("xb") as f:
            f.write(formatted(record))
    require(REPORT.read_bytes() == formatted(record), "different identity report")
    if opts.out:
        write_copy(opts.out, items, record)
    if opts.verify:
        compare(opts.verify, items, record)
    print(
        len(items) - 1,
        "reversible views. Two unplaced roots.",
        digest(items["both.gds"]),
        "HOLD.",
    )


if __name__ == "__main__":
    main()
