"""Regenerate layouts or compare them byte for byte with the retained study."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from manufacturing.records import digest, formatted, require

from . import dual, tiny
from . import model as m


def evaluate(step):
    out = {}
    book = {
        "plan": digest((m.HERE / "plan.md").read_bytes()),
        "cpp": digest(tiny.SOURCE.read_bytes()),
        "designs": {},
        "diagnostics": {},
    }
    full = {}
    inputs = {}
    for name in m.NAMES:
        design = m.base(name)
        inputs[name] = design
        boxes = design.start
        history = []
        for k, params in enumerate(m.SCHEDULE):
            boxes, record = step(name, k, design, boxes, params, None)
            out[f"{name}-{k + 1}.txt"] = m.text(boxes).encode()
            history.append(record)
        book["designs"][name] = {
            "original": design.hdr["streams"]["bare"],
            "input_area_nm2": m.START[name],
            "rounds": history,
        }
        full[name] = boxes
        book["diagnostics"][name] = m.streams(design, boxes, 420)[0]
    book["aggregate"] = m.aggregate(*[full[k] for k in m.NAMES])
    design = inputs["four"]
    points, edge = m.table(design, full["four"])
    book["pools"] = {"margins": points, "last_pass_nm": edge}
    for mark in (edge, edge + 5):
        left, right, result = m.mix(design, full["four"], mark)
        proof = dual.weights(left, right)
        dual.verify(left, right, result, proof)
        out[f"certificate-{mark}.csv"] = (
            "first,second,charge_nm2\n" + "".join(f"{i},{j},{x}\n" for i, j, x in proof)
        ).encode()
    book["perimeter"] = []
    last = None
    for mark in range(edge, 421, 5):
        mixed = m.mix(design, full["four"], mark)[2]
        after, trace = step("rim", mark, design, mixed, m.RIM, mark)
        out[f"rim-{mark}.txt"] = m.text(after).encode()
        book["perimeter"].append(trace)
        if trace["area_nm2"] < m.GOAL:
            break
        last = mark
        book["diagnostics"]["rim"] = m.streams(design, after, mark)[0]
    require(last is not None, "lost passing layout")
    book["last_rim_nm"] = last
    book["payload"] = {k: digest(v) for k, v in out.items()}
    out["study.json"] = formatted(book)
    return out


def solve(exe):
    def step(name, k, design, before, params, edge):
        return m.run(exe, design, before, params, edge)

    return evaluate(step)


def save(result, folder):
    folder.mkdir(parents=True, exist_ok=False)
    for path, data in result.items():
        with (folder / path).open("xb") as f:
            f.write(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        help="write to a fresh directory, otherwise compare to the release",
    )
    opt = parser.parse_args()
    with TemporaryDirectory(prefix="sv-corner-", ignore_cleanup_errors=True) as tmp:
        directory = Path(tmp)
        tiny.build(directory / "small", tiny=True)
        tiny.run(directory / "small")
        tiny.build(directory / "full")
        result = solve(directory / "full")
    if opt.out:
        save(result, opt.out)
    else:
        require(
            set(result) == {p.name for p in m.RECORDS.iterdir() if p.is_file()},
            "wrong record set",
        )
        for name, raw in result.items():
            require((m.RECORDS / name).read_bytes() == raw, "changed run " + name)
    table = json.loads(result["study.json"])
    print(
        "Geometry",
        table["last_rim_nm"],
        table["aggregate"],
        digest(result["study.json"]),
    )


if __name__ == "__main__":
    main()
