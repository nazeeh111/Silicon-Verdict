"""Replay the translated five-probe challenge through both serial simulators."""

import argparse
import base64
import json
import re
import tempfile
import zlib
from pathlib import Path

from .....check import MODES, formatted, need, sha
from .... import simulate, wire
from .. import acquire, model, pin_record, pins, synthesis
from . import check, match, outcomes

ROOT = match.HERE / "serial"
FIXED = ("record.json", "score.json", "wire.bin")


def setup(mode):
    old, new, map_doc = check.read(mode)
    check.verify(old, new, map_doc)
    source = match.inputs(mode)[1]
    logic = model.identity(mode, "linux")[1]
    need(sha(source["post.v"]) == logic, "other build")
    text = source["post.v"].decode("ascii")
    panel = acquire.fanout(text, json.loads(source["arithmetic.json"]))
    need([p["q"] for p in panel] == new.panel, "selected site order")
    files = pins.inject(mode, text, panel)
    plan = pins.panels(mode)
    for batch in plan:
        for row in batch:
            a, b = outcomes.translate((row["left"], row["right"]), map_doc["perm"])
            row.update(left=a, right=b, first=str(a), second=str(b))
    schedule = sha(
        formatted(
            {"macos": pins.PANEL, "crosswalk": check.HASHES[mode][2], "rows": plan}
        )
    )
    return plan, files, logic, schedule, outcomes.PREDICTION


def verify(mode, folder):
    args = setup(mode)
    results = []
    for backend in pins.ENGINES:
        saved = folder / backend
        result = pin_record.read_panel(mode, backend, saved, *args)
        expected = (pin_record.BASE / mode / backend / "wire.bin").read_bytes()
        need(
            (saved / "wire.bin").read_bytes() == expected,
            "different return after translation",
        )
        need(
            all(
                t["ten_matches"] == 5
                and t["strict_preflight_pass"]
                and t["full_equality_by_probe"] == [True] * 4 + [False]
                and t["supplement_arithmetic_changes"]
                for t in result["trials"][1:]
            ),
            "fifth probe",
        )
        results.append(result)
    need(results[0] == results[1], "backend mismatch")
    return results[0]


def record(mode, root):
    return perform(mode, root, setup(mode), wire.vectors, pins.grade)


def perform(mode, root, plan, stimulus, analyze):
    output = root / "observations"
    for backend in pins.ENGINES:
        src = root / backend
        pins.run_panel(mode, backend, src, *plan, stimulus=stimulus, analyze=analyze)
        tools = json.loads((src / "record.json").read_bytes())["tools"]
        need(
            simulate.digest(src / "build.log") == tools["compiler_log"]
            and simulate.digest(src / "test") == tools["compiled_test"]
            and all((src / k).read_bytes() == v for k, v in plan[1].items()),
            "simulator receipts",
        )
        folder = output / backend
        folder.mkdir(parents=True, exist_ok=False)
        for j, batch in enumerate(plan[0], 1):
            need(
                (src / f"{j:02d}.txt").read_bytes() == stimulus(mode, batch),
                "vectors",
            )
            synthesis.put(
                folder, f"process-{j:02d}.txt", (src / f"{j:02d}.log").read_bytes()
            )
        for k in FIXED:
            synthesis.put(folder, k, (src / k).read_bytes())
    return output


def members(mode):
    for b in pins.ENGINES:
        for k in FIXED:
            yield f"{b}/{k}"
        for j in range(1, 3 + (mode == "exchange4")):
            yield f"{b}/process-{j:02d}.txt"


def transport(mode, folder):
    doc = {
        k: base64.b64encode((folder / k).read_bytes()).decode("ascii")
        for k in members(mode)
    }
    raw = zlib.compress(formatted(doc), 9)
    data = base64.b64encode(raw).decode("ascii")
    parts = [data[j : j + 3456] for j in range(0, len(data), 3456)]
    prefix = f"ProbeTranslation {mode} {sha(raw)}"
    for j, part in enumerate(parts, 1):
        print(prefix, j, len(parts), part, flush=True)


def restore(mode, content, out, *, validate=verify):
    chunks = {}
    group = set()
    for line in content.splitlines():
        if "ProbeTranslation " not in line:
            continue
        m = re.fullmatch(
            r"ProbeTranslation (four|exchange4) ([a-f0-9]{64}) (\d+) (\d+) ([0-9a-zA-Z+/=]{1,3456})",
            line[line.index("ProbeTranslation ") :],
        )
        need(m and m[1] == mode and int(m[3]) not in chunks, "bad part")
        chunks[int(m[3])] = m[5]
        group.add((m[2], int(m[4])))
    need(len(group) == 1, "archive identity")
    digest, count = group.pop()
    need(1 <= count <= 40 and sorted(chunks) == list(range(1, count + 1)), "sequence")
    raw = base64.b64decode("".join(chunks[k] for k in sorted(chunks)), validate=True)
    need(sha(raw) == digest, "damaged archive")
    z = zlib.decompressobj()
    plain = z.decompress(raw, 500001)
    need(
        len(plain) <= 500000 and z.eof and not z.unused_data and not z.unconsumed_tail,
        "payload extent",
    )
    doc = json.loads(plain)
    need(
        formatted(doc) == plain and set(doc) == set(members(mode)), "unregistered field"
    )
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        for engine in pins.ENGINES:
            (stage / engine).mkdir()
        for k in members(mode):
            synthesis.put(stage, k, base64.b64decode(doc[k], validate=True))
        validate(mode, stage)
        out.mkdir(parents=True, exist_ok=False)
        for engine in pins.ENGINES:
            (out / engine).mkdir()
        for k in members(mode):
            synthesis.put(out, k, (stage / k).read_bytes())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=MODES)
    ap.add_argument("--emit", action="store_true")
    task = ap.add_mutually_exclusive_group()
    task.add_argument("--run", type=Path)
    task.add_argument("--log", type=Path)
    args = ap.parse_args()
    mode = args.mode
    folder = ROOT / mode
    if args.run:
        args.run.mkdir(parents=True, exist_ok=False)
        folder = record(mode, args.run)
    if args.log:
        restore(mode, args.log.read_text(), folder)
    report = verify(mode, folder)
    print(
        mode,
        report["bytes"],
        "simulated serial bytes per engine",
        report["wire"],
        "HOLD",
    )
    if args.emit:
        transport(mode, folder)
