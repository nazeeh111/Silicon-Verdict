"""Read all registration and timing receipts without running hardware tools."""
from base64 import b64decode
from decimal import Decimal as D
from hashlib import sha256
import json
import re
import zlib

from flow import BASE, LIBS, ORIENT, require, wrapper, Graph
from candidates import PHASES

PROOF = ["SAT proof finished - no model found: SUCCESS!", "SAT proof finished - model found: FAIL!"]
POWER = ["Found 2 unannotated drivers.", "VDD", "VSS", "Found 0 partially unannotated drivers."]
SUPPLY = ["Warning: There are 2 input ports missing set_input_delay.", "VDD", "VSS",
          "Warning: There are 2 unconstrained endpoints.", "VDD", "VSS"]


def digest(text):
    return sha256(text.encode()).hexdigest()


def one(pattern,text):
    m = re.findall(pattern,text,re.M)
    require(len(m)==1, f"nonunique or missing {pattern}")
    return m[0]


def unpack(payload):
    packet = json.loads(payload)
    n = packet["uncompressed_bytes"]
    require(type(n) is int and 0<n<8_000_000, "invalid archive size")
    codec = zlib.decompressobj()
    raw = codec.decompress(b64decode(packet["body"],validate=True), n+1)
    require(codec.eof and not codec.unused_data and not codec.unconsumed_tail
            and len(raw)==n and sha256(raw).hexdigest()==packet["sha256"], "source archive integrity")
    return packet["receipt"],json.loads(raw)


def fs(value):
    return int(round(D(value)*1000000))


def endpoints(text,kind):
    """One worst path to each of the eight captured bits. Clock in ns."""
    rows = text.split("Startpoint: ")
    require(len(rows)==9 and not rows[0].strip(),"expected eight capture paths")
    values,arrivals = {},{}
    for row in rows[1:]:
        source = one(r"^(bank[AB][0-7]) \(rising edge-triggered flip-flop clocked by core\)",row)
        k = int(one(r"^Endpoint: bankZ([0-7]) \(rising edge-triggered flip-flop clocked by core\)",row))
        require(k not in values and one(r"^Path Type: (\w+)$",row)==kind, "capture endpoint")
        slack = one(r"^ *(-?\d+\.\d+) +slack \((?:MET|VIOLATED)\)",row)
        uncertainty = one(r"^ *(-?\d+\.\d+) +-?\d+\.\d+ +clock uncertainty",row)
        require(fs(uncertainty)==(-100000 if kind=="max" else 30000), "uncertainty setting")
        required = one(r"^ *(-?\d+\.\d+) +data required time\n +-?\d+\.\d+ +data arrival time",row)
        arrival = one(r"^ *(-?\d+\.\d+) +data arrival time\n-+",row)
        diff = D(required)+D(arrival)
        require(abs(fs(slack)-fs(diff if kind=="max" else -diff))<=3, "slack terms inconsistent")
        values[k] = fs(slack)
        arrivals[k] = source
    critical = min(values,key=values.get)
    return [values[k] for k in range(8)], [arrivals[critical],critical]


def cleaned(lines):
    return [l.strip() for l in lines.splitlines() if l.strip()]


def timing(data,corner,base=""):
    stage = "extracted" if base else "ideal"
    status = data[base+"timing-"+corner+".log"]
    require("PORT_CENSUS registers 24" in status and "PORT_COMPLETE "+stage in status,"STA failure")
    view = base+corner+"-"
    a,start = endpoints(data[view+"max.rpt"],"max")
    b,short = endpoints(data[view+"min.rpt"],"min")
    period = 20000000-min(a)
    require(0<period<40000000, "period range")
    ann = cleaned(data[view+"annotation.rpt"]) if base else []
    signal = ann in (POWER,["Found 0 unannotated drivers.","Found 0 partially unannotated drivers."],[])
    if base:
        require(ann,"missing annotation")
    setup = cleaned(data[view+"setup.rpt"])
    limits = data[view+"limits.rpt"]
    return dict(period_fs=period,hold_fs=min(b),setup_slack_fs=a,hold_slack_fs=b,
                setup_path=start,hold_path=short,signal_annotation=signal if base else None,
                missing_checks=setup not in ([],SUPPLY),power_inouts=(setup==SUPPLY),
                limit_violations=limits.count("VIOLATED"),limits_sha256=digest(limits))


def proof(text):
    require([s for s in text.splitlines() if "SAT proof finished" in s]==PROOF,
            "lost expected proof or negative control")


def prepare(data,group,key,method):
    x,y = PHASES[group][key]
    require(data["dut.v"]==Graph(x,y,method).render()
            and (data["wrapper.v"],data["oracle.v"])==wrapper(x,y), "wrong program or spec")
    proof(data["proof.log"])
    result = timing(data,"tt")
    require(data["net.v"].count("sg13cmos5l_dfrbpq_1 ")==24, "register coverage")
    return dict(task=key,method=method,rtl=digest(data["dut.v"]),mapped=digest(data["net.v"]),
                ideal=result,proof=True)


def geometry(design,side):
    require("DIEAREA ( 0 0 ) ( 115200 113400 ) ;" in design
            and "SPECIALNETS 2 ;" in design and "PINS 28 ;" in design, "footprint")
    pins = design.split("PINS 28 ;")[1].split("END PINS")[0].split("    - ")[1:]
    coords = {}
    for block in pins:
        pin=block.split()[0]
        if pin not in ("VDD","VSS"):
            coords[pin] = tuple(map(int,one(r"\+ FIXED \( (\d+) (\d+) \)",block)))
    given = {"clk":(57600,600),"rstn":(57600,112800)}
    xin = 600 if side=="left" else 114600
    for k in range(8):
        for bus,x,dy in (("a",xin,0),("b",xin,5880),("y",115200-xin,2940)):
            given[f"{bus}[{k}]"]=(x,12600+11760*k+dy)
    require(coords==given,"pin displacement")
    return int(one(r"^NETS (\d+) ;",design)),int(one(r"^COMPONENTS (\d+) ;",design))


def physical(data,side):
    root = side+"/"
    proof(data[root+"proof.log"])
    report = data[root+"route.log"]
    require("PORT_COMPLETE "+side in report, "incomplete routing")
    n,cells = geometry(data[root+"routed.def"],side)
    spef = data[root+"routed.spef"]
    caps = re.findall(r"^\*D_NET (\S+) ([\d.eE+\-]+)",spef,re.M)
    require(len(caps)==len(set(t for t,_ in caps))==n and all(D(v)>0 for _,v in caps)
            and "*T_UNIT 1 NS" in spef and "*C_UNIT 1 PF" in spef and "*R_UNIT 1 OHM" in spef,
            "SPEF coverage")
    views = {m:timing(data,m,root) for m in LIBS}
    # Do not drop a delivered training or test outcome because of this flag.
    drc = int(one(r"^PORT_CENSUS drc (\d+)",report))
    antenna = int(one(r"^PORT_CENSUS antenna (\d+)",report))
    eligible = drc==0 and all(r["signal_annotation"] and not r["missing_checks"]
        for r in views.values()) and min(views["tt"]["setup_slack_fs"])>=0 and views["tt"]["hold_fs"]>=0
    return dict(drc=drc,antenna=antenna,eligible=eligible,cells=cells,nets=n,views=views,
                net_sha256=digest(data[root+"routed.v"]),def_sha256=digest(data[root+"routed.def"]),
                spef_without_date_sha256=digest(re.sub(r"^\*DATE .*\n","",spef,flags=re.M)),
                cap_af=int(round(sum(D(x) for _,x in caps)*1000000)),
                warnings=sorted(set(re.findall(r"^\[WARNING ([^\]]+)\]",report,re.M))))


def inspect(blob,group,task,method,routed):
    mark,data = unpack(blob)
    require(mark["success"] and mark["task"]==task and mark["method"]==method,"failed job")
    row = prepare(data,group,task,method)
    if routed:
        row["routes"]={side:physical(data,side) for side in ORIENT}
    else:
        require(not any("/" in k for k in data), "placement before forecast")
    return row
