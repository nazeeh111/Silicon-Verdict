"""Run the published mixed commands at settled gates and in individual OpenSTA processes."""

import argparse
import json
import subprocess
from collections import Counter
from itertools import batched
from pathlib import Path

from asic.accumulator.study import pack, unpack
from asic.deployment.conditional import inspect
from asic.mixed import delivery, design, exercise, transfer
from asic.mixed.design import digest, formatted, require, write
from asic.product.pincheck import assignments, pin
from asic.recurrence import archives, replay
from characterization.library import CMOS, FIVE, verify

from . import population as p

OUT = design.ROOT / "build/orders"
PREFIX = "audit/orders/reports/"
KEY = "feedback-orders"
PIN = "daf952c271f2135e456be2b6b27a1db3264a22f8a6e28bf5269a9fe273382adb"


def probe_text(mode, book, entries):
    text = design.bench(mode).decode().split("    initial begin")[0]
    actions = []
    tests = []
    count = 0
    for n, item in enumerate(entries):
        row = item["command"]
        require(
            row == p.stimulus(item["family"], item["candidate"]), "stimulus changed"
        )
        u, v, _ = row["product"]
        a, b = row["A"], row["filter"][0]
        actions.append(f"        trial(16'd{u},16'd{v},8'd{a},8'd{b},2,4'hf,0);")
        selected = [book["paths"][mode][k] for k in item["paths"][mode]]
        require(
            [t["lane"] for t in selected] == p.lanes(mode, item["family"]),
            "wrong lanes",
        )
        for tick in (0, 1):
            values = assignments(selected, tick)
            block = [f"                if (tests=={n + 1} && observed=={tick}) begin"]
            for name, level in values.items():
                expected = f"1'b{level}"
                if not count:
                    expected = (
                        f"({expected} ^ ($test$plusargs(\"broken\") ? 1'b1 : 1'b0))"
                    )
                block.append(
                    f'                    if ({pin(name)} !== {expected}) $fatal(1,"wrong gate {count}");'
                )
                count += 1
            block.append(
                f"                    probes=probes+{len(values)};\n                end"
            )
            tests.extend(block)
    marker = "            repeat(received) begin clk=1;#40;clk=0;#40;end"
    require(
        text.count(marker) == 1 and count > 0 and "    reg testing=0;" in text,
        "test template",
    )
    text = text.replace(
        "    reg testing=0;", "    reg testing=0;\n    integer probes=0,observed;"
    )
    text = text.replace(
        marker,
        "\n".join(
            [
                "            for(observed=0;observed<received;observed=observed+1) begin",
                *tests,
                "                clk=1;#40;clk=0;#40;",
                "            end",
            ]
        ),
    )
    n = len(entries)
    result = "\n".join(
        [
            text,
            "    initial begin",
            *actions,
            f'        if(tests!={n} || checks!={64 * n} || probes!={count}) $fatal(1,"incomplete");',
            '        $display("PASS %0d %0d %0d",tests,checks,probes);',
            "        $finish;",
            "    end",
            "endmodule",
            "`default_nettype wire",
            "",
        ]
    )
    return result.encode(), count


def gate_test(folder, net, body):
    folder.mkdir(parents=True, exist_ok=False)
    files = [CMOS / "verilog" / name for name in exercise.CELLS]
    require(
        all(
            digest(path.read_bytes()) == FIVE["files"]["verilog/" + path.name]
            for path in files
        ),
        "cell models",
    )
    write(folder / "chip.v", net)
    write(folder / "tb.sv", body)
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-DFUNCTIONAL",
            "-DSIM",
            "-DGL_TEST",
            "-s",
            "tb",
            "-o",
            "probe.vvp",
            *files,
            "chip.v",
            "tb.sv",
        ],
        cwd=folder,
        check=True,
        timeout=2000,
    )
    logs = {}
    for key, flags in (("ok", []), ("fault", ["+broken"])):
        check = subprocess.run(
            ["vvp", "probe.vvp", *flags],
            cwd=folder,
            timeout=2000,
            check=False,
            text=True,
            stderr=subprocess.STDOUT,
            stdout=subprocess.PIPE,
        )
        logs[key] = {"rc": check.returncode, "stdout": check.stdout}
    return logs


def gates(book, mode, net=None, saved=None, root=OUT):
    require((net is None) != (saved is None), "gate mode")
    report = {
        "network": book["summary"]["inputs"][mode]["netlist"],
        "models": {k: FIVE["files"]["verilog/" + k] for k in exercise.CELLS},
        "batches": [],
    }
    if net is not None:
        require(report["network"] == digest(net), "netlist")
    for i, entries in enumerate(batched(book["cases"], 32)):
        body, n = probe_text(mode, book, entries)
        logs = (
            gate_test(root / f"{mode}-pins-{i}", net, body)
            if net is not None
            else saved["batches"][i]["logs"]
        )
        normal, bad = logs["ok"], logs["fault"]
        mark = f"PASS {len(entries)} {len(entries) * 64} {n}"
        require(
            normal["rc"] == 0
            and normal["stdout"].splitlines().count(mark) == 1
            and "FATAL" not in normal["stdout"]
            and bad["rc"] != 0
            and "FATAL: tb.sv:" in bad["stdout"]
            and "wrong gate 0" in bad["stdout"]
            and "PASS" not in bad["stdout"],
            "gate check",
        )
        report["batches"].append(
            {"size": len(entries), "pins": n, "test": digest(body), "logs": logs}
        )
        print(mode, "probe", i, mark, flush=True)
    if saved is not None:
        require(saved == report, "changed probes")
    return report


def jobset(book, mode):
    paths = book["paths"][mode]
    jobs = {}
    owners = {}
    for row in book["cases"]:
        for key in row["paths"][mode]:
            x = paths[key]
            for c in p.CORNERS:
                uid = x["scripts"][c]
                query = transfer.directed(x, c, row["command"]["A"])
                require(
                    digest(query.encode()) == uid
                    and jobs.setdefault(uid, (x, query))[1] == query,
                    "wrong Tcl",
                )
                owners.setdefault(uid, set()).add((key, c))
    return jobs, owners


def evaluate(book, sta=None, fetch=False, saved=None):
    require((sta is None) != (saved is None), "select one analysis")
    if saved is None:
        verify(fetch)
    filenames = set()
    values = {}
    history = {}
    reasons = Counter()
    for mode in p.MODES:
        files = None if saved is not None else delivery.record(mode, fetch)
        filename = mode + "-pins.json"
        filenames.add(filename)
        if saved is None:
            gate = gates(book, mode, files[1])
            write(OUT / "reports" / filename, formatted(gate))
        else:
            gate = gates(book, mode, saved=json.loads(saved[PREFIX + filename]))
        history[mode] = digest(formatted(gate))
        jobs, owners = jobset(book, mode)
        values[mode] = {}
        for i, part in enumerate(batched(sorted(jobs), 200)):
            label = f"{mode}-{i:03d}"
            filename = label + ".json"
            filenames.add(filename)
            if saved is None:
                replies = replay.run(
                    sta, OUT / label, files, {k: jobs[k] for k in part}, 3
                )
                compressed = pack(replies)
                require(unpack(compressed) == replies, "lossy archive")
                write(OUT / "reports" / filename, formatted(compressed))
            else:
                replies = unpack(json.loads(saved[PREFIX + filename]))
            require(set(replies) == set(part), "response coverage")
            for k in part:
                body = replies[k]
                checks = [
                    inspect(book["paths"][mode][key], body)
                    for key, _ in sorted(owners[k])
                ]
                require(
                    all(v == checks[0] for v in checks), "inconsistent shared answer"
                )
                answer = checks[0]
                result = {
                    "status": answer["status"],
                    "fs": answer.get("required_fs"),
                    "reply": digest(body.encode()),
                }
                values[mode][k] = result
                reasons[result["status"]] += 1
            print(label, len(values[mode]), len(jobs), flush=True)
    require(sum(reasons.values()) == book["summary"]["unique_calls"], "coverage")
    doc = {
        "schema": "sv-order-return-1",
        "physical": False,
        "approved": False,
        "registration": p.PIN,
        "evidence": "conditional_static_timing",
        "coverage": dict(reasons),
        "pins": history,
        "results": values,
    }
    raw = p.encoded(doc)
    if saved is None:
        write(OUT / "reports/answers.json", raw)
    else:
        require(
            saved[PREFIX + "answers.json"] == raw
            and {PREFIX + k for k in filenames | {"answers.json"}} == set(saved),
            "raw binding",
        )
    print("COVERAGE", dict(reasons), flush=True)
    return doc


def source(raw=False, fetch=False, admit=False):
    root = p.HERE / "records"
    receipt = digest((root / (KEY + ".json")).read_bytes())
    require(receipt == PIN or (admit and PIN is None and raw), "unknown census")
    book = p.read()
    files = ["answers.json", *[m + "-pins.json" for m in p.MODES]]
    selected, proof = archives.read(KEY, files, root=root, prefix=PREFIX)
    doc = selected["answers.json"]
    require(
        doc["physical"] is doc["approved"] is False and doc["registration"] == p.PIN,
        "evidence binding",
    )
    if raw:
        rev = proof["manifest"]["head_sha"]
        for name in (
            p.BOOK,
            p.INDEX,
            p.HERE / "plan.md",
            p.HERE / "population.py",
            p.HERE / "score.py",
        ):
            archived = subprocess.check_output(
                ["git", "show", rev + ":" + str(name.relative_to(design.ROOT))],
                cwd=design.ROOT,
            )
            require(archived == name.read_bytes(), "input freeze changed")
        require(
            evaluate(book, saved=archives.raw(proof, KEY, fetch)) == doc,
            "changed response set",
        )
    else:
        for m in p.MODES:
            require(
                doc["results"][m].keys() == jobset(book, m)[0].keys()
                and doc["pins"][m] == digest(formatted(selected[m + "-pins.json"])),
                "coverage",
            )
    print("VERIFIED", receipt, doc["coverage"])
    return doc


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--sta", type=Path)
    for option in ("admit", "raw", "fetch"):
        cli.add_argument("--" + option, action="store_true")
    a = cli.parse_args()
    if a.sta:
        evaluate(p.read(), sta=a.sta.resolve(), fetch=a.fetch)
    else:
        source(a.raw or a.fetch, a.fetch, a.admit)
