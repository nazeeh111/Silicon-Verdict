"""Independent receipt reader. Reads only the stages requested, never launches EDA."""

import argparse
import csv
import hashlib
import io
import itertools
import json
import re
import sys
import zlib
from fractions import Fraction as Q
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import read_schedule

FROZEN = "34b73dcc756463a500886543658da5cedb8bf414"
CONFIG = "541bf0f9f4fa4e749efa1e398b07bf18959e55cefde814be47538381cf789825"
# Check the portable bytes against the separately published stage records.
DIGEST = {
    "choices.json.z": "bb937c22bd4e4a1af5a432c671d9404882535a0721ac4d54cb0d5349f9c99e8b",
    "audit.json.z": "aa0bbd48fb2726bd1608f6afff9eec074db8da73d64345e2bd4271c06f39c569",
}
NAMED = {
    "clamp": ["Extended", "Signs", "Biased"],
    "complex": ["Four", "Sums", "Mix"],
    "mask": ["Loop", "Tree", "Packed"],
}


def require(v, what):
    if not v:
        raise ValueError("check failed for " + what)


def seq(data):
    return (json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + "\n").encode(
        "ascii"
    )


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def verify_hash(x):
    require(type(x) is str and re.fullmatch(r"[0-9a-f]{64}", x), "digest")


def load(raw):
    return json.loads(raw, object_pairs_hook=read_schedule.unique)


def equal(a, b):
    require(seq(a) == seq(b), "receipt")


def public_file(name):
    data = (HERE / name).read_bytes()
    if name in DIGEST:
        require(sha(data) == DIGEST[name], "changed public reports")
    if name.endswith(".z"):
        reader = zlib.decompressobj()
        data = reader.decompress(data, 64 * 1024 * 1024)
        require(reader.eof and not reader.unused_data, "zlib")
    return load(data)


def period(report):
    raw = report["text"]
    require(sha(raw.encode("ascii")) == report["sha256"], "portable report digest")
    verify_hash(report["raw_sha256"])
    doc = json.loads(raw, parse_float=Q, object_pairs_hook=read_schedule.unique)
    (clock,) = doc["fmax"]
    freq = doc["fmax"][clock]
    require(
        freq["constraint"] == 12
        and type(freq["achieved"]) in (int, Q)
        and freq["achieved"] > 0,
        "frequency",
    )
    p = Q(1000000) / freq["achieved"]
    (route,) = [
        x["path"]
        for x in doc["critical_paths"]
        if x["from"] == x["to"] == "posedge " + clock
    ]
    require(
        route[0]["type"] == "clk-to-q" and route[-1]["type"] == "setup",
        "sequenced endpoints",
    )
    require(
        all(type(x["delay"]) in (int, Q) and x["delay"] >= 0 for x in route),
        "path delay",
    )
    require(abs(sum(x["delay"] for x in route) * 1000 - p) < 1, "path total")
    equal(
        [report["period"], report["start"], report["end"]],
        [str(p), route[0]["from"]["cell"], route[-1]["to"]["cell"]],
    )
    return p


def bounds(data, n):
    # Hindsight at a partial table. Each rival needing a new value can
    # be forced to lose by a single arbitrarily large entry.
    low = {m: max(line.values(), default=0) for m, line in data.items()}
    done = [m for m in data if len(data[m]) == n]
    incumbent = min(done, key=low.get, default=None)
    live = [m for m in data if not incumbent or low[m] < low[incumbent]]
    need = sum(n - len(data[m]) for m in live)
    possible = []
    for name, floor in low.items():
        prices = n - len(data[name])
        others = [m for m, v in low.items() if m != name and (v == 0 or v < floor)]
        if not set(others).intersection(done):
            possible.append(prices + len(others))
    return (
        min(possible),
        need,
        (None if not live else min(live, key=low.get)),
        incumbent,
    )


def safe(data, candidate, n):
    return len(data[candidate]) == n and all(
        line and max(line.values()) >= max(data[candidate].values())
        for m, line in data.items()
        if m != candidate
    )


def cut(data, choice, n):
    require(safe(data, choice, n), "unsupported choice")
    small = {
        m: (v.copy() if m == choice else {max(v, key=v.get): max(v.values())})
        for m, v in data.items()
    }
    require(safe(small, choice, n), "incomplete certificate")
    ids = []
    for m, line in small.items():
        for s in list(line):
            ids.append([m, s])
            v = line.pop(s)
            require(not safe(small, choice, n), "nonpivotal retained job")
            line[s] = v
    return ids


def examine(frozen, selection, extras=None):
    plan = frozen["plan"]
    ids = plan["order"]
    seeds = plan["seeds"]
    require(
        plan["format"] == "sv-rtl-study-1"
        and plan["reference"] == ids[0]
        and type(ids) is list
        and all(
            type(k) is str
            and re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,38}", k)
            and k.lower() not in {"select", "audit", "trail"}
            for k in ids
        )
        and 2 <= len(ids) == len({k.lower() for k in ids}) <= 32
        and type(seeds) is list
        and all(type(s) is int and 0 < s < 2**31 for s in seeds)
        and 1 <= len(seeds) == len(set(seeds)) <= 64
        and set(ids) == set(frozen["designs"]) == set(plan["sources"]),
        "layout list",
    )
    require(
        all(type(plan[k]) is int for k in ("limit_ppm", "threads", "clock_mhz"))
        and plan["limit_ppm"] == 0
        and plan["threads"] == 1
        and plan["clock_mhz"] == 12
        and plan["device"] == "iCE40 UP5K SG48",
        "settings",
    )
    verify_hash(plan["pins_sha256"])
    for label in ids:
        verify_hash(plan["sources"][label])
        verify_hash(frozen["designs"][label]["map_sha256"])
    given = sha(seq(frozen))
    data = {k: {} for k in ids}
    previous = given
    out = {}
    partial = None
    for stage, packet in [("select", selection), ("audit", extras)]:
        if packet is None:
            break
        work = packet["reports"]
        proof = packet["declaration"]
        unused = [(m, s) for m in ids for s in seeds if s not in data[m]]
        if stage == "audit":
            require(len(work) == len(unused), "audit length")
            previous = sha(seq(selection["declaration"]))
        events = []
        for ix, step in enumerate(work):
            lo, hi, name, _ = bounds(data, len(seeds))
            if stage == "audit":
                name, seed = unused[ix]
            else:
                require(name is not None, "late selection")
                seed = next(t for t in seeds if t not in data[name])
            answer = step["answer"]
            graph = frozen["designs"][name]["map_sha256"]
            verify_hash(step["tool_log_sha256"])
            equal(
                step["request"],
                {
                    "argv": [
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
                    ],
                    "design": name,
                    "freeze_sha256": given,
                    "index": ix + 1,
                    "map_sha256": graph,
                    "pin_sha256": plan["pins_sha256"],
                    "prior_sha256": previous,
                    "seed": seed,
                    "stage": stage,
                },
            )
            equal(
                [answer["design"], answer["seed"], answer["map_sha256"]],
                [name, seed, graph],
            )
            cost = period(answer)
            data[name][seed] = cost
            previous = sha(seq(step))
            events.append(
                {
                    "before_low": lo if stage == "select" else None,
                    "before_high": hi if stage == "select" else None,
                    "design": name,
                    "seed": seed,
                    "period": str(cost),
                    "receipt_sha256": previous,
                }
            )
        lo, hi, name, incumbent = bounds(data, len(seeds))
        require(not lo and not hi and not name and incumbent is not None, "early stop")
        csvdata = io.StringIO()
        writer = csv.writer(csvdata, lineterminator="\n")
        writer.writerow(["design", "job", "effort", "period"])
        for m, s in itertools.product(ids, seeds):
            writer.writerow([m, f"s{s}", 1, data[m].get(s, "")])
        menu = csvdata.getvalue()
        read_schedule.check(menu, 0, proof["decision"])
        require(proof["decision"]["choice"] == incumbent, "wrong minimum")
        expect = {
            "stage": stage,
            "events": events,
            "decision": proof["decision"],
            "freeze_sha256": given,
            "last_sha256": previous,
            "extra_jobs": len(events),
            "all_jobs": sum(map(len, data.values())),
            "measurements": 0,
        }
        if stage == "select":
            partial = {k: v.copy() for k, v in data.items()}
            chosen = incumbent
            ids_needed = cut(data, chosen, len(seeds))
            margin = min(max(v.values()) for m, v in data.items() if m != chosen) - max(
                data[chosen].values()
            )
            out = {
                "chosen": chosen,
                "cost_ps": str(max(data[chosen].values())),
                "first_stage": len(events),
                "deferred": len(seeds) * len(data) - len(events),
                "minimal_witness": ids_needed,
                "excess_jobs": len(events) - len(ids_needed),
                "first_margin_ps": str(margin),
                "strict": margin > 0,
            }
        else:
            require(all(len(v) == len(seeds) for v in data.values()), "complete panel")
            require(safe(data, chosen, len(seeds)), "selected row loses")
            expect.update(
                original_choice=chosen,
                select_sha256=sha(seq(selection["declaration"])),
                excess="0",
            )
            out["winners"] = [
                m
                for m, v in data.items()
                if max(v.values()) == max(data[chosen].values())
            ]
        equal(expect, proof)
    require(partial is not None, "missing selection")
    return out, data


def local(folder, stage):
    folder = Path(folder)
    declaration = load((folder / (stage + ".json")).read_bytes())
    require(
        (folder / (stage + ".csv")).read_text() == declaration["decision"]["menu"],
        "exported table",
    )
    root = folder / stage
    children = sorted(root.iterdir()) if root.is_dir() else []
    require(
        [p.name for p in children]
        == [f"{i:04}" for i in range(1, len(declaration["events"]) + 1)],
        "job coverage",
    )
    trail = folder / "trail"
    require(
        trail.is_dir()
        and not trail.is_symlink()
        and root.is_dir()
        and not root.is_symlink(),
        "stage directories",
    )
    require(
        sorted(p.name for p in trail.glob(stage + "-*.json"))
        == [f"{stage}-{p.name}.json" for p in children],
        "request inventory",
    )
    packets = []
    for path in children:
        require(path.is_dir() and not path.is_symlink(), "job directory")
        require(
            b"Program finished normally" in (path / "tool.log").read_bytes(),
            "incomplete route",
        )
        obj = load((path / "answer.json").read_bytes())
        req = obj["request"]
        equal(req, load((folder / "trail" / f"{stage}-{path.name}.json").read_bytes()))
        equal(req, load((path / "request.json").read_bytes()))
        for filename, digest in [
            ("timing.json", obj["answer"]["raw_sha256"]),
            ("tool.log", obj["tool_log_sha256"]),
            ("map.json", req["map_sha256"]),
            ("pins.pcf", req["pin_sha256"]),
        ]:
            require(
                sha((path / filename).read_bytes()) == digest, "altered " + filename
            )
        raw = (path / "timing.json").read_text("ascii")
        expected = re.sub(
            r'(?<=["|])/(?:[^"|:\n]*/)?share/yosys/ice40/', "YOSYS/ice40/", raw
        )
        require(expected == obj["answer"]["text"], "unmatched portable timing data")
        packets.append(obj)
    return {"declaration": declaration, "reports": packets}


def public(audit=False):
    frozen = public_file("frozen.json")
    require(sha(seq(frozen)) == CONFIG, "frozen designs")
    first = public_file("choices.json.z")
    later = public_file("audit.json.z") if audit else None
    require(
        set(first) == set(frozen["freeze"]) == set(NAMED)
        and (not audit or set(later) == set(NAMED)),
        "families",
    )
    summaries = {}
    values = {}
    for name, order in NAMED.items():
        base = frozen["freeze"][name]
        equal(base["plan"]["order"], order)
        equal(base["plan"]["seeds"], [17, 53, 97])
        summary, matrix = examine(base, first[name], later[name] if audit else None)
        summaries[name] = summary
        values[name] = matrix
    return summaries, values


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument(
        "folder",
        nargs="?",
        type=Path,
        help="a local run, or omit to replay the published study",
    )
    cli.add_argument("--audit", action="store_true")
    cli.add_argument(
        "--expect",
        metavar="SHA256",
        help="require an independently retained local freeze digest",
    )
    opt = cli.parse_args()
    try:
        if opt.folder:
            root = opt.folder
            baseline = (root / "freeze.json").read_bytes()
            prep = load(baseline)
            require(seq(prep) == baseline, "noncanonical freeze")
            require(
                opt.expect is None or sha(baseline) == opt.expect, "different freeze"
            )
            equal(prep["plan"], load((root / "request.json").read_bytes()))
            for m in prep["plan"]["order"]:
                require(re.fullmatch("[a-zA-Z][a-zA-Z0-9_-]{0,38}", m), "label")
                require(
                    sha((root / m / "source.sv").read_bytes())
                    == prep["plan"]["sources"][m],
                    "source digest",
                )
                require(
                    sha((root / m / "map.json").read_bytes())
                    == prep["designs"][m]["map_sha256"],
                    "map digest",
                )
            results = {
                "local": examine(
                    prep,
                    local(root, "select"),
                    local(root, "audit") if opt.audit else None,
                )[0]
            }
        else:
            require(opt.expect is None, "a local directory is required for --expect")
            results, _ = public(opt.audit)
        for case, rec in results.items():
            print(
                "VERIFIED",
                case,
                rec["chosen"],
                "first",
                rec["first_stage"],
                "deferred",
                rec["deferred"],
                "above floor",
                rec["excess_jobs"],
                "strict",
                rec["strict"],
                "minimum subset",
                len(rec["minimal_witness"]),
            )
        print(
            "Conditional on records and verified source equivalence. Hardware evidence absent."
        )
    except (
        KeyError,
        ValueError,
        OSError,
        TypeError,
        ArithmeticError,
        UnicodeError,
        IndexError,
        StopIteration,
        zlib.error,
        RecursionError,
    ):
        sys.exit("REJECTED. Check the recorded choices, job reports and settings.")
