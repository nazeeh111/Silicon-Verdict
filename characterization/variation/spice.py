"""Reproducible setup for the pinned IHP statistical and mismatch models."""

import os
import re
import subprocess
from pathlib import Path

from characterization.transient import simulator as sim
from manufacturing.records import digest, require

HERE = Path(__file__).resolve().parent
CORNERS = {
    "nominal": "mos_tt",
    "global": "mos_tt_stat",
    "default": "mos_tt_mismatch",
    "local": "mos_tt_mismatch",
}
FILES = (
    "cornerMOSlv.lib",
    "sg13g2_moslv_mismatch.lib",
    "sg13g2_moslv_mod_mismatch.lib",
    "sg13g2_moslv_stat.lib",
    "sg13g2_moslv_mod.lib",
    "sg13g2_moslv_parm.lib",
)


def library(names, mode):
    """Only the enabled mode changes MOS arguments, never files from the PDK."""
    text = sim.selected_library(set(names))
    devices = 0
    parts = []
    for line in text.splitlines():
        if line.lower().startswith("x"):
            require(
                re.search(r"\bsg13_lv_[np]mos\b", line) and "mm_ok" not in line.lower(),
                "unrecognized MOS call",
            )
            devices += 1
            if mode == "local":
                line += " mm_ok=1"
        parts.append(line)
    require(devices > 0 and mode in CORNERS, "unknown variant")
    body = "\n".join(parts)
    require(
        body.count("mm_ok=1") == devices * int(mode == "local"),
        "partial mismatch control",
    )
    return body


def startup(seed):
    require(type(seed) is int and 0 < seed < 2**31, "seed domain")
    return f"""setcs sourcepath = ( $sourcepath ./models )
osdi './psp103.osdi'
osdi './psp103_nqs.osdi'
setseed {seed}
echo SV_PREDECK $rndseed
"""


def chips():
    return {k: digest((sim.TECH / "ngspice/models" / k).read_bytes()) for k in FILES}


def seeded(program, seed):
    """Require an explicit seed in the parsed input options before expansion."""
    startup(seed)
    require(
        not re.search(
            r"(?im)^\s*(?:\.opt(?:ions?)?\b[^\n]*\bseed\s*=|setseed\b)", program
        ),
        "seed already present",
    )
    title, body = program.split("\n", 1)
    return f"{title}\n.option seedinfo seed={seed}\n{body}"


def call(label, seed, program, names):
    program = seeded(program, seed)
    require(re.fullmatch("[-_a-z0-9]+", label), "job name")
    dest = sim.BASE / "jobs" / label
    dest.mkdir(exist_ok=False, parents=True)
    (dest / "models").symlink_to(sim.TECH / "ngspice/models", target_is_directory=True)
    for k in ("psp103.osdi", "psp103_nqs.osdi"):
        (dest / k).symlink_to(sim.BIN / k)
    (dest / "trial.cir").write_bytes(program.encode())
    (dest / ".spiceinit").write_bytes(startup(seed).encode())
    out = subprocess.run(
        [sim.EXE, "-b", "trial.cir"],
        check=False,
        env=dict(os.environ, HOME=str(dest), LC_ALL="C"),
        cwd=dest,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=300,
        text=True,
    )
    (dest / "log").write_text(out.stdout)
    try:
        diag = sim.startup(out.stdout)
        require(
            out.returncode == 0
            and "SV_TRANSIENT_COMPLETE" in out.stdout
            and (dest / "raw.dat").is_file(),
            "no transient",
        )
        text = (dest / "raw.dat").read_text()
        payload = {
            "seed": seed,
            "program": digest(program.encode()),
            "init": digest(startup(seed).encode()),
            "labels": names,
            "wave": sim.pack(text),
            "console": sim.pack(out.stdout),
            "diagnostics": diag,
        }
        values = replay(payload, program, names, seed, prepared=True)
        return values, payload
    except (ValueError, OSError):
        print(out.stdout[:1040], out.stdout[-1070:], flush=True)
        raise


def replay(record, program, names, seed, *, prepared=False):
    if not prepared:
        program = seeded(program, seed)
    require(
        record["program"] == digest(program.encode())
        and record["init"] == digest(startup(seed).encode())
        and record["seed"] == seed
        and record["labels"] == names,
        "different circuit or seed",
    )
    text = sim.unpack(record["console"])
    require(
        record["diagnostics"] == sim.startup(text)
        and text.count("SV_TRANSIENT_COMPLETE") == 1
        and re.findall(r"SV_PREDECK\s+([0-9]+)", text) == [str(seed)]
        and re.findall(r"SV_RNG\s+([0-9]+)", text) == [str(seed)],
        "missing seed or diagnostic",
    )
    data = sim.parse(sim.unpack(record["wave"]), names)
    require(
        re.findall(r"No. of Data Rows *: *([0-9]+)", text) == [str(len(data))],
        "trace length",
    )
    return data
