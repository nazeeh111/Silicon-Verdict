"""Freeze the two-layout population and its order without reading a waveform."""

from collections import defaultdict
from itertools import combinations
from pathlib import Path

from ..mixed import catalog, plan
from ..model import digest, label, loads, require, sha
from ..panels import estimates
from ..recording import line

ORDER = catalog.LAYOUTS
AREA = ("voltage_mv", "temperature_c", "tolerance_mv", "tolerance_c")
GRID = ("selected", "repeats", "sweep_ps", "guard_ps")


def paths(root, key):
    here = root / "plans" / key
    return here / "plan.json", here / "procedure.txt"


def regular(file):
    require(file.is_file() and not file.is_symlink(), "expected a regular file")
    return file


def rail_protocol(f):
    energy = f["calibration"]["energy"]
    if energy is None:
        return None
    return {
        **{k: energy[k] for k in ("rail", "start_ps", "stop_ps")},
        "guard_ps": f["guard_ps"],
    }


def assign(table, seed):
    """Give each layout the first position equally often up to odd lot sizes."""
    require(type(seed) is int and 0 <= seed < 2**32, "invalid order seed")
    blocks = defaultdict(dict)
    settings = {}
    aliases = set()
    labs = {}
    panels = {}
    formats = set()
    sources = {}
    presets = {}
    for key, f in table.items():
        require(
            label(key) and key == f["run_id"] and key.casefold() not in aliases,
            "run identity",
        )
        aliases.add(key.casefold())
        die = (f["lot_id"], f["device_id"])
        lab = f["lab_id"]
        env = f["condition_id"]
        part = f["layout"]
        modes = {v["family"] for v in f["profile"]["arms"].values()}
        require(len(modes) == 1 and part in ORDER, "unknown mode")
        family = next(iter(modes))
        formats.add(f["source"])
        require(labs.setdefault(die, lab) == lab, "die relabelled at another site")
        fields = {n: f[n] for n in AREA}
        require(settings.setdefault(env, fields) == fields, "condition changed")
        pair = (lab, *die, env, family)
        require(part not in blocks[pair], "repeated run block")
        blocks[pair][part] = key
        condition = {n: f[n] for n in GRID}
        condition["energy"] = rail_protocol(f)
        require(
            panels.setdefault((family, env), condition) == condition, "different grid"
        )
        require(
            presets.setdefault(family, f["selected"]) == f["selected"],
            "different population",
        )
        hardware = f["exposure"]
        # The same integrated die must actually contain both blocks. Lane and
        # macro identities are separately checked by plan.resolve().
        hardware_id = hardware["files"]["integrated.gds"] if hardware else None
        stamp = {
            "die": hardware_id,
            "catalog": f["catalog"],
            "sources": f["sources"],
            "procedure": f["procedure"],
        }
        for what, value in stamp.items():
            require(sources.setdefault(what, value) == value, "different " + what)
        exposed = hardware["comparisons"] if hardware else None
        tag = (part, family, env)
        require(
            panels.setdefault(tag, exposed) == exposed,
            "revised prediction across devices",
        )
    require(
        len(formats) == 1 and set(formats) <= {plan.EXAMPLE, plan.EXPERIMENT},
        "mixed evidence types",
    )
    require(
        len(settings)
        == len({(e["voltage_mv"], e["temperature_c"]) for e in settings.values()}),
        "duplicate physical conditions",
    )
    for a, b in combinations(settings.values(), 2):
        require(
            abs(a["voltage_mv"] - b["voltage_mv"])
            > a["tolerance_mv"] + b["tolerance_mv"]
            or abs(a["temperature_c"] - b["temperature_c"])
            > a["tolerance_c"] + b["tolerance_c"],
            "overlapping environmental windows",
        )
    require(
        len(labs) == len({(a.casefold(), b.casefold()) for a, b in labs}),
        "ambiguous die label",
    )
    require(
        len(blocks) == len(labs) * len(settings) * len(presets)
        and all(set(v) == set(ORDER) for v in blocks.values()),
        "incomplete planned rectangle",
    )
    strata = defaultdict(list)
    for pair in blocks:
        lab, lot, _, env, family = pair
        strata[lab, lot, env, family].append(pair)
    order = []

    def roll(x):
        return digest(line([seed, x]))

    for s, rows in sorted(strata.items()):
        odd = int(roll(s), 16) % 2
        for j, pair in enumerate(sorted(rows, key=roll)):
            a, b = ORDER if (odd + j) % 2 == 0 else reversed(ORDER)
            runs = blocks[pair]
            left, right = (table[runs[mode]] for mode in ORDER)
            require(
                left["calibration"] == right["calibration"], "unmatched calibration"
            )
            for tag in left["selected"]:
                u, v = (item["profile"]["arms"][tag] for item in (left, right))
                clean = lambda r: {
                    k: w for k, w in r.items() if k not in ("lanes", "preintegration")
                }
                require(clean(u) == clean(v), "unmatched stimulus")
            order.append(
                {
                    "lab": pair[0],
                    "lot": pair[1],
                    "die": pair[2],
                    "condition": pair[3],
                    "family": pair[4],
                    "runs": runs,
                    "sequence": [runs[a], runs[b]],
                }
            )
    return {
        "seed": seed,
        "identity": sources,
        "source": next(iter(formats)),
        "conditions": settings,
        "devices": len(labs),
        "populations": presets,
        "blocks": order,
    }


def inventory(root, seed):
    folder = root / "plans"
    require(folder.is_dir() and not folder.is_symlink(), "missing plans")
    plans = {}
    pins = {}
    for d in sorted(folder.iterdir()):
        require(
            d.is_dir() and not d.is_symlink() and label(d.name), "invalid plan member"
        )
        lock, doc = paths(root, d.name)
        names = {"plan.json", "procedure.txt"}
        if (d / "integration").exists():
            pack = d / "integration"
            names.add("integration")
            require(
                pack.is_dir()
                and not pack.is_symlink()
                and {x.name for x in pack.iterdir()}
                == {*plan.FILES, "predictions.json"},
                "integration inventory",
            )
        require({x.name for x in d.iterdir()} == names, "unexpected plan files")
        pin = sha(regular(lock))
        f = plan.resolve(lock, regular(doc), pin)
        require(
            ("integration" in names) == (f["source"] == plan.EXPERIMENT),
            "wrong plan type",
        )
        plans[d.name] = f
        pins[d.name] = pin
    module = Path(__file__).parent
    checker = {
        name: sha(module / name) for name in ("roster.py", "analysis.py", "report.py")
    }
    checker["panels/estimates.py"] = sha(Path(estimates.__file__))
    return {
        "schema": "sv-crossover-1",
        "approves_acquisition": False,
        "origin_verified": False,
        "plans": pins,
        "reader": checker,
        **assign(plans, seed),
    }, plans


def freeze(root, seed):
    require(
        not any(
            (root / k).exists() or (root / k).is_symlink()
            for k in ("raw", "outcomes.json")
        ),
        "freeze before recording",
    )
    data = inventory(root, seed)[0]
    raw = line(data)
    with (root / "roster.json").open("xb") as handle:
        handle.write(raw)
    return digest(raw)


def reopen(root, pin):
    body = regular(root / "roster.json").read_bytes()
    require(digest(body) == pin, "incorrect external roster digest")
    data, plans = inventory(root, loads(body)["seed"])
    require(body == line(data), "plan, roster, or reader changed")
    return data, plans
