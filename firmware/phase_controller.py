"""Single-owner pattern generator contract for the optional injection experiment.

This firmware has no device-specific GPIO defaults. The lab adapter owns UI,
UIO, enable, synchronous reset and clock throughout a single transaction.
Every call must complete before the next one. Clock is idle low except for
the requested pulse. Importing this module does not touch any hardware.
"""


def run(adapter, vector, separation_ps):
    """Capture one stimulus. adapter.burst returns simultaneous scope samples."""
    if (type(vector) not in (tuple,list) or len(vector)!=4 or
            any(type(x) is not int or not 0<=x<256 for x in vector) or
            type(separation_ps) is not int):
        raise ValueError("invalid transaction")
    def read(base, count):
        return [adapter.read(base+i) for i in range(count)]
    try:
        # Verify exclusive ownership and an initially low clock out of band.
        if adapter.begin() != "ready_low":
            raise RuntimeError("unverified clock idle state")
        adapter.slow(False,0,0)
        for i,value in enumerate(vector,1):
            adapter.slow(True,(i<<5)|16,value)
        for _ in range(2):
            adapter.slow(True,176,0)
        before=read(0,16)
        # In burst the controller holds reset released, enable high, UIO=255,
        # and UI[7:1]=0. UI0 rises once and one pulse is issued. The offset
        # is signed clock crossing minus select crossing.
        samples=adapter.burst(separation_ps)
        after=read(0,16)
        diag=read(224,6)
        again=read(0,16)
        result=dict(vector=list(vector),before=before,after=after,again=again,diag=diag)
        return result,samples
    finally:
        if adapter.isolate()!="isolated":
            raise RuntimeError("controller isolation not confirmed")
