"""Check the two IHP input-pad model revisions against their own Liberty grids."""

from concurrent.futures import ThreadPoolExecutor
from itertools import product

from characterization.transient import cone
from characterization.transient import simulator as sim
from manufacturing.records import digest, formatted, require

from . import references as ref

GRID = list(product(ref.RELEASES, sim.VIEWS, (120, 480, 2400), (24, 96, 240)))
SOLVE = {"base": ("1e-4", "5"), "fine": ("2e-5", "2.5")}


def tag(key, corner, slew, load):
    return f"pad-{key}-{corner}-{slew:04}-{load:03}"


def deck(key, corner, slew, load, quality):
    require((key, corner, slew, load) in GRID, "unregistered pad test")
    v, t = sim.VIEWS[corner]
    vi = ref.IO[corner]
    rel, dt = SOLVE[quality]
    pins = cone.drive(
        0, "pad", "inputpin", [(0, 0), (4000, 1), (12000, 0)], vi, slew * 1.25
    )
    cols = ["pad", "out", "core_current", "io_current"]
    return (
        f"""Historical carrier IO study {key} {corner} {quality}
{ref.preamble(corner)}
.temp {t}
.option reltol={rel} abstol=1e-14 vntol=1e-7
{ref.schematic(key)[0]}
Vcore rail 0 {v}
Vio io 0 {vi}
{pins}
{ref.driver(key, "inputpin", "response")}
Ccase response 0 {load}f
.control
set wr_singlescale
set numdgt=11
tran {dt}p 19n 0 {dt}p
wrdata raw.dat v(inputpin) v(response) i(Vcore) i(Vio)
echo SV_TRANSIENT_COMPLETE
quit
.endc
.end
""",
        cols,
    )


def score(rows, corner, slew):
    supply = float(sim.VIEWS[corner][0])
    io = float(ref.IO[corner])
    require(abs(rows[-1][0] * 1e12 - 19000) < 0.01, "short input trace")

    def crossings(idx, v, rising):
        return [sim.crossing(rows, idx, v * n / 10, rising) for n in (1, 5, 9)]

    events = {}
    issue = []
    for index, name, v in [(1, "input", io), (2, "output", supply)]:
        for rising, mode in ((True, "rise"), (False, "fall")):
            xs = crossings(index, v, rising)
            events[name + "_" + mode] = [[round(x * 1000) for x in row] for row in xs]
            if any(len(row) != 1 for row in xs):
                issue.append(name + "_" + mode)
    levels = [cone.level(rows, 2, supply, t) for t in (500, 8000, 18500)]
    if levels != [0, 1, 0]:
        issue.append("output_state")
    rec = {"crossings_fs": events, "logic": levels, "errors": issue}
    if issue:
        return rec
    a = {}
    for direction, mid in (("rise", 4000000), ("fall", 12000000)):
        lo, half, hi = [x[0] for x in events["input_" + direction]]
        require(
            abs(half - mid) <= 1 and abs(abs(hi - lo) - slew * 1000) <= 2,
            "incorrect pad ramp",
        )
        x, y, z = [x[0] for x in events["output_" + direction]]
        require((x < y < z) if direction == "rise" else (z < y < x), "edge order")
        a["cell_" + direction] = y - half
        a[direction + "_transition"] = abs(z - x)
    a["stretch_fs"] = a["cell_fall"] - a["cell_rise"]
    return dict(rec, observed_fs=a)


def compare(pair, reference):
    require(set(pair) == set(SOLVE), "two solver settings")
    refvals = dict(
        reference, stretch_fs=reference["cell_fall"] - reference["cell_rise"]
    )
    if any(r["errors"] for r in pair.values()):
        return {"status": "unresolved", "liberty_fs": refvals}
    a, b = [pair[q]["observed_fs"] for q in SOLVE]
    span = max(abs(a[k] - b[k]) for k in refvals)
    delta = {k: a[k] - v for k, v in refvals.items()}
    return {
        "status": "stable" if span <= 5000 else "tolerance_disagreement",
        "largest_shift_fs": span,
        "liberty_fs": refvals,
        "transient_minus_table_fs": delta,
    }


def generate():
    ref.verify(True)
    sim.OUT.mkdir(exist_ok=True, parents=True)
    tools = sim.tools()
    details = {
        k: digest((sim.BIN / (k + ".osdi")).read_bytes()) for k in ("r3_cmc", "mosvar")
    }
    print("Additional models", details, flush=True)

    def one(config):
        key, corner, slew, load = config
        name = tag(*config)
        scores = {}
        for q in SOLVE:
            body, cols = deck(*config, q)
            data, r = sim.simulate(name + "-" + q, body, cols, io_models=True)
            out = formatted(
                dict(
                    r,
                    case=list(config),
                    quality=q,
                    evidence="pad_simulation",
                    approved=False,
                    physical=False,
                )
            )
            with (sim.OUT / (name + "-" + q + ".json")).open("xb") as f:
                f.write(out)
            scores[q] = dict(score(data, corner, slew), raw_sha256=digest(out))
        result = compare(scores, ref.grid(key, corner)[slew, load])
        print(
            name,
            result["status"],
            result.get("largest_shift_fs"),
            result.get("transient_minus_table_fs"),
            flush=True,
        )
        return name, {"case": list(config), "compare": result, "solvers": scores}

    # Start with one from each library. Avoid launching all jobs if either
    # schematic has unresolved model dependencies.
    probes = [(k, "tt", 480, 96) for k in ref.RELEASES]
    output = dict(one(cfg) for cfg in probes)
    with ThreadPoolExecutor(max_workers=3) as pool:
        output.update(dict(pool.map(one, [cfg for cfg in GRID if cfg not in probes])))
    require(len(output) == 54, "pad study incomplete")
    results = {
        "schema": "sv-carrier-pad-1",
        "approved": False,
        "physical": False,
        "evidence": "pad_simulation",
        "plan": digest((ref.BASE / "pad.md").read_bytes()),
        "libraries": digest(ref.PINS.read_bytes()),
        "tools": tools,
        "extra_models": details,
        "cases": output,
    }
    with (sim.OUT / "pads.json").open("xb") as f:
        f.write(formatted(results))


if __name__ == "__main__":
    generate()
