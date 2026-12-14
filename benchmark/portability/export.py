"""Bind the offline comparison view to the exact SV4 publication."""

import argparse
import json

from audit import DATA, evidence, panel, read

TARGET = DATA.parents[2] / "docs/portability/data.js"


def export():
    report = evidence()
    frozen = read("lock.json")["test"]
    tasks = {
        key: {
            "coefficients": frozen[key]["coefficients"],
            "choices": frozen[key]["choices"],
            "circuits": circuits,
        }
        for key, circuits in panel().items()
    }
    result = {
        "tasks": tasks,
        "device_tested": report["device_tested"],
        "evidence": report["evidence"],
    }
    return ("window.SV4=" + json.dumps(result, separators=(",", ":")) + ";\n").encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    blob = export()
    if parser.parse_args().check:
        if TARGET.read_bytes() != blob:
            raise ValueError("SV4 display differs from the published records")
        print("SV4 display matches the published slacks, seeds and locked decisions")
    else:
        TARGET.write_bytes(blob)
