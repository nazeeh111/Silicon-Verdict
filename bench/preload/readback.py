"""Restore stopped bytes from orders or compare a fresh, unaltered simulator output."""

import argparse
import json
from pathlib import Path

from . import evidence
from . import verify as v
from .spread import certificate
from .spread import evidence as repeated

UNIFORM = tuple(evidence.RESULTS)
CASES = (*UNIFORM, *repeated.DIGESTS)


def reference(case):
    if case in UNIFORM:
        path, pin = v.HERE / f"{case}.json", evidence.RESULTS[case]
    else:
        path = certificate.HERE / f"{case}-gate.json"
        pin = repeated.DIGESTS[case]
    return json.loads(v.pinned(path, pin))


def expand(words):
    """Compute each stopped register bank directly, without the compiler."""
    out = bytearray()
    for x in words:
        b, a = divmod(x, 256)
        product = (a * b) ^ 0xD009
        filt = (37 * a + 45 * b) % 256
        before = bytes((a, b)) * 4 + bytes((b,)) * 4 + bytes.fromhex("09 d0 00 a0")
        after = (
            product.to_bytes(2, "little") * 4
            + bytes((filt,)) * 4
            + bytes((9, 208, a | 128, 161))
        )
        out.extend(before * 2 + after * 2)
    out.extend((bytes(12) + bytes.fromhex("09 d0 00 a0")) * 2)
    return bytes(out)


def compare(expected, actual):
    v.require(len(expected) == len(actual), "incorrect stopped byte count")
    if actual != expected:
        pos = next(j for j, value in enumerate(actual) if expected[j] != value)
        raise ValueError(
            f"stopped byte {pos} at scan {pos // 16}, slot {pos % 16} differs"
        )


def confirm(case, ref, words, payload):
    v.require(
        ref["decision"] == "HOLD"
        and ref["physical"] is ref["approved"] is False
        and ref["read_bytes"] == len(payload) == 64 * len(words) + 32
        and ref["n_launches"] == len(words)
        and ref["ordered_words"] == v.digest(v.encode(words))
        and ref["readback"] == ref["reply_bytes"] == v.digest(payload),
        "wrong trace or experiment " + case,
    )


def recovered(cases):
    cache = {}
    for case in cases:
        ref = reference(case)
        key = ref["ordered_words"]
        if key not in cache:
            if case in UNIFORM:
                words = v.audit()[0]
            else:
                words = certificate.materialize(ref["repeated"], ref["extra"])[0]
            cache[key] = (words, expand(words))
        words, data = cache[key]
        confirm(case, ref, words, data)
        yield case, ref, data


def compare_run(case, ref, data, folder):
    # Check identity as well as the bytes. The uniform traces have identical
    # response contents even when simulated on different implementations.
    filename = "run.json" if case in UNIFORM else "result.json"
    v.require(
        (folder / filename).read_bytes() == v.package(ref),
        "wrong simulator receipt",
    )
    compare(data, (folder / "observed.bin").read_bytes())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    action = p.add_mutually_exclusive_group()
    action.add_argument("--recover", type=Path, help="fresh directory, derived bytes")
    action.add_argument(
        "--compare",
        nargs=2,
        metavar=("CASE", "SIMULATOR_DIR"),
        help="check the raw simulation file and receipt for " + ", ".join(CASES),
    )
    args = p.parse_args()
    cases = CASES
    if args.compare:
        name, folder = args.compare
        if name not in cases:
            p.error("unknown simulation")
        cases = (name,)
    if args.recover:
        args.recover.mkdir(parents=True, exist_ok=False)
    total = 0
    for case, ref, data in recovered(cases):
        if args.compare:
            compare_run(case, ref, data, Path(folder))
        if args.recover:
            with (args.recover / f"{case}.reconstructed.bin").open("xb") as stream:
                stream.write(data)
        print(case, len(data), ref["readback"])
        total += len(data)
    print(
        total,
        "simulated bytes",
        "compared" if args.compare else "reconstructed",
        "from launch orders. No physical samples. HOLD",
    )


if __name__ == "__main__":
    main()
