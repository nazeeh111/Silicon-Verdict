"""One placement per request. Reconstruct the prefix before doing any work."""

import os
import subprocess
import sys
from fractions import Fraction as Q
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import catalog as cat
import decision
import extract
import order
import packed
import prepare
import sdf
import verify

need = cat.need
raw = prepare.read
seal = prepare.seal
encode = cat.encode
digest = cat.digest
no_links = prepare.no_links


def policy(header):
    opt = decision.Policy(**{k: Q(v) for k, v in header["policy"].items()})
    need(opt.fields() == header["policy"], "policy")
    need(
        set(header["map"]) == set(header["order"])
        and header["pins"] == digest(cat.pins())
        and header["threads"] == 1
        and header["clock_mhz"] == 12
        and header["device"] == "iCE40 UP5K SG48"
        and header["command"] == "nextpnr-ice40",
        "tool settings",
    )
    need(all(type(s) is int and 0 < s < 2**31 for s in header["seeds"]), "seed")
    return opt


def put(plan, table, item):
    m = item["request"]["design"]
    s = str(item["request"]["seed"])
    need(
        not table[m][s] and item["request"]["map"] == plan["map"][m],
        "duplicate or wrong map",
    )
    table[m][s] = item["lines"]


def history(plan, first):
    table = order.declared(plan["order"], plan["seeds"])
    if first:
        for row in first["jobs"]:
            put(plan, table, row)
    return table


def ticket(plan, phase, i, pair, prior):
    m, s = pair
    return {
        "phase": phase,
        "index": i,
        "design": m,
        "seed": int(s),
        "map": plan["map"][m],
        "pins": plan["pins"],
        "previous": prior,
        "plan": digest(encode(plan)),
        "argv": [*extract.invoke(int(s)), "--write", "placed.json"],
    }


def collect(folder, req):
    need(raw(folder / "request.json") == encode(req), "request")
    need(
        raw(folder / "exit") == b"0\n"
        and b"Program finished normally" in raw(folder / "route.log"),
        "unconfirmed attempt",
    )
    names = [
        "map.json",
        "pins.pcf",
        "timing.json",
        "placed.json",
        "route.sdf",
        "route.log",
    ]
    contents = {p: raw(folder / p) for p in names}
    hashes = {p: digest(v) for p, v in contents.items()}
    need(
        hashes["map.json"] == req["map"] and hashes["pins.pcf"] == req["pins"],
        "job drift",
    )
    model = packed.compact(contents["placed.json"])
    timing = extract.portable(contents["timing.json"]).decode("ascii")
    time, _, _ = verify.period(timing)
    graph = contents["route.sdf"].decode("ascii")
    main, segments = sdf.analyze(graph, timing, model)
    result = {
        "request": req,
        "hashes": hashes,
        "cells": model,
        "sdf": graph,
        "timing": timing,
        "period": str(time),
        "nominal": list(main),
        "lines": [list(v) for v in segments],
    }
    return result


def perform(base, target, token, req):
    need(not target.exists() and not token.exists(), "no repeated request")
    source = no_links(base[req["design"]])
    files = {"map.json": raw(source / "map.json"), "pins.pcf": raw(source / "pins.pcf")}
    need(
        digest(files["map.json"]) == req["map"]
        and digest(files["pins.pcf"]) == req["pins"],
        "input changed",
    )
    payload = encode(req)
    seal(token, payload)
    target.mkdir()
    seal(target / "request.json", payload)
    for k, v in files.items():
        seal(target / k, v)
    print("Request", req["phase"], req["index"], req["design"], req["seed"], flush=True)
    try:
        run = subprocess.run(
            req["argv"],
            cwd=target,
            check=False,
            capture_output=True,
            timeout=1800,
            env={**os.environ, "LC_ALL": "C", "HOME": ".", "TMPDIR": "."},
        )
    except subprocess.TimeoutExpired as error:
        seal(
            target / "route.log",
            (error.stdout or b"") + (error.stderr or b"") + b"\nTIMEOUT\n",
        )
        raise
    seal(target / "route.log", run.stdout + run.stderr)
    seal(target / "exit", f"{run.returncode}\n".encode())
    need(run.returncode == 0, "route failed. Keep the failed job")
    answer = collect(target, req)
    seal(target / "receipt", digest(encode(answer)).encode("ascii"))
    print(
        "Observed",
        sum(answer["nominal"]),
        "ps,",
        len(answer["lines"]),
        "segments",
        flush=True,
    )
    return answer


def inventory(root, part, completed):
    folder = no_links(root / part)
    trail = no_links(root / "trail")
    boxes = sorted(folder.iterdir()) if folder.exists() else []
    names = [f"{j:04}" for j in range(1, len(boxes) + 1)]
    need(
        [x.name for x in boxes] == names and all(no_links(p).is_dir() for p in boxes),
        "broken job sequence",
    )
    need(
        [p.name for p in sorted(trail.glob(part + "-*.json"))]
        == [part + "-" + n + ".json" for n in names],
        "lost receipt or request",
    )
    if completed:
        doc = prepare.manifest(root / (part + ".json"))
        need(doc["count"] == len(boxes), "missing sealed job")
    return boxes


def check_conclusion(initial, later):
    need(later["status"] != "continue", "audit not terminal")
    if initial["status"] == "impossible":
        need(later["status"] == "impossible", "change of verdict")
    else:
        current = next(
            row for row in later["bounds"]["rows"] if row["design"] == initial["choice"]
        )
        need(
            current["state"] == "bounded"
            and Q(current["excess"]) <= Q(initial["policy"]["excess"]),
            "initial winner loses",
        )


def walk(root, plan, sources, part, steps=None, *, read_only=False, first=None):
    """Return a sealed stage, or None on a verified pause. No jobs are retried."""
    need(
        part in ("select", "audit") and (part == "audit") == bool(first),
        "ordered stages",
    )
    need(steps is None or type(steps) is int and steps >= 0, "job allowance")
    opt = policy(plan)
    no_links(root)
    output = no_links(root / (part + ".json"))
    sealed = output.is_file()
    if part == "select" and not sealed:
        need(
            not any(no_links(root / n).exists() for n in ("audit", "audit.json"))
            and not list(no_links(root / "trail").glob("audit-*")),
            "audit before selection",
        )
    past = inventory(root, part, sealed)
    if read_only or sealed:
        need(raw(root / "plan.json") == encode(plan), "plan drift")
    else:
        need(
            not root.exists() or (root / "plan.json").is_file(),
            "preserve partial job root",
        )
        root.mkdir(parents=True, exist_ok=True)
        seal(root / "plan.json", encode(plan))
        (root / "trail").mkdir(exist_ok=True)
        (root / part).mkdir(exist_ok=True)
    folders = root / part
    table = history(plan, first)
    follow = (
        [[m, s] for m, row in table.items() for s, terms in row.items() if not terms]
        if first
        else []
    )
    previous = digest(encode(first["summary"] if first else plan))
    jobs = []
    trace = []
    used = 0
    while True:
        state = decision.stage(table, opt)
        i = len(jobs)
        if first:
            step = follow[i] if i < len(follow) else None
        else:
            step = state["next"]
        if not step:
            break
        req = ticket(plan, part, i + 1, step, previous)
        token = no_links(root / "trail" / f"{part}-{i + 1:04}.json")
        if i < len(past):
            need(raw(token) == encode(req), "wrong or substituted ticket")
            job = collect(past[i], req)
            need(
                raw(past[i] / "receipt") == digest(encode(job)).encode("ascii"),
                "missing or changed receipt",
            )
        else:
            need(not sealed, "unexpected end of history")
            if read_only or steps == used:
                print("Verified open", part, "prefix", i, "next", *step, flush=True)
                return None
            if not used:
                need(extract.version() == plan["version"], "routing tool changed")
            job = perform(sources, folders / f"{i + 1:04}", token, req)
            used += 1
        put(plan, table, job)
        jobs.append(job)
        previous = digest(encode(job))
        trace.append(
            {
                "query": step,
                "reason": state.get("reason") if not first else "complement",
                "allowed_before": state["eligible"],
                "sha256": previous,
            }
        )
    need(len(inventory(root, part, sealed)) == len(jobs), "job after stop")
    if first:
        need(all(all(row.values()) for row in table.values()), "incomplete audit")
        check_conclusion(first["summary"]["outcome"], state)
    summary = {
        "plan": digest(encode(plan)),
        "phase": part,
        "count": len(jobs),
        "trace": trace,
        "outcome": state,
        "last": previous,
        "first": digest(encode(first["summary"])) if first else None,
    }
    if sealed:
        need(raw(output) == encode(summary), "inconsistent stage seal")
    elif read_only:
        print("All jobs checked. Stage is unsealed. Reissue", part)
        return None
    else:
        seal(output, encode(summary))
    print(
        "Checked",
        part,
        plan["task"],
        len(jobs),
        state["status"],
        state["choice"],
        digest(encode(summary)),
        flush=True,
    )
    return {"summary": summary, "jobs": jobs}


def execute(root, plan, source, part, steps=None, read_only=False):
    if part == "audit":
        need((root / "select.json").is_file(), "seal selection first")
        first = walk(root, plan, source, "select", read_only=True)
        need(first is not None, "incomplete selection")
    else:
        first = None
    return walk(root, plan, source, part, steps, read_only=read_only, first=first)
