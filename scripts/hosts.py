"""Replay both platform records and require exact within-platform replication."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile

from choice import dump
from report import audit, census, cmp, PLACEMENTS, summarize


MAC = Path("data")
LINUX = MAC / "linux-x64"
ARCHIVE = "https://github.com/nazeeh111/Silicon-Verdict/tree/3fa24598ab17f6bb095eb36064d1e5e6e438da77"


def check_inventory(build, manifest):
    """All outputs of the original Linux experiment are held to their hashes."""
    for key, expected in manifest["files"].items():
        rel = key.removeprefix("audit/")
        if rel == key or ".." in rel or rel.startswith("/"):
            raise ValueError("invalid reference path")
        src = build / rel
        if src.is_symlink() or sha256(src.read_bytes()).hexdigest() != expected:
            raise ValueError("Linux build differs at " + rel)


def record():
    manifest = json.loads((LINUX / "manifest.json").read_bytes())
    if len(manifest["files"]) != 15 or "48937604200" not in manifest["html_url"]:
        raise ValueError("incomplete pilot")
    mac = audit(MAC)
    base = Path("build/hosts/linux-x64")
    data = base / "screen/data"
    data.mkdir(parents=True, exist_ok=True)
    for name in ("features.csv", "selection.json", "settling.csv", "vectors.csv"):
        copyfile(MAC / name, data / name)
    for name in ("train.csv", "test.csv", "freeze.json"):
        copyfile(LINUX / name, data / name)
    for target in ("asic/summary.json", "fpga/silicon-verdict.bin", "fpga/summary.json", "fpga/route.json"):
        (base / target).parent.mkdir(exist_ok=True)
        copyfile(LINUX / target, base / target)
    (base / "verify").mkdir(exist_ok=True)
    copyfile(MAC / "verification.json", base / "verify/verification.json")
    linux = audit(data)
    scores = summarize(data, base / "report")
    check_inventory(base, manifest)
    mac_fpga = json.loads(Path("fpga/evidence/summary.json").read_bytes())
    lin_fpga = json.loads((LINUX / "fpga/summary.json").read_bytes())
    for name in ("verified_uart_frames", "source_sha256", "checks", "top", "board", "seed", "device"):
        if mac_fpga[name] != lin_fpga[name]:
            raise ValueError("board mismatch " + name)
    for name in ("launch.csv", "frames.jsonl"):
        if mac_fpga["artifact_sha256"][name] != lin_fpga["artifact_sha256"][name]:
            raise ValueError("UART evidence mismatch")
    for name, digest in lin_fpga["artifact_sha256"].items():
        if name in ("silicon-verdict.bin", "route.json") and sha256((LINUX / "fpga" / name).read_bytes()).hexdigest() != digest:
            raise ValueError("bad FPGA evidence")
    ignored = {"yosys", "netlist_sha256"}
    a, b = [json.loads(p.read_bytes()) for p in (MAC / "asic/map.json", LINUX / "asic/summary.json")]
    if {k: v for k, v in a.items() if k not in ignored} != {k: v for k, v in b.items() if k not in ignored}:
        raise ValueError("mapped chip mismatch")
    deltas = []
    for task, candidates in mac.items():
        for method, row in candidates.items():
            other = linux[task][method]
            for field in (*PLACEMENTS, "route_ps"):
                if row[field] != other[field]:
                    deltas.append(dict(task=task, method=method, field=field,
                                       macos_ps=row[field], linux_ps=other[field]))
    selection = json.loads((MAC / "selection.json").read_bytes())
    pairs = list(zip(census(mac, selection), census(linux, selection)))
    if len(pairs) != 168:
        raise ValueError("missing pairs")
    changes = []
    for a, b in pairs:
        pair = {k: a[k] for k in ("task", "a", "b")}
        if any(a[k] != b[k] for k in pair):
            raise ValueError("mismatched pair")
        if cmp(a["delta_route_ps"], 0) != cmp(b["delta_route_ps"], 0):
            changes.append(dict(pair, change="median_order"))
        if a["seed_stable"] != b["seed_stable"]:
            changes.append(dict(pair, change="stable_across_seeds",
                                macos=bool(a["seed_stable"]), linux=bool(b["seed_stable"])))
    return dict(schema="sv-host-contrast-1", evidence="fpga_route_estimate",
                linux_archive=ARCHIVE, first_linux_run=manifest["html_url"],
                seeds_per_design=3, designs=56, pairs=168, period_changes=deltas, pair_changes=changes,
                count_changed_medians=sum(d["field"] == "route_ps" for d in deltas),
                count_changed_seeds=sum(d["field"] != "route_ps" for d in deltas),
                uart_replies_equal=lin_fpga["verified_uart_frames"], linux=scores,
                fpga={k: {**v["estimates"], "image_sha256": v["artifact_sha256"]["silicon-verdict.bin"]}
                      for k, v in (("macos_arm64", mac_fpga), ("linux_x64", lin_fpga))})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--build", type=Path, help="require a fresh Linux build to reproduce all 15 hashes")
    parser.add_argument("--write", action="store_true", help="regenerate the derived cross-host table")
    args = parser.parse_args()
    Path("build").mkdir(exist_ok=True)
    if args.build:
        check_inventory(args.build, json.loads((LINUX / "manifest.json").read_bytes()))
    result = record()
    path = LINUX / "contrast.json"
    if args.write:
        path.write_bytes(dump(result))
    if path.read_bytes() != dump(result):
        raise SystemExit("host contrast differs")
    print(result["count_changed_seeds"], "changed seeds,", result["count_changed_medians"], "changed medians")
    print("Pair changes", result["pair_changes"])
