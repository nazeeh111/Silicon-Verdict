"use strict";
// Helpers for the offline desk. Decimal intervals are compared as exact integers.
const Desk = (() => {
  const nt =
    typeof module !== "undefined" && module.exports
      ? require("./next.cjs")
      : NextTest;
  function intervals(values, margin) {
    const unit = 10n ** 12n;
    function asInteger(s) {
      if (typeof s !== "string" || !/^\d{1,24}(\.\d{1,12})?$/.test(s.trim()))
        throw Error(
          "Use positive decimals, up to 24 whole and 12 fractional digits. Keep the same units.",
        );
      const [a, b = ""] = s.trim().split(".");
      const n = BigInt(a) * unit + BigInt(b.padEnd(12, "0"));
      if (n <= 0n) throw Error("All four limits must be positive.");
      return n;
    }
    if (
      !Array.isArray(values) ||
      values.length !== 4 ||
      !Number.isInteger(margin) ||
      margin < 0 ||
      margin > 10000000
    )
      throw Error("Supply four limits and an integer test margin.");
    const [a, b, c, d] = values.map(asInteger);
    if (b < a || d < c)
      throw Error("The lower limit cannot exceed the upper one.");
    const ratio = 1000000n + BigInt(margin);
    const left = b * 1000000n <= c * ratio,
      right = d * 1000000n <= a * ratio;
    const side =
      left && right
        ? b * a <= d * c
          ? "L"
          : "R"
        : left
          ? "L"
          : right
            ? "R"
            : "X";
    return { side, both: left && right };
  }
  function readProblem(doc) {
    const p =
      doc?.format === "sv-remedies-1"
        ? doc.original?.problem
        : doc?.format === "sv-next-1"
          ? doc.problem
          : null;
    if (
      !p ||
      !Array.isArray(p.names) ||
      !Array.isArray(p.rows) ||
      p.rows.length > 64 ||
      p.names.length > 12
    )
      throw Error("Choose a menu CSV or an exported proof.json.");
    if (
      p.rows.some(
        (r) =>
          !Array.isArray(r) ||
          r.length !== 5 ||
          r.slice(0, 4).some((x) => !Number.isSafeInteger(x)) ||
          ![".", "L", "R", "X"].includes(r[4]),
      ) ||
      p.names.some((s) => typeof s !== "string" || s.length > 40)
    )
      throw Error("The exported menu has invalid fields.");
    const q = nt.parse(nt.csv(p), p);
    if (
      ["names", "rows", "limit", "errors", "losses"].some(
        (k) => JSON.stringify(p[k]) !== JSON.stringify(q[k]),
      )
    )
      throw Error("The recorded menu or settings could not be reconstructed.");
    return q;
  }
  const enc = new TextEncoder();
  function zip(files) {
    // STORE-only ZIP32, fixed DOS timestamp. No shell files, paths or user-controlled filenames.
    const locals = [],
      central = [];
    let offset = 0,
      size = 0;
    function little(fields) {
      const data = new Uint8Array(fields.reduce((n, r) => n + r[0], 0));
      const view = new DataView(data.buffer);
      let i = 0;
      for (const [n, value] of fields) {
        if (n === 2) view.setUint16(i, value, true);
        else view.setUint32(i, value, true);
        i += n;
      }
      return data;
    }
    const table = Array.from({ length: 256 }, (_, v) => {
      for (let k = 0; k < 8; k++) v = v & 1 ? (v >>> 1) ^ 0xedb88320 : v >>> 1;
      return v;
    });
    for (const [key, content] of Object.entries(files)) {
      if (!/^[a-z0-9-]+\.[a-z]+$/.test(key))
        throw Error("Invalid export filename.");
      const data =
        content instanceof Uint8Array ? content : enc.encode(content);
      const name = enc.encode(key);
      let c = 0xffffffff;
      for (const b of data) c = table[(c ^ b) & 255] ^ (c >>> 8);
      const common = [
        [2, 20],
        [2, 0],
        [2, 0],
        [2, 0],
        [2, 33],
        [4, c ^ 0xffffffff],
        [4, data.length],
        [4, data.length],
        [2, name.length],
        [2, 0],
      ];
      const entry = little([[4, 0x04034b50], ...common]);
      locals.push(entry, name, data);
      const record = little([
        [4, 0x02014b50],
        [2, 20],
        ...common,
        [2, 0],
        [2, 0],
        [2, 0],
        [4, 0],
        [4, offset],
      ]);
      central.push(record, name);
      offset += entry.length + name.length + data.length;
      size += record.length + name.length;
    }
    const n = Object.keys(files).length;
    return [
      ...locals,
      ...central,
      little([
        [4, 0x06054b50],
        [2, 0],
        [2, 0],
        [2, n],
        [2, n],
        [4, size],
        [4, offset],
        [2, 0],
      ]),
    ];
  }
  function kit(doc, reader, entries = []) {
    const p = readProblem(doc);
    const cmd =
      "python3 -IB check.py --limit " +
      p.limit +
      " --errors " +
      p.errors +
      " --losses " +
      p.losses +
      " --notes notes.csv menu.csv proof.json";
    const details = [
      "Silicon Verdict  /  Comparison plan",
      "",
      "Keep the extracted files together. With Python 3.12+ run",
      "",
      cmd,
      "",
      "Compare menu.csv and the three budgets with your own records first.",
      "A passing proof can certify that a decision is impossible. Read its status.",
      "The checker validates the mathematical claim given those inputs.",
      "It cannot establish calibration, common conditions, provenance or safety.",
      "This file grants no permission to operate hardware.",
      "To resume, open proof.json in the comparison desk. It will recalculate.",
      "notes.csv contains only the intervals entered since the menu was loaded.",
      "Only their consistency with the named rows is checked. Keep the original measurements.",
      "New data, new conditions or changed bounds require a fresh assessment.",
      "",
    ].join("\n");
    const evidence = ["row,left_low,left_high,right_low,right_high,side"];
    for (const r of entries) {
      if (
        !Number.isInteger(r.k) ||
        !p.rows[r.k] ||
        r.z !== p.rows[r.k][4] ||
        intervals(r.values, p.rows[r.k][2]).side !== r.z
      )
        throw Error("Interval entry does not match the recorded comparison.");
      evidence.push([r.k + 1, ...r.values.map((x) => x.trim()), r.z].join(","));
    }
    return zip({
      "menu.csv": nt.csv(p),
      "proof.json": JSON.stringify(doc) + "\n",
      "check.py": reader,
      "readme.txt": details,
      "notes.csv": evidence.join("\n") + "\n",
    });
  }
  return { intervals, readProblem, kit };
})();
if (typeof module !== "undefined" && module.exports) module.exports = Desk;
