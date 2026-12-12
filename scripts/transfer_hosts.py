"""Score the disclosed SV2 frame on macOS and compare it to the Linux run."""
import argparse
from itertools import combinations
import json
from pathlib import Path
from shutil import copyfile

from choice import dump
from designs import METHODS, SEEDS
from report import cmp
from transfer import score
from transfer_audit import REF, table, verify_ref

MAC = Path("data/transfer-macos")
TEMP = Path("build/transfer-macos-audit")


def compare():
    verify_ref(REF)
    TEMP.mkdir(parents=True,exist_ok=True)
    for name in ("features.csv","freeze.json","routes.csv"):
        copyfile(MAC/name,TEMP/name)
    score(TEMP)
    for name in ("summary.json","regret.csv"):
        if (TEMP/name).read_bytes() != (MAC/name).read_bytes():
            raise ValueError("macOS score mismatch " + name)
    lin, mac = (table(path/"routes.csv") for path in (REF,MAC))
    left, right = (json.loads((path/"freeze.json").read_bytes()) for path in (REF,MAC))
    if {**left, "features_sha256":right["features_sha256"]} != right:
        raise ValueError("different predictions")
    periods = ("route_ps", *(f"seed_{s}_ps" for s in SEEDS))
    deltas = {k:[] for k in periods}
    reversals, ties, changes = [],0,[]
    for t, designs in lin.items():
        for m,a in designs.items():
            b = mac[t][m]
            if any(a[k]!=b[k] for k in a if k not in (*periods,"netlist_sha256")):
                raise ValueError("different inputs")
            for k in periods:
                if a[k] != b[k]:
                    deltas[k].append(b[k]-a[k])
        def winners(g):
            best = min(r["route_ps"] for r in g.values())
            return sorted(m for m in METHODS if g[m]["route_ps"]==best)
        if winners(designs)!=winners(mac[t]):
            changes.append(dict(task=t,linux=winners(designs),macos=winners(mac[t])))
        for a,b in combinations(METHODS,2):
            x,y = [g[a]["route_ps"]-g[b]["route_ps"] for g in (designs,mac[t])]
            if not x*y:
                ties += 1
            elif cmp(x,0)!=cmp(y,0):
                reversals.append(dict(task=t,a=a,b=b,linux_ps=x,macos_ps=y))
    count = len(lin)*len(list(combinations(METHODS,2)))
    return dict(evidence="fpga_route_estimate", role="disclosed_frame_rerun",
                forecasts_identical=True, changed_medians=len(deltas["route_ps"]),
                changed_seeds=sum(len(deltas[k]) for k in periods[1:]),
                largest_absolute_median_change_ps=max(map(abs,deltas["route_ps"]),default=0),
                pairs=count, strict=count-ties, ties=ties, reversals=reversals, winner_changes=changes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    data = compare()
    path = MAC / "contrast.json"
    if args.write:
        path.write_bytes(dump(data))
    if path.read_bytes()!=dump(data):
        raise SystemExit("SV2 host contrast differs")
    print({k:v if not isinstance(v,list) else len(v) for k,v in data.items()})
