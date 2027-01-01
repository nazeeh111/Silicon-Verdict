"""Run or check the registered placement queues, preserving the original stops."""

import argparse
import concurrent.futures
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import catalog as cat
import extract
import freeze_queue as freeze
import lane
import prepare

need = cat.need
NAMES = {"select": "first", "audit": "rest"}


def maps(group, pair, rtl, stored):
    if group == "reserve":
        return {m: stored / (pair + "-" + m) for m in cat.FILTERS}
    return {m: rtl / pair / "maps" / m for m in cat.FILTERS}


def check_sources(record, rtl, stored):
    for group, pair in freeze.ordered():
        entry = record["plans"][group + "-" + pair]
        paths = maps(group, pair, rtl, stored)
        if group == "phase":
            need(
                prepare.confirm(rtl / pair / "maps") == record["phase"][pair],
                "prepared maps changed",
            )
        for name, p in paths.items():
            need(
                cat.digest(prepare.read(p / "map.json")) == entry["map"][name]
                and prepare.read(p / "pins.pcf") == cat.pins(),
                "stale job input",
            )
            need(
                not list(p.glob("seed-*"))
                and not list(p.glob("*.sdf"))
                and not (p / "timing.json").exists(),
                "prior placement",
            )


def checkpoint(part, tasks, record, save):
    label = NAMES[part]
    jobs = sum(v["summary"]["count"] for v in tasks.values())
    public = {
        "stage": part,
        "study": cat.digest(cat.encode(record)),
        "prior": cat.digest((HERE / "first.json").read_bytes())
        if part == "audit"
        else None,
        "jobs": jobs,
        "measurements": 0,
        "sha256": cat.digest(cat.encode(tasks)),
        "summaries": {k: v["summary"] for k, v in tasks.items()},
    }
    if save:
        doc = extract.portable_archive(tasks)
        path = HERE / (label + ".json.z")
        if not path.exists():
            prepare.seal(path, zlib.compress(doc, 9))
        need(cat.archive(path) == tasks, "stage changed")
        freeze.seal(cat.encode(public), HERE / (label + ".json"))
    if (HERE / (label + ".json")).is_file():
        need(
            cat.archive(HERE / (label + ".json.z")) == tasks
            and prepare.read(HERE / (label + ".json")) == cat.encode(public),
            "different staged result",
        )
    print(
        part,
        "verified",
        len(tasks),
        "menus,",
        jobs,
        "new reports",
        public["sha256"],
        flush=True,
    )
    return public


def perform(args):
    record = prepare.manifest(freeze.FROZEN)
    need(record["plans"] == freeze.tables(record), "settings mismatch")
    ident = cat.digest(cat.encode(record))
    need(args.expect == ident, "use the published SHA-256 of queue.json")
    need(prepare.read(freeze.FROZEN) == cat.encode(record), "noncanonical queue")
    base = prepare.no_links(args.directory)
    mode = args.stage
    tasks = [g + "-" + t for g, t in freeze.ordered()]
    if not args.check:
        need(not args.publish, "publication requires --check")
        check_sources(record, args.phase, args.reserve)
        base.mkdir(parents=True, exist_ok=True)
        prepare.seal(base / "study.json", cat.encode(record))
    need(prepare.read(base / "study.json") == cat.encode(record), "wrong job root")
    need(
        {q.name for q in base.iterdir()} <= {*tasks, "study.json"}, "unrecognized task"
    )
    if mode == "audit":
        need((HERE / "first.json").is_file(), "selection must be frozen")
        rows = {
            name: lane.execute(
                base / name, record["plans"][name], None, "select", read_only=True
            )
            for name in tasks
        }
        checkpoint("select", rows, record, False)
    elif args.publish:
        need(
            not list(base.rglob("audit")) and not list(base.rglob("audit*.json")),
            "cannot register after audit",
        )

    def submit(key):
        group, sep, pair = key.partition("-")
        need(sep and group in {"phase", "reserve"}, "group")
        sources = None if args.check else maps(group, pair, args.phase, args.reserve)
        return lane.execute(
            base / key, record["plans"][key], sources, mode, read_only=args.check
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        items = dict(zip(tasks, pool.map(submit, tasks), strict=True))
    need(all(items.values()), "interrupted prefix")
    expected = sum(d["summary"]["count"] for d in items.values())
    if mode == "audit":
        expected += prepare.manifest(HERE / "first.json")["jobs"]
        need(expected == 120, "incomplete table")
    if mode == "audit" or not list(base.rglob("audit")):
        need(
            len(list(base.rglob("timing.json")))
            == len(list(base.rglob("route.sdf")))
            == expected,
            "additional jobs",
        )
    checkpoint(mode, items, record, args.publish)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("stage", choices=("select", "audit"))
    p.add_argument("directory", type=Path)
    p.add_argument("--phase", type=Path)
    p.add_argument("--reserve", type=Path)
    p.add_argument("--expect", required=True)
    p.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    p.add_argument("--check", action="store_true")
    p.add_argument(
        "--publish",
        action="store_true",
        help="seal verified local releases only. No network activity",
    )
    options = p.parse_args()
    if not options.check and not (options.phase and options.reserve):
        p.error("give both --phase and --reserve")
    perform(options)
