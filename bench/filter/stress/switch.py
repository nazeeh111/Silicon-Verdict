"""Generate, exhaust and prove the switchable arithmetic and check the reserve.

Never launches place and route. Use separate new directories for new studies.
"""

import argparse
import concurrent.futures
import itertools
import os
import subprocess
import sys
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "rtl")]
import catalog as cat
import design
import formal
import prepare
import verify

PLAN = "1b4f943035e96eb89d38ab8ffbc2c1dfe1d94ebf"
HASH = "5b7655f516e65a753b1539367c3fce775260f471241c8111eef20ff46410db29"
NAMES = cat.FILTERS
need = cat.need


def pair_id(a, b):
    return f"{a:02}-{b:02}"


def sets():
    need(cat.digest((HERE / "live.md").read_bytes()) == HASH, "changed plan")
    names = {k.rsplit("-", 1)[0] for k in verify.read("mapped.json.z")}
    previous = {
        k.rsplit("-", 2)[0]
        for src in ("train", "held")
        for k in verify.read(src + ".json.z")
    }
    symmetric = {k.rsplit("-", 1)[0] for k in verify.read("symmetric.json.z")}
    reserve = sorted(names - previous)
    need(
        len(names) == 22
        and len(symmetric) == 6
        and reserve == ["09-27", "11-15", "13-25", "17-29"],
        "unexpected reserve",
    )

    def badge(pair):
        a, b = pair
        return sha256(f"sv-phase-wire-01|{a}|{b}".encode("ascii")).digest()

    remaining = [
        p
        for p in itertools.combinations(range(3, 32, 2), 2)
        if pair_id(*p) not in names | symmetric
    ]
    return reserve, [pair_id(*p) for p in sorted(remaining, key=badge)[:6]]


def numbers(key):
    a, b = map(int, key.split("-"))
    need(
        3 <= a < b <= 31 and a % 2 == b % 2 == 1 and pair_id(a, b) == key,
        "coefficients",
    )
    return a, b


def source(key, name):
    a, b = numbers(key)
    header = """module top(input [4:0] w, x, y, z, input phase, output signed [11:0] result);
    wire [11:0] fw = {7'd0,w};
    wire [11:0] fx = {7'd0,x};
    wire [11:0] fy = {7'd0,y};
    wire [11:0] fz = {7'd0,z};
"""
    choices = {
        "Direct": f"""    wire [11:0] original = 12'd{a}*fw + 12'd{b}*fx - 12'd{b}*fy - 12'd{a}*fz;
    wire [11:0] reversed_pair = 12'd{b}*fw + 12'd{a}*fx - 12'd{a}*fy - 12'd{b}*fz;
    assign result = phase ? reversed_pair : original;
""",
        "Fold": f"""    wire [11:0] lo = phase ? v : u;
    wire [11:0] hi = phase ? u : v;
    assign result = 12'd{a}*lo + 12'd{b}*hi;
""",
        "Delta": f"""    wire [11:0] hi = phase ? u : v;
    assign result = 12'd{a}*(u+v) + 12'd{b - a}*hi;
""",
        "Butterfly": f"""    wire [11:0] both = 12'd{(a + b) // 2}*(u+v);
    wire [11:0] diff = 12'd{(b - a) // 2}*(v-u);
    assign result = phase ? both-diff : both+diff;
""",
    }
    if name != "Direct":
        header += "    wire [11:0] u = fw - fz;\n    wire [11:0] v = fx - fy;\n"
    return header + choices[name] + "endmodule\n"


def bench(key):
    code = "".join(
        source(key, m).replace("module top(", f"module trial{j}(")
        for j, m in enumerate(NAMES)
    )
    code += "module test;\ninteger i;\nreg [20:0] data;\n"
    for j in range(4):
        code += f"wire signed [11:0] r{j};\ntrial{j} f{j}(data[4:0],data[9:5],data[14:10],data[19:15],data[20],r{j});\n"
    return (
        code
        + """initial begin
 for(i=0;i<2097152;i=i+1) begin
    data=i;
    #1;
    if ((^r0===1'bx) || r0!==r1 || r0!==r2 || r0!==r3)
       $fatal(1,"different results on %h",data);
    $display("%03h",r0);
 end
end
endmodule
"""
    )


def truth(key, where):
    print(key, "integer check", flush=True)
    a, b = numbers(key)
    work = where / key / "integer"
    dest = work / "receipt.json"
    args = {
        "env": {**os.environ, "HOME": ".", "LC_ALL": "C", "TMPDIR": "."},
        "cwd": work,
    }
    text = bench(key).encode("ascii")
    if not work.exists():
        work.mkdir(parents=True)
        prepare.seal(work / "bench.sv", text)
        subprocess.run(
            ["iverilog", "-g2012", "-s", "test", "-o", "models.vvp", "bench.sv"],
            timeout=180,
            check=True,
            **args,
        )
        with (work / "words.hex").open("xb") as out:
            subprocess.run(
                ["vvp", "models.vvp"], stdout=out, timeout=7200, check=True, **args
            )
    need(prepare.read(work / "bench.sv") == text, "stale bench")
    digest = sha256()
    with prepare.no_links(work / "words.hex").open("rb") as handle:
        for sample in range(2**21):
            w = sample & 31
            x = sample >> 5 & 31
            y = sample >> 10 & 31
            z = sample >> 15 & 31
            m, n = (b, a) if sample >> 20 else (a, b)
            expected = m * w + n * x - n * y - m * z
            actual = int(handle.readline(), 16)
            if not (-1860 <= expected <= 1860 and actual == (expected & 4095)):
                raise ValueError(
                    f"different integer result at {sample}, {expected} vs {actual}"
                )
            digest.update(actual.to_bytes(2, "little"))
        need(not handle.read(), "trailing output")
    answer = {
        "inputs": 2**21,
        "words_sha256": digest.hexdigest(),
        "bench_sha256": cat.digest(text),
    }
    prepare.seal(dest, cat.encode(answer))
    print(key, "integer passed", answer, flush=True)
    return answer


def maps(key, where):
    print(key, "checking circuits", flush=True)
    path = where / key
    inputs = path / "input"
    inputs.mkdir(exist_ok=True, parents=True)
    sources = []
    for label in NAMES:
        target = inputs / (label + ".sv")
        prepare.seal(target, source(key, label).encode("ascii"))
        sources.append(target)
    record = prepare.prepare(path / "maps", sources)
    need(record["plan"]["seeds"] == list(cat.SEEDS), "seeds")
    print(key, "checked maps", cat.digest(cat.encode(record)), flush=True)
    return record


def old(base, write=True):
    records = {}
    panel = verify.read("mapped.json.z")
    for pair in sets()[0]:
        result = {}
        for m in NAMES:
            tag = pair + "-" + m
            folder = base / tag
            need(
                not list(folder.glob("seed-*"))
                and not list(folder.rglob("*.sdf"))
                and not list(folder.glob("timing*")),
                "prior result in reserve",
            )
            obj = panel[tag]
            raw = prepare.read(folder / "map.json")
            need(
                cat.digest(raw) == obj["map_sha256"]
                and design.compact(raw) == obj["graph"],
                "different reserve mapping",
            )
            need(
                prepare.read(folder / "top.v").decode("ascii")
                == obj["logic"]
                == design.rtl(*numbers(pair), m),
                "reserve source",
            )
            need(
                prepare.read(folder / "pins.pcf") == cat.pins()
                and b"PASS 2079" in prepare.read(folder / "simulation.log"),
                "reserve pin or serial mismatch",
            )
            row = formal.verify(obj["graph"], *numbers(pair))
            result[m] = {
                "map": obj["map_sha256"],
                "logic": cat.digest(obj["logic"].encode("ascii")),
                "metrics": row,
            }
        records[pair] = result
        if write:
            print(pair, "reserve 4 verified maps, no prior job", flush=True)
    return records


def main():
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cli.add_argument("action", choices=["reserve", "truth", "maps", "list"])
    cli.add_argument("directory", type=Path, nargs="?")
    cli.add_argument("--workers", type=int, choices=range(1, 5), default=1)
    opt = cli.parse_args()
    print("Fixed tasks", sets(), flush=True)
    if opt.action == "list":
        return
    if not opt.directory:
        cli.error("give a private study folder")
    if opt.action == "reserve":
        old(opt.directory)
    else:
        task = truth if opt.action == "truth" else maps
        with concurrent.futures.ThreadPoolExecutor(max_workers=opt.workers) as pool:
            data = list(pool.map(lambda k: task(k, opt.directory), sets()[1]))
        print("Verified", len(data), opt.action, "sets", flush=True)


if __name__ == "__main__":
    main()
