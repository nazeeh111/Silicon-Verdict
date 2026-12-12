"""Bind public byte graphs to a review-only pair of replicated circuit banks.

An externally committed roster and a later seed are independent inputs.
No publication, device access, signing or submission side effects.
"""
import argparse
import csv
from contextlib import redirect_stdout
import sys
import json
from pathlib import Path
import re

import entry
import rounds
from entry import require
from rounds import ROOT, dump, git
from designs import EXPERT, TASKS, SEEDS, reference, render, sha
import chip
import screen

BENCH = ("bench/__init__.py","bench/__main__.py","bench/archive.py","bench/fixture.py",
         "bench/manual_adapter.py","bench/model.py","bench/reduce.py","bench/rig.py",
         "bench/rtl.py","bench/study.py","bench/trace.py","bench/protocol.md",
         "firmware/sv_board.py")

SOURCES = BENCH + ("benchmark/chip_score.py","benchmark/bench-guide.md",
           "scripts/chip.py", "scripts/designs.py", "scripts/screen.py",
           "benchmark/entry.py", "benchmark/rounds.py", "benchmark/vehicle.py",
           "test/protocol.v", "test/tb.sv", "test/Makefile", "test/xunit.py",
           "test/verify.py", "info.yaml", "src/config.json", "docs/info.md",
           "data/train.csv", "data/test.csv", "LICENSE", "NOTICE",
           ".github/workflows/gds.yaml")


def pins():
    return {s: sha((ROOT/s).read_bytes()) for s in SOURCES}


def textbook(task):
    """Pick from three conventional transcriptions using disclosed pilot estimates."""
    controls = {}
    for name in ["train", "test"]:
        with (ROOT/"data"/(name+".csv")).open(newline="") as f:
            for r in csv.DictReader(f):
                m = r["method"]
                if r["task"] == task and m in EXPERT:
                    require(r["sat"] == "pass" and sha(render(task, m).encode()) == r["rtl_sha256"],
                            "stale conventional circuit")
                    controls[m] = int(r["route_ps"])
    require(set(controls) == set(EXPERT), "incomplete controls")
    return min(controls, key=lambda m: (controls[m], m))


def validate_pool(candidates, tasks):
    require(len(tasks) == len(set(tasks)) == 2 and set(tasks) <= set(entry.COLLECTION),
            "choose two distinct tasks")
    require(set(tasks) == {c["task"] for c in candidates}, "empty or foreign task")
    seen, names, codes = set(), set(), set()
    for c in candidates:
        require(c["forecast"]["stage"] == "die_pair", "physical forecasts only")
        slot = c["task"], c["creator"].casefold()
        require(slot not in seen, "one authorized entry per creator and task")
        require(c["id"].casefold() not in names, "duplicate ID")
        require(c["rtl_sha256"] not in codes, "duplicate emitted graph")
        seen.add(slot)
        names.add(c["id"].casefold())
        codes.add(c["rtl_sha256"])


def one_profile(candidate, baseline):
    for r in [candidate, baseline]:
        rounds.numbers(r)
        for f in ("depth", "ticks"):
            require(type(r[f]) is int and r[f] > 0, "invalid predictor")
    signs = []
    for key in ("ticks", "depth", "route_ps"):
        signs.append(int(candidate[key] > baseline[key]) - int(candidate[key] < baseline[key]))
    conflict = sum(a*b < 0 for i, a in enumerate(signs) for b in signs[:i])
    return dict(signs=signs, strict_inversions=conflict,
                route_gap_ps=abs(candidate["route_ps"]-baseline["route_ps"]),
                same_synthesis_cone=candidate["cone_sha256"] == baseline["cone_sha256"])


def prepare(paths, tasks, mode, practice, source, out):
    require(not out.exists(), "fresh output directory required")
    require(0 < len(source) <= 400 and source.isprintable(), "name the future seed source")
    candidates = rounds.inventory(paths, practice)
    rows = candidates["entries"]
    validate_pool(rows, tasks)
    if not practice:
        require(not git("status", "--porcelain", "--", *SOURCES), "uncommitted evaluator")
    candidates.update(schema="sv-vehicle-roster-v1", stage="die_pair", mode=mode,
                      tasks=list(tasks), beacon_source=source, inputs=pins(),
                      conventional={t:textbook(t) for t in tasks}, profiles={})
    out.mkdir(parents=True)
    for c, path in zip(rows, sorted(paths), strict=True):
        raw = entry.read_bytes(path)
        require(sha(raw) == c["payload_sha256"], "payload changed")
        (out/(c["payload_sha256"]+".json")).write_bytes(raw)
        c.pop("path")
    if mode == "mixed":
        # Fitness is calculated only on task two. Never redraw the reference task.
        t = tasks[1]
        old = screen.BUILD
        try:
            screen.BUILD = out/"baseline"
            d, _ = screen.build((t, "direct"))
            direct = screen.route(d)
            candidates["screen"] = dict(direct=direct, seeds=list(SEEDS),
                yosys=rounds.version("yosys", "-V"), nextpnr=rounds.version("nextpnr-ice40", "--version"))
            for c in rows:
                if c["task"] == t:
                    result = entry.evaluate(out/(c["payload_sha256"]+".json"), implement=True)
                    require(result["rtl_sha256"] == c["rtl_sha256"], "different implementation")
                    candidates["profiles"][c["id"]] = dict(receipt=result, **one_profile(result, direct))
        finally:
            screen.BUILD = old
    body = dump(candidates)
    (out/"roster.json").write_bytes(body)
    return sha(body)


def index(seed, bound):
    """Rejection sampling avoids modulo bias under the uniform-hash assumption."""
    require(0 < bound <= 2**64, "invalid pool")
    limit = 2**256 - (2**256 % bound)
    n = 0
    while True:
        x = int(sha(seed+n.to_bytes(8, "big")), 16)
        if x < limit:
            return x % bound
        n += 1


def draw(roster, commitment, beacon):
    require(sha(dump(roster)) == commitment, "roster receipt changed")
    require(re.fullmatch("[0-9a-f]{64}", beacon), "256-bit seed expected")
    tasks = roster["tasks"]
    validate_pool(roster["entries"], tasks)
    result = []
    for i, t in enumerate(tasks):
        group = sorted((c for c in roster["entries"] if c["task"] == t),
                       key=lambda c: c["payload_sha256"])
        pool = group
        label = "uniform"
        if roster["mode"] == "mixed" and i == 1:
            def objective(c):
                r = roster["profiles"][c["id"]]
                m = r["receipt"]
                require((m["payload_sha256"], m["rtl_sha256"]) ==
                        (c["payload_sha256"], c["rtl_sha256"]), "profile identity")
                score = one_profile(m, roster["screen"]["direct"])
                require(all(r[k] == v for k, v in score.items()), "changed profile")
                return score["strict_inversions"], score["route_gap_ps"]
            best = max(map(objective, group))
            pool = [c for c in group if objective(c) == best]
            label = "disagreement" if best[0] else "no_strict_inversion"
        domain = b"SV-Open-01/vehicle/v1\0"+bytes.fromhex(commitment+beacon)+t.encode()
        j = index(domain, len(pool))
        result.append(dict(task=t, frame=len(group), rule=label, pool=len(pool),
                           selected_index=j, entry=pool[j]))
    return result


def exactly(text, old, new):
    require(text.count(old) == 1, "template drift " + old)
    return text.replace(old, new)


def emit(selected, graphs):
    """Only fixed slot names, HDL generated by the trusted compiler and integers."""
    mapping, rtl, lanes = {}, {}, ["echo", "xor"]
    for i, chosen in enumerate(selected):
        t = chosen["task"]
        slots = []
        for k, m in enumerate(["direct", textbook(t), "graph"]):
            tag = f"set{i}_design{k}"
            slots.append(tag)
            if m == "graph":
                body = graphs[i]
            else:
                body = render(t, m)
            rtl[tag] = exactly(body, "module dut(", "module sv_"+tag+"(")
            mapping[tag] = dict(task=t, coefficients=list(TASKS[t]), method=m,
                                source_sha256=sha(body.encode()))
        lanes.extend(slots + slots[::-1])
    lanes.extend(["xor", "counter"])
    dut = exactly(chip.banks(lanes, rtl.__getitem__),
                  "// Generated by scripts/chip.py from data/selection.json. Do not hand edit.",
                  "// Generated by benchmark/vehicle.py. Review only.")
    return dut, dict(lanes=lanes, implementations=mapping)


def oracle(tasks, a, b):
    require(all(type(x) is int and 0 <= x <= 255 for x in [a, b]), "byte operands")
    y = [(TASKS[t][0]*a + TASKS[t][1]*b) % 256 for t in tasks]
    return [a, a ^ b] + [y[0]]*6 + [y[1]]*6 + [a ^ b, 8]


def harness(tasks):
    tb = (ROOT/"test/tb.sv").read_text()
    protocol = (ROOT/"test/protocol.v").read_text()
    a, b = map(reference, tasks)
    tb = exactly(tb, "oracle=a+b;", "oracle=("+a+");")
    tb = exactly(tb, "oracle=3*a+5*b;", "oracle=("+b+");")
    moved = [re.sub(r"\b([ab])\b", r"\g<1>1", v) for v in [a, b]]
    protocol = exactly(protocol, "a1+b1 : 8'd3*a1+8'd5*b1;", f"({moved[0]}) : ({moved[1]});")
    guide = (ROOT/"docs/info.md").read_text()
    guide = guide[:guide.index("| 2 and 7")] + "".join(
        f"| {base+k} and {base+5-k} | {t} ({reference(t)}), {m} |\n"
        for t, base in zip(tasks, [2, 8])
        for k, m in enumerate(["inferred", textbook(t), "challenger"])) + guide[guide.index("| 15 |"):]
    guide = guide[:guide.index("Example with")] + (
        "Broadcast check for the transition from (0, 0) to (255, 1). "
        "In address order expect the following decimal bytes.\n\n"
        + "`"+str(oracle(tasks, 255, 1))+"`\n\n"
        + "Use the generated oracle and testbench for these tasks. "
          "The included host code is specific to this task pair.\n\n") + guide[guide.index("## External hardware"):]
    return {"test/protocol.v":protocol, "test/tb.sv":tb, "docs/info.md":guide}


def host(tasks):
    """Copy the reviewed period instrument and specialize only the numeric oracle."""
    validate = set(tasks)
    require(len(tasks)==len(validate)==2 and validate<=set(entry.COLLECTION),"two known tasks")
    files={name:(ROOT/name).read_text() for name in BENCH}
    files["chip_score.py"]=(ROOT/"benchmark/chip_score.py").read_text()
    files["bench/README.md"]=(ROOT/"benchmark/bench-guide.md").read_text()
    terms=[f"({x} * a + ({y}) * b) % 256" for x,y in map(TASKS.get,tasks)]
    text=exactly(files["bench/model.py"],
                 "[(a + b) % 256] * 6 + [(3 * a + 5 * b) % 256] * 6",
                 f"[{terms[0]}] * 6 + [{terms[1]}] * 6")
    files["bench/model.py"]=exactly(text,"    screened_lanes(frozen)\n",
        "    screened_lanes(frozen)\n    if physical:\n"
        "        from chip_score import check_physical\n        check_physical(frozen)\n")
    files["bench/study.py"]=exactly(files["bench/study.py"],
        'ARMS = ("direct","sampled","enriched")','ARMS = ("direct","conventional","graph")')
    return files


def build(folder, commitment, beacon, out):
    raw = (folder/"roster.json").read_bytes()
    require(len(raw)<16*1024**2 and sha(raw) == commitment, "external commitment mismatch")
    roster = json.loads(raw)
    require(roster["schema"] == "sv-vehicle-roster-v1" and roster["inputs"] == pins(),
            "regenerate with the committed evaluator")
    require(roster["role"] in ("practice", "accepted") and roster["stage"] == "die_pair" and
            roster["mode"] in ("uniform", "mixed"), "wrong roster type")
    require(roster["conventional"] == {t:textbook(t) for t in roster["tasks"]}, "controls changed")
    code = {}
    for c in roster["entries"]:
        digest = c["payload_sha256"]
        require(re.fullmatch("[0-9a-f]{64}", digest), "non-digest entry")
        payload = entry.read_bytes(folder/(digest+".json"))
        require(sha(payload) == digest, "changed graph payload")
        obj = entry.decode(payload)
        rtl = entry.compile_graph(obj)
        entry.exhaustive(obj)
        require(sha(rtl.encode()) == c["rtl_sha256"] and all(c[k] == obj[k] for k in
                ("task","source","creator","version","id","forecast")), "entry changed")
        if roster["role"] == "accepted":
            require(re.fullmatch("[0-9a-f]{40}", roster["commit"]), "invalid Git revision")
            require(git("show", roster["commit"]+":entries/"+obj["id"]+".json") == payload,
                    "entry differs from source revision")
        code[digest] = rtl
    chosen = draw(roster, commitment, beacon)
    dut, info = emit(chosen, [code[c["entry"]["payload_sha256"]] for c in chosen])
    require(not out.exists(), "use a fresh directory")
    files = {"src/project.v":dut, **harness(roster["tasks"]), **host(roster["tasks"])}
    for name in [".github/workflows/gds.yaml","test/verify.py","test/Makefile","test/xunit.py",
                 "LICENSE","NOTICE","info.yaml","src/config.json"]:
        files[name] = (ROOT/name).read_text()
    config = json.loads(files["src/config.json"])
    config["SYNTH_STRATEGY"] = "AREA 0"
    files["src/config.json"] = dump(config).decode()
    # Generated projects are always opt-in, even if pushed directly to main.
    key = ".github/workflows/gds.yaml"
    files[key] = files[key].split("  push:", 1)[0]+"permissions:"+files[key].split("permissions:", 1)[1]
    require("  push:" not in files[key] and "workflow_dispatch:" in files[key], "workflow trigger")
    files["oracle.json"] = dump([dict(a=a, b=b, outputs=oracle(roster["tasks"], a, b))
                                 for a, b in [(0,0),(255,1),(37,182),(128,128),(75,4),(255,255)]]).decode()
    info.update(schema="sv-vehicle-v1", role=roster["role"], chosen=chosen,
                source_commit=roster["commit"], roster_sha256=commitment, beacon=beacon,
                beacon_source=roster["beacon_source"], approved_for_submission=False,
                physical=False, checks={k:sha(v.encode()) for k, v in files.items()})
    files["vehicle.json"] = dump(info).decode()
    out.mkdir(parents=True)
    for name, content in files.items():
        dest = out/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content.encode())
    return info


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    lock = sub.add_parser("prepare")
    group = lock.add_mutually_exclusive_group(required=True)
    group.add_argument("--practice", nargs="+", type=Path)
    group.add_argument("--accepted", nargs="+", type=Path)
    lock.add_argument("--tasks", nargs=2, required=True, choices=entry.COLLECTION)
    lock.add_argument("--source", required=True)
    lock.add_argument("--mode", choices=("uniform","mixed"), default="uniform")
    b = sub.add_parser("build")
    b.add_argument("--roster", type=Path, required=True)
    b.add_argument("--commitment", required=True)
    b.add_argument("--beacon", required=True)
    for child in (lock, b):
        child.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if a.command == "prepare":
        with redirect_stdout(sys.stderr):
            digest = prepare(a.practice or a.accepted, a.tasks, a.mode, bool(a.practice), a.source, a.out)
        print(digest)
    else:
        data = build(a.roster, a.commitment, a.beacon, a.out)
        print("Review only", data["role"], data["checks"]["src/project.v"])


if __name__ == "__main__":
    main()
