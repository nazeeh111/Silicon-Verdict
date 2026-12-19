"""Simulate the exact seven RTL strings together and check every output byte."""

import subprocess
from concurrent.futures import ThreadPoolExecutor

from . import fixed as f
from .fixed import check, sha


def bench(r):
    lines = []
    x, y = r["x"], r["y"]
    for i, m in enumerate(f.LABELS):
        src = r["sources"][m]["rtl"]
        check(
            src.startswith("module dut(") and src.count("module dut(") == 1,
            "wrong module",
        )
        lines.append(src.replace("module dut(", f"module case_{i}(", 1))
    lines.append("""module tb;
integer n;
integer stream;
reg [7:0] a,b,expected;""")
    for i, m in enumerate(f.LABELS):
        lines.append(f"wire [7:0] q{i}; case_{i} u{i}(.a(a),.b(b),.y(q{i}));")
    lines.append(f"""
initial begin
  stream = $fopen("truth.hex","w");
  if (!stream) $fatal(1,"no output file");
  for (n = 0; n < 65536; n = n + 1) begin
    a = n[7:0];
    b = n[15:8];
    expected = {x} * a + ({y}) * b;
    #1;""")
    for i, m in enumerate(f.LABELS):
        lines.append(
            f'    if (q{i} !== expected) $fatal(1,"{m} n=%0d want=%h got=%h",n,expected,q{i});'
        )
    lines.append("""    $fwrite(stream,"%02x\\n",q0);
  end
  $fclose(stream);
  $display("PASS 65536 x 7");
  $finish;
end
endmodule
""")
    return "\n".join(lines)


def reference(r):
    x, y = r["x"], r["y"]
    return bytes((x * (n % 256) + y * (n // 256)) % 256 for n in range(65536))


def signature(r):
    return {
        "sources": {m: r["sources"][m]["source_sha256"] for m in f.LABELS},
        "bench": sha(bench(r).encode()),
        "expected": sha(reference(r)),
        "vectors": 65536,
        "cases": len(f.LABELS),
        "checks": 65536 * len(f.LABELS),
    }


def simulate(root, t, r):
    folder = root / t
    folder.mkdir(exist_ok=False, parents=True)
    (folder / "all.v").write_text(bench(r))
    subprocess.run(
        ["iverilog", "-g2012", "-s", "tb", "-o", "test", "all.v"],
        cwd=folder,
        check=True,
        timeout=300,
    )
    res = subprocess.run(
        ["vvp", "test"],
        cwd=folder,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
        timeout=900,
    )
    (folder / "test.log").write_text(res.stdout)
    check(
        res.returncode == 0 and res.stdout.splitlines().count("PASS 65536 x 7") == 1,
        t + " functional failure " + res.stdout[-480:],
    )
    actual = bytes.fromhex((folder / "truth.hex").read_text())
    check(actual == reference(r), "output stream mismatch")
    print("Icarus", t, len(actual) * 7, "comparisons", sha(actual), flush=True)
    return signature(r)


def run(data, root):
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = pool.map(
            lambda t: simulate(root, t, data["issued"][t]), data["issued"]
        )
    return {
        "checks": len(data["issued"]) * 65536 * 7,
        "device_tested": False,
        "engine": subprocess.check_output(
            ["iverilog", "-V"], text=True, stderr=subprocess.STDOUT
        ).splitlines()[0],
        "issue": f.ISSUED,
        "cases": dict(zip(data["issued"], results, strict=True)),
    }
