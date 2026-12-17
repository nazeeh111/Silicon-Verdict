"""Recreate the historical reset alias without sending a command to hardware."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from . import build, protocol

REV = "081b6c0176c51c8b5a8153ed59b0f049c5a17c2f"
ALIAS = "6bb7c400000001070f03005a000000000000000000000000000000a0de"
OLD = Path("fpga/stopped")


def fetch(name):
    return subprocess.check_output(["git", "show", f"{REV}:{OLD / name}"]).decode()


def run():
    old = fetch("bank_tb.sv")
    # Keep the old testbench driver and monitor. Seed with the old program's
    # reset, preload, arm and zero-edge sample. Only change the following burst.
    head = old.split("    initial begin\n        if(!$value$plusargs")[0]
    protocol.require(head != old, "original bench mismatch")
    tail = """
    integer n;
    initial begin
        if(!$value$plusargs("edges=%d",n)) $fatal(1,"missing pulse count");
        clear();
        SEED
        clear();
        feed(arms[0]);ready(1,0,0);
        pulses(n,61777);
        feed(seals[0]);ready(0,0,0);
        $display("ORIGINAL %058h",last_reply);
        $finish;
    end
endmodule
"""
    msg = protocol.fw.requests("four")[0]
    commands = []
    for i, step in enumerate(protocol.sequence("four", msg)):
        commands.append(f"""
            arms[{i}]=64'h{step.request(protocol.ARM).hex()};
            seals[{i}]=64'h{step.request(protocol.SEAL).hex()};
            feed(arms[{i}]);ready(1,0,0);
            pulses({step.count},120019);
            feed(seals[{i}]);ready(0,0,0);
        """)
    with TemporaryDirectory() as tmp:
        wd = Path(tmp)
        (wd / "aliased.sv").write_text(head + tail.replace("SEED", "".join(commands)))
        (wd / "old.v").write_text(fetch("session.v"))
        (wd / "core.v").write_bytes(build.sources("four")["core.v"])
        subprocess.run(
            [
                "iverilog",
                "-g2012",
                "-DMODE=8'hc4",
                "-s",
                "tb_session",
                "-o",
                "old.vvp",
                "core.v",
                "old.v",
                "aliased.sv",
            ],
            check=True,
            cwd=wd,
            timeout=300,
        )
        for n in (1, 17, 33):
            reply = subprocess.check_output(
                ["vvp", "-i", "old.vvp", f"+edges={n}"], text=True, cwd=wd, timeout=300
            )
            original = [
                s.split()[1] for s in reply.splitlines() if s.startswith("ORIGINAL ")
            ]
            protocol.require(original == [ALIAS], "different historical result")
            print("HISTORICAL_ALIAS", n, ALIAS, flush=True)


if __name__ == "__main__":
    run()
