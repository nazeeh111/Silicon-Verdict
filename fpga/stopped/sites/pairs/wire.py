"""Replay all fixed double-echo errors on the two extracted serial controllers.

The two selects are testbench signals, never FPGA inputs. No board is used.
No output value participates in selection, compilation or resumption.
"""

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .. import archive as originals
from .. import check, program, sequential, transport
from ..check import MODES, formatted, need, sha
from . import cohort, simulate

FROZEN = "463f686bd4b560bc626c0f6eff775f5b2265582c"
INPUTS = "0d51514389870c0e2b0591008e01eef75f3cd6a8965bc8a0d91ba521aae19831"
BUILD = [
    "verilator",
    "--binary",
    "--timing",
    "--sched-zero-delay",
    "-j",
    "1",
    "--top-module",
    "tb_pins",
    "--output-split",
    "8000",
    "--output-split-cfuncs",
    "400",
    "-CFLAGS",
    "-O1",
    "-Wno-fatal",
    "-Wno-TIMESCALEMOD",
    "case.sv",
    "pins_tb.sv",
]


def replace_once(original, changes):
    for a, b in changes:
        need(original.count(a) == 1, "unexpected fixture")
        original = original.replace(a, b)
    return original


def sources(mode):
    post = originals.read(mode)["post.v"]
    targets = sequential.scan(
        post.decode("ascii"),
        json.loads((originals.STORE / mode / "sites.json").read_bytes()),
    )
    need(
        sha(formatted(targets)) == transport.freeze(mode)["interventions"]
        and formatted(targets) == simulate.inputs(mode)["sites.json"],
        "different site numbers",
    )
    case = replace_once(
        transport.insert(post, targets).decode("ascii"),
        [
            (", fault_select);", ", fault_select, second_select);"),
            ("input [5:0] fault_select;", "input [5:0] fault_select, second_select;"),
        ],
    )
    ids = []

    def insert(m):
        ids.append(int(m[1]))
        return m[0] + " ^ (second_select == 6'd" + m[1] + ")"

    case = re.sub(r"\(fault_select == 6'd(\d+)\)", insert, case)
    need(sorted(ids) == list(range(1, 43)), "select count")

    tb = replace_once(
        transport.fixture().decode("ascii"),
        [
            ("integer setting;", "integer setting, other, transactions;"),
            ("reg [5:0] select_line=0;", "reg [5:0] select_line=0, other_line=0;"),
            (
                ".fault_select(select_line),",
                ".fault_select(select_line),.second_select(other_line),",
            ),
            (
                'file=$fopen(path,"r");',
                """if(!$value$plusargs("second=%d",other) || other<0 || other>41 ||
           (other!=0 && (setting<1 || other<=setting)) || setting>41)
            $fatal(1,"invalid pair");
        if(!$value$plusargs("transactions=%d",transactions) || transactions<1 || transactions>128)
            $fatal(1,"invalid transaction count");
        $display("START %0d %0d %0d",setting,other,transactions);
        file=$fopen(path,"r");""",
            ),
            (
                " select_line=setting[5:0];",
                " begin select_line=setting[5:0]; other_line=other[5:0]; end",
            ),
            (
                "                select_line=0;",
                "                select_line=0; other_line=0;",
            ),
            ("if(total!=16)", "if(total!=4*transactions)"),
            ("repeat(2100000)", "repeat(70000000)"),
            (
                '            $display("FRAME %016h %058h",message,received);',
                '            $display("FRAME %016h %058h",message,received); $fflush();',
            ),
        ],
    )
    return {
        "case.sv": case.encode("ascii"),
        "pins_tb.sv": tb.encode("ascii"),
        "sites.json": formatted(targets),
    }


def groups(mode):
    need(
        mode in MODES
        and sha((cohort.HERE / "wire-plan.md").read_bytes()) == cohort.CONTRACT,
        "wrong plan",
    )
    data = cohort.PATH.read_bytes()
    need(sha(data) == INPUTS, "changed selection")
    batches = {}
    for row in csv.DictReader(data.decode("ascii").splitlines()):
        if row["mode"] == mode:
            batches.setdefault(int(row["run"]), []).append(row)
    need(
        list(batches) == list(range(1, 1 + {"four": 54, "exchange4": 48}[mode])),
        "run numbers",
    )
    for batch in batches.values():
        need(
            0 < len(batch) <= 128
            and [int(r["tag"]) for r in batch] == list(range(len(batch)))
            and len({(r["first"], r["second"]) for r in batch}) == 1,
            "schedule",
        )
    return batches


def vectors(mode, batch):
    trials = [[int(r["a"]), int(r["q"]), 1, 15] for r in batch]
    wire = check.history(mode, trials)[2]
    seq = program.sequence(mode, program.encode(mode, trials))
    need(
        wire == b"".join(t + a + s + r for _, t, a, s, r, _ in seq),
        "different request programs",
    )
    output = []
    for j in range(len(trials) * 4):
        x = wire[74 * j : 74 * (j + 1)]
        ps = (109313, 177137, 51383, 238841, 139927)[j % 5]
        output.append(
            f"{x[:8].hex()} {x[8:37].hex()} {x[37:45].hex()} {x[45:].hex()} 1 {ps}\n"
        )
    return "".join(output).encode("ascii")


def command(index, rows):
    return [
        "./test",
        f"+vectors={index:02d}.txt",
        "+scenario=" + rows[0]["first"],
        "+second=" + rows[0]["second"],
        f"+transactions={len(rows)}",
    ]


def read(log, rows):
    lines = log.decode("ascii").splitlines()
    n = 8 * len(rows)
    need(
        len(lines) >= n + 4
        and lines[0] == f"START {rows[0]['first']} {rows[0]['second']} {len(rows)}",
        "wrong intervention",
    )
    raw = bytearray()
    for x in lines[1 : n + 1]:
        need(re.fullmatch(r"FRAME [0-9a-f]{16} [0-9a-f]{58}", x), "incomplete frame")
        raw.extend(bytes.fromhex(x[6:]))
    need(
        lines[n + 1 : n + 3]
        == [
            "CAUGHT 17 reset edges",
            f"PASS {n // 2} bursts, {n} frames, idle fault and reset",
        ]
        and re.fullmatch(r"- pins_tb.sv:\d+: Verilog \$finish", lines[n + 3])
        and not any(
            re.match(r"(?:FRAME|START|PASS|CAUGHT|%Error)", x) for x in lines[n + 4 :]
        ),
        "failed controls",
    )
    return bytes(raw)


def prepare(mode):
    files = sources(mode)
    batches = groups(mode)
    for i, rows in batches.items():
        files[f"{i:02d}.txt"] = vectors(mode, rows)
    return files, batches


def identity(mode, files, batches, tools):
    return {
        "mode": mode,
        "selector": FROZEN,
        "input_sha256": INPUTS,
        "contract": cohort.CONTRACT,
        "version": simulate.VERSION,
        "tools": tools,
        "files": simulate.hashes(files),
        "build": BUILD,
        "commands": [command(i, r) for i, r in batches.items()],
        "physical": False,
        "approved": False,
        "decision": "HOLD",
    }


def compile_model(files, folder):
    need(
        subprocess.check_output(["verilator", "--version"], text=True).strip()
        == simulate.VERSION,
        "simulator revision",
    )
    with tempfile.TemporaryDirectory(
        prefix="paired-serial-", ignore_cleanup_errors=True
    ) as tmp:
        need(all(not c.isspace() for c in tmp), "space in compiler path")
        root = Path(tmp)
        for name in ("case.sv", "pins_tb.sv"):
            (root / name).write_bytes(files[name])
        with (folder / "build.log").open("xb") as out:
            subprocess.run(
                BUILD,
                cwd=tmp,
                env={**os.environ, "TMPDIR": tmp},
                stdout=out,
                stderr=subprocess.STDOUT,
                check=True,
                timeout=10800,
            )
        image = root / "obj_dir/Vtb_pins"
        shutil.copy2(image, folder / "test")
        return {
            "verilator": simulate.digest(Path(shutil.which("verilator"))),
            "compiled_test": simulate.digest(image),
            "compiler_log": simulate.digest(folder / "build.log"),
        }


def checked(mode, folder, files, batches):
    params = (folder / "build.json").read_bytes()
    tools = json.loads(params)["tools"]
    need(
        params == formatted(identity(mode, files, batches, tools))
        and set(tools) == {"verilator", "compiled_test", "compiler_log"}
        and all(re.fullmatch(r"[a-f0-9]{64}", x) for x in tools.values()),
        "source receipt",
    )
    for name, raw in files.items():
        need((folder / name).read_bytes() == raw, "changed serial inputs")
    need(
        simulate.digest(folder / "test") == tools["compiled_test"]
        and simulate.digest(folder / "build.log") == tools["compiler_log"],
        "changed build",
    )
    return json.loads(params)


def collect(mode, folder, files, batches):
    record = checked(mode, folder, files, batches)
    capture = bytearray()
    receipts = []
    for i, rows in batches.items():
        log = (folder / f"{i:02d}.log").read_bytes()
        payload = read(log, rows)
        ack = {
            "batch": i,
            "status": 0,
            "log": sha(log),
            "wire": sha(payload),
            "bytes": len(payload),
        }
        need(
            (folder / f"{i:02d}.json").read_bytes() == formatted(ack), "change to trial"
        )
        receipts.append(ack)
        capture.extend(payload)
    need(len(capture) == 296 * sum(map(len, batches.values())), "truncated session")
    return {
        **record,
        "results": receipts,
        "bytes": len(capture),
        "wire": sha(capture),
    }, bytes(capture)


def run(mode, folder):
    files, batches = prepare(mode)
    folder.mkdir(exist_ok=False, parents=True)
    for name, data in files.items():
        with (folder / name).open("xb") as f:
            f.write(data)
    print(mode, len(batches), "sources ready", flush=True)
    tools = compile_model(files, folder)
    print(mode, tools, flush=True)
    (folder / "build.json").write_bytes(
        formatted(identity(mode, files, batches, tools))
    )
    checked(mode, folder, files, batches)
    failures = []
    for i, rows in batches.items():
        path = folder / f"{i:02d}.log"
        ack = {"batch": i}
        try:
            with path.open("xb") as log:
                p = subprocess.run(
                    command(i, rows),
                    cwd=folder,
                    check=False,
                    timeout=10800,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                )
            ack["status"] = p.returncode
            need(p.returncode == 0, "serial simulator failed")
            data = read(path.read_bytes(), rows)
            ack.update(wire=sha(data), bytes=len(data))
        except (subprocess.SubprocessError, ValueError, OSError) as exc:
            ack["failure"] = type(exc).__name__
            failures.append(i)
        ack["log"] = simulate.digest(path)
        (folder / f"{i:02d}.json").write_bytes(formatted(ack))
        print(mode, i, len(rows), ack.get("wire", ack.get("failure")), flush=True)
    need(not failures, f"rejected, keep logs of all batches, failed {failures}")
    record, buf = collect(mode, folder, files, batches)
    (folder / "trial.json").write_bytes(formatted(record))
    (folder / "pins.bin").write_bytes(buf)
    return record


def verify(mode, folder):
    files, batches = prepare(mode)
    record, buf = collect(mode, folder, files, batches)
    need(
        (folder / "trial.json").read_bytes() == formatted(record)
        and (folder / "pins.bin").read_bytes() == buf,
        "wrong serial capture",
    )
    return record


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=MODES)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--verify", action="store_true")
    opt = cli.parse_args()
    report = (verify if opt.verify else run)(opt.mode, opt.folder)
    print(
        opt.mode,
        report["bytes"],
        report["wire"],
        "control injections passed. Digital only. HOLD",
    )
