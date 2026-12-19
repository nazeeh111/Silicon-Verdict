"""Build each exact matrix and evaluate it on only the requested workload."""

import argparse
import gzip
import io
import struct
import subprocess
from contextlib import redirect_stdout
from hashlib import sha256
from math import ceil, floor
from pathlib import Path

from manufacturing.records import digest, formatted, require

from . import forms, gates, sources

STORE = gates.HERE / "records"
PINS = {
    "four": "b9fc1facc5f0a7d5e153262aba13e7fa190b064a3fd3a6677a0f7a545a6120f4",
    "exchange4": "81a580474a3705e2ef626875245e90060c86bfcdd9ee4ef5a09be0fd28bf714d",
}
SCALE = 500_000
PER_FF = SCALE * 10**9
ROW = struct.Struct("<12q")
K = len(forms.NAMES)
LINE = struct.Struct("<HH" + "qB" * K)
PARTS = ("train", "test")


def train(word):
    return sha256(("sv-joint|" + str(word)).encode("ascii")).digest()[0] < 64


def flips(word):
    a, b = word % 256, word // 256
    return (b ^ ((21 * a + 25 * b) % 256)).bit_count()


def words(phase):
    require(phase in PARTS, "workload")
    return [w for w in range(65536) if train(w) == (phase == "train")]


def filename(mode, phase, key):
    require(
        mode in PINS and key in sources.FAMILY[mode] and phase in PARTS, "invalid slice"
    )
    return mode + "-" + phase + "-" + key


def info(mode):
    blob = gzip.decompress((STORE / (mode + ".json.gz")).read_bytes())
    require(digest(blob) == PINS[mode], "changed projection")
    with redirect_stdout(io.StringIO()):
        return sources.verify(mode, blob)


def planes_for(mode, d):
    net, _, _ = gates.inputs(mode)
    planes, drivers, owners = gates.terminal_data(mode, net)
    require(
        drivers == d["drivers"]
        and d["owners"] == owners
        and gates.key(planes) == d["gate_response"],
        "driver set or logic changed",
    )
    return planes


def stimulus(planes):
    return b"".join(
        value.to_bytes(8192, "little")
        for name in sorted(planes)
        for value in planes[name]
    )


def coefficients(shapes):
    pairs = sorted(set().union(*(set(row) for row in shapes.values())))
    require(set(shapes) == set(forms.NAMES), "model inventory")
    result = bytearray()
    norms = [0] * K
    for i, j in pairs:
        fields = []
        for pos, name in enumerate(forms.NAMES):
            value = shapes[name].get((i, j), 0) * SCALE
            lo, hi = floor(value), ceil(value)
            fields.extend((lo, hi - lo))
            norms[pos] += abs(lo) + hi - lo
        result += LINE.pack(i, j, *fields)
    require(max(norms) < 2**63, "counter overflow")
    return len(pairs), bytes(result), norms


def executable(folder):
    folder.mkdir(exist_ok=True, parents=True)
    out = folder / "census"
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-O3",
            "-Wall",
            "-Wextra",
            "-Werror",
            str(gates.HERE / "census.cpp"),
            "-o",
            out,
        ],
        check=True,
    )
    return out


def scores(exe, planes, shapes, subset):
    require(
        subset == sorted(set(subset))
        and subset
        and 0 <= subset[0] <= subset[-1] < 65536,
        "invalid words",
    )
    count, fixed, norms = coefficients(shapes)
    data = (
        struct.pack("<III", len(planes), len(subset), count)
        + stimulus(planes)
        + fixed
        + struct.pack("<" + "H" * len(subset), *subset)
    )
    reply = subprocess.run(
        [exe], input=data, stdout=subprocess.PIPE, check=True, timeout=1800
    )
    out = reply.stdout
    require(len(out) == ROW.size * len(subset), "missing bound")
    width = [0] * K
    for row in ROW.iter_unpack(out):
        for k in range(K):
            diff = row[k + K] - row[k]
            require(0 <= diff <= count, "interval ordering")
            width[k] = max(width[k], diff)
    details = {
        "digest": digest(out),
        "rows": len(subset),
        "terms": count,
        "abs_bound": norms,
        "widest": width,
        "fixed": digest(fixed),
        "inputs": digest(data),
    }
    return out, details


def matrices(d):
    return {k: forms.derive(v["projection"]) for k, v in d["cases"].items()}


def generate(mode, phase, root):
    if phase == "test":
        from . import fitting

        fitting.verify_seal()
    selected = words(phase)
    data = info(mode)
    source = planes_for(mode, data)
    binary = executable(root / mode)
    for key in sources.FAMILY[mode]:
        circuit = data["cases"][key]
        shapes = forms.derive(circuit["projection"])
        buf, meta = scores(binary, source, shapes, selected)
        tag = filename(mode, phase, key)
        summary = {
            "model": PINS[mode],
            "planes": data["gate_response"],
            "input_hash": digest(formatted(selected)),
            "phase": phase,
            "model_order": list(forms.NAMES),
            "scale": SCALE,
            "key": key,
            "source": digest((gates.HERE / "census.cpp").read_bytes()),
            **meta,
        }
        for ext, raw in ((".bin", buf), (".json", formatted(summary))):
            out = root / (tag + ext)
            if not out.exists():
                with out.open("xb") as f:
                    f.write(raw)
            require(out.read_bytes() == raw, "earlier run differs")
        print(
            phase,
            mode,
            key,
            len(selected),
            digest(buf),
            "maximum width",
            max(meta["widest"]),
            flush=True,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=PINS)
    p.add_argument("phase", choices=PARTS)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    generate(args.mode, args.phase, args.out)
