"""Portable SV5 two-pulse driver. An operator supplies a qualified adapter.

This module makes no pin, board, voltage, timebase or device assumptions.
The adapter is responsible for authorization, safe shutdown and capturing
a clock trace before and after the complete burst. No GPIO setup at import.
"""


def expected(panel,a,b,edges):
    if (panel not in ("dsp","legacy") or type(edges) is not int or not 0<=edges<=3
            or any(type(x) is not int or x<0 or x>255 for x in (a,b))):
        raise ValueError("panel, byte operands and zero to three edges")
    state=[b]*15
    for _ in range(edges):
        for i in range(15):
            if i==0:
                state[i]=a
            elif i==1 or i==14:
                state[i]^=a
            elif panel=="legacy":
                state[i]=((a+state[i]) if i<8 else 3*a+5*state[i])&255
            elif i<6:
                state[i]=(3*a+27*state[i])&255
            elif i<10:
                state[i]=(19*a+25*state[i])&255
            else:
                state[i]=(21*a+25*state[i])&255
    return state+[[160,161,163,167][edges]]


def read(adapter):
    return [adapter.read(k) for k in range(16)]


def prime(adapter,a,b):
    adapter.slow(False,0,0)
    adapter.slow(True,31,b)
    adapter.slow(True,48,a)
    return read(adapter)


def run(adapter,panel,a,b,period_ps):
    wants=[expected(panel,a,b,n) for n in range(4)]
    if type(period_ps) is not int or period_ps<=0:
        raise ValueError("positive integer pair interval required")

    def verify(values,index):
        if any(type(t) is not int for t in values) or values!=wants[index]:
            raise RuntimeError("slow preflight failure at edge "+str(index))

    try:
        if adapter.begin()!="ready_low":
            raise RuntimeError("require exclusive ownership with clock low")
        pre=[prime(adapter,a,b)]
        verify(pre[0],0)
        # Slow one-, two- and three-edge correctness checks while stopped.
        for n in range(1,4):
            adapter.slow(True,47,a)
            pre.append(read(adapter))
            verify(pre[-1],n)
        before=prime(adapter,a,b)
        verify(before,0)
        # One indivisible adapter action. Command 0x2f and data stay unchanged.
        # Two rising edges with no intervening reads, clock returns to low.
        trace=adapter.pair(47,a,period_ps)
        after=read(adapter)
        again=read(adapter)
        return dict(preflight=pre,before=before,after=after,again=again),trace
    finally:
        if adapter.isolate()!="isolated":
            raise RuntimeError("isolation not confirmed")
