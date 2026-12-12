"""Link each placed standard cell to the named capture pin or combinational cone."""

import argparse
from decimal import Decimal
import json
import re
import subprocess

from characterization.library import CMOS, FIVE
from manufacturing.records import digest, require, TOP, REPOSITORY
from .paths import Network
from .policies import EXTENSION
from .stage import BASE

LAYOUTS = ("area", *EXTENSION)
LIB = "lef/sg13cmos5l_stdcell.lef"
DIE = (202080, 154980)
OUT = BASE / "placement"


def dimensions(raw):
    require(digest(raw) == FIVE["files"][LIB], "changed standard-cell view")
    result = {}
    for name, body in re.findall(
        r"^MACRO (\w+)\n(.*?)^END \1\s*$", raw.decode(), re.M | re.S
    ):
        x, y = re.search(r"^  SIZE ([.0-9]+) BY ([.0-9]+) ;", body, re.M).groups()
        w, h = [Decimal(z) * 1000 for z in (x, y)]
        require(w == int(w) and h == 3780, "cell site geometry")
        result[name] = (int(w), int(h))
    require(len(result) > 70, "library view coverage")
    return result


def get(label, fetch=False):
    pin = json.loads((BASE / f"input/{label}.json").read_bytes())
    if fetch:
        subprocess.run(
            ["git", "fetch", "--no-tags", REPOSITORY + ".git", pin["evidence"]],
            check=True,
        )

    def raw(name):
        return subprocess.check_output(["git", "show", pin["evidence"] + ":" + name])

    manifest = raw("manifest.json")
    require(digest(manifest) == pin["manifest_sha256"], "unknown manifest")
    source = json.loads(manifest)["files"]

    def file(name):
        data = raw(name)
        require(digest(data) == source[name], "changed evidence " + name)
        return data

    net = file("submission/" + TOP + ".v")
    layout = file("final/def/" + TOP + ".def")
    metrics = json.loads(file("final/metrics.json"))
    lib = dimensions((CMOS / LIB).read_bytes())
    diagram = Network(net)
    klass = {}
    for name, (i, _) in diagram.registers.items():
        klass[name] = i // 8
    for lane in range(15):
        for wire, _, _ in diagram.cone(lane)[1]:
            gate = diagram.source[wire]
            klass[gate] = lane if gate not in klass else 16
    require(
        {k for k, v in klass.items() if v == 16} == set(diagram.overlap()["shared"]),
        "overlap classification",
    )
    text = layout.decode()
    require(
        "UNITS DISTANCE MICRONS 1000 ;" in text
        and "DIEAREA ( 0 0 ) ( 202080 154980 ) ;" in text,
        "unexpected die dimensions",
    )
    content = text.split("\nCOMPONENTS ")[1].split("\nEND COMPONENTS")[0].splitlines()
    placed = {}
    occupancy = {}
    visible = []
    for line in content[1:]:
        match = re.fullmatch(
            r"\s+- (\w+) (\w+)(?: \+ SOURCE \w+)? \+ PLACED \( (\d+) (\d+) \) (N|S|FN|FS) ;",
            line,
        )
        require(match, "placement syntax " + line[:120])
        instance, kind, x, y, _ = match.groups()
        require(
            instance not in placed and diagram.kind.get(instance) == kind,
            "gate identity " + instance,
        )
        w, h = lib[kind]
        x, y = int(x), int(y)
        require(
            0 <= x <= DIE[0] - w
            and 0 <= y <= DIE[1] - h
            and y % h == x % 480 == w % 480 == 0,
            "site bounds",
        )
        placed[instance] = kind
        occupancy.setdefault(y, []).append((x, x + w))
        if kind.startswith(("sg13cmos5l_decap", "sg13cmos5l_fill")):
            continue
        role = klass.get(
            instance, 17 if instance.startswith(("clkbuf", "clkload")) else 18
        )
        # Origin is lower left. Retain real placement rather than an inferred
        # route. Role 15 denotes the monitor, 16 a shared cone, 17 clock.
        visible.append([instance, kind.removeprefix("sg13cmos5l_"), x, y, w, role])
    for row in occupancy.values():
        row.sort()
        require(
            all(a[1] <= b[0] for a, b in zip(row, row[1:])), "overlapping components"
        )
    require(
        placed == diagram.kind
        and len(placed) == int(content[0].split()[0])
        and len(visible) == metrics["design__instance__count__stdcell"],
        "coverage mismatch",
    )
    return dict(
        layout=label,
        gds=source["submission/" + TOP + ".gds"],
        lef=FIVE["files"][LIB],
        net=digest(net),
        definition=digest(layout),
        extent_nm=list(DIE),
        height_nm=3780,
        total=len(placed),
        cells=visible,
    )


def verify(data, label):
    require(
        label in LAYOUTS
        and data["layout"] == label
        and data["extent_nm"] == list(DIE)
        and data["height_nm"] == 3780
        and data["lef"] == FIVE["files"][LIB],
        "map metadata",
    )
    instances = set()
    roles = set()
    for inst, kind, x, y, w, role in data["cells"]:
        require(
            inst not in instances
            and re.fullmatch(r"\w+", inst)
            and re.fullmatch(r"\w+", kind)
            and role in range(19)
            and 0 <= x <= DIE[0] - w
            and 0 <= y <= DIE[1] - 3780
            and y % 3780 == x % 480 == w % 480 == 0,
            "invalid placed cell",
        )
        instances.add(inst)
        roles.add(role)
    require(roles == set(range(19)), "missing block")
    panel = json.loads((BASE / "silicon-checks" / (label + ".json")).read_bytes())
    require(
        data["total"] == panel["instances"]
        and data["gds"] == panel["gds"]
        and data["net"] == panel["gates"],
        "different gate identity",
    )
    if (BASE / label / "design.json").is_file():
        design = json.loads((BASE / label / "design.json").read_bytes())
        require(
            len(data["cells"]) == design["logic_cells"]
            and data["net"] == design["netlist"],
            "timing identity",
        )
        require(
            {i for i, _, _, _, _, group in data["cells"] if group == 16}
            == set(design["overlap"]["shared"]),
            "shared cells",
        )
    return data


def read(label):
    return verify(json.loads((OUT / (label + ".json")).read_bytes()), label)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", action="store_true")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--write", action="store_true")
    p.add_argument("--layout", choices=LAYOUTS)
    args = p.parse_args()
    if args.write:
        OUT.mkdir(exist_ok=True)
    for name in (args.layout,) if args.layout else LAYOUTS:
        if args.fetch or args.raw or args.write:
            obj = verify(get(name, args.fetch), name)
            raw = (
                json.dumps(obj, separators=(",", ":"), sort_keys=True) + "\n"
            ).encode()
            dest = OUT / (name + ".json")
            if args.write and not dest.exists():
                with dest.open("xb") as out:
                    out.write(raw)
            require(raw == dest.read_bytes(), "changed placement map")
        rec = read(name)
        print(
            name,
            len(rec["cells"]),
            "logic and clock cells /",
            rec["total"],
            "placed instances",
            rec["definition"],
            flush=True,
        )
