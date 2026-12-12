"""Materialize authenticated single-bit probe builds and enumerate common witnesses."""
from pathlib import Path
import json
import re

from manufacturing.comparison import ARMS, CORNERS, fs
from manufacturing.records import (HERE, REPOSITORY, TOP, check, digest, formatted, from_zip,
                                   require, tree)
from manufacturing.experiments import timing
from manufacturing.prove import prove, state_map
from characterization.library import CMOS, LIB
from characterization.paired.search import (Net, View, describe, groups, trace, lead, SDF,
                                              DelayTables, Select, vector)
import stage_toggle

OUT = Path(__file__).resolve().parent
ROOT = HERE.parent
DEST = ROOT/"build"/"toggle-study"
PLAN = ROOT/"asic"/"toggle.md"


def restore(mode, fetch=False):
    d = json.loads((OUT/"builds.json").read_bytes())[mode]
    source = tree(d["evidence"],fetch)
    require(digest(source["manifest.json"])==d["manifest"], "different implementation manifest")
    info = json.loads(source["manifest.json"])
    require(info["html_url"]==REPOSITORY+"/actions/runs/"+d["run"] and
            info["path"]==".github/workflows/toggle.yaml" and info["conclusion"]=="success",
            "workflow identity")
    for loc, expected in info["files"].items():
        require(digest(source[loc])==expected, "corrupted artifact "+loc)
    blob = tree(d["archive"],fetch)["tt_submission.zip"]
    artifact, = [r for r in info["artifacts"] if r["name"]=="tt_submission"]
    require("sha256:"+digest(blob)==artifact["digest"] and len(blob)==artifact["size_in_bytes"],
            "archive checksum")
    members = from_zip(blob)
    for loc in info["files"]:
        if loc.startswith("submission/"):
            require(members["tt_"+loc]==source[loc], "archive member differs "+loc)
    staged = stage_toggle.stage(mode)
    for name in ["src/project.v","info.yaml","src/config.json","docs/info.md"]:
        require((staged/name).read_bytes()==members[name], "different staged input "+name)
    require(b"TOGGLE PASS directions=256 added=4096" in source["gatelevel/results.xml"],
            "incomplete test set")
    result = check(info,source,gate_count=29005)
    net = source["submission/"+TOP+".v"]
    sdc = source["final/sdc/"+TOP+".sdc"]
    require(b"-period 20.0000" in sdc and b"set_clock_uncertainty 0.2500" in sdc and
            b"set_input_delay 4.0000 -clock [get_clocks {clk}] -add_delay [get_ports {ui_in[0]}]" in sdc,
            "clock or external delay changed")
    m = json.loads(source["final/metrics.json"])
    result.update(id="toggle_"+mode, evidence="asic_implementation", physical=False,
                  tiles="1x2", strategy=json.loads(members["src/config.json"])["SYNTH_STRATEGY"],
                  registers=400, gate_checks=29005, kit=digest(blob), kit_tree=d["archive"],
                  tree=d["evidence"], netlist=digest(net), electrical_exceptions={},
                  submission_allowed=False, sdc_sha256=digest(sdc),
                  rtl_sha256=digest(members["src/project.v"]),
                  logic_cells=m["design__instance__count__stdcell"],
                  stdcell_utilization=m["design__instance__utilization__stdcell"])
    spef = source["submission/"+TOP+".nom.spef"]
    sdfs = {c:source[f"final/sdf/nom_{n}/{TOP}__nom_{n}.sdf"] for c,(n,_) in SDF.items()}
    result["sdf_sha256"] = {c:digest(raw) for c,raw in sdfs.items()}
    return result,net,sdc,spef,sdfs


def implementation(mode, files, sta, base):
    record, net, sdc, spef, _ = files
    text = net.decode()
    names, pins, groups = state_map(text,True,True)
    expected = set()
    for ff, (index,_) in pins.items():
        name = names[index//8]
        match = re.fullmatch(r"lane_(\d+)\.sampled",name)
        if match and (2 <= int(match[1]) <= 13 or index%8==0):
            expected.add(ff+"/D")
    require(len(expected)==99,"expected 96 arithmetic bits and 3 control bits")
    label = "phase_toggle_"+mode
    record["timing"] = {
        c: timing(sta,label,c,text,spef,sdc,groups,select_targets=expected) for c in LIB
    }
    record["select_capture_pins"] = sorted(expected)
    lib = CMOS/"lib"/"sg13cmos5l_stdcell_typ_1p20V_25C.lib"
    record["transition"], _ = prove(base/"proof",text,lib,True,"toggle")
    return record


class FileDelays(DelayTables):
    def __init__(self, net, sdf):
        text = sdf.decode()
        census = (text.count("(INTERCONNECT "),text.count("(IOPATH "),800,800)
        require(census[0]>400 and census[1]>400, "missing SDF terms")
        self.read_tables(text,View(net),census)


class Toggle(Select):
    def assignment(self, wire, lane):
        if re.fullmatch(rf"lane_{lane}\.a_d\[[1-7]\]",wire):
            wire=wire.replace(".a_d[", ".a_q[")
        return super().assignment(wire,lane)


def enumeration(raw, sdfs):
    """Word = A + 256 B. UI0 rises while the launch bank is stationary."""
    net = Net(raw,400)
    tables = {c:FileDelays(net,b) for c,b in sdfs.items()}
    prepared = {}
    for lane in range(2,14):
        cone = net.cone(lane)
        for j, (values, routes, changed) in enumerate(trace(net,cone,lane,0,True,Toggle(0))):
            ff = net.source[f"lane_{lane}.sampled[{j}]"]
            data = []
            for path in routes:
                scores = {c:lead(tables[c],path,ff) for c in CORNERS}
                data.append((path,scores,ff,values))
            prepared[lane,j] = data,changed
    for arm, lanes in ARMS.items():
        for j in range(8):
            options = [prepared[k,j] for k in lanes]
            changed = options[0][1]
            require(all(x[1]==changed for x in options), "lane truth mismatch")
            credited = 0
            classes = []
            for common, quad in groups([x[0] for x in options]):
                require(common & credited == 0 and common & changed == common, "duplicate or invalid word")
                credited |= common
                classes.append((common,quad))
            yield arm, j, lanes, changed.bit_count(), credited.bit_count(), classes, net


def frame(mode, files, locked=None):
    """A holdout sees only the previously chosen vectors and target bits."""
    require((mode=="area") == (locked is None), "no search on test layout")
    record, raw, _, _, sdfs = files
    result = {k:dict(classes=[],eligible_words=None if locked else 0,
                     changed_outputs=None if locked else 0) for k in ARMS}
    for arm, bit, lanes, changed, credited, matches, net in enumeration(raw,sdfs):
        bucket = result[arm]
        if locked:
            original = locked["comparisons"][arm]["selected"]
            if not original or original["target"] != bit:
                continue
            a,b,_,_ = original["stimulus"]
            required = a+256*b
        else:
            bucket["changed_outputs"] += changed
            bucket["eligible_words"] += credited
        for common, quad in matches:
            if locked and not common & (1 << required):
                continue
            word = required if locked else (common & -common).bit_length()-1
            row = dict(target=bit, stimulus=vector((word,word ^ 1)), changing_input=0,
                       class_size=common.bit_count(),
                       paths=[describe(net,k,bit,word,x) for k,x in zip(lanes,quad,strict=True)])
            if locked:
                require(row["stimulus"]==original["stimulus"] and not bucket["classes"],
                        "changed holdout trial")
            bucket["classes"].append(row)
    return result


def score_paths(row, probes, controls, fixed=None):
    """Use only exact chains. The independent envelope is a sensitivity analysis."""
    from characterization.paired.search import margins
    gaps, refs = [], []
    for corner in CORNERS:
        results = [probes[link[corner]] for link in row["queries"]]
        if any(t["status"]!="exact" for t in results):
            return dict(available=False, status="path_unresolved")
        a,b,x,y = [r["required_fs"] for r in results]
        refs.extend([v-controls[corner] for v in (a,b,x,y)])
        gaps.extend([x-a,y-b])
    sdf_control,sdf_pair = margins([(None,r["timing"]) for r in row["paths"]],controls,True)
    ctrl = min(refs)
    orders = [min(gaps), -max(gaps)]
    scores = [min(ctrl, x) for x in orders]
    direction = ["direct","challenger"]
    j = direction.index(fixed) if fixed else int(scores[1]>scores[0])
    return dict(available=True,direction=direction[j],score_fs=scores[j],gap_fs=orders[j],
                control_gap_fs=ctrl, all_gaps_fs=gaps, all_control_gaps_fs=refs,
                sdf_pair_fs=sdf_pair[j],sdf_control_fs=sdf_control,
                sensitivity={str(u):scores[j]>2000*u for u in (0,10,25,50,100)},
                sdf_clears_25ps=min(sdf_control,sdf_pair[j])>50000,
                clears_25ps=scores[j]>50000)


def selection(mode, record, rows, probes, locked=None):
    require((mode=="area") == (locked is None), "ineligible selection")
    controls = {c:fs(record["timing"][c]["select"]["control_ps"]) for c in CORNERS}
    comparisons = {}
    for arm, item in rows.items():
        prior = locked["comparisons"][arm]["selected"] if locked else None
        trials = []
        for row in item["classes"]:
            require(not locked or (row["stimulus"]==prior["stimulus"] and
                    row["target"]==prior["target"]), "different holdout")
            metrics = score_paths(row,probes,controls,prior["direction"] if prior else None)
            if metrics["available"]:
                trials.append(dict(**row, **metrics))
        require(not locked or len(item["classes"])<=1, "searched holdout")
        best = min(trials, key=lambda r:(-r["score_fs"],r["direction"]!="direct",
                   r["target"],r["stimulus"][0]+256*r["stimulus"][1]), default=None)
        comparisons[arm] = dict(eligible_words=item["eligible_words"], changed_outputs=item["changed_outputs"],
                                assessed=len(item["classes"]), exact=len(trials), selected=best)
    return dict(schema="sv-toggle-v1", endpoint="bit_zero_toggle_lead", mode=mode,
                plan_sha256=digest(PLAN.read_bytes()), physical=False, approved_for_testing=False,
                gds_sha256=record["gds_sha256"], netlist=record["netlist"], control_fs=controls,
                prior_sha256=digest(formatted(locked)) if locked else None, comparisons=comparisons)
