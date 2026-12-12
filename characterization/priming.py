"""Prove capture prefixes and break the priming path as a negative control."""

from pathlib import Path
import hashlib
import json
import subprocess
from library import HERE, ROOT


def prove():
    dest = ROOT / "build" / "priming"
    dest.mkdir(parents=True, exist_ok=True)
    content = (ROOT / "src/project.v").read_text()
    clause = "((cmd == 3'd5) || (cmd == 3'd6))"
    if content.count(clause) != 1:
        raise ValueError("source drift")
    bad = content.replace(clause, "(cmd == 3'd6)")
    (dest / "missing_prime.v").write_text(bad)
    proofs = []
    for stop, broken in [(7, False), (8, False), (9, False), (7, True)]:
        design = "missing_prime.v" if broken else "../../src/project.v"
        args = [
            f"read_verilog {design} ../../characterization/priming.v",
            f"chparam -set STOP {stop} prefix_check",
            "prep -top prefix_check -flatten",
            "memory_map",
            "opt",
            f"sat -verify -seq {stop + 1} -prove-skip {stop} -prove mismatch 0 -show phase,saved,target,address,all_lanes",
        ]
        log = dest / f"{stop}_{broken}.log"
        with log.open("wb") as out:
            rc = subprocess.run(
                ["yosys", "-p", "; ".join(args)],
                cwd=dest,
                stdout=out,
                stderr=subprocess.STDOUT,
                timeout=3600,
            ).returncode
        body = log.read_text()
        if broken:
            if rc == 0 or (
                "SAT proof finished - model found: FAIL" not in body
                and "proof did fail" not in body
            ):
                raise ValueError("missing priming not detected or unrelated failure")
        elif rc != 0 or "SAT proof finished - no model found: SUCCESS" not in body:
            raise ValueError(f"proof failed, see {log}")
        proofs.append(
            {
                "enabled_clocks": stop - 1,
                "omitted_priming": broken,
                "verdict": "counterexample" if broken else "equivalent",
            }
        )
        print(proofs[-1], flush=True)
    result = {
        "evidence": "bounded_symbolic",
        "checks": proofs,
        "rtl": hashlib.sha256(content.encode()).hexdigest(),
        "proof": hashlib.sha256((HERE / "priming.v").read_bytes()).hexdigest(),
    }
    (dest / "receipt.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    prove()
