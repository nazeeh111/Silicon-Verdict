"""Check the electrical tap identity separately from two-state equivalence."""

from asic.carryspan.proof import isolated_topology
from benchmark.trace.bitproof import Diagram
from characterization.library import LIB
from manufacturing.records import digest, formatted, require

from .. import proof
from ..bypass import mapping, verify
from ..encoded import mapped_proof
from . import stage


def topology(graph, pick):
    return isolated_topology(graph, 64, direct_bypass=pick)


def transition(graph, base):
    d = Diagram()
    pins, old = verify.variables(d)
    expected, pads = mapped_proof.reference(d, pins, old, base, 8)
    new, out = graph.actual(d, pins, old)
    require(
        len(new) == 142 and len(out) == 24 and new == expected and out == pads,
        "different state or output",
    )
    return d, pins, old, new


def validate(net, mode):
    lib = mapping.LIB.read_bytes()
    require(
        digest(lib) == mapping.LIBERTY
        and lib.replace(b"sg13cmos5l", b"sg13g2") == LIB["tt"].read_bytes(),
        "liberty identity",
    )
    base, pick = stage.split(mode)
    graph = proof.Network(net.decode("ascii"))
    census = topology(graph, pick)
    d, pins, old, new = transition(graph, base)
    witnesses = {}
    for gate in ("bypass_gate", "arithmetic_gate"):
        connections = graph.cells[gate][2]
        hold = connections["B"]
        try:
            connections["B"] = "1'h0"
            altered, _ = graph.actual(d, pins, old)
        finally:
            connections["B"] = hold
        for j in (31, 63):
            v = d.witness(d.gate("^", new[j], altered[j]))
            require(
                d.evaluate(new[j], v) != d.evaluate(altered[j], v), "surviving mutation"
            )
            witnesses[f"{gate}/{j}"] = hex(v)

    # Retap by one stage in memory. The sums must still agree while the
    # independent structural test must fail on this same changed graph.
    wire = graph.cells["bypass_gate"][2]
    original = wire["A"]
    try:
        wire["A"] = graph.cells[f"delay_{pick - 1:03d}"][2]["X"]
        transition(graph, base)
        try:
            topology(graph, pick)
        except ValueError as err:
            require("missing or extra branch" in str(err), "unrelated rejection")
        else:
            raise ValueError("one-stage substitution accepted")
    finally:
        wire["A"] = original
    require(topology(graph, pick) == census, "mutation restoration")
    return census, {
        "free_bits": len(pins) + len(old),
        "next_bits": len(new),
        "outputs": 24,
        "topology_sha256": digest(formatted(census)),
        "counterexamples": witnesses,
        "substitute_stage": pick - 1,
        "substitute_logic_equal": True,
        "substitute_route_rejected": True,
    }
