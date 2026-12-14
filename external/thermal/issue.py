"""Issue one commitment before requesting any held-out temperature counts."""

import argparse
import json
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import rule as r
from . import source as src


def verify(folder, fetch):
    for name, pin in (
        ("plan.md", r.PLAN),
        ("source.py", r.READER),
        ("frame.json", r.FRAME),
    ):
        require(digest((src.HERE / name).read_bytes()) == pin, "technical frame")
    snapshot = src.frame(folder, fetch)
    require(digest(formatted(snapshot)) == r.FRAME, "missing file or axis change")
    require(snapshot["same_50_boards"] and not snapshot["read_counter_values"], "split")
    return src.retrieve(folder)[0]


def panel(path, mode, state):
    """Explicitly subscribe only to the permitted board and temperature slices."""
    import h5py

    require(mode in ("issue", "observed"), "unknown phase")
    with h5py.File(path, "r") as f:
        ds = f["data/ro_counts"]
        serials = f["axis/board_serialnumbers"][:].tolist()
        sequence = r.order(serials)
        temps = f["axis/temperatures"][:].tolist()
        require(temps == list(r.TEMPERATURES), "temperature order")
        if mode == "issue":
            donors = {
                t: [
                    r.medians(ds[0, i, temps.index(t), :, :], state)
                    for i in sequence[: r.N]
                ]
                for t in r.TEMPERATURES
            }
            allowed = (r.LOCAL,)
        else:
            donors = {}
            allowed = r.TARGETS
        receivers = {
            t: [
                r.medians(ds[0, i, temps.index(t), :, :], state)
                for i in sequence[r.N :]
            ]
            for t in allowed
        }
    return donors, receivers


def commitments(views):
    pins = {}
    for name in src.NAMES:
        pins[name] = {}
        for t in r.TARGETS:
            cell = views[name][t]
            require(
                len(cell) == r.N
                and all(len(row) * 4 == r.WIDTHS[name] for row in cell),
                "roster",
            )
            # Lexicographic positions in the declared board, quartet and method order.
            buf = bytes(s + 1 for row in cell for quartet in row for s in quartet)
            require(
                len(buf) == r.N * r.WIDTHS[name] and max(buf) <= 2, "forecast shape"
            )
            pins[name][str(t)] = digest(buf)
    return pins


def generate(paths):
    stats = r.quality()
    forecasts = {}
    for name, file in paths.items():
        x, local = panel(file, "issue", stats)
        require(set(local) == {r.LOCAL}, "receiver outcomes accessed early")
        forecasts[name] = {}
        if not r.valid(stats):
            continue
        for t in r.TARGETS:
            donor, adjustment = r.train(x[r.LOCAL], x[t])
            forecasts[name][t] = [
                r.predict(name, series, donor, adjustment) for series in local[r.LOCAL]
            ]
    require(stats["read"] == sum(r.WIDTHS.values()) * r.N * 7 * 101, "issue counts")
    good = r.valid(stats)
    pins = commitments(forecasts) if good else {}
    doc = {
        **r.bounds(),
        "schema": "sv-temperature-forecast-1",
        "issue_quality": dict(stats),
        "issued": good,
        "forecast_sha256": digest(formatted(pins)) if good else None,
        "methods": list(r.METHODS),
        "commitments": pins,
        "programs": {
            name: digest((src.HERE / name).read_bytes())
            for name in (
                "source.py",
                "rule.py",
                "issue.py",
                "analysis.py",
                "details.md",
            )
        },
    }
    return doc, forecasts if good else {}


def audit(doc):
    require(
        doc["schema"] == "sv-temperature-forecast-1"
        and doc["issued"] is True
        and r.valid(doc["issue_quality"])
        and doc["methods"] == list(r.METHODS)
        and all(doc[k] == x for k, x in r.bounds().items())
        and doc["issue_quality"]["read"] == sum(r.WIDTHS.values()) * r.N * 7 * 101,
        "invalid forecast",
    )
    pins = doc["commitments"]
    require(
        set(pins) == set(r.WIDTHS)
        and all(set(m) == set(map(str, r.TARGETS)) for m in pins.values())
        and all(
            len(bytes.fromhex(pin)) == 32 for m in pins.values() for pin in m.values()
        )
        and digest(formatted(pins)) == doc["forecast_sha256"],
        "incomplete forecast",
    )
    for k in ("source.py", "rule.py", "issue.py", "analysis.py", "details.md"):
        require(
            doc["programs"][k] == digest((src.HERE / k).read_bytes()), "changed rule"
        )


def output(name, data, save):
    raw = formatted(data)
    if save:
        results = src.BASE / "reports"
        results.mkdir(exist_ok=False, parents=True)
        with (results / name).open("xb") as f:
            f.write(raw)
    print(name, digest(raw), "external FPGA only", flush=True)


def arguments():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--data", type=Path, default=src.BASE / "data")
    cli.add_argument("--save", action="store_true")
    return cli.parse_args()


if __name__ == "__main__":
    args = arguments()
    issue, _ = generate(verify(args.data, args.fetch))
    if issue["issued"]:
        audit(issue)
    print(json.dumps(issue["issue_quality"]), "issued", issue["issued"])
    output("issue.json", issue, args.save)
