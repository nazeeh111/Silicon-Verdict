"""Recreate firmware stimuli and independently check the retained scan bytes."""

import gzip
from argparse import ArgumentParser
from pathlib import Path

from ..model import digest, dumps, loads, names, require
from . import catalog, compressed, wires

STORE = wires.HERE / "readback"
PINS = {
    "mask-deduplicated": "c058945f9be9d9240734ccc04164e956b518e09b9484e3b93991d0daa44f2eaa",
    "mask-directed": "56616aa448bec43086a61f1d89eb62c77ce110f7a7fa1a73f4347428c950967e",
    "mask-position": "63583f1fca608a5a38ebab00ef3d58eac970b99782c3e896df57c05936b5f36e",
    "mask": "bbcd6ed2ae03466af07be0111ac06e58789dc98b0781c091fd4eb12cb636e556",
    "exchange": "2ed795509bc59d362e53f28e867aa82699a84b2c758693f42e3dff52c5076ce3",
    "base": "f66cf8422edffa6154118b56372dc4414fb6ee8fba52dd85ae6fb81997f2092a",
}


def verify(key, raw=None, admit=False, suite=None):
    label = key + "-" + suite if suite else key
    require(
        suite is None or (key == "mask" and suite in compressed.MODES), "invalid suite"
    )
    folder = STORE / label
    if admit:
        require(raw is not None and label not in PINS, "new trial directory needed")
        folder.mkdir(parents=True, exist_ok=False)
        a, b = ((raw / (stage + ".txt")).read_bytes() for stage in wires.VIEWS)
        require(a == b, "source and routed scans disagree")
        with (folder / "scans.txt.gz").open("xb") as out:
            out.write(gzip.compress(a, mtime=0))
        with (folder / "result.json").open("xb") as out:
            out.write((raw / "result.json").read_bytes())
    record = (folder / "result.json").read_bytes()
    require(admit or digest(record) == PINS.get(label), "wrong pin")
    data = loads(record)
    actions, want, fields = wires.vectors(key, suite)
    names(
        data,
        "evidence physical approved layout views stimulus cells negative_controls_per_view "
        + " ".join(fields),
    )
    require(
        all(dumps(data[k]) == dumps(v) for k, v in fields.items())
        and data["physical"] is data["approved"] is False
        and data["evidence"] == "logic_simulation"
        and data["layout"] == key
        and data["negative_controls_per_view"] == list(wires.FAULTS)
        and data["stimulus"] == digest(actions)
        and set(data["views"]) == set(wires.VIEWS)
        and data["views"]["routed"]["input"] == catalog.read(key)["netlist"],
        "incorrect simulation or catalog",
    )
    trace = gzip.decompress((folder / "scans.txt.gz").read_bytes())
    require(
        trace == want
        and all(r["trace"] == digest(trace) for r in data["views"].values()),
        "scan disagreement",
    )
    if raw is not None:
        require(
            (raw / "result.json").read_bytes() == record
            and (raw / "records.txt").read_bytes() == actions
            and all(
                (raw / (stage + ".txt")).read_bytes() == want for stage in wires.VIEWS
            ),
            "different response",
        )
    if wires.ROOT.name != "operator":
        from characterization.library import FIVE
        from manufacturing.panels.bounds import locations

        report = loads((locations(key)[1] / (key + "-report.json")).read_bytes())
        require(
            data["views"]["source"]["input"] == report["rtl_sha256"]
            and data["cells"]
            == {name: FIVE["files"]["verilog/" + name] for name in wires.LIBRARY},
            "implementation mismatch",
        )
    print(label, digest(record), fields["reads"], "verified reads per view")
    return data


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--layout", choices=catalog.MODES)
    p.add_argument(
        "--directory", type=Path, help="Root with one subdirectory per layout"
    )
    p.add_argument("--admit", action="store_true")
    p.add_argument("--suite", choices=compressed.MODES)
    a = p.parse_args()
    if a.suite:
        require(a.layout in (None, "mask"), "only mask has shared acquisitions")
        name = "mask-" + a.suite
        verify("mask", a.directory / name if a.directory else None, a.admit, a.suite)
    else:
        for k in [a.layout] if a.layout else catalog.MODES:
            verify(k, a.directory / k if a.directory else None, a.admit)
