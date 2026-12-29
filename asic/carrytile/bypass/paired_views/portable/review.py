"""Verify the two version E designs offline. No submission or hardware interface."""

import argparse
import hashlib
import json
import struct
import subprocess
import sys
import tempfile
import zlib
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEAL = "@INVENTORY_SHA256@"
NAMES = ("tt_um_sv_e_dn", "tt_um_sv_e_nd")
OLD = "tt_um_silicon_verdict"
SELECT = {NAMES[0]: (2252, 2253), NAMES[1]: (2178, 2179)}
CORNERS = ("ff", "tt", "ss")
MODELS = ("sg13cmos5l_udp.v", "sg13cmos5l_stdcell.v")
COUNTS = (2400, 8, 8, 8, 8, 8)
HOLD = {
    "decision": "HOLD",
    "integrated": False,
    "measurements": 0,
    "fabrication_approval": False,
}
IDENTITY = "194e521a59e2a11f76c587be95fb92f7628b95afa3f291f721c364e93ec52fb7"
TIMING = "86fc025b84ed3f3a8e03004c5563cf8b1c85497a1e612d836148c500fe4e91cc"
SCANS = "bb74bdb20debe3101f94abe9dd5ecdb5e26988646339e45bb79daaa935037c62"
LAYOUT = "2fdf0fbb084509769ff323a385cfb3ee11ce85bdcfcfce0e00d1a13928e5f66d"


def need(test, message):
    if not test:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def formatted(doc):
    return (json.dumps(doc, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def allowed_dirs(names):
    return {p.as_posix() for n in names for p in Path(n).parents if p.as_posix() != "."}


def read(root, seal):
    """Reject additions, missing files, path aliases and edits before importing helpers."""
    need(root == root.absolute() == root.resolve() and root.is_dir(), "kit root")
    header = root / "inventory.json"
    need(
        header.is_file() and not header.is_symlink() and header.stat().st_size < 60000,
        "inventory",
    )
    raw = header.read_bytes()
    need(sha(raw) == seal, "inventory digest")
    doc = json.loads(raw)
    need(
        all(type(doc.get(k)) is type(v) and doc[k] == v for k, v in HOLD.items())
        and set(doc) == set(HOLD) | {"schema", "files", "reader_template_sha256"}
        and doc["schema"] == "sv-e-offline-1",
        "unsupported claim",
    )
    known = doc["files"]
    paths = set(known) | {"inventory.json", "review.py"}
    dirs = allowed_dirs(paths)
    items = {}
    for file in root.rglob("*"):
        name = file.relative_to(root).as_posix()
        need(not file.is_symlink(), "symlink " + name)
        if file.is_dir():
            need(name in dirs, "unexpected directory " + name)
            continue
        need(name in paths and file.is_file(), "unexpected file " + name)
        paths.remove(name)
        if name == "review.py":
            need(file.stat().st_size < 64000, "reader length")
            src = file.read_bytes()
            marker = seal.encode("ascii")
            template = src.replace(marker, b"@" + b"INVENTORY_SHA256@")
            need(
                src.count(marker) == 1
                and sha(template) == doc["reader_template_sha256"],
                "reader changed",
            )
        if name in known:
            need(file.stat().st_size == known[name]["bytes"], "length " + name)
            data = file.read_bytes()
            need(sha(data) == known[name]["sha256"], "digest " + name)
            items[name] = data
    need(not paths and items.keys() == known.keys(), "missing files")
    return items


def label(name):
    b = name.encode("ascii")
    b += b"\0" * (len(b) % 2)
    return struct.pack(">HH", 4 + len(b), 0x0606) + b


def restore(named, top, path):
    # No parent contained either alias. The old module name also belongs to
    # internal tie cells. Work backwards, leaving every old instance intact.
    a, b = (
        (label(top), label(OLD))
        if path.endswith(".gds")
        else (top.encode(), OLD.encode())
    )
    need(a in named, "missing declaration " + path)
    return named.replace(a, b)


def layouts(items):
    need(sha(items["identity.json"]) == IDENTITY, "identity")
    identity = json.loads(items["identity.json"])
    need(
        sha(items["both.gds"]) == identity["unplaced_library"]["sha256"],
        "merged library",
    )
    need(identity["unplaced_library"]["roots"] == list(NAMES), "root order")
    parents = []
    for top, source in zip(NAMES, identity["slots"], strict=True):
        need(source["name"] == top and len(source["views"]) == 16, "layout order")
        archive = items[f"origins/{top}.json"]
        need(sha(archive) == source["original_manifest_sha256"], "parent manifest")
        hashes = json.loads(archive)["files"]
        original = {}
        for path, entry in source["views"].items():
            named = items[f"{top}/{path}"]
            key = entry["source"]
            before = restore(named, top, path)
            need(
                sha(named) == entry["after"]
                and sha(before) == entry["before"] == hashes[key],
                "cannot restore " + path,
            )
            original[key] = before
        key = f"submission/{OLD}.oas"
        original[key] = items[f"origins/{top}.oas"]
        need(sha(original[key]) == hashes[key] == source["original_only"][key], "OASIS")
        parents.append(original)
    return parents


def controls(queries, top):
    """Check which inputs changed. Report hashes alone cannot do this."""
    need(set(queries) == {"base", "0", "1", "2", "3"}, "query set")
    for q in queries.values():
        need(
            q.splitlines().count("link_design " + top) == 1 and q.count(top) == 1,
            "linked top",
        )
    for mask in range(4):
        expected = queries["0"]
        for bit, pin in enumerate(SELECT[top]):
            anchor = "[get_pins {_" + str(pin) + "_/Q}]"
            zero = "set_case_analysis 0 " + anchor
            need(
                expected.splitlines().count(zero) == 1 and expected.count(anchor) == 1,
                "control pin",
            )
            if mask & (1 << bit):
                expected = expected.replace(zero, "set_case_analysis 1 " + anchor)
        need(queries[str(mask)] == expected, f"control setting {mask}")


def timing(items):
    raw = items["timing.json"]
    need(sha(raw) == TIMING, "timing summary")
    doc = json.loads(raw)
    need(doc["identity"] == IDENTITY, "timing source")
    rows = doc["rows"]
    need(
        [(r["top"], r["corner"]) for r in rows]
        == [(t, c) for t in NAMES for c in CORNERS],
        "rows",
    )
    scripts = {}
    for t in NAMES:
        scripts[t] = {
            k: items[f"queries/{t}/{k}.tcl"].decode()
            for k in ("base", "0", "1", "2", "3")
        }
        controls(scripts[t], t)
    for row in rows:
        need(
            sha(items["cells/" + row["corner"] + ".lib"]) == row["library"],
            "Liberty input",
        )
        need(
            row["slots"] == 1024 and len(row["base"]["open_clock_loads"]) == 14,
            "timing scope",
        )
    return doc, scripts


def samples(items, pair):
    need(sha(items["scans.json"]) == SCANS, "selector report")
    doc = json.loads(items["scans.json"])
    need(
        doc["identity"] == IDENTITY
        and doc["device_tested"] is False
        and doc["fabrication_approval"] is False
        and doc["delays"] is False,
        "simulation scope",
    )
    for name, digest in doc["cell_models"].items():
        need(sha(items["cells/" + name]) == digest, "model " + name)
    for name, digest in doc["source_files"].items():
        key = (
            "logic/pair_tb.sv"
            if name == "pair_tb.sv"
            else name[:-2] + "/submission/" + name
        )
        need(sha(items[key]) == digest, "simulation source")
    _, req, expected = pair.verify(HERE / "logic")
    need(sha(req) == doc["request_sha256"], "stimuli")
    size = sum(COUNTS) * (pair.READS + pair.STEPS)
    stream = zlib.decompressobj()
    data = stream.decompress(items["scans.bin.z"], size + 1)
    need(
        stream.eof
        and not stream.unused_data
        and len(data) == size
        and sha(data) == doc["sample_sha256"],
        "response stream",
    )
    pos = 0
    for i, (n, row) in enumerate(zip(COUNTS, doc["tests"], strict=True)):
        mid = pos + pair.READS * n
        stop = mid + pair.STEPS * n
        replies, edges = data[pos:mid], data[mid:stop]
        pair.compare(i, replies, expected[: n * pair.READS], edges)
        need(
            sha(replies) == row["replies_sha256"]
            and sha(edges) == row["edges_sha256"]
            and row["requests"] == n
            and sum(edges) == row["edges"],
            "selector evidence",
        )
        pos = stop
    return req, data


def execute(args, folder):
    proc = subprocess.run(
        args,
        cwd=folder,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=2400,
        check=False,
    )
    log = proc.stdout
    need(proc.returncode == 0, "tool failed " + log[-1700:].decode(errors="replace"))
    return log


def simulate(items, folder, requests, data):
    folder.mkdir()
    files = {k: items["cells/" + k] for k in MODELS}
    files.update({t + ".v": items[f"{t}/submission/{t}.v"] for t in NAMES})
    files["pair_tb.sv"] = items["logic/pair_tb.sv"]
    for k, v in files.items():
        (folder / k).write_bytes(v)
    log = execute(
        [
            "iverilog",
            "-g2012",
            "-s",
            "pair_tb",
            "-DFUNCTIONAL",
            "-DSIM",
            "-o",
            "pair.vvp",
            *files,
        ],
        folder,
    )
    need(not log.strip(), "Icarus compiler diagnostics")
    raw = []
    for fault, n in enumerate(COUNTS):
        case = folder / str(fault)
        case.mkdir()
        (case / "requests.txt").write_bytes(requests[: n * 744])
        log = execute(["vvp", "../pair.vvp", f"+fault={fault}"], case)
        (case / "log.txt").write_bytes(log)
        need(
            f"PASS shots={n} sampled={n * 108} clocks=".encode() in log,
            "selector did not complete",
        )
        replies = (case / "actual.bin").read_bytes()
        edges = (case / "clocks.bin").read_bytes()
        need(
            len(replies) == n * 108 and len(edges) == n * 124,
            "incorrect simulation length",
        )
        raw.extend((replies, edges))
        print(
            f"Case {fault}   {len(replies):6d} replies   {sum(edges):5d} rising edges",
            flush=True,
        )
    need(b"".join(raw) == data, "simulator disagreed with the issued evidence")
    return sha(data)


def compare_reports(row, view, actual):
    # Each value is a file digest. The keys bind names, including empty reports.
    if view == "parent":
        need(actual == row["unrestricted_original"], "original report mismatch")
    elif view == "base":
        need(actual == row["unrestricted"], "unrestricted report mismatch")
    else:
        need(
            len(actual) == 14 and sha(formatted(actual)) == row["reports"][view],
            "directed report mismatch for setting " + view,
        )


def changed_clocks(raw, top):
    """Recognize exactly two top cell edits per check, preserving the raw bytes."""
    active = json.loads(raw)["checks"]
    old = OLD.encode()
    need(
        len(active) > 0
        and raw.count(old) == 2 * len(active)
        and top.encode() not in raw,
        "unexpected original top occurrences",
    )
    for check in active:
        for path in ("source_clock_path", "target_clock_path"):
            first = check[path][0]
            need(
                first["instance"] == ""
                and first["pin"] == "clk"
                and first["cell"] == OLD,
                "unexpected input clock",
            )
    return raw.replace(old, top.encode())


def compare_pair(top, old, new):
    need(old.keys() == new.keys() and old, "original and renamed inventories")
    changed = 0
    for key, raw in old.items():
        copy = raw
        if key.endswith(".json"):
            copy = changed_clocks(raw, top)
            changed += 1
        need(copy == new[key], "different timing bytes " + key)
    return changed


def reports(engine, path, files, query, key):
    path.mkdir(parents=True)
    for name, data in files.items():
        (path / name).write_bytes(data)
    (path / "check.tcl").write_bytes(query.encode())
    log = execute([engine, "-no_init", "-no_splash", "-exit", "check.tcl"], path)
    (path / "log.txt").write_bytes(log)
    need(
        b"CARRYLINE_DONE" in log
        and b"REGISTER_CENSUS 142" in log.splitlines()
        and b"Error:" not in log
        and b"Warning:" not in log,
        "OpenSTA diagnostics " + key,
    )
    return {
        f.name: f.read_bytes() for f in path.iterdir() if f.suffix in (".rpt", ".json")
    }


def sta(items, parents, doc, scripts, engine, folder):
    engine = engine.resolve(strict=True)
    digest = sha(engine.read_bytes())
    need(
        execute([engine, "-version"], folder).decode().strip()
        == doc["tool"]["version"],
        "OpenSTA version",
    )
    checks = {}
    changed = 0
    for row in doc["rows"]:
        name, corner = row["top"], row["corner"]
        origin = parents[NAMES.index(name)]
        old_files = {"cells.lib": items["cells/" + corner + ".lib"]}
        new_files = old_files.copy()
        for src, dest in [
            (f"submission/{name}.v", "chip.v"),
            (f"submission/{name}.nom.spef", "chip.spef"),
            (f"final/sdc/{name}.sdc", "chip.sdc"),
        ]:
            old_files[dest] = origin[src.replace(name, OLD)]
            new_files[dest] = items[name + "/" + src]
        for view, query in scripts[name].items():
            key = f"{name}/{corner}/{view}"
            pair = {}
            for owner, files, program in [
                ("original", old_files, query.replace(name, OLD)),
                ("renamed", new_files, query),
            ]:
                run = key + "/" + owner
                raw = reports(engine, folder / run, files, program, run)
                pair[owner] = raw
                hashes = {k: sha(v) for k, v in raw.items()}
                if owner == "renamed":
                    compare_reports(row, view, hashes)
                elif view == "base":
                    compare_reports(row, "parent", hashes)
                checks[run] = sha(formatted(hashes))
            changed += compare_pair(name, pair["original"], pair["renamed"])
        print(
            name,
            corner,
            "five fresh report pairs matched after clock-owner normalization",
            flush=True,
        )
    need(
        len(checks) == 60 and changed == 360 and sha(engine.read_bytes()) == digest,
        "changed engine or missing comparisons",
    )
    return {
        "engine": digest,
        "same_binary_as_reference": digest == doc["tool"]["sha256"],
        "report_sets": checks,
        "normalized_json_pairs": changed,
        "reference": TIMING,
    }


def layout(items, parents, folder):
    import masks
    from klayout import db

    need(version("klayout") == "0.30.14", "use KLayout 0.30.14")
    rows = masks.build(db, items, parents, folder)
    result = {
        "schema": "sv-e-pair-mask-1",
        "klayout": version("klayout"),
        "identity": IDENTITY,
        "compared": rows,
        "controls": ["mask", "label"],
        "decision": "HOLD",
        "integrated": False,
        "fabrication_approval": False,
    }
    raw = formatted(result)
    need(sha(raw) == LAYOUT, "layout receipt")
    (folder / "comparison.json").write_bytes(raw)
    return LAYOUT


def run(args, folder):
    items = read(HERE, SEAL)
    parents = layouts(items)
    doc, scripts = timing(items)
    # Keep the unverified extraction directory off the import path until
    # every member has been checked. Run the reader with Python -I -B.
    sys.path.insert(0, str(HERE))
    from logic import replay as pair

    requests, data = samples(items, pair)
    report = {
        "schema": "sv-e-replay-1",
        "input_inventory": SEAL,
        **HOLD,
        "scope": "two unplaced macros",
        "replayed": {},
    }
    print("32 views restored and two original OASIS streams verified.")
    print("Selector settings and archived raw samples checked. No hardware readings.")
    if args.layout:
        report["replayed"]["layout"] = layout(items, parents, folder / "layouts")
    if args.simulate:
        report["replayed"]["functional_gates"] = simulate(
            items, folder / "gates", requests, data
        )
    if args.sta:
        report["replayed"]["sta"] = sta(items, parents, doc, scripts, args.sta, folder)
    need(read(HERE, SEAL) == items, "kit changed during replay")
    with (folder / "lab.json").open("xb") as out:
        out.write(formatted(report))
    print(
        "Tools run in this replay",
        ", ".join(report["replayed"]) or "none (checked archived evidence only)",
    )
    print("HOLD. No device test, integrated layout or approval for fabrication.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--simulate", action="store_true", help="replay all six Icarus cases"
    )
    cli.add_argument(
        "--layout",
        action="store_true",
        help="compare original and renamed designs using KLayout",
    )
    cli.add_argument("--sta", type=Path, help="path to the OpenSTA 3.2.0 executable")
    cli.add_argument(
        "--out", type=Path, help="keep raw reports in a new directory outside the kit"
    )
    args = cli.parse_args()
    sys.dont_write_bytecode = True
    if args.out is None:
        with tempfile.TemporaryDirectory() as tmp:
            run(args, Path(tmp).resolve())
    else:
        dest = args.out.resolve()
        need(
            dest != HERE and HERE not in dest.parents and not args.out.is_symlink(),
            "choose a new directory outside the kit",
        )
        dest.mkdir()
        run(args, dest)


if __name__ == "__main__":
    main()
