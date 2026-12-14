"""Repeat a coupled receiver deck with the KLU direct solver."""

import re
import subprocess

from characterization.transient import simulator as sim
from manufacturing.records import digest, formatted, require

from . import joint, recording

SPEC = joint.PLAN.with_name("matrix.md")
PLAN = "ae86467f89a4ea1492975294bac0f96d9346f59d387f7920b1e1f0171019fd41"
SELECTED = "Using KLU as Direct Linear Solver"
LIMIT = 20_000


def change(name, deck):
    require(digest(SPEC.read_bytes()) == PLAN, "solver protocol changed")
    row = recording.table()[name]
    require(
        digest(deck.encode()) == row["selective_sha256"]
        and deck.count("\n.option reltol=") == 1
        and not re.search(r"(?mi)^\.opt\w*\s+.*\b(?:sparse|klu)\b", deck),
        "input is not the scheduled selective recording",
    )
    return deck.replace("\n.option reltol=", "\n.option klu\n.option reltol=")


def metadata(deck):
    return {
        "protocol": PLAN,
        "selective": digest(deck.encode()),
        "message": SELECTED,
        "limit_seconds": LIMIT,
    }


def progress(text):
    found = re.findall(r"Reference value\s*:\s*([0-9.]+e[+-]\d+)", text, re.IGNORECASE)
    modes = [
        line.strip() for line in text.splitlines() if "as Direct Linear Solver" in line
    ]
    return {
        "messages": modes,
        "updates": len(found),
        "last_fs": round(float(found[-1]) * 1e15) if found else None,
        "transcript": digest(text.encode()),
    }


def simulate(name, deck, cols):
    active = change(name, deck)
    print("Linear solver comparison", PLAN, digest(active.encode()), flush=True)
    try:
        values, report = sim.simulate(name, active, cols, timeout=LIMIT, io_models=True)
    except subprocess.TimeoutExpired as error:
        text = error.output or b""
        if isinstance(text, bytes):
            text = text.decode(errors="replace")
        stat = dict(
            progress(text),
            name=name,
            requested=metadata(deck),
            deck=digest(active.encode()),
            outcome=None,
            physical=False,
            approved=False,
        )
        with (sim.OUT / ("timeout-" + name + ".json")).open("xb") as f:
            f.write(formatted(stat))
        print("Timeout", stat, flush=True)
        raise
    text = (sim.BASE / "jobs" / name / "log").read_text()
    stat = progress(text)
    require(stat["messages"] == [SELECTED], "unverified solver")
    report["matrix"] = metadata(deck)
    report["matrix_log"] = stat
    return values, report


def replay(name, deck, case):
    signed = case["matrix_log"]
    require(
        case["matrix"] == metadata(deck)
        and signed["messages"] == [SELECTED]
        and type(signed["updates"]) is int
        and signed["updates"] >= 0
        and (signed["last_fs"] is None) == (signed["updates"] == 0)
        and re.fullmatch(r"[a-f0-9]{64}", signed["transcript"]),
        "unverified KLU record",
    )
    return change(name, deck)
