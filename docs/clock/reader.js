/* Calculate the actual sample indices with integers. The traces are drawn separately. */
"use strict";
((root) => {
  function rational(value) {
    const [n, d = 1n] = String(value).split("/").map(BigInt);
    if (!(d > 0n)) throw new Error("Invalid observation");
    return [n, d];
  }
  function numeric(value) {
    const [a, b] = rational(value);
    return Number(a) / Number(b);
  }
  function grid(value, origin, rate, offset) {
    const [a, b] = rational(value),
      [c, d] = rational(origin);
    const num = (a * d - c * b) * BigInt(rate) - BigInt(offset) * b * d;
    const den = 1000n * b * d;
    const quo = num / den,
      rem = num % den;
    return {
      down: Number(quo - (rem < 0n ? 1n : 0n)),
      up: Number(quo + (rem > 0n ? 1n : 0n)),
    };
  }
  function read(item, rate, offset) {
    if (
      !Number.isSafeInteger(rate) ||
      !Object.hasOwn(item.rates, rate) ||
      !Number.isSafeInteger(offset) ||
      offset < 0 ||
      offset > 999
    )
      throw new Error("Grid outside the study");
    const w = item.wave,
      roots = w.crossings;
    const g = (x) => grid(x, w.start, rate, offset);
    const pitch = 1000 / rate,
      origin = numeric(w.start) + offset / rate;
    const bands = roots[50].map((v, i) => {
      const a = roots[i % 2 ? 51 : 49][i],
        b = roots[i % 2 ? 49 : 51][i];
      const l = g(a).up - 1,
        r = g(b).down + 1;
      return {
        l,
        r,
        lo: origin + l * pitch,
        hi: origin + r * pitch,
        rise: numeric(v),
      };
    });
    const low = roots[19],
      high = roots[81];
    const spans = [
      [w.start, low[0]],
      [high[0], high[1]],
      [low[1], low[2]],
      [high[2], high[3]],
      [low[3], w.stop],
    ];
    const result = { pitch, origin, bands };
    if (bands.some((x) => x.r - x.l > 2))
      return { ...result, state: "ambiguous" };
    if (spans.some(([a, b]) => (g(b).down - g(a).up) * 1000 < 152 * rate))
      return { ...result, state: "plateau" };
    const [a, , b] = bands;
    const lo = (b.l - a.r) * 1000 - 2 * rate,
      hi = (b.r - a.l) * 1000 + 2 * rate;
    if (lo < 300 * rate) return { ...result, state: "minimum" };
    const pass =
      lo >= (item.target - 25) * rate && hi <= (item.target + 25) * rate;
    return {
      ...result,
      lo: lo / rate,
      hi: hi / rate,
      state: pass ? "inside" : "outside",
    };
  }
  // For a rise let l,r be the instants of entry and exit from the
  // uncertainty band. The least lower endpoint occurs at alignment
  // with r1, the greatest upper at l1. All brackets contain the
  // simulated period, so their union on a trace has no internal gap.
  function timingRange(item, rate) {
    if (!item.rates[rate]?.admitted) return null;
    const { 49: l, 51: r } = item.wave.crossings;
    const minimum = (grid(l[2], r[0], rate, 0).up - 2) * 1000 - 2 * rate;
    const maximum = (grid(r[2], l[0], rate, 0).down + 2) * 1000 + 2 * rate;
    const target = item.target * rate;
    if (
      ![minimum, maximum, target].every(Number.isSafeInteger) ||
      minimum > maximum
    )
      throw Error("Invalid clock range");
    return [
      Math.max(0, minimum - target, target - maximum),
      Math.max(maximum - target, target - minimum),
    ];
  }

  function compare(data, { layout, trial, rate }) {
    if (!data.rates.includes(rate)) throw Error("Unsupported rate");
    const ranges = {};
    for (const policy of ["a", "b", "c", "d"]) {
      const rec = data.records[[layout, trial, policy].join("/")];
      const items = ["base", "fine"].map((k) => rec.samples[k].clk);
      if (items.some((item) => item.target !== (policy === "d" ? 5000 : 1532)))
        throw Error("Terminal target mismatch");
      const v = items.map((item) => timingRange(item, rate));
      if (v.some((x) => x === null)) return null;
      if (policy !== "d")
        ranges[policy] = [
          Math.min(v[0][0], v[1][0]),
          Math.max(v[0][1], v[1][1]),
        ];
    }
    const decisions = {};
    for (const other of ["a", "b"]) {
      const [best, worst] = ranges[other],
        [first, last] = ranges.c;
      decisions[other] = {
        status: last < best ? "better" : worst < first ? "worse" : "overlap",
        guaranteed_advantage_ps: (best - last) / rate,
      };
    }
    const errors_ps = Object.fromEntries(
      Object.entries(ranges).map(([level, v]) => [
        level,
        v.map((n) => n / rate),
      ]),
    );
    return {
      layout,
      trial,
      rate,
      channel: "modeled_terminal",
      target_ps: 1532,
      errors_ps,
      decisions,
    };
  }

  function inspect(data, state) {
    const { layout, trial, level, setting, channel, rate, phase } = state;
    const record = data.records[[layout, trial, level].join("/")];
    const sample = record.samples[setting];
    const channelData = sample[channel];
    const roles = data.positions[layout];
    const width = sample.clk.wave.crossings[50];
    const pin = record.pin[setting === "base" ? 0 : 1] / 1000;
    const byteResults = record.bytes.map((byte, i) => ({
      address: 6 + i,
      role: ["Direct", "Signed", "Binary", "Skew"][roles[i]],
      value: byte,
      byte: byte === record.target,
      bit: ((byte ^ record.target) & 8) === 0,
      forecast:
        trial === "original" && level !== "d" ? data.forecast[layout][i] : null,
    }));
    return {
      record,
      sample,
      channelData,
      bracket: read(channelData, rate, phase),
      coverage: channelData.rates[rate],
      byteResults,
      pin,
      goal: sample.clk.target,
      delta: pin - sample.clk.target,
      launch: numeric(width[0]),
      capture: numeric(width[2]),
    };
  }
  root.ClockReader = { read, numeric, inspect, compare };
})(globalThis);
