"""Rebuild a synthetic 560-position carrier after losing a reflected pair of addresses."""

import json
from pathlib import Path

from bench.carrytile.targets import archive, stimulus
from manufacturing.records import digest, formatted, require

from .. import challenge, native, panel, simulation
from . import capacity as cap
from . import verify

SELECTION = tuple(zip(cap.ADDRESSES, cap.SIZES, strict=True))
EARLIER_BENCH = "02234c9e6c87e140a59065e3749d909a427ab171daa1466ec06c66e943ef1d05"
MODEL_BYTES = 1539648


def location():
    require(digest(cap.REPORT.read_bytes()) == verify.REPORT, "wrong loss evidence")
    require(
        verify.verify(json.loads(cap.REPORT.read_bytes()))["eight"] == 15, "loss check"
    )
    free = cap.snapshot()
    require(cap.candidate(free) == list(cap.ADDRESSES), "wrong new assignment")
    return free


def official(folder, free):
    """Use the official address decoder, suitability check and template generators."""
    tt = native.tool()
    system = native.sources(tt)
    require(native.check_shapes(tt, system) == 4, "official shapes")
    require(
        native.compare(system.placer, tt.ModuleSlot, free) == 11200, "anchor coverage"
    )
    require(
        native.enumerate_mirrors(system.placer, tt.ModuleSlot, free) == (38000, 712800),
        "official placement counts",
    )
    config = (panel.s.CACHE / "mux/cfg" / panel.s.CFG).resolve()
    input_file = (folder / "modules.yaml").resolve()
    engine = tt.TinyTapeout(str(config), str(input_file)).placer
    occupied = cap.grid.GRID - engine.pgrid_free - cap.grid.SYSTEM
    require(
        len(engine.lgrid) == len(engine.pgrid) == 10
        and len(occupied) == 14
        and occupied <= free,
        "relocation or occupancy",
    )
    actual = set()
    for where, side in SELECTION:
        pos = cap.coordinate(where)
        found = engine.lgrid[divmod(where, 32)]
        require(
            found.name == f"trial{where}"
            and (found.width, found.height) == (side, side)
            and found.pg_vdd_module == f"tt_pg_1v5_ll_{side}",
            "moved or wrong module",
        )
        actual.update(cap.grid.footprint(pos, f"{side}x{side}"))
    require(actual == occupied, "official placer differs")
    print(
        "Verified all 11200 official placement checks and both reflected counts",
        flush=True,
    )


def circuits(fetch=False):
    """Bind the assignment to the same eight placed macros and check reversible hierarchy edits."""
    body = (panel.s.HERE / "evidence/assembly.json").read_bytes()
    require(digest(body) == simulation.ASSEMBLY, "previous assembly")
    prior = json.loads(body)
    generated = {}
    rows = []
    for name, (where, side), old in zip(
        panel.MODES, SELECTION, prior["cases"], strict=True
    ):
        require(
            name == old["name"]
            and side == old["side"]
            and where // 32 == old["address"] // 32,
            "different block or branch",
        )
        assembly = panel.small if side == 1 else panel.large
        spec = assembly.stage
        detail = json.loads((spec.HERE / "records" / (name + ".json")).read_bytes())
        pin = detail["pin"]
        assembly.verify_pin(name, pin)
        require(
            pin["evidence"] == old["evidence"]
            and detail["methods"] == old["methods"]
            and detail["physical"] is False
            and detail["approved_for_submission"] is False
            and detail["decision"] == "HOLD",
            "macro identity",
        )
        for kind, source, record, prefix in (
            ("rtl", spec.rtl(name).encode(), "source", "rtl-"),
            ("routed", panel.routed(name, pin, fetch), "netlist", "gate-"),
        ):
            path = prefix + name + ".v"
            require(digest(source) == old[record], "macro changed")
            raw = panel.rename(source, where, kind)
            restored = raw.replace(
                f"trial{where}".encode(), f"trial{old['address']}".encode()
            )
            require(
                digest(restored) == prior["files"][path],
                "change outside the module identifier",
            )
            generated[path] = raw
        rows.append({**old, "address": where})
    return generated, rows, prior


def bench():
    template = (panel.s.HERE / "testbench.sv").read_bytes()
    require(digest(template) == EARLIER_BENCH, "changed reference monitor")
    text = template.decode().replace(
        "expected=417 observed=418", "expected=420 observed=421"
    )
    extension = (cap.HERE / "stopped.svh").read_text()
    body = text.replace(
        "  initial begin\n    if(!$value",
        extension + "\n  initial begin\n    if(!$value",
    )
    require(body.count("task retained;") == 1, "missing full scan")
    body = body.replace(
        '    fd=$fopen("program.txt","r");',
        """
    if ($test$plusargs("retained")) begin
      retained();
      $finish;
    end
    fd=$fopen("program.txt","r");""",
    )
    require(body.count("retained();") == 1, "wrong insertion point")
    return body.encode()


def expectations():
    program, response = challenge.generate()
    require(
        digest(program) == simulation.PROGRAM and digest(response) == simulation.READS,
        "different legacy challenge",
    )
    _, records = archive.contents()
    clean = records["normal.bin.gz"]
    require(len(clean) * 6 == MODEL_BYTES, "normal scan length")
    steps, _, _, _ = stimulus.streams()
    # First address error is detected by the bus order monitor, independent of value.
    return (
        {
            "program.txt": program,
            "steps.hex": steps,
            "target.hex": b"".join(f"{b:02x}\n".encode() for b in clean),
        },
        response,
        clean * 6,
    )


def build(folder: Path, fetch=False, upstream=False):
    panel.s.restore(fetch)
    sites = location()
    files, rows, previous = circuits(fetch)
    files.update(
        {
            "tt_defs.vh": panel.local_defs(),
            "tt_user_module.v": panel.local_slots(SELECTION),
            "modules.yaml": native.modules(SELECTION),
            "probe.svh": panel.probes(cap.ADDRESSES),
            "rom.vmem": bytes("".join(f"{j ^ 165:02x}\n" for j in range(256)), "ascii"),
        }
    )
    changes = sorted(
        name for name, b in files.items() if digest(b) != previous["files"][name]
    )
    require(
        changes
        == sorted(
            [
                "gate-carrytile.v",
                "gate-carryfliptile.v",
                "rtl-carrytile.v",
                "rtl-carryfliptile.v",
                "modules.yaml",
                "tt_user_module.v",
                "probe.svh",
            ]
        ),
        "unexpected changed files",
    )
    tests, original, moved = expectations()
    files.update(tests)
    files["testbench.sv"] = bench()
    folder.mkdir(parents=True, exist_ok=False)
    for name, b in files.items():
        with (folder / name).open("xb") as f:
            f.write(b)
    if upstream:
        official(folder, sites)
        panel.upstream(folder, files)
    assembled = {
        "registration": cap.REGISTERED,
        "study": cap.PLAN,
        "placement": verify.REPORT,
        "previous": simulation.ASSEMBLY,
        "changed_inputs": changes,
        "grid": panel.s.PIN,
        "cases": rows,
        "files": {name: digest(b) for name, b in files.items()},
        "expected": {
            k: digest(v) for k, v in (("original", original), ("preloads", moved))
        },
        "physical": False,
        "assigned": False,
        "approved": False,
        "decision": "HOLD",
    }
    with (folder / "assembly.json").open("xb") as f:
        f.write(formatted(assembled))
    print("Reconstructed", digest(formatted(assembled)), flush=True)
    return assembled, original, moved
