"""Second reader of the pinned 1 ns SDF subset, using S-expression structure."""

import re
from collections import defaultdict
from decimal import Decimal

from manufacturing.records import digest, formatted, require

from ..period import backwards


def parse(source):
    stack = [[]]
    for token in re.findall(r'"[^"]*"|[()]|[^()\s"]+', source.decode()):
        if token == "(":
            stack.append([])
        elif token == ")":
            require(len(stack) > 1, "unbalanced SDF")
            row = stack.pop()
            stack[-1].append(row)
        else:
            stack[-1].append(token)
    ((body,),) = stack
    require(
        body[0] == "DELAYFILE"
        and ["TIMESCALE", "1ns"] in body
        and ["DIVIDER", "."] in body,
        "wrong delay scale",
    )
    return [x for x in body[1:] if x[0] == "CELL"]


def triple(expr):
    (value,) = expr
    items = [Decimal(t) * 1000 for t in value.split(":")]
    require(
        len(items) == 3 and all(t.is_finite() and int(t) == t for t in items),
        "bad picoseconds",
    )
    return tuple(int(x) for x in items)


def ends(values):
    return min(values), max(values)


def add(rows):
    return [sum(v) for v in zip(*rows, strict=True)]


class View:
    def __init__(self, source, driver):
        self.driver = driver
        self.nets = {}
        self.cells = defaultdict(list)
        self.setup = {}
        self.hold = {}
        self.width = {}
        self.kind = {}
        for block in parse(source):
            _, (_, model), header, *sections = block
            require(header[0] == "INSTANCE" and len(header) <= 2, "bad instance")
            name = header[1] if len(header) > 1 else ""
            require(name not in self.kind, "duplicate SDF cell")
            self.kind[name] = model.strip('"')
            for kind, *data in sections:
                if kind == "TIMINGCHECK":
                    for row in data:
                        self.register(name, row)
                    continue
                (arcs,) = data
                require(kind == "DELAY" and arcs[0] == "ABSOLUTE", "unsupported delay")
                for arg in arcs[1:]:
                    # All conditions enter the upper and lower bounds.
                    clause = arg[-1] if arg[0] == "COND" else arg
                    op, p, q, *pair = clause
                    if op == "INTERCONNECT":
                        require(
                            not name and q not in self.nets and len(pair) in (1, 2),
                            "wire",
                        )
                        self.nets[q] = (p, [ends(triple(pair[i])) for i in (0, -1)])
                    else:
                        require(
                            op == "IOPATH" and name and len(pair) == 2, "bad SDF path"
                        )
                        if p == "RESET_B":
                            require(q == "Q", "unexpected reset")
                            continue
                        for e, v in enumerate(pair):
                            self.cells[name, p, q, e].extend(triple(v))
        self.storage = {
            cell for kind, cell, port, pins in driver.values() if port == "Q"
        }
        keys = {(n, i) for n in self.storage for i in (0, 1)}
        require(
            len(self.storage) == 400
            and keys == self.setup.keys() == self.hold.keys() == self.width.keys(),
            "flop coverage",
        )

    def register(self, name, row):
        mode, a, *values = row
        if a == ["negedge", "RESET_B"] or a == ["posedge", "RESET_B"]:
            require(mode in ("RECOVERY", "REMOVAL", "WIDTH"), "reset timing check")
            return
        require(a[0] in ("negedge", "posedge"), "unknown direction")
        key = name, int(a[0] == "negedge")
        if mode == "WIDTH":
            require(a[1] == "CLK" and len(values) == 1, "bad width")
            store = self.width
        else:
            require(
                mode in ("SETUP", "HOLD")
                and a[1] == "D"
                and values[0] == ["posedge", "CLK"]
                and len(values) == 2,
                "unknown check",
            )
            store = self.setup if mode == "SETUP" else self.hold
        require(key not in store, "duplicate timing check")
        store[key] = ends(triple(values[-1]))

    def clock(self, reg, e):
        path = []
        used = set()
        cell, port = reg, "CLK"
        while cell:
            require(cell not in used, "clock cycle")
            used.add(cell)
            src, wire = self.nets[cell + "." + port]
            path.append(wire[e])
            if src == "clk":
                return add(path)
            cell, out = src.split(".")
            require(
                self.kind[cell].startswith("sg13cmos5l_buf_") and out == "X",
                "non-buffer clock",
            )
            port = "A"
            path.append(ends(self.cells[cell, port, out, e]))
        raise ValueError("incomplete clock tree")

    def widths(self):
        items = []
        for name in sorted(self.storage):
            for e in range(2):
                allowed = max(self.width[name, e])
                op = max(self.clock(name, e))
                cl = min(self.clock(name, 1 - e))
                items.append(
                    {
                        "cell": name,
                        "level": ("high", "low")[e],
                        "limit_ps": allowed,
                        "open_ps": op,
                        "close_ps": cl,
                        "period_fs": 2000 * (allowed + op - cl),
                    }
                )
        return {
            "registers": len(self.storage),
            "hash": digest(formatted(items)),
            "worst": max(items, key=lambda a: a["period_fs"]),
        }

    def trace(self, p):
        prev = "CLK"
        wires = []
        gates = []
        for wire, edge, start, end in p["path"]:
            cell, src = start.split("/")
            signal, delays = self.nets[end.replace("/", ".")]
            require(
                signal == cell + "." + src and self.driver[wire][1:3] == (cell, src),
                "wrong driver",
            )
            gates.append(ends(self.cells[cell, prev, src, edge]))
            wires.append(delays[edge])
            prev = end.split("/")[-1]
        launch = p["launch_q"].split("/")[0]
        capture = p["capture_d"].split("/")[0]
        require(
            prev == "D" and capture in self.storage and launch in self.storage,
            "not a register path",
        )
        a = self.clock(launch, 0)
        b = self.clock(capture, 0)
        skew = [b[0] - a[1], b[1] - a[0]]
        setup = self.setup[capture, p["path"][-1][1]]
        total = add([*wires, *gates, a, (-b[1], -b[0]), setup, (250, 250)])
        return {
            "period_ps": total,
            "cell_ps": add(gates),
            "wire_ps": add(wires),
            "capture_minus_launch_ps": skew,
            "setup_ps": list(setup),
            "logic_stages": len(gates) - 1,
        }


def audit(files, raw, prior, plan):
    net = backwards.design(raw)
    paths = list(plan["logic"]["controls"].values())
    for row in plan["comparisons"].values():
        for choice in row["chosen"].values():
            paths.extend(choice["paths"])
    for c, h in prior["sdf_sha256"].items():
        (source,) = [
            v for k, v in files.items() if k.endswith(".sdf") and digest(v) == h
        ]
        reader = View(source, net)
        require(reader.widths() == plan["logic"]["clock"][c], "incorrect duty floor")
        for p in paths:
            require(
                reader.trace(p) == p["timing"][c],
                "different SDF timing for " + p["capture_d"],
            )
        print(
            c,
            "checked both polarities of",
            len(reader.storage),
            "registers and",
            len(paths),
            "path descriptors",
        )
