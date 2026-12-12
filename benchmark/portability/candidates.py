"""Cohort allocation, pre-ASIC features and FPGA comparisons on frozen pins."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import csv
from hashlib import sha256
from itertools import combinations, product
from statistics import median

from flow import BASE, BUILD, Graph, METHODS, TASKS, require
import circuits
import designs
import screen
from transfer import frame as prior


def draw():
    skip = {tuple(sorted(p)) for mapping in (designs.TASKS,prior(),TASKS) for p in mapping.values()}
    pool = set(combinations(range(3,32,2),2)) - skip
    require(len(pool)==63, "cohort leakage or unintended prior task")
    key = lambda c: sha256(f"sv4-port|{c[0]}|{c[1]}".encode()).digest()
    pairs = sorted(pool,key=key)[:12]
    return {f"k{x:02d}x{y:02d}":(x,y) for x,y in pairs}


PHASES = {"train":TASKS,"test":draw()}
DEV = BASE.parent/"recoding/records/routes.csv"
FROZEN = BASE/"records"


@contextmanager
def fpga_context():
    old = circuits.TASKS,circuits.OUT
    circuits.TASKS = PHASES["test"]
    circuits.OUT = BUILD/"ice"
    try:
        with circuits.screen_context():
            yield
    finally:
        circuits.TASKS,circuits.OUT = old


def census(group):
    return list(product(PHASES[group],METHODS))


def inputs(group,path=None):
    if path is None:
        path = DEV if group=="train" else FROZEN/"fpga.csv"
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    require([(r["task"],r["method"]) for r in rows]==census(group), "FPGA rows or order")
    for row in rows:
        x,y = PHASES[group][row["task"]]
        circuit = Graph(x,y,row["method"])
        require(row["sat"]=="pass" and row["exhaustive"]=="65536"
                and circuit.adders==int(row["adders"])
                and row["rtl_sha256"]==sha256(circuit.render().encode()).hexdigest(), "program")
        periods = [int(row[f"seed_{i}_ps"]) for i in (11,29,47)]
        require(0<median(periods)==int(row["route_ps"]), "FPGA median")
    return rows


def generate():
    require(__debug__, "run without -O")
    path = BUILD/"records"
    path.mkdir(parents=True,exist_ok=False)
    with fpga_context(),ThreadPoolExecutor(max_workers=3) as pool:
        maps = list(pool.map(circuits.build,census("test")))
        print("Proved 48 new programs, enumerated 65536 input pairs each",flush=True)
        results = list(pool.map(circuits.route,maps))
    screen.write(path/"fpga.csv",results)
    inputs("test",path/"fpga.csv")
    locked = FROZEN/"fpga.csv"
    if locked.exists():
        require(locked.read_bytes()==(path/"fpga.csv").read_bytes(), "FPGA reproduction differs")
    print("All 144 iCE40 seed outcomes recorded. No held-out ASIC placement.")


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--generate",action="store_true")
    if p.parse_args().generate:
        generate()
    else:
        print(PHASES)
        print(len(inputs("train")),"SV3 rows bound to these programs")
