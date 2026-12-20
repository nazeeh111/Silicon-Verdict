"""Link each observed register and calibration cell to its actual DEF origin."""

import re

from manufacturing.records import digest, require


def locate(body, net, census, methods):
    text = body.decode("ascii")
    require(
        re.findall(r"(?m)^UNITS DISTANCE MICRONS (\d+) ;$", text) == ["1000"],
        "DEF units",
    )
    (extent,) = re.findall(r"(?m)^DIEAREA \( 0 0 \) \( (\d+) (\d+) \) ;$", text)
    w, h = map(int, extent)
    require(
        (w, h)
        == {2: (202080, 154980), 4: (202080, 313740), 8: (419520, 313740)}.get(
            len(methods)
        ),
        "unexpected DEF outline",
    )
    (declared,) = re.findall(r"(?m)^COMPONENTS (\d+) ;$", text)
    components = text.split("COMPONENTS " + declared + " ;\n", 1)[1].split(
        "\nEND COMPONENTS", 1
    )[0]
    lines = re.findall(r"(?m)^\s*-\s+(\S+)\s+(\S+)\s+([^;]+);", components)
    require(
        len(lines) == int(declared) == len({i for i, _, _ in lines}),
        "DEF component inventory",
    )
    points = {name: (kind, data) for name, kind, data in lines}
    # Tie observed instances back to the actual routed netlist, including drive strength.
    gates = re.findall(rb"(?m)^\s*(sg13cmos5l_\w+)\s+(\w+)\s*\(", net)
    cells = {name.decode(): kind.decode() for kind, name in gates}
    require(len(gates) == len(cells), "duplicate cell")
    state = census["state"]
    extras = [*census["ordered_cells"], census["fork"], *sorted(census["branches"])]
    names = state + extras
    require(
        len(methods) in (2, 4, 8)
        and len(state) == 32 * len(methods) + 78
        and len(set(names)) == len(names) == len(state) + 143,
        "site inventory",
    )
    seen = set()

    def origin(name):
        kind, data = points[name]
        require(kind == cells[name], "gate type mismatch " + name)
        (row,) = re.findall(
            r"^\+ (?:PLACED|FIXED) \( (\d+) (\d+) \) (N|S|FN|FS)\s*$", data
        )
        x, y = int(row[0]), int(row[1])
        require(
            0 <= x < w and 0 <= y < h and (x, y) not in seen,
            "invalid or colliding origin",
        )
        seen.add((x, y))
        return [x, y, row[2]]

    xy = [origin(i) for i in state]
    lanes = []
    for lane, method in enumerate(methods):
        loc = xy[lane * 32 : lane * 32 + 32]
        x, y = zip(*(p[:2] for p in loc))
        lanes.append(
            {
                "method": method,
                "lane": lane,
                "mean_origin_nm": [sum(x) / 32, sum(y) / 32],
                "origin_bounds_nm": [min(x), min(y), max(x), max(y)],
            }
        )
    return {
        "schema": "sv-carry-placements-1",
        "def_sha256": digest(body),
        "extent_nm": [w, h],
        "total_components": len(lines),
        "state_origins_nm": xy,
        "calibration_origins_nm": {i: origin(i) for i in extras},
        "lanes": lanes,
    }
