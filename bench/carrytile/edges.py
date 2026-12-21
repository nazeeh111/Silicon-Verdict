"""Inject read pulses in Icarus using concrete edge histories and routed IHP cells.

This calculation never calls the decision diagram or its register map. All
comparisons are on public pins. The generated stream includes the four symbolic
witness settings, both paper examples and two controls with inhibit set.
"""

import argparse
import json
import subprocess
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory

from manufacturing.records import formatted

from . import read
from .read import HERE, digest, require

SYMBOLIC = "8171e75e52944de16ac7b110a34e82462050631c1fc69a670baa3433d8361e6d"
CASES = ("add_hidden", "add_visible", "bypass_hidden", "bypass_visible")
C1 = (0xC1, 0xAD)
STAGES = ("armed", "pending", "done")


def inputs():
    raw = (HERE / "records" / "symbolic.json").read_bytes()
    require(digest(raw) == SYMBOLIC, "unexpected symbolic proof")
    cases = json.loads(raw)["cases"]
    states = cases["carrytile"]["conditions"]
    require(all(s["conditions"] == states for s in cases.values()), "witness differs")
    result = {}
    for key in CASES:
        ex = states[key]["example"]
        params = tuple(ex[k] for k in ("a", "q", "carry", "inhibit", "bypass"))
        a, q, c, held, copy = params
        new = c ^ (1 - held)
        y = new * 0xFFFFFFFF if copy else (a + q + new) % 2**32
        require(
            (q == y) == key.endswith("hidden")
            and bool(copy) == key.startswith("bypass"),
            "alias witness",
        )
        result[key] = params
    result.update(
        {
            "trial_253": (0, 0x7FFFFFFF, 1, 0, 0),
            "trial_261": (0, 0xFFFFFFFF, 1, 0, 0),
            "held_add": (0x35AC9E71, 0x0FC383CF, 1, 1, 0),
            "held_bypass": (0xCFFA9669, 0x7DF271C8, 0, 1, 1),
        }
    )
    return result


def histories():
    yield "omitted", (), 0xD1, 0, 0
    yield "short", (C1,), 0xD2, 0, 0
    yield "complete", (C1, C1), 0xD4, 0, 0xAD
    yield "long", (C1, C1, C1), 0xD4, 1, 0xAD
    yield "token_AC", (C1, (0xC1, 0xAC)), 0xD4, 0, 0xAC
    for k, name in enumerate(STAGES):
        for addr in range(27):
            yield (
                f"{name}_{addr:02x}",
                (C1,) * k + ((addr, 0),),
                (0xD1, 0xD8, 0xD4)[k],
                0,
                0xAD if k == 2 else 0,
            )


def program():
    """Build hex steps directly. The controller does not receive the expected output."""
    cases = inputs()
    clock = read_count = 0
    scan = [f"2{k:02x}00\n" for k in range(27)]
    read_both = scan + scan[::-1]
    code = []
    records = []
    for key, (a, q, c, held, copy) in cases.items():
        setting = 15 + 128 * copy + 64 * held
        preload = ["10000\n"] * 3
        for cmd, val in ((148, a), (144, q)):
            for j in range(4):
                preload.append(f"3{cmd + j:02x}{(val >> (8 * j)) & 255:02x}\n")
        preload += [f"3980{c}\n"] + [f"3c0{setting:02x}\n"] * 2

        def bank(st, x, prev, word, tok, count, a=a, setting=setting):
            ref = 65535 if st == 0xD4 and x else 0
            return pack(
                "<II8xIBBHBBB",
                word,
                word,
                a,
                164 + prev * 2 + x,
                setting,
                ref,
                tok,
                count,
                st,
            )

        before = bank(0xD1, c, 0, q, 0, 0)
        for name, commands, status, extra, token in histories():
            code.extend(preload)
            code.extend(read_both)
            code.extend(f"3{cmd:02x}{data:02x}\n" for cmd, data in commands)
            code.extend(read_both)
            clock += len(preload) + len(commands)
            read_count += 108
            now = c ^ (1 - held) if status != 0xD1 else c
            prev = c if status != 0xD1 else 0
            value = q
            if status == 0xD4:
                value = now * 0xFFFFFFFF if copy else (q + a + now) % 2**32
            after = bank(status, now, prev, value, token, extra)
            records.append((key, name, before + before[::-1] + after + after[::-1]))
    require(
        len(records) == 688 and len(code) == clock + read_count and read_count == 74304,
        "read pulse population",
    )
    return "".join(code).encode(), clock, read_count, records


def validate(data, records):
    require(len(data) == 108 * len(records), "extra or missing edge records")
    observed = {}
    for offset, (case, key, want) in enumerate(records):
        raw = data[offset * 108 : (offset + 1) * 108]
        require(raw == want, f"read pulse mismatch {case} {key} {raw.hex()}")
        observed.setdefault(case, {})[key] = raw[54:81]
    for case, banks in observed.items():
        require(len(banks) == 86, "duplicate or missing condition " + case)
        for addr in range(27):
            require(
                banks[f"armed_{addr:02x}"] == banks["omitted"]
                and banks[f"done_{addr:02x}"] == banks["complete"]
                and banks[f"pending_{addr:02x}"] == banks["short"][:-1] + bytes([0xD8]),
                "read-pulse observation " + case,
            )
        for key, byte in (("token_AC", 24), ("long", 25)):
            different = [j for j in range(27) if banks[key][j] != banks["complete"][j]]
            require(different == [byte], "positive control " + key)
    return len(observed)


def execute(mode, net, folder, hexcode, edges, nreads):
    from . import simulate

    # Keep the same observer. Only the step bound and exit counters change.
    original = (HERE / "stopped.sv").read_bytes()
    require(digest(original) == simulate.BENCH, "observer changed")
    bench = original.replace(b"61776", str(edges).encode()).replace(
        b"427680", str(nreads).encode()
    )
    files, meta = simulate.sources(
        "routed", net, {"stopped.sv": bench, "steps.hex": hexcode}
    )
    args = meta["compile"]
    old = f"-DSTEPS={simulate.STEPS}"
    require(args.count(old) == 1, "unexpected compiler command")
    args[args.index(old)] = f"-DSTEPS={edges + nreads}"
    for name, data in files.items():
        simulate.save(folder / name, data)
    for label in ("compile", "run"):
        p = subprocess.run(
            meta[label], cwd=folder, check=False, capture_output=True, timeout=1200
        )
        require(
            p.returncode == 0, f"{mode} {label} failed {(p.stdout + p.stderr)[-320:]!r}"
        )
        meta[label + "_log"] = [digest(p.stdout), digest(p.stderr)]
        if label == "run":
            require(
                p.stdout.splitlines().count(
                    f"PASS pulses={edges} bytes={nreads}".encode()
                )
                == 1,
                "incomplete pulse scan",
            )
    require(
        all(data == (folder / name).read_bytes() for name, data in files.items()),
        "changed inputs",
    )
    return (folder / "banks.bin").read_bytes(), meta


def run(modes, out, fetch):
    from . import simulate

    simulate.verify(fetch)
    hexcode, edges, nreads, records = program()
    out.mkdir(parents=True, exist_ok=False)
    for mode in modes:
        net = simulate.delivery.gates(mode, fetch)
        with TemporaryDirectory(dir=out.parent, ignore_cleanup_errors=True) as tmp:
            data, meta = execute(mode, net, Path(tmp), hexcode, edges, nreads)
        simulate.save(out / (mode + ".bin"), data)
        size = validate(data, records)
        report = {
            "schema": "sv-read-pulse-1",
            "mode": mode,
            "physical": False,
            "approved": False,
            "decision": "HOLD",
            "proof": SYMBOLIC,
            "bench": meta,
            "bytes": nreads,
            "pulses": edges,
            "steps_sha256": digest(hexcode),
            "answer_sha256": digest(data),
            "cases": size,
            "histories": len(records),
        }
        simulate.save(out / (mode + ".json"), formatted(report))
        print(mode, len(records), edges, nreads, digest(data), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    layouts = [x for group in read.GROUPS.values() for x in group]
    parser.add_argument("--mode", choices=layouts)
    parser.add_argument("--out", type=Path, default=Path("build/carryline-reports"))
    parser.add_argument("--fetch", action="store_true")
    arg = parser.parse_args()
    run([arg.mode] if arg.mode else layouts, arg.out, arg.fetch)
