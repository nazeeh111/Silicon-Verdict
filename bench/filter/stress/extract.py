"""Repeat placements with --sdf in a separate directory. Never touch prior jobs."""

import argparse
import concurrent.futures
import os
import re
import subprocess
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import catalog as cat

need = cat.need


def unlinked(path):
    need(not path.is_symlink(), "unexpected link")
    return path


def seal(path, raw):
    if not unlinked(path).exists():
        with path.open("xb") as file:
            file.write(raw)
    need(path.read_bytes() == raw, "existing result changed " + path.name)


def portable(raw):
    return re.sub(rb'(?<=["|])/(?:[^"|:\n]*/)?share/yosys/ice40/', b"YOSYS/ice40/", raw)


def check_map(source, rec, exact):
    src = unlinked(source)
    graph = unlinked(src / "map.json").read_bytes()
    pins = unlinked(src / "pins.pcf").read_bytes()
    need(pins == cat.pins(), "changed pins")
    if exact:
        need(cat.digest(graph) == rec["map"], "different original mapping")
    return cat.digest(graph), cat.digest(pins)


def invoke(seed):
    return [
        "nextpnr-ice40",
        "--up5k",
        "--package",
        "sg48",
        "--threads",
        "1",
        "--freq",
        "12",
        "--seed",
        str(seed),
        "--pcf",
        "pins.pcf",
        "--json",
        "map.json",
        "--report",
        "timing.json",
        "--sdf",
        "route.sdf",
    ]


def version():
    r = subprocess.run(
        ["nextpnr-ice40", "--version"], capture_output=True, timeout=30, check=True
    )
    return version_line((r.stdout + r.stderr).decode("ascii"))


def version_line(output):
    # The distribution wrapper may emit host-specific diagnostics. Record
    # only the exact program identity. Keep private job transcripts intact.
    lines = [
        line
        for line in output.splitlines()
        if re.fullmatch(
            r'"nextpnr-ice40" -- Next Generation Place and Route \(Version [a-zA-Z0-9.+_-]+\)',
            line,
        )
    ]
    need(len(lines) == 1, "expected one nextpnr version line")
    return lines[0]


def public_answer(answer):
    request = answer["request"]
    return {**answer, "request": {**request, "tool": version_line(request["tool"])}}


def portable_archive(data):
    raw = cat.encode(data)
    need(
        not re.search(rb"/Users/|/home/|/private/|\.work/|github_pat_|ghp_", raw),
        "nonportable metadata",
    )
    return raw


def retrieve(target, ticket, rec):
    need(
        unlinked(target / "request.json").read_bytes() == cat.encode(ticket),
        "wrong request",
    )
    for key, file in [("map", "map.json"), ("pins", "pins.pcf")]:
        need(
            cat.digest(unlinked(target / file).read_bytes()) == ticket[key],
            "changed " + key,
        )
    log = unlinked(target / "route.log").read_bytes()
    need(
        b"Program finished normally" in log
        and unlinked(target / "exit").read_bytes() == b"0\n",
        "unconfirmed tool run",
    )
    sdf = unlinked(target / "route.sdf").read_bytes()
    need(
        not re.search(rb"/Users/|/home/|/private/|\.work/|github_pat_|ghp_", sdf),
        "nonportable graph",
    )
    raw = unlinked(target / "timing.json").read_bytes()
    public = portable(raw)
    need(public == rec["text"].encode("ascii"), "replay differs from original report")
    out = {
        "request": ticket,
        "sdf_sha256": cat.digest(sdf),
        "raw_sha256": cat.digest(raw),
        "original_bytes_equal": cat.digest(raw) == rec["raw"],
        "text_sha256": cat.digest(public),
    }
    return out, sdf


def perform(parent, key, rec, src, tool, exact, check_only=False):
    name = cat.job(key)
    folder = unlinked(parent / name)
    token = unlinked(parent / (name + ".request"))
    mapping, pins = check_map(src, rec, exact)
    ticket = {
        "name": name,
        "argv": invoke(key[-1]),
        "map": mapping,
        "pins": pins,
        "tool": tool,
        "expected": rec["portable"],
    }
    if not folder.exists():
        need(not check_only and not token.exists(), "missing requested job " + name)
        seal(token, cat.encode(ticket))
        folder.mkdir()
        seal(folder / "request.json", cat.encode(ticket))
        for file, ref in [("map.json", mapping), ("pins.pcf", pins)]:
            data = (src / file).read_bytes()
            need(cat.digest(data) == ref, "file changed before route")
            seal(folder / file, data)
        print("Extract", name, flush=True)
        proc = subprocess.run(
            ticket["argv"],
            cwd=folder,
            capture_output=True,
            timeout=1800,
            check=False,
            env={**os.environ, "LC_ALL": "C", "HOME": ".", "TMPDIR": "."},
        )
        seal(folder / "route.log", proc.stdout + proc.stderr)
        seal(folder / "exit", str(proc.returncode).encode() + b"\n")
        need(proc.returncode == 0, "route failed " + name)
    need(token.read_bytes() == cat.encode(ticket), "incomplete receipt " + name)
    answer, sdf = retrieve(folder, ticket, rec)
    if check_only:
        need(
            unlinked(folder / "result.json").read_bytes() == cat.encode(answer),
            "changed answer",
        )
    else:
        seal(folder / "result.json", cat.encode(answer))
    return answer, sdf


def public(root, groups, workers, exact, check, export):
    allrows = cat.original()
    engine = version() if not check else None
    root = unlinked(root)
    if not check:
        root.mkdir(parents=True, exist_ok=True)
    names = {}
    for (g, p, m, s), rec in allrows.items():
        if g not in groups:
            continue
        base = groups[g]
        src = base / p / m if g == "rtl" else base / (p + "-" + m)
        check_map(src, rec, exact)
        names[g, p, m, s] = src
    print("Inputs checked", len(names), cat.summary(allrows), engine, flush=True)

    def run(key):
        rec = allrows[key]
        tool = engine
        if check:
            tool = cat.decode((root / (cat.job(key) + ".request")).read_bytes())["tool"]
        try:
            return key, perform(root, key, rec, names[key], tool, exact, check)
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            print("HELD", cat.job(key), str(e), flush=True)
            return key, None

    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as exe:
        for key, pair in exe.map(run, sorted(names)):
            if pair is not None:
                results[key] = pair
    failures = sorted(cat.job(k) for k in set(names) - set(results))
    print(
        "Matched reports",
        len(results),
        "including identical raw bytes",
        sum(p[0]["original_bytes_equal"] for p in results.values()),
        "failures",
        len(failures),
    )
    need(not failures, "unmatched jobs " + ", ".join(failures[:10]))
    if export:
        need(
            check and exact and set(groups) == set(cat.TOTAL),
            "verify all original maps before export",
        )
        for group in cat.TOTAL:
            data = {
                cat.job(k): {**public_answer(row), "sdf": sdf.decode("ascii")}
                for k, (row, sdf) in results.items()
                if k[0] == group
            }
            raw = portable_archive(data)
            dest = HERE / (group + ".json.z")
            if not dest.exists():
                seal(dest, zlib.compress(raw, 9))
            need(cat.archive(dest) == data, "archive comparison")
            print(group, len(data), len(raw), cat.digest(raw))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("target", type=Path)
    for g in cat.TOTAL:
        p.add_argument("--" + g, type=Path)
    p.add_argument("--workers", type=int, choices=range(1, 9), default=1)
    p.add_argument(
        "--exact-maps",
        action="store_true",
        help="also require identical unnormalized input bytes",
    )
    p.add_argument(
        "--check",
        action="store_true",
        help="inspect existing reports without invoking EDA",
    )
    p.add_argument(
        "--export", action="store_true", help="archive the checked original runs once"
    )
    opts = p.parse_args()
    groups = {g: getattr(opts, g) for g in cat.TOTAL if getattr(opts, g)}
    if not groups:
        p.error("provide at least one source of maps")
    public(opts.target, groups, opts.workers, opts.exact_maps, opts.check, opts.export)
