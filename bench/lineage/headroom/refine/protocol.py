"""Change only relative tolerance and the two step fields in the original SS decks."""

import argparse
import re
from pathlib import Path

from characterization.library import verify
from manufacturing.records import digest, formatted, require

from .. import protocol as prior

HERE = Path(__file__).resolve().parent
PLAN = "e91a7ef8e2e95123b9346b56906278dee7c4c08308240a37855ca7cb0edd3e1d"
STAGE = "transient-refine"
LOCK = "8c32891c4ce7376174a322310b2b5eaf677f8989ddce047765a5f4bd78a47ef9"
COMMAND = "h175"
HISTORICAL = {"step8loose": "h175", "step4tight": "h175-fine"}
STEPS = (8, 4, 2)
TOL = {"loose": "1e-4", "tight": "2e-5"}
ALL = {f"step{step}{tag}": (step, tol) for step in STEPS for tag, tol in TOL.items()}
NEW = tuple(k for k in ALL if k not in HISTORICAL)
PERIODS = {"executed": "2813.4095", "stored": "2238.762"}


def forecast(code, key):
    require(key in ALL and code in PERIODS, "unknown condition")
    if code == "stored":
        return [1, 1, 0, 0]
    return [0, 0, int(ALL[key][0] < 8), 1]


def convert(text, key, stop):
    require(key in NEW, "only new settings")
    step, tolerance = ALL[key]
    start = ".option reltol=1e-4 abstol=1e-14 vntol=1e-7"
    target = start.replace("1e-4", tolerance)
    tran = f"tran 8p {stop}p 0 8p"
    changed = f"tran {step}p {stop}p 0 {step}p"
    require(
        re.findall(r"(?mi)^\.option.*$", text) == [start]
        and re.findall(r"(?mi)^tran .*$", text) == [tran],
        "unexpected integration directives",
    )
    result = text.replace(start, target).replace(tran, changed)
    require(
        result != text and result.replace(target, start).replace(changed, tran) == text,
        "additional circuit edits",
    )
    return result


def prepare(source, key, code):
    text, metadata, prediction = source
    step, tol = ALL[key]
    require(
        metadata["which"] == "center"
        and metadata["condition"] == COMMAND
        and metadata["step_ps"] == 8
        and metadata["plan"] == prior.PLAN
        and metadata["corner"] == "ss"
        and metadata["program"] == code
        and metadata["period_ps"] == prediction["period_ps"] == PERIODS[code]
        and metadata["stimulus"] == prior.STIMULI[code]
        and digest(text.encode()) == prediction["deck"]
        and digest(formatted(metadata)) == prediction["model"],
        "historical source mismatch",
    )
    out = convert(text, key, metadata["stop_ps"])
    model = {
        **metadata,
        "which": key,
        "condition": key,
        "plan": PLAN,
        "step_ps": step,
        "reltol": tol,
        "development_deck": prediction["deck"],
    }
    entry = {
        **prediction,
        "deck": digest(out.encode()),
        "model": digest(formatted(model)),
        "development": prediction["deck"],
        "reltol": tol,
        "step_ps": step,
        "prediction": forecast(code, key),
    }
    return out, model, entry


def generate(fetch):
    verify()
    book = prior.fixed()
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "scope mismatch")
    layout, files = prior.src.source(fetch)
    require(prior.src.limits(files) == book["widths"], "changed width checks")
    items = {k: {} for k in NEW}
    for code in PERIODS:
        case = book["cases"][code]
        net = prior.src.capture.closed(layout, case)
        basis = prior.prepare(net, case, "ss", COMMAND)
        require(
            basis[-1] == book["decks"][code + "/ss/" + COMMAND],
            "different original stimulus",
        )
        for key in NEW:
            items[key][code] = prepare(basis, key, code)
    entries = {
        code + "/" + k: triplet[2]
        for k, pair in items.items()
        for code, triplet in pair.items()
    }
    hashes = {t["deck"] for t in entries.values()}
    require(
        len(hashes) == 8
        and hashes.isdisjoint(v["deck"] for v in book["decks"].values()),
        "duplicate transient input",
    )
    return {
        "stage": STAGE,
        "plan": PLAN,
        "original": prior.LOCK,
        "decks": entries,
        "physical": False,
        "approved": False,
        "decision": "HOLD",
        "historical": HISTORICAL,
    }, items


def fixed():
    x = prior.src.check.document(HERE / "frozen.json", LOCK)
    require(
        digest((HERE / "plan.md").read_bytes()) == x["plan"] == PLAN
        and x["stage"] == STAGE
        and x["decision"] == "HOLD"
        and x["original"] == prior.LOCK
        and x["historical"] == HISTORICAL
        and x["physical"] is x["approved"] is False
        and set(x["decks"]) == {c + "/" + k for c in PERIODS for k in NEW},
        "assignment drift",
    )
    for name, v in x["decks"].items():
        c, k = name.split("/")
        require(
            v["prediction"] == forecast(c, k)
            and v["period_ps"] == PERIODS[c]
            and (v["step_ps"], v["reltol"]) == ALL[k],
            "changed decision",
        )
    return x


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fetch", action="store_true")
    cli.add_argument("--write", action="store_true")
    opts = cli.parse_args()
    table, _ = generate(opts.fetch)
    buf = formatted(table)
    if opts.write:
        with (HERE / "frozen.json").open("xb") as output:
            output.write(buf)
    else:
        require(table == fixed(), "different inputs")
    print(len(table["decks"]), "frozen sensitivity decks", digest(buf))
