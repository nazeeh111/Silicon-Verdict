"""Manual pulse-instrument adapter for a qualified operator at a bench.

This program does not issue instrument commands or derive measurements.
All interactions with the operator use the controlling terminal.
"""

import json
import sys
from pathlib import Path


def run(reader, writer):
    def prompt(message):
        writer.write(message + "\n> ")
        writer.flush()
        value = reader.readline().strip()
        if not value:
            raise ValueError("cancelled")
        return value

    for line in sys.stdin:
        cmd = json.loads(line)
        op = cmd["op"]
        out = {"id": cmd["id"]}
        if op == "begin":
            msg = ("Review setup " + cmd["setup_sha256"] + "\nand procedure " +
                   cmd["procedure_sha256"] + ". Confirm external clock isolated from chip.")
        elif op == "isolate":
            msg = "Disconnect or isolate external driver. Verify high impedance."
        elif op == "reference":
            msg = ("ASIC isolated. Capture independent reference pair at " +
                   str(cmd["period_ps"]) + " ps. Save CSV to " + cmd["path"])
        elif op == "single":
            msg = ("Setup step " + str(cmd["step"]) +
                   ". With RP2 clock released, generate ONE qualified slow pulse. Verify low.")
        elif op == "pair":
            msg = ("Generate ONE two-edge burst at " + str(cmd["period_ps"]) +
                   " ps, " + cmd["kind"] + " lane " + str(cmd["lane"]) +
                   ". Check idle low, save trace CSV to " + cmd["path"])
        else:
            raise ValueError("unknown request")
        if prompt(msg + " Enter OK to attest completion.") != "OK":
            raise ValueError("unconfirmed")
        if "path" in cmd and not Path(cmd["path"]).is_file():
            raise FileNotFoundError("missing trace")
        if op in {"single", "pair"}:
            out.update(state="low", edges=2 if op == "pair" else 1)
        else:
            out["state"] = "isolated"
        if op == "pair":
            out.update(voltage_mv=float(prompt("Measured rail mV")),
                       temperature_c=float(prompt("Measured sensor deg C")))
        print(json.dumps(out, allow_nan=False), flush=True)
        if op == "isolate":
            break


if __name__ == "__main__":
    with open("/dev/tty", encoding="utf-8") as reader, open("/dev/tty", "w", encoding="utf-8") as writer:
        run(reader, writer)
