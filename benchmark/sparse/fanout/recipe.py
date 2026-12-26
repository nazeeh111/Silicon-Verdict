"""One predeclared change to the clock-tree command across the entire job list."""

from hashlib import sha256

from benchmark.product.sources import put

from ..program import BUILD, HERE, need, sha

PLAN = "f443954f19c19fa665be287c3b1984764928dd01c73e79ffc7c7809f27f2185f"
REGISTERED = "33109259187431429e06eaa989c14e4735bf88d5"
PARENT = "dd73aec0a8dc8679922cba2fc44b7cd296349cfa9d39d8ce67983289e7a95f04"
GROUPS = tuple("fanout-" + letter for letter in "abcd")
ORIGINAL = "    -sink_clustering_enable -sink_clustering_max_diameter 45"
CHANGE = (
    "    -sink_clustering_enable -sink_clustering_size 6 -sink_clustering_max_diameter 45"
    " -distance_between_buffers 38 -branching_point_buffers_distance 1 -dont_use_dummy_load"
)


def phase(name):
    need(name in GROUPS, "unknown clock-tree group")
    return f"route{GROUPS.index(name)}"


def script():
    path = HERE / "route.tcl"
    need(
        sha(path) == PARENT and sha(HERE / "fanout/plan.md") == PLAN,
        "changed clock recipe or registration",
    )
    prior = path.read_text()
    need(
        prior.count(ORIGINAL) == 1 and prior.count("clock_tree_synthesis") == 1,
        "CTS command mismatch",
    )
    return prior.replace(ORIGINAL, CHANGE)


def install(route):
    need(route in tuple(map(phase, GROUPS)), "rerouting only")
    target = BUILD / "fanout.tcl"
    put(target, script().encode())
    return target


if __name__ == "__main__":
    print("Clock intervention", sha256(script().encode()).hexdigest(), REGISTERED)
