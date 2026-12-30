// Small STORE-only ZIP writer for deterministic offline receipts.
const Packet = (() => {
  "use strict";
  const utf8 = new TextEncoder();
  function crc32(bytes) {
    let c = 0xffffffff;
    for (const v of bytes) {
      c ^= v;
      for (let i = 0; i < 8; i++) c = (c >>> 1) ^ (c & 1 ? 0xedb88320 : 0);
    }
    return (c ^ 0xffffffff) >>> 0;
  }
  function zip(files) {
    const entries = [],
      index = [];
    let size = 0;
    const short = (n) => [n & 255, (n >>> 8) & 255],
      wide = (n) => [...short(n), ...short(n >>> 16)];
    const chunks = (...a) => Uint8Array.from(a.flat());
    for (const [name, raw] of Object.entries(files)) {
      if (!/^(?:guard\/)?[a-zA-Z0-9_-]+(?:\.[a-z]+)?$/.test(name))
        throw Error("Invalid packet name");
      const data = typeof raw === "string" ? utf8.encode(raw) : raw;
      const head = [
        ...short(20),
        ...short(0),
        ...short(0),
        ...short(0),
        ...short(0x5d9e),
        ...wide(crc32(data)),
        ...wide(data.length),
        ...wide(data.length),
        ...short(name.length),
        0,
        0,
      ];
      const encoded = [...utf8.encode(name)];
      const local = chunks(wide(0x04034b50), head, encoded);
      const record = chunks(
        wide(0x02014b50),
        short(20),
        head,
        new Array(10).fill(0),
        wide(size),
        encoded,
      );
      size += local.length + data.length;
      entries.push(local, data);
      index.push(record);
    }
    const end = chunks(
      wide(0x06054b50),
      0,
      0,
      0,
      0,
      short(index.length),
      short(index.length),
      wide(index.reduce((a, x) => a + x.length, 0)),
      wide(size),
      0,
      0,
    );
    return new Blob([...entries, ...index, end], { type: "application/zip" });
  }
  function create(T, readers, source, nominal, decision) {
    if (nominal.menu !== decision.menu) throw Error("The tables differ.");
    const settings = {
      limit_ppm: decision.limit_ppm,
      local_ppm: decision.local_ppm,
      common_ppm: decision.common_ppm,
      separate: decision.separate,
      fixed: decision.fixed,
    };
    const active =
      decision.choice === null
        ? "No supported choice"
        : "Choose " + decision.choice;
    const files = {
      "README.txt": [
        "Silicon Verdict   /   Finite timing decision",
        "",
        active,
        "",
        source,
        "",
        "Unzip into a new directory. Run with Python 3.12 or newer in this folder.",
        "    python3 -IB check.py",
        "",
        "Check the declared job list and error assumptions before using the answer.",
        "menu.csv contains reported values only. Blank cells remain unknown.",
        "settings.json holds the tolerance, local and second radii in parts per million.",
        "separate=false means equal job codes share the second multiplier.",
        "fixed gives the required candidate. A null value permits any eligible candidate.",
        "decision.json uses both errors. Its keep field lists the minimum-price evidence.",
        "nominal.json is a separate zero-error schedule, without a required candidate.",
        "Use the nominal order only for planning. The uncertain decision can still abstain.",
        "The checker verifies the conditional math. It cannot authenticate source readings,",
        "prove a shared clock effect or grant permission to operate hardware.",
        "These files include your data. Keep them private unless cleared for release.",
        "",
        "Replay tools from https://github.com/nazeeh111/Silicon-Verdict/tree/main/bench/filter",
        "The included software is covered by the accompanying LICENSE and NOTICE files.",
        "",
      ].join("\n"),
      "menu.csv": decision.menu,
      "settings.json": JSON.stringify(settings, null, 2) + "\n",
      "nominal.json": T.encode(nominal) + "\n",
      "decision.json": T.encode(decision) + "\n",
      ...readers,
    };
    return zip(files);
  }
  return { zip, create };
})();
if (typeof module !== "undefined") module.exports = Packet;
