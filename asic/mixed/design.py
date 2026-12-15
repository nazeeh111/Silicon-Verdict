"""Generate both 124-bit mixed layouts from the exact issued programs."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLAN = "c79de3d0c02bbf7dbaa64963b72005a85fb266c478fc27c648c2f539a9cd6a21"
SOURCE = {
    "mask": "7eb2db7314695165793661ccb8c28b71885df089bbe0b1a1e62b8574937dfaf1",
    "base": "17f9019a7a5eca6312d880647007a6295734ae8df4dea992affa56897bddbadc",
}
SELECTION = {
    "product/records/mask/selected.json": "ff28d479e6258eaa3be4dba5df108370ab4ae9e9b14cece461bc3d3f6c2838d0",
    "deployment/records/shared.json": "8dc000c55b10b25c0c192b3b332867611a241b581aa5255034ab5f2ab822221d",
}
TOP = "tt_um_silicon_verdict"
BUILD = ROOT / "build/mixed"
MODES = ("mixed", "swapped")
METHODS = ("prefix", "wallace", "learned", "signed")
ORDER = {"mixed": (0, 1, 1, 0, 2, 3, 3, 2), "swapped": (1, 0, 0, 1, 3, 2, 2, 3)}
LOCK = HERE / "inputs.json"
PIN = "0ec018be732bd74233848ecc8919f4d2070a4a1c5fcce054d9db555a91885161"


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def formatted(obj):
    return (json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def write(p, data):
    p.parent.mkdir(exist_ok=True, parents=True)
    with p.open("xb") as out:
        out.write(data)


def archive(k):
    p = ROOT / "manufacturing/panels" / k / "inputs.zip"
    require(digest(p.read_bytes()) == SOURCE[k], "unknown programs")
    with ZipFile(p) as z:
        return {
            name.removeprefix("source/"): z.read(name)
            for name in z.namelist()
            if name.startswith("source/")
        }


def sources():
    tpl = archive("mask")
    chip = tpl["src/project.v"].decode()
    mux = archive("base")["src/project.v"].decode()
    header = chip[: chip.index("    wire [3:0] cmd")].replace(
        "asic/product/device.py", "asic/mixed/design.py"
    )
    attrib = chip[
        chip.index("// The following gate") : chip.index("module multiply_operator")
    ]
    body = chip[
        chip.index("module multiply_published") : chip.index("`default_nettype wire")
    ]
    dsp = mux[
        mux.index("module sv_k37x45_learned") : mux.index("module sv_k39x45_analytic")
    ]
    require(
        body.count("endmodule") == dsp.count("endmodule") == 2
        and "MIT License" in attrib,
        "truncated logic",
    )
    return header, attrib + body + "\n" + dsp + "\n`default_nettype wire\n", tpl


def rtl(mode):
    header, modules, _ = sources()
    names = ORDER[mode]
    code = [
        header,
        """    wire [3:0] cmd = uio_in[7:4];
    wire [3:0] address = uio_in[3:0];
    wire sample = (cmd == 4'd2);
    reg [2:0] count;
    reg extra;
    always @(posedge clk) begin
        if (!rst_n || (ena && cmd==4'd3)) begin
            count <= 3'b000;
            extra <= 1'b0;
        end else if (ena) begin
            if (sample) count <= {count[1:0],1'b1};
            else extra <= 1'b1;
        end
    end
    wire [7:0] slot [0:15];
    assign slot[15] = {4'ha,extra,count};
    assign uo_out = ena ? slot[address] : 8'b0;""",
    ]
    for i in range(15):
        code.append(f"    reg [7:0] q{i};\n    assign slot[{i}] = q{i};")
    code.append("    wire [15:0] mask = {q13,q12};")
    for i, k in enumerate(names[:4]):
        mod = ("multiply_proposed", "multiply_published")[k]
        code.append(f"""    wire [15:0] p{i};
    wire [15:0] ans{i} = p{i} ^ mask;
    {mod} bank{i} (.u({{q{2 * i + 1},q{2 * i}}}), .f(p{i}));""")
    for lane, k in enumerate(names[4:], 8):
        code.append(f"""    wire [7:0] f{lane};
    sv_k37x45_{METHODS[k]} lane_{lane} (.a(ui_in),.b(q{lane}),.y(f{lane}));""")
    for i in range(15):
        load = f"(cmd == 4'd1 && address == 4'd{i})"
        on_sample = ""
        if i < 8:
            load += f" || (cmd == 4'd4 && address[0]==1'b{i % 2})"
            idx = names[i // 2]
            bits = "7:0" if i % 2 == 0 else "15:8"
            on_sample = f"if (sample && address[{idx}]) q{i} <= ans{i // 2}[{bits}];\n            else "
        elif i < 12:
            load += " || cmd == 4'd5"
            on_sample = f"if (sample && address[{names[i - 4]}]) q{i} <= f{i};\n            else "
        elif i == 14:
            on_sample = "if (sample) q14 <= {q14[7:4] ^ (ui_in[7:4] | 4'h8), ui_in[3:0]};\n            else "
        code.append(f"""    always @(posedge clk) begin
        if (!rst_n) q{i} <= 8'b0;
        else if (ena) begin
            {on_sample}if ({load}) q{i} <= ui_in;
        end
    end""")
    return ("\n".join([*code, "endmodule", modules])).encode()


def population():
    docs = []
    for filename, h in SELECTION.items():
        b = (HERE.parent / filename).read_bytes()
        require(digest(b) == h, "trial selection changed")
        docs.append(json.loads(b))
    product = docs[0]["comparisons"]["u_CSAwallace_cla8/prefix"]
    dsp = docs[1]["arms"]["compiler"]
    rows = []
    for p, d in zip(
        [product["target"], *product["references"]],
        [dsp["target"], *dsp["draw"]],
        strict=True,
    ):
        a, b = d["ab"]
        c = (37 * a + 45 * b) & 255
        e = (37 * a + 45 * c) & 255
        u, v = p["u"], p["v"]
        m = ((u >> 8) * (u & 255)) ^ v
        z = ((v >> 8) * (v & 255)) ^ m
        require(
            [b, c, e] == d["states"]
            and b ^ c == 1 << d["launch"]
            and (c ^ e) >> d["bit"] & 1
            and m == p["mask"]
            and p["q2"] == z
            and (z ^ v) >> p["bit"] & 1
            and u ^ v == 1 << p["launch"],
            "invalid transfer",
        )
        rows.append(
            {
                "A": a,
                "filter": [b, c, e],
                "filter_bit": d["bit"],
                "filter_launch": d["launch"],
                "product": [u, v, z],
                "mask": m,
                "product_bit": p["bit"],
                "product_launch": p["launch"],
                "source": "draw" if rows else "target",
            }
        )
    require(
        len(rows) == 9
        and rows[0]["product"][:2] == [44474, 44475]
        and rows[0]["filter"] == [110, 46, 238],
        "unexpected cases",
    )
    return rows


def bench(mode):
    calls = "\n".join(
        f"                trial(16'd{r['product'][0]},16'd{r['product'][1]},8'd{r['A']},8'd{r['filter'][0]},j,g[3:0],0);"
        for r in population()
    )
    return (
        (HERE / "tb.sv")
        .read_text()
        .replace("FROZEN_CALLS", calls)
        .replace("SWAP_VALUE", str(int(mode == "swapped")))
        .encode()
    )


def project(mode):
    require(mode in MODES, "layout")
    part = archive("mask")
    part["src/project.v"] = rtl(mode)
    part["test/tb.sv"] = bench(mode)
    part["info.yaml"] = (
        part["info.yaml"]
        .decode()
        .replace("Silicon Verdict masked products", "Silicon Verdict " + mode)
        .replace(
            "Three replicated byte multipliers with a programmable response mask",
            "Two replicated product and filter pairs with individually enabled methods",
        )
        .encode()
    )
    part["docs/info.md"] = (
        (HERE / "protocol.md").read_text().replace("LAYOUT", mode).encode()
    )
    part["test/xunit.py"] = (
        part["test/xunit.py"]
        .replace(b"masked-product", b"selective-mixed")
        .replace(b"two_edge_product", b"two_edge_selective")
        .replace(
            b"PASS trials=288 checks=18432 guards=18",
            b"PASS trials=848 checks=54272 guards=18",
        )
    )
    require(
        b'tiles: "1x2"' in part["info.yaml"] and b"trials=848" in part["test/xunit.py"],
        "template",
    )
    return part


def emit(mode, folder):
    for name, body in project(mode).items():
        p = folder / name
        if not p.exists():
            write(p, body)
        require(p.read_bytes() == body, "existing file changed " + name)


def snapshot():
    require(digest((HERE / "plan.md").read_bytes()) == PLAN, "unregistered plan")
    return {
        "schema": "sv-mixed-design-1",
        "plan": PLAN,
        "physical": False,
        "approved": False,
        "inputs": SOURCE,
        "trials": SELECTION,
        "commands": population(),
        "mapping": {m: [METHODS[i] for i in ORDER[m]] for m in MODES},
        "files": {m: {k: digest(v) for k, v in project(m).items()} for m in MODES},
    }


def check(issue=False):
    data = formatted(snapshot())
    if issue:
        require(PIN is None, "sealed")
        write(LOCK, data)
    require(
        LOCK.read_bytes() == data and (issue or digest(data) == PIN),
        "source lock mismatch",
    )
    print("DESIGN", digest(data), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--issue", action="store_true")
    cli.add_argument("--stage", choices=MODES)
    a = cli.parse_args()
    check(a.issue)
    if a.stage:
        require(not a.issue, "verify the committed source lock first")
        emit(a.stage, BUILD / a.stage)
