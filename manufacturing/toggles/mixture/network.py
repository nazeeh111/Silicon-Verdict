"""Compact terminal moments for components in the eleven previous gaps."""

import argparse
import gzip
import json
from pathlib import Path

from ..shared import edges as e
from .reader import STATES
from .screen import HERE, PINS, N, digest, require

LABEL = "89cae4268155dd60dc0e2307bbd5efb97e61cea2"
PLAN = "758ecb571946df9c52d59d9c0454763a7ce9d1c2f63fb6080a8a4fb3c9a3ee24"
SUMMARIES = {
    "mixed": "adcd052165afd2d01977b56a0c36e588b4be7ec5a25165223948d0a124cc6cf0",
    "swapped": "306bb3230ae42eff9eb89df93f91462fb64924fed3911c77d5fdcdd5480f6fd9",
}


def canonical(data):
    return (json.dumps(data, sort_keys=True, indent=2) + "\n").encode()


def rows(mode):
    summary = (HERE / (mode + ".json")).read_bytes()
    require(
        digest(summary) == SUMMARIES[mode]
        and digest((HERE / "refinement.md").read_bytes()) == PLAN,
        "previous result",
    )
    cases = [d for d in json.loads(summary)["conditions"] if d["open_integers"]]
    require(
        len(cases) == (6 if mode == "mixed" else 5)
        and all(
            d["retained"] == [d["repeated_word"]]
            and d["uniform_lower"] > 0
            and d["reversed_at"] <= d["anchor_upper"]
            for d in cases
        ),
        "different open set",
    )
    return cases


def encode(mode, planes):
    states = b"".join(a.to_bytes(N // 8, "little") for pair in planes for a in pair)
    require(
        digest(states) == STATES[mode] and all(x & y == 0 for x, y in planes),
        "different signed state vectors",
    )
    _, graphs, net = e.pair(mode)
    ports = len(net[0].names)
    require(ports == len(planes), "changed stimuli")
    words = sorted({d["repeated_word"] for d in rows(mode)})

    def moment(i, j):
        a, b = planes[i]
        c, d = planes[j]
        return ((a & c) | (b & d)).bit_count() - ((a & d) | (b & c)).bit_count()

    snapshots = []
    keys = set()
    for block in e.direct.components(net[0].edges):
        if e.b.same(*net, block):
            continue
        west, east = (e.branches(k, block) for k in net)
        labels = sorted(set(west) | set(east))
        pins = sorted({a for a, _ in labels if 0 <= a < ports})
        data = {
            "vertices": sorted(ports + i for i in block),
            "pins": pins,
            "branches": [
                [a, b, west.get((a, b), 0), east.get((a, b), 0)] for a, b in labels
            ],
            "gram": [[moment(i, j) for j in pins] for i in pins],
            "launches": {
                str(w): [
                    ((planes[k][0] >> w) & 1) - ((planes[k][1] >> w) & 1) for k in pins
                ]
                for w in words
            },
        }
        require(keys.isdisjoint(labels), "repeated branch")
        keys.update(labels)
        snapshots.append(data)
    fixed = [e.fixed_edges(item) for item in graphs]
    required = {
        k
        for k in set(fixed[0]) | set(fixed[1])
        if fixed[0].get(k, 0) != fixed[1].get(k, 0)
    }
    marked = json.loads(
        gzip.decompress((HERE / (mode + "-edges.json.gz")).read_bytes())
    )
    require(
        sorted(keys | required) == list(map(tuple, marked["edges"]))
        and keys.isdisjoint(required),
        "retained endpoints",
    )
    return {
        "assignment": mode,
        "nlaunch": N,
        "ports": ports,
        "signals": STATES[mode],
        "input": PINS[mode][2],
        "parent": SUMMARIES[mode],
        "plan": PLAN,
        "revision": LABEL,
        "decision": "HOLD",
        "physical": False,
        "approved": False,
        "components": snapshots,
    }


def subset(data, planes):
    pins = sorted({k for block in data["components"] for k in block["pins"]})
    return b"".join(z.to_bytes(N // 8, "little") for k in pins for z in planes[k])


def write_pins(mode, trace, out):
    path = out / (mode + "-ports.bin.gz")
    if out.resolve() != HERE and not path.exists():
        out.mkdir(exist_ok=True, parents=True)
        with path.open("xb") as handle:
            handle.write(gzip.compress(trace, compresslevel=1, mtime=0))
    require(gzip.decompress(path.read_bytes()) == trace, "signed state mismatch")
    print(mode, len(trace), digest(trace), flush=True)


def rebuild(mode):
    from ..shift import gateproof

    activity, _ = gateproof.verify(gateproof.read(), mode, False, transposed=False)
    planes = [(b & ~a, a & ~b) for a, b in (activity[k] for k in sorted(activity))]
    data = encode(mode, planes)
    return data, subset(data, planes)


def write(data, out):
    mode = data["assignment"]
    raw = canonical(data)
    target = out / (mode + "-moments.json")
    if out.resolve() != HERE and not target.exists():
        out.mkdir(exist_ok=True, parents=True)
        with target.open("xb") as f:
            f.write(raw)
    require(target.read_bytes() == raw, "moment drift")
    print(
        mode,
        digest(raw),
        len(data["components"]),
        sum(len(v["branches"]) for v in data["components"]),
        "HOLD",
        flush=True,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=PINS)
    cli.add_argument("--out", type=Path, default=HERE)
    opt = cli.parse_args()
    record, trace = rebuild(opt.mode)
    write(record, opt.out)
    write_pins(opt.mode, trace, opt.out)
