"use strict";
(() => {
  const rows = 65536,
    bytes = 44;
  const pairs = {
    exchange: {
      mode: "exchange4",
      name: "Exchanged",
      labels: ["Prior", "Revised"],
      start: 36249,
      compare: 1,
    },
    mixed: {
      mode: "mixed",
      name: "Mixed",
      labels: ["West", "East"],
      start: 17946,
      compare: 5,
    },
    swapped: {
      mode: "swapped",
      name: "Swapped",
      labels: ["West", "East"],
      compare: 1,
    },
    "primary-a": {
      mode: "four",
      name: "Primary",
      labels: ["210", "285"],
      compare: 1,
    },
    "primary-b": {
      mode: "four",
      name: "Primary",
      labels: ["210", "325"],
      compare: 1,
    },
    "primary-c": {
      mode: "four",
      name: "Primary",
      labels: ["285", "325"],
      compare: 1,
    },
  };
  const names = [
    "Incident",
    "Diagonal",
    "Clamped",
    "Lower bound",
    "Upper bound",
    "Midpoint",
    "7/16 blend",
    "Full model",
  ];
  const methods = [
    "incident",
    "diagonal",
    "ground",
    "lower",
    "upper",
    "midpoint",
    "seven",
    "full",
  ];
  const stages = [
    "Separate bounds",
    "Cancel common terms",
    "Single · initial",
    "Single · 1 step",
    "Single · 2 steps",
    "Single · 4 steps",
    "Paired · initial",
    "Paired · 1 step",
    "Paired · 2 steps",
    "Paired · 4 steps",
    "Exact difference",
  ];
  const stageKeys = [
    "original",
    "cancel",
    "single-0",
    "single-1",
    "single-2",
    "single-4",
    "paired-0",
    "paired-1",
    "paired-2",
    "paired-4",
    "exact",
  ];
  const levels = [
    "0",
    "1 ppb",
    "10 ppb",
    "100 ppb",
    "1 ppm",
    "10 ppm",
    "100 ppm",
    "1,000 ppm",
    "10,000 ppm",
  ];
  const modes = ["winner", "reversal", "proof", "stress"];
  const ready = (ok, why) => {
    if (!ok) throw new Error(why);
  };
  function number(raw, max, init) {
    if (raw === null || !/^(0|[1-9][0-9]{0,5})$/.test(raw)) return init;
    const n = Number(raw);
    return Number.isSafeInteger(n) && n >= 0 && n <= max ? n : init;
  }
  function state(query) {
    const u = new URLSearchParams(query);
    const pair = Object.hasOwn(pairs, u.get("pair"))
      ? u.get("pair")
      : "exchange";
    const mode = modes.includes(u.get("mode")) ? u.get("mode") : "reversal";
    return {
      pair,
      mode,
      word: number(u.get("word"), 65535, null),
      rule: number(u.get("rule"), 6, pairs[pair].compare),
      step: number(u.get("step"), 10, 0),
      limit: number(u.get("limit"), 8, 5),
    };
  }
  function make(doc, data) {
    const p = pairs[doc.pair];
    ready(
      p &&
        doc.schema === "signed-choice/1" &&
        doc.row_bytes === bytes &&
        doc.n === rows &&
        data.byteLength === rows * bytes &&
        doc.assignment === p.mode &&
        doc.options.join("/") === p.labels.join("/").toLowerCase() &&
        doc.methods.join(",") === methods.join(",") &&
        doc.stages.join(",") === stageKeys.join(",") &&
        doc.threshold_ppb.join(",") ===
          "1,10,100,1000,10000,100000,1000000,10000000",
      "Unexpected layout data",
    );
    const view = new DataView(data);
    const col = (w, k) => view.getFloat32(bytes * w + 4 * k, true);
    const flag = (w, k) => view.getUint8(bytes * w + k);
    const status = (w, k) =>
      flag(w, 41) & (1 << k) ? 2 : Math.sign(col(w, k));
    const proved = (w, k) =>
      !!(view.getUint16(bytes * w + 36, true) & (1 << k));
    const robust = (w, l) =>
      !flag(w, 42) ? 0 : flag(w, 38) >= l ? 1 : flag(w, 39) < l ? -1 : 2;
    const chosen = (w) => flag(w, 43);
    const detail = (w) => {
      ready(Number.isInteger(w) && w >= 0 && w < rows, "Unknown input");
      return {
        w,
        a: w % 256,
        b: w >> 8,
        delta: methods.map((_, k) => col(w, k)),
        sign: methods.map((_, k) => status(w, k)),
        proof: stages.map((_, k) => proved(w, k)),
        phase: flag(w, 40),
        flips: flag(w, 42),
        global: chosen(w),
        ppm: col(w, 8),
        secure: flag(w, 38),
        possible: flag(w, 39),
      };
    };
    function tally(s) {
      const colors = new Uint8Array(rows),
        by = [0, 0, 0, 0, 0],
        reversals = [],
        resolved = [],
        totals = [0, 0, 0];
      let n = 0,
        weak = null,
        flips = 0,
        open = 0,
        uncertain = 0;
      for (let w = 0; w < rows; w++) {
        let code = 0;
        const exact = status(w, 7),
          approx = status(w, s.rule);
        ready(
          exact !== 2 &&
            !!exact === !!flag(w, 42) &&
            proved(w, 10) === !!exact &&
            flag(w, 38) <= flag(w, 39) &&
            flag(w, 39) <= 8,
          "Inconsistent input",
        );
        if (exact) {
          n++;
          if (weak === null || col(w, 8) < col(weak, 8)) weak = w;
          totals[exact + 1]++;
          if (approx * exact === -1) {
            reversals.push(w);
            flips++;
          }
          if (proved(w, s.step)) resolved.push(w);
          if (approx === 2 || !approx) open++;
          if (robust(w, s.limit) === 2) uncertain++;
          code = exact < 0 ? 1 : 2;
          if (s.mode === "reversal")
            code = approx === 2 || !approx ? 4 : approx * exact < 0 ? 3 : code;
          if (s.mode === "proof" && !proved(w, s.step)) code = 4;
          if (s.mode === "stress" && robust(w, s.limit) !== 1)
            code = robust(w, s.limit) === 2 ? 4 : 3;
        } else totals[1]++;
        by[code]++;
        colors[w] = code;
      }
      ready(n > 0 && n + totals[1] === rows, "Missing inputs");
      return {
        colors,
        by,
        n,
        weak,
        flips,
        open,
        uncertain,
        totals,
        reversals,
        proved: resolved.length,
      };
    }
    return { p, doc, tally, detail, robust };
  }
  async function unpack(doc) {
    const bin = atob(doc.payload);
    const data = Uint8Array.from(bin, (c) => c.charCodeAt(0));
    const stream = new Blob([data])
      .stream()
      .pipeThrough(new DecompressionStream("gzip"));
    const bytes = await new Response(stream).arrayBuffer();
    if (globalThis.crypto?.subtle) {
      const hash = new Uint8Array(
        await globalThis.crypto.subtle.digest("SHA-256", bytes),
      );
      const actual = Array.from(hash, (b) =>
        b.toString(16).padStart(2, "0"),
      ).join("");
      ready(actual === doc.data_sha256, "Data checksum differs");
    }
    return make(doc, bytes);
  }
  const exposed = {
    rows,
    names,
    methods,
    stages,
    levels,
    pairs,
    modes,
    state,
    number,
    make,
    unpack,
  };
  if (typeof module !== "undefined") module.exports = exposed;
  else window.FillAtlas = exposed;
})();
