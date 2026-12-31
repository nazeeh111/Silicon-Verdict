"""Compare equivalent combinational designs on an iCE40 timing model.

Supply trusted Verilog files in declaration order. The first is the reference.
No bitstream, programmer, network access or hardware action is involved.
"""

import argparse
import re
import subprocess
import sys
from fractions import Fraction as Q
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

import prepare
import read_schedule
import schedule
import verify

need = prepare.need
seal = prepare.seal
encode = prepare.encode
sha = prepare.sha
read = prepare.read
load = prepare.manifest
STAGES = ("select", "audit")
READY = "freeze.json"


def normalized(raw):
    clean = re.sub(
        rb'(?<=["|])/(?:[^"|:\n]*/)?share/yosys/ice40/', b"YOSYS/ice40/", raw
    )
    need(
        verify.period(raw.decode("ascii")) == verify.period(clean.decode("ascii")),
        "nonportable timing field",
    )
    return clean


def observation(raw, digest, name, seed):
    clean = normalized(raw)
    text = clean.decode("ascii")
    period, launch, capture = verify.period(text)
    # Keep the original MHz decimal, not a float rounded from the period.
    return {
        "design": name,
        "seed": seed,
        "raw_sha256": sha(raw),
        "sha256": sha(clean),
        "period": str(period),
        "start": launch,
        "end": capture,
        "map_sha256": digest,
        "text": text,
    }


def invocation(seed):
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
    ]


def ticket(doc, stage, index, name, seed, previous):
    return {
        "stage": stage,
        "index": index,
        "design": name,
        "seed": seed,
        "freeze_sha256": sha(encode(doc)),
        "prior_sha256": previous,
        "map_sha256": doc["designs"][name]["map_sha256"],
        "pin_sha256": doc["plan"]["pins_sha256"],
        "argv": invocation(seed),
    }


def collect(directory, request):
    verify.same(load(directory / "request.json"), request)
    need(
        b"Program finished normally" in read(directory / "tool.log"),
        "unconfirmed route attempt. Preserve this work folder.",
    )
    need(
        sha(read(directory / "map.json")) == request["map_sha256"],
        "job mapping changed",
    )
    need(
        sha(read(directory / "pins.pcf")) == request["pin_sha256"],
        "pin assignments changed",
    )
    row = observation(
        read(directory / "timing.json"),
        request["map_sha256"],
        request["design"],
        request["seed"],
    )
    return {
        "request": request,
        "answer": row,
        "tool_log_sha256": sha(read(directory / "tool.log")),
    }


def perform(base, request):
    stage = request["stage"]
    index = request["index"]
    directory = base / stage / f"{index:04}"
    token = base / "trail" / f"{stage}-{index:04}.json"
    existing = prepare.no_links(directory).exists()
    if existing:
        # A write after a successful tool exit may have been interrupted.
        # Reconstruct the answer from its original log. Never reissue a job.
        need(
            (directory / "request.json").exists(),
            "partial job folder. Inspect the original run.",
        )
    else:
        need(not token.exists(), "a requested job folder disappeared. Do not rerun it.")
        seal(token, encode(request))
        directory.mkdir()
        seal(directory / "request.json", encode(request))
        source = base / request["design"]
        for file, key in [("map.json", "map_sha256"), ("pins.pcf", "pin_sha256")]:
            buf = read(source / file)
            need(sha(buf) == request[key], "frozen source changed before routing")
            seal(directory / file, buf)
        print(
            "Running",
            stage,
            index,
            request["design"],
            "seed",
            request["seed"],
            flush=True,
        )
        prepare.run(directory, request["argv"], "tool.log", 1800)
    packet = collect(directory, request)
    seal(directory / "answer.json", encode(packet))
    if not existing:
        print("Reported period in ps", packet["answer"]["period"], flush=True)
    return packet


def inventory(path):
    prepare.no_links(path)
    if not path.exists():
        return []
    need(path.is_dir(), "wrong job storage")
    children = sorted(path.iterdir())
    need(
        all(
            d.name == f"{i:04}" and d.is_dir() and not d.is_symlink()
            for i, d in enumerate(children, 1)
        ),
        "missing, substituted or extra job folder",
    )
    return children


def choose_order(table):
    result = schedule.frontier(table, 0)
    read_schedule.check(result["menu"], 0, result)
    return result


def empty(doc):
    cfg = doc["plan"]
    return {m: {"s" + str(s): (1, None) for s in cfg["seeds"]} for m in cfg["order"]}


def execute(folder, stage, steps=None, *, check_only=False, inspect_prefix=False):
    need(stage in STAGES, "stage")
    need(not inspect_prefix or check_only, "inspection must be read-only")
    need(steps is None or type(steps) is int and steps >= 0, "invalid step count")
    doc = prepare.confirm(folder)
    verify.same(load(folder / "request.json"), doc["plan"])
    need(read(folder / READY) == encode(doc), "noncanonical freeze")
    table = empty(doc)
    prefix = sha(encode(doc))
    out = folder / (stage + ".json")
    finished = prepare.no_links(out).is_file()
    csv_file = prepare.no_links(folder / (stage + ".csv"))
    if finished:
        check_only = True
    if not check_only:
        versions, _ = prepare.tools()
        verify.same(versions, doc["plan"]["tools"])
    before = []
    if stage == "audit":
        need((folder / "select.json").is_file(), "no fixed choice. Finish select first")
        first = execute(folder, "select", check_only=True)
        need(first is not None and first["decision"]["choice"] is not None, "no choice")
        prefix = sha(encode(first))
        table = schedule.parse(first["decision"]["menu"])
        before = first["events"]
        remaining = [
            [n, k]
            for n, line in table.items()
            for k, (_, v) in line.items()
            if v is None
        ]
    elif not finished:
        need(
            not any(
                prepare.no_links(folder / k).exists()
                for k in ("audit", "audit.json", "audit.csv")
            )
            and not list(prepare.no_links(folder / "trail").glob("audit-*.json")),
            "premature audit",
        )
    plan = folder / stage
    children = inventory(plan)
    trail = prepare.no_links(folder / "trail")
    if not trail.exists():
        need(
            not children and not finished and not csv_file.exists(), "missing job trail"
        )
        if not check_only:
            trail.mkdir()
    else:
        need(trail.is_dir(), "invalid job trail")
    tickets = sorted(trail.glob(stage + "-*.json"))
    need(
        [p.name for p in tickets]
        == [f"{stage}-{idx:04}.json" for idx in range(1, len(children) + 1)],
        "lost request or job. Check the original run.",
    )
    prior = load(out) if finished else None
    if finished:
        need(
            len(prior["events"]) == len(children),
            "completed evidence is missing. No reruns",
        )
    if check_only:
        need(finished or inspect_prefix, "stage has not been sealed")
    elif not plan.exists():
        plan.mkdir()
    events = []
    added = 0
    while True:
        record = choose_order(table)
        n = len(events)
        step = (
            record["next"]
            if stage == "select"
            else (remaining[n] if n < len(remaining) else None)
        )
        if not step:
            break
        name, key = step
        seed = int(key[1:])
        entry = ticket(doc, stage, n + 1, name, seed, prefix)
        if n < len(children):
            need(read(tickets[n]) == encode(entry), "request trail mismatch")
            box = children[n]
            if finished or check_only or n + 1 < len(children):
                need((box / "answer.json").is_file(), "missing intermediate receipt")
                part = collect(box, entry)
                need(encode(part) == read(box / "answer.json"), "report digest changed")
            else:
                part = perform(folder, entry)
        else:
            need(not csv_file.exists(), "incomplete evidence behind exported table")
            if inspect_prefix and not finished:
                print(f"{stage} unsealed. Verified {n} jobs. Next {name} seed {seed}.")
                return None
            need(not (finished or check_only), "incomplete sealed history")
            if added == steps:
                print(f"PAUSED. {n} {stage} jobs recorded. Next {name} seed {seed}.")
                return None
            part = perform(folder, entry)
            added += 1
        reward = Q(part["answer"]["period"])
        need(table[name][key] == (1, None), "repeated job")
        table[name][key] = (1, reward)
        packet_sha = sha(encode(part))
        events.append(
            {
                "design": name,
                "seed": seed,
                "period": str(reward),
                "receipt_sha256": packet_sha,
                "before_low": record["best_case_effort"] if stage == "select" else None,
                "before_high": record["worst_case_effort"]
                if stage == "select"
                else None,
            }
        )
        prefix = packet_sha
    need(len(inventory(plan)) == len(events), "evidence after stopping point")
    answer = {
        "stage": stage,
        "events": events,
        "decision": record,
        "freeze_sha256": sha(encode(doc)),
        "last_sha256": prefix,
        "extra_jobs": len(events),
        "all_jobs": len(before) + len(events),
        "measurements": 0,
    }
    if stage == "audit":
        selected = first["decision"]["choice"]
        frozen_best = Q(record["lower"][selected])
        optimum = min(map(Q, record["lower"].values()))
        need(
            frozen_best == optimum
            and all(v is not None for row in table.values() for w, v in row.values()),
            "decision disagrees with completed panel",
        )
        answer["original_choice"] = selected
        answer["select_sha256"] = sha(encode(first))
        answer["excess"] = str(frozen_best / optimum - 1)
    if inspect_prefix and not finished:
        if csv_file.exists():
            need(read(csv_file) == record["menu"].encode("ascii"), "changed table")
        print(
            f"{stage} unsealed. Verified {len(events)} jobs. Reissue {stage} to seal."
        )
        return None
    # The JSON seal is the final write. Do not complete a damaged earlier stage.
    for name, raw in [
        (stage + ".csv", record["menu"].encode("ascii")),
        (stage + ".json", encode(answer)),
    ]:
        path = folder / name
        if check_only or finished:
            need(read(path) == raw, "stored result changed")
        else:
            seal(path, raw)
    if not check_only or finished:
        print(
            stage.upper(),
            "verified",
            answer["extra_jobs"],
            "jobs. Choose",
            answer.get("original_choice", record["choice"]),
            "at zero excess for the specified seeds.",
        )
        print("Proof", out, "SHA-256", sha(encode(answer)))
    return answer


def status(folder):
    doc = prepare.confirm(folder)
    print("Verified frozen inputs", sha(encode(doc)))
    for stage in STAGES:
        if execute(folder, stage, check_only=True, inspect_prefix=True) is None:
            return


def parser():
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = cli.add_subparsers(dest="op", required=True)
    for name in ("solve", "prepare", "select", "audit", "check"):
        cmd = sub.add_parser(name, allow_abbrev=False)
        cmd.add_argument("directory", type=Path)
        if name in ("check", "select", "audit"):
            cmd.add_argument(
                "--expect",
                metavar="SHA256",
                help="require this exact freeze before any work",
            )
        if name in ("prepare", "solve"):
            cmd.add_argument(
                "sources",
                type=Path,
                nargs="+",
                help="trusted .v or .sv files, reference first",
            )
            cmd.add_argument("--top", default="top")
            cmd.add_argument(
                "--seeds", default="17,53,97", help="comma-separated positive integers"
            )
        if name in ("solve", "select", "audit"):
            cmd.add_argument(
                "--steps", type=int, help="maximum extra jobs in this call"
            )
    return cli


def main():
    opts = parser().parse_args()
    folder = opts.directory.absolute()
    try:
        prepare.no_links(folder)
        if getattr(opts, "expect", None) is not None:
            need(
                sha(read(folder / READY)) == opts.expect,
                "freeze differs from retained digest",
            )
        if hasattr(opts, "steps"):
            need(opts.steps is None or opts.steps >= 0, "use nonnegative steps")
        if opts.op in ("prepare", "solve"):
            tokens = opts.seeds.split(",")
            need(
                all(re.fullmatch("[1-9][0-9]{0,9}", s) for s in tokens), "invalid seeds"
            )
            prepare.prepare(folder, opts.sources, opts.top, list(map(int, tokens)))
        if opts.op in ("solve", "select", "audit"):
            outcome = execute(
                folder, "audit" if opts.op == "audit" else "select", opts.steps
            )
            if outcome is None:
                return 2
        if opts.op == "check":
            status(folder)
        return 0
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        UnicodeError,
        ArithmeticError,
        subprocess.SubprocessError,
        StopIteration,
        RecursionError,
    ) as error:
        print("ABSTAIN.", str(error) or type(error).__name__, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
