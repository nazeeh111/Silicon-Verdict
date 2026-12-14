"""Pin a procedure and an exact set of experiments before acquisition."""

import re
from pathlib import Path

from firmware import mask, matched

from ..feedback import protocol
from ..model import digest, dumps, loads, names, require, sha
from . import catalog, compressed

FIELDS = protocol.SETTINGS + " selected"
SCHEMA = "sv-locked-capture-1"
GROUPED = "sv-shared-capture-1"
EXAMPLE = "offline_fixture"
EXPERIMENT = "operator_declaration"
SOURCES = (EXAMPLE, EXPERIMENT)
RANKING = "winner lower_separation_fs lower_control_fs"
HARDWARE = (
    "macro_gds_sha256 integrated_gds_sha256 interface_sha256 timing_report_sha256 "
    "post_integration_forecast_sha256 comparisons"
)
HEX = r"[0-9a-f]{64}"


def firmware(key):
    return mask if key == "mask" else matched


def fields(cfg):
    return FIELDS + (" suite" if "suite" in cfg else "")


def menu_for(layout, suite=None):
    if suite is None:
        return catalog.read(layout)
    require(layout == "mask", "shared acquisitions require the multiplier")
    return compressed.read(suite)


def binding(cfg):
    return compressed.PIN if cfg.get("suite") in compressed.PACKED else catalog.PIN


def forecast_bytes(x, config):
    """Canonical forecast binds design, condition, test identities and margins."""
    params = {
        k: config[k]
        for k in (
            "layout",
            "condition_id",
            "voltage_mv",
            "temperature_c",
            "tolerance_mv",
            "tolerance_c",
            "selected",
        )
    }
    if "suite" in config:
        params["suite"] = config["suite"]
    manifest = {
        k: x[k] for k in HARDWARE.split() if k != "post_integration_forecast_sha256"
    }
    return (
        dumps(
            dict(
                manifest,
                condition=params,
                catalog=binding(config),
                endpoint="second_clock_target_bit",
            )
        )
        + "\n"
    ).encode("ascii")


def verify_forecast(x, arms, menu, config):
    names(x, HARDWARE)
    values = [n for k, n in x.items() if k.endswith("_sha256")]
    require(
        all(isinstance(v, str) and re.fullmatch(HEX, v) for v in values)
        and len(set(values)) == 5
        and x["macro_gds_sha256"] == menu["gds"]
        and x["post_integration_forecast_sha256"] == digest(forecast_bytes(x, config)),
        "integration evidence",
    )
    rows = x["comparisons"]
    require(
        type(rows) is dict and rows.keys() == arms.keys(), "hardware forecast coverage"
    )
    for tag, case in rows.items():
        names(case, RANKING)
        require(
            case["winner"] in arms[tag]["methods"]
            and all(
                type(case[k]) is int
                for k in ("lower_separation_fs", "lower_control_fs")
            ),
            "forecast assignment",
        )


def build(config, procedure, integration=None):
    names(config, fields(config))
    layout = config["layout"]
    shared = "suite" in config
    require(not shared or config["suite"] in compressed.MODES, "unknown suite")
    menu = menu_for(layout, config.get("suite"))
    ids = config["selected"]
    require(
        type(ids) is list
        and ids
        and all(type(k) is str and k in menu["vectors"] for k in ids)
        and sorted(set(ids)) == ids,
        "sorted distinct registered tests required",
    )
    arms = {k: menu["vectors"][k] for k in ids}
    groups = compressed.groups(arms) if shared else {}
    protocol.validate_conditions(
        config, len(groups or arms) + int(config["calibration"]["energy"] is not None)
    )
    require(isinstance(procedure, bytes) and procedure.strip(), "procedure bytes")
    if integration is not None:
        verify_forecast(integration, arms, menu, config)
    return dict(
        config,
        profile={
            "arms": arms,
            "gds": menu["gds"],
            "net": menu["netlist"],
            "source": menu["proof"],
            **({"groups": groups} if shared else {}),
        },
        exposure=integration,
        source=EXAMPLE if integration is None else EXPERIMENT,
        schema=GROUPED if shared else SCHEMA,
        catalog=binding(config),
        procedure=digest(procedure),
        authorizes_operation=False,
        firmware=sha(Path(firmware(layout).__file__)),
        endpoint="second_clock_target_bit",
    )


def resolve(p, procedure, pin):
    payload = p.read_bytes()
    require(type(pin) is str and digest(payload) == pin, "public plan mismatch")
    f = loads(payload)
    names(
        f,
        fields(f)
        + " profile exposure source schema catalog procedure authorizes_operation firmware endpoint",
    )
    config = {k: f[k] for k in fields(f).split()}
    expected = build(config, procedure.read_bytes(), f["exposure"])
    require(dumps(expected) == dumps(f), "different setup, program or comparison")
    return f


def sequence(plan):
    refs = plan["calibration"]["reference_ps"]
    runs = sorted(plan["profile"]["groups"]) if "suite" in plan else plan["selected"]
    yield ["before", None, 0, refs]
    for name in runs:
        yield ["guard", name, 0, plan["guard_ps"]]
    baseline = plan["calibration"]["energy"] is not None
    for rep in range(plan["repeats"]):
        all_cases = []
        for period in plan["sweep_ps"]:
            all_cases.extend(["sample", k, rep, period] for k in runs)
            if baseline:
                all_cases.append(["null", None, rep, period])
        yield from sorted(
            all_cases, key=lambda row: digest(dumps([plan["seed"], row]).encode())
        )
    for name in reversed(runs):
        yield ["guard", name, 1, plan["guard_ps"]]
    yield ["after", None, 0, refs]


def inputs(f, cmd):
    if cmd[0] == "null":
        return [0, 0]
    return f["profile"]["arms"][cmd[1]]["operands"]


def metadata(f, pin):
    return {
        "schema": "sv-shared-events-1" if "suite" in f else "sv-stopped-events-1",
        **({"suite": f["suite"]} if "suite" in f else {}),
        "source": f["source"],
        "endpoint": f["endpoint"],
        "plan": pin,
        "layout": f["layout"],
        "run": f["run_id"],
        "device": f["device_id"],
        "lab": f["lab_id"],
        "lot": f["lot_id"],
        "condition": f["condition_id"],
        "origin_verified": False,
        "authorized": False,
        "eligible_for_training": False,
    }
