"""Read the actual Yosys XC7 graph, then try clock and synchronizer faults."""

import argparse
import json
from collections import Counter
from copy import deepcopy
from pathlib import Path

from port import PANELS, PINS, WRAPPER, require


def trace(m):
    ports = m["ports"]
    cells = list(m["cells"].values())
    require(set(ports) == set(PINS), "wrong package signals")

    def one(kind, **connections):
        parts = [
            c
            for c in cells
            if c["type"] == kind
            and all(c["connections"][k] == [b] for k, b in connections.items())
        ]
        require(len(parts) == 1, "missing or ambiguous " + kind)
        return parts[0]

    def bit(c, k):
        (n,) = c["connections"][k]
        return n

    def pin(name):
        (n,) = ports[name]["bits"]
        return n

    def chain_input(wire):
        return bit(one("IBUF", I=pin(wire)), "O")

    def consumers(node):
        return [
            i
            for i, c in enumerate(cells)
            for k, nets in c["connections"].items()
            if c["port_directions"][k] == "input" and node in nets
        ]

    def synchronizer(net):
        reg = m["netnames"][net]
        require(
            reg["attributes"]["async_reg"].lower() == "true", "synchronizer attribute"
        )
        q1, q2 = reg["bits"]
        first = one("FDRE", Q=q1, R="0", CE="1")
        last = one("FDRE", Q=q2, D=q1, R="0", CE="1")
        require(
            consumers(q1) == [cells.index(last)] and consumers(q2),
            "unisolated first sampler",
        )
        return bit(first, "D")

    ref = bit(one("IBUFDS", I=pin("SYSCLK_P"), IB=pin("SYSCLK_N")), "O")
    source = one("MMCME2_BASE", CLKIN1=ref, RST="0", PWRDWN="0")
    params = source["parameters"]
    require(
        (
            float(params["CLKIN1_PERIOD"]),
            float(params["CLKFBOUT_MULT_F"]),
            int(params["DIVCLK_DIVIDE"], 2),
            float(params["CLKOUT0_DIVIDE_F"]),
        )
        == (5, 9, 2, 75),
        "clock divider",
    )
    one("BUFG", I=bit(source, "CLKFBOUT"), O=bit(source, "CLKFBIN"))
    clock = bit(one("BUFG", I=bit(source, "CLKOUT0")), "O")
    clrn = bit(one("INV", I=bit(source, "LOCKED")), "O")
    q = "1"
    startup = []
    for _ in range(4):
        reg = one("FDCE", D=q, C=clock, CE="1", CLR=clrn)
        require(reg["parameters"]["INIT"] == "0", "startup setting")
        q = bit(reg, "Q")
        startup.append(q)
    require(
        len(set(startup)) == 4 and all(len(consumers(x)) == 1 for x in startup[:3]),
        "startup chain",
    )
    kinds = Counter(c["type"] for c in cells)
    require(
        set(kinds)
        <= {
            "IBUF",
            "OBUF",
            "IBUFDS",
            "BUFG",
            "MMCME2_BASE",
            "INV",
            "MUXF7",
            "MUXF8",
            "FDCE",
            "FDRE",
            "FDSE",
            "RAM32M",
            "CARRY4",
            "$scopeinfo",
            *(f"LUT{i}" for i in range(1, 7)),
        },
        "unreviewed cell type",
    )
    require(kinds["BUFG"] == 2 and kinds["FDCE"] == 4, "clock topology")
    for c in cells:
        kind = c["type"]
        if kind.startswith("FD") or kind == "RAM32M":
            require(
                bit(c, "WCLK" if kind == "RAM32M" else "C") == clock,
                "wrong clock domain",
            )
    rx = chain_input("UART_RX")
    require(
        synchronizer("demo.receiver.sync") == rx and len(consumers(rx)) == 1,
        "RX first stage",
    )
    reset = chain_input("CPU_RESET")
    trigger = synchronizer("demo.button")
    lut = one("LUT2", O=trigger)
    inputs = [bit(lut, "I0"), bit(lut, "I1")]
    require(
        set(inputs) == {reset, q}
        and len(consumers(trigger)) == len(consumers(reset)) == 1,
        "button and lock",
    )
    mask = int(lut["parameters"]["INIT"], 2)
    require(mask == 1 << (1 << inputs.index(q)), "button active polarity")
    return {
        "startup": 4,
        "uart": 2,
        "button": 2,
        "registers": sum(kinds[k] for k in kinds if k.startswith("FD")),
        "ram_clocks": kinds["RAM32M"],
        "pfd_mhz": 100,
        "vco_mhz": 900,
        "clkout_mhz": 12,
    }


def faults(m):
    for fault in ("feedback", "divider", "polarity", "consumer", "async"):
        candidate = deepcopy(m)
        net = candidate["netnames"]
        cells = candidate["cells"]
        if fault == "feedback":
            cells["source"]["connections"]["CLKFBIN"] = ["0"]
        if fault == "divider":
            cells["source"]["parameters"]["CLKOUT0_DIVIDE_F"] = "74.0"
        if fault == "polarity":
            c = cells["input_pair"]["connections"]
            c["I"], c["IB"] = c["IB"], c["I"]
        if fault == "consumer":
            one = next(c for c in cells.values() if c["type"] == "OBUF")
            one["connections"]["I"] = [net["demo.receiver.sync"]["bits"][0]]
        if fault == "async":
            net["demo.button"]["attributes"]["async_reg"] = "false"
        try:
            trace(candidate)
        except ValueError:
            continue
        raise AssertionError("accepted " + fault)


def read(directory):
    return json.loads((directory / "mapped.json").read_bytes())["modules"][WRAPPER]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("--panel", choices=PANELS)
    opts = parser.parse_args()
    for label in [opts.panel] if opts.panel else PANELS:
        module = read(opts.build / label)
        print(label, trace(module))
        faults(module)
        print("PASS rejected five wiring faults")
