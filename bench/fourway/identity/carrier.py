"""Two synthetic full-row fixtures and an intentionally equivalent source change."""

import argparse
import json
import subprocess
from pathlib import Path

from characterization.shuttle27 import assemble as a
from characterization.shuttle27 import inputs, simulation
from characterization.shuttle27.space import slots
from manufacturing.records import digest, formatted, require

from . import formal, reader
from . import signatures as sig

RUNS = {
    "left-source": (False, "source", False),
    "left-routed": (False, "routed", False),
    "right-source": (True, "source", False),
    "right-routed": (True, "routed", False),
    "substitute": (False, "source", True),
}


def placement(reverse):
    rows = list(a.GRID[:2])
    for x, y, m, b, sel in slots.candidates():
        k = reader.MODES.index(reader.mode_at(sel, reverse))
        require(
            a.slot(m, b) == {"mux": m, "block": b, "x": x, "y": y, "address": sel},
            "site projection",
        )
        rows.append((m, b, a.GRID[2 + k][2]))
    return tuple(rows)


def watches():
    lines = []
    for j, (_, _, m, b, sel) in enumerate(slots.candidates()):
        path = f"carrier.tt.top_I.branch[{m}].check_mask.block[{b}].um_I"
        lines.extend(
            [
                f"assign address[{j}]=10'd{sel};",
                f"assign local_clk[{j}]={path}.clk;",
                f"assign local_ena[{j}]={path}.ena;",
                f"assign local_pg[{j}]={path}.pg_ena;",
                f"assign local_input[{j}]={path}.iw;",
                f"assign local_drive[{j}]={{{path}.uio_oe,{path}.uio_out}};",
                f"always @(posedge local_clk[{j}]) edges[{j}]=edges[{j}]+1;",
            ]
        )
    return ("\n".join(lines) + "\n").encode()


def fixture(out, name, native):
    reverse, kind, substitute = RUNS[name]
    inputs.sources()
    design, originals = a.fragments()
    base = json.loads(a.REGISTRY.read_bytes())
    require(
        digest(a.REGISTRY.read_bytes()) == simulation.REG
        and originals == base["originals"]
        and {k: digest(v) for k, v in design.items()} == base["fixture"],
        "changed original circuit",
    )
    grid = placement(reverse)
    design["modules.yaml"] = a.occupancy(grid)
    design["tt_user_module.v"] = a.expand_slots(grid)
    if substitute:
        changed = formal.sources()[2]
        design["source-four.v"] = a.project(changed.encode(), "four", "source")
    program, manifest = reader.contract()
    design.update(
        {
            "sites.svh": watches(),
            "tb.sv": (sig.HERE / "identity.sv").read_bytes(),
            "probe.svh": simulation.probe(),
            "program.txt": program,
        }
    )
    out.mkdir(parents=True, exist_ok=False)
    for key, body in design.items():
        (out / key).write_bytes(body)
    if native:
        a.generators(out, design)
    print(name, "prepared", digest(design["tt_user_module.v"]), flush=True)
    simulation.compile_design(out, kind)
    return {
        "map": digest((slots.m.HERE / "slots.csv").read_bytes()),
        "design": {k: digest(v) for k, v in design.items()},
        "carrier": inputs.PIN,
        "program": manifest,
        "plan": sig.PIN,
        "decision": "HOLD",
        "physical": False,
        "assigned": False,
        "approved": False,
        "name": name,
        "kind": kind,
        "reverse": reverse,
        "replacement": substitute,
    }


def run(out, record, fault):
    kind = record["kind"]
    binary = out / "readout.bin"
    require(not binary.exists(), "stale readout")
    filename = out / f"fault-{fault}.log"
    with filename.open("xb") as stream:
        result = subprocess.run(
            ["vvp", "-i", kind + ".vvp", f"+fault={fault}"],
            cwd=out,
            check=False,
            stdout=stream,
            stderr=subprocess.STDOUT,
            timeout=21600,
        )
    log = filename.read_text(errors="replace")
    if fault == 1:
        require(
            result.returncode != 0
            and "wrong address" in log
            and "DONE" not in log
            and binary.stat().st_size == 0,
            "misaddress control " + log[-320:],
        )
    else:
        require(
            result.returncode == 0 and f"DONE {fault}" in log.splitlines(),
            "carrier failure " + log[-480:],
        )
    path = out / f"fault-{fault}.bin"
    require(not path.exists(), "duplicate output")
    binary.rename(path)
    data = path.read_bytes()
    if not fault:
        sites = slots.candidates()
        header = ["SELECT 1024 320 704 14", "REFERENCE 256 256"]
        header.extend(f"SITE {i} {p[-1]} 9 2304 181" for i, p in enumerate(sites))
        header.append("DONE 0")
        require(
            log.splitlines()[: len(header)] == header
            and all(
                t.startswith("tb.sv:") and "$finish called" in t
                for t in log.splitlines()[len(header) :]
            ),
            "missing control or count",
        )
        reader.validate(record["reverse"], data)
    elif fault > 1:
        steps = 1 if fault == 2 else 3
        prefix = slots.candidates()[0][-1]
        start = reader.mode_at(prefix, record["reverse"])
        require(
            f"SITE 0 {prefix} 9 2304 {9 * (18 + steps)}" in log
            and len(data) == 2304
            and not reader.analyze(start, data)["exact"],
            "wrong pulse count admitted",
        )
        # All slow checks and final arm must be intact. A short or extra
        # pair must equal the corresponding slow check on both stopped scans.
        ref = reader.replies(start)
        for p in range(0, 2304, 256):
            offset = p + (steps * 2 - 1) * 32
            require(
                data[p : p + 224] == ref[p : p + 224]
                and data[p + 224 : p + 256] == ref[offset : offset + 32],
                "incorrect fault model",
            )
    print(record["name"], fault, len(data), digest(data), flush=True)
    return digest(data)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--native", action="store_true")
    p.add_argument("--case", choices=tuple(RUNS))
    args = p.parse_args()
    args.folder.mkdir(parents=True, exist_ok=False)
    for name in RUNS if args.case is None else [args.case]:
        out = args.folder / name
        record = fixture(out, name, args.native)
        record["readouts"] = {str(f): run(out, record, f) for f in (1, 2, 3, 0)}
        record["upstream_generator"] = args.native
        (out / "trial.json").write_bytes(formatted(record))
        print(
            name,
            digest(formatted(record)),
            "verified. Simulation only. HOLD",
            flush=True,
        )


if __name__ == "__main__":
    main()
