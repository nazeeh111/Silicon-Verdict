"""Select gmin stepping directly and keep the previous strict diagnostic policy."""

import subprocess

from characterization.transient import simulator as sim
from manufacturing.records import digest, formatted, require

from . import console, matrix

SPEC = matrix.SPEC.with_name("startup.md")
PIN = "dff61be7261daa0c1a89484059d5473f4e3d0abd0ae376817091a082abc3f8dc"
START = "Note: Starting dynamic gmin stepping"
SUCCESS = "Note: Dynamic gmin stepping completed"
RETRY = (
    "Warning: Dynamic gmin stepping failed",
    "Note: Starting true gmin stepping",
    "Note: True gmin stepping completed",
)
TAIL = ("Initial Transient Solution", "No. of Data Rows", "SV_TRANSIENT_COMPLETE")
DIAGNOSTICS = (
    matrix.SELECTED,
    START,
    SUCCESS,
    *RETRY,
    *TAIL,
    "singular matrix",
    "timestep too small",
    "source stepping",
    "True gmin stepping failed",
    "analysis aborted",
    "fatal error",
)


def change(name, deck):
    require(digest(SPEC.read_bytes()) == PIN, "startup policy")
    active = matrix.change(name, deck)
    return active.replace("\n.option klu\n", "\n.option klu noopiter\n")


def messages(text):
    events = []
    for s in DIAGNOSTICS:
        i = 0
        while (j := text.find(s, i)) != -1:
            events.append((j, s))
            i = j + len(s)
    return [k for _, k in sorted(events)]


def checked(info):
    require(info["messages"] == [matrix.SELECTED], "matrix selection")
    require(
        info["sequence"]
        in (
            [matrix.SELECTED, START, SUCCESS, *TAIL],
            [matrix.SELECTED, START, *RETRY, *TAIL],
        ),
        "unverified solver startup",
    )
    return info


def simulate(name, deck, cols):
    active = change(name, deck)
    launched = {**matrix.metadata(deck), "start": PIN, "console": console.policy()}
    print("Direct gmin start", PIN, digest(active.encode()), flush=True)
    log = sim.BASE / "jobs" / name / "log"
    try:
        values, result = console.simulate(name, active, cols, timeout=matrix.LIMIT)
        text = log.read_text()
        summary = checked({**matrix.progress(text), "sequence": messages(text)})
    except (ValueError, subprocess.TimeoutExpired) as err:
        output = getattr(err, "output", None)
        text = (
            log.read_text()
            if log.is_file()
            else (output or b"").decode(errors="replace")
        )
        stat = {
            **matrix.progress(text),
            "sequence": messages(text),
            "name": name,
            "requested": launched,
            "deck": digest(active.encode()),
            "outcome": None,
            "physical": False,
            "approved": False,
        }
        with (sim.OUT / ("startup-" + name + ".json")).open("xb") as f:
            f.write(formatted(stat))
        print("Unscored", stat, flush=True)
        raise
    result["matrix"] = launched
    result["matrix_log"] = summary
    return values, result


def replay(name, deck, case):
    require(case["matrix"].get("start") == PIN, "initialization missing")
    require(case["matrix"].get("console") == console.policy(), "unwrapped log")
    text = console.replay(case)
    require(
        case["matrix_log"] == {**matrix.progress(text), "sequence": messages(text)},
        "log mismatch",
    )
    checked(case["matrix_log"])
    control = dict(case["matrix"])
    del control["start"]
    del control["console"]
    matrix.replay(name, deck, {**case, "matrix": control})
    return change(name, deck)
