"""Enumerate every held input against a separate integer definition and three RTLs."""

import argparse
import hashlib
import json
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
GROUPS = {
    "clamp": (
        19,
        10,
        ("Extended", "Signs", "Biased"),
        "word[8:0], word[17:9], word[18]",
        "[8:0]",
        "[9]",
    ),
    "complex": (
        20,
        22,
        ("Four", "Sums", "Mix"),
        "word[4:0], word[9:5], word[14:10], word[19:15]",
        "[10:0]",
        "[21:11]",
    ),
    "mask": (16, 10, ("Loop", "Tree", "Packed"), "word", "[4:0]", "[8:5]", "[9]"),
}


def require(condition, note):
    if not condition:
        raise ValueError(note)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def signed(word, n):
    value = word & ((1 << n) - 1)
    return value - (1 << n) if value >= (1 << (n - 1)) else value


def reference(case, w):
    if case == "clamp":
        a, b = signed(w, 9), signed(w >> 9, 9)
        value = a - b if w >> 18 else a + b
        bounded = min(255, max(-256, value))
        return (bounded & 511) | ((value != bounded) << 9)
    if case == "complex":
        a, b, c, d = (signed(w >> j, 5) for j in (0, 5, 10, 15))
        return ((a * c - b * d) & 2047) | (((a * d + b * c) & 2047) << 11)
    if case == "mask":
        first = (w & -w).bit_length() - 1 if w else 0
        return w.bit_count() | (first << 5) | (int(w != 0) << 9)
    raise ValueError(case)


def generate(name):
    bits, width, methods, args, *outputs = GROUPS[name]
    sources = []
    calls = []
    digests = {}
    for i, variant in enumerate(methods):
        raw = (HERE / "cases" / name / (variant + ".sv")).read_bytes()
        digests[variant] = sha(raw)
        source = raw.decode("ascii")
        require(source.count("module top(") == 1, "module name")
        sources.append(source.replace("module top(", f"module d{i}("))
        wires = ", ".join(f"v{i}" + suffix for suffix in outputs)
        calls.append(
            f"  wire [{width - 1}:0] v{i};\n  d{i} candidate{i}({args}, {wires});"
        )
    tb = (
        "\n".join(sources)
        + f"""
module test;
  integer i;
  reg [{bits - 1}:0] word;
"""
        + "\n".join(calls)
        + f"""
  initial begin
    for(i=0;i<{1 << bits};i=i+1) begin
      word=i;
      #1;
      if ((^v0===1'bx) || v0!==v1 || v1!==v2)
        $fatal(1,"disagreement at word %h: %h %h %h",word,v0,v1,v2);
      $display("%h", v0);
    end
  end
endmodule
"""
    )
    return tb, digests


def run(dest, name):
    bits, width, *_ = GROUPS[name]
    source, digests = generate(name)
    work = dest / name
    work.mkdir()
    (work / "check.sv").write_text(source, encoding="ascii")
    env = {**os.environ, "HOME": ".", "TMPDIR": ".", "LC_ALL": "C"}
    subprocess.run(
        ["iverilog", "-g2012", "-s", "test", "-o", "sim.vvp", "check.sv"],
        cwd=work,
        env=env,
        timeout=240,
        check=True,
    )
    with (work / "values.hex").open("xb") as fd:
        status = subprocess.run(
            ["vvp", "sim.vvp"], cwd=work, env=env, timeout=7200, stdout=fd, check=False
        )
    if status.returncode:
        raise ValueError(
            (work / "values.hex").read_bytes()[-250:].decode(errors="replace")
        )
    digest = hashlib.sha256()
    with (work / "values.hex").open("rb") as reads:
        for word in range(1 << bits):
            actual = int(reads.readline(), 16)
            expected = reference(name, word)
            if actual != expected:
                raise ValueError(
                    f"{name} at {word:x}. Expected {expected:x}, got {actual:x}."
                )
            digest.update(actual.to_bytes((width + 7) // 8, "little"))
        require(not reads.read().strip(), "unexpected simulator output")
    return {
        "assignments": 1 << bits,
        "output_bits": width,
        "rtl_sha256": digests,
        "word_sha256": digest.hexdigest(),
        "bench_sha256": sha(source.encode("ascii")),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True)
    rows = {}
    for name in GROUPS:
        print("Exhausting", name, flush=True)
        rows[name] = run(out, name)
        print(name, rows[name]["assignments"], rows[name]["word_sha256"], flush=True)
    result = (json.dumps(rows, sort_keys=True, indent=2) + "\n").encode("ascii")
    with (out / "truth.json").open("xb") as file:
        file.write(result)
    ref = HERE / "truth.json"
    if ref.exists():
        require(result == ref.read_bytes(), "different truth or source")
    print("Verified all held inputs and variants.", sha(result))


if __name__ == "__main__":
    main()
