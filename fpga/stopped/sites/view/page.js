"use strict";
(async function () {
  const C = CircuitStudy,
    one = (id) => document.getElementById(id),
    data = JSON.parse(one("data").textContent);
  const state = { ...C.initial };
  const h = C.hex;
  const set = (id, text) => {
    one(id).textContent = text;
  };
  const node = (name, style, text) => {
    const n = document.createElement(name);
    if (style) n.className = style;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const option = (key, title) => new Option(title, String(key));
  const group = (parent, opts) => {
    for (const [label, ids] of opts) {
      const pick = node("optgroup");
      pick.label = label;
      for (const id of ids) {
        const v = current().targets[id];
        pick.append(
          option(
            id,
            id +
              " · " +
              v[0] +
              " (" +
              v.slice(1, 4).join(", ") +
              ") · " +
              v[4].length +
              " lane" +
              (v[4].length === 1 ? "" : "s"),
          ),
        );
      }
      parent.append(pick);
    }
  };
  const current = () => data.images[state.mode];
  let raw;
  function populate() {
    const g = current(),
      ids = Array.from({ length: 41 }, (_, i) => i + 1);
    one("site").replaceChildren(option(0, "No inversion · healthy"));
    group(one("site"), [
      ["All lanes hold", ids.filter((i) => g.stats[i][1])],
      [
        "Shared carry outputs",
        ids.filter((i) => g.targets[i][0] === "CARRY" && !g.stats[i][1]),
      ],
      [
        "Shared lookup tables",
        ids.filter((i) => g.targets[i][0] === "LUT" && !g.stats[i][1]),
      ],
      ["Isolated control", [42]],
    ]);
    one("lane").replaceChildren(
      ...g.roles.map((v, i) => option(i + 6, i + 6 + " · " + C.methods[v])),
    );
    one("bit").replaceChildren(
      ...Array.from({ length: 8 }, (_, i) => option(i, "Bit " + i)),
    );
  }
  function diagram() {
    const g = current(),
      target = g.targets[state.site];
    let painter =
      '<svg viewBox="0 0 410 420" role="img" aria-labelledby="plotTitle plotDesc"><title id="plotTitle">Arithmetic logic on the ' +
      C.label(state.mode) +
      ' image</title><desc id="plotDesc">A cropped view of the logic positions. The eight highlighted storage bits are address ' +
      state.lane +
      ". " +
      (target
        ? "The marked primitive is at " + target.slice(1, 4).join(", ") + "."
        : "No intervention.") +
      "</desc>";
    const pos = (x, y, z) => [
      40 + (x - 1) * 33 + (z % 4) * 7,
      26 + (15 - y) * 25 + Math.floor(z / 4) * 10,
    ];
    painter +=
      '<g font-family="monospace" font-size="12" fill="#b4cfd3" text-anchor="middle">';
    for (let x = 1; x <= 11; x++)
      painter +=
        '<text x="' + (50.5 + (x - 1) * 33) + '" y="407">' + x + "</text>";
    for (let y = 1; y <= 15; y++) {
      const Y = 15 - y;
      painter += '<text x="16" y="' + (35 + Y * 25) + '">' + y + "</text>";
      for (let x = 1; x <= 11; x++)
        painter +=
          '<rect x="' +
          (35 + (x - 1) * 33) +
          '" y="' +
          (20 + Y * 25) +
          '" width="31" height="22" rx="3" fill="#1d4253"/>';
    }
    painter += "</g>";
    for (const [kind, x, y, z, mask] of g.nodes) {
      const [X, Y] = pos(x, y, z);
      const highlighted = !!(mask & (1 << (state.lane - 6)));
      const color = highlighted ? "#67e0c3" : "#83a9b2";
      painter += kind
        ? '<path fill="' +
          color +
          '" d="M' +
          (X - 2.8) +
          " " +
          (Y + 2.8) +
          'h5.6l-2.8-5.8z"/>'
        : '<rect x="' +
          (X - 2.35) +
          '" y="' +
          (Y - 2.35) +
          '" width="4.7" height="4.7" rx="0.5" fill="' +
          color +
          '"/>';
    }
    g.storage
      .slice((state.lane - 6) * 8, (state.lane - 5) * 8)
      .forEach(([x, y, z], i) => {
        const [X, Y] = pos(x, y, z);
        painter +=
          '<circle cx="' +
          X +
          '" cy="' +
          Y +
          '" r="3.8" fill="#66f0d0" stroke="#092c36" stroke-width="1.3"/>';
        if (i === state.bit)
          painter +=
            '<circle cx="' +
            X +
            '" cy="' +
            Y +
            '" r="6.3" fill="none" stroke="white" stroke-width="1.9"/>';
      });
    if (target) {
      const [X, Y] = pos(...target.slice(1, 4));
      painter +=
        '<circle cx="' +
        X +
        '" cy="' +
        Y +
        '" r="11" fill="none" stroke="#ffb780" stroke-width="1.8"/><path fill="#ffb780" stroke="#0f2f40" stroke-width="1" d="M' +
        X +
        " " +
        (Y - 7) +
        'l7 7-7 7-7-7z"/>';
    }
    one("graphic").innerHTML = painter + "</svg>";
    const where = g.storage[(state.lane - 6) * 8 + state.bit];
    set(
      "selected",
      "Lane " +
        state.lane +
        " · Bit " +
        state.bit +
        " at (" +
        where.slice(0, 3).join(", ") +
        ")",
    );
  }
  function bitCell(value, bad = false) {
    return node(
      "span",
      "cell" + (value ? " on" : "") + (bad ? " off" : ""),
      value,
    );
  }
  function table() {
    const g = current(),
      reading = C.reading(data, raw, state),
      { next, expected, wrong, echoes, echoOK, serial, agree } = reading;
    const title =
      wrong.length === 0
        ? "All eight outputs are correct"
        : agree
          ? "All eight agree and are wrong"
          : wrong.length + " of 8 outputs are wrong";
    set("headline", title);
    set("expected", String(expected));
    set("explain", "(21 × " + state.a + " + 25 × " + state.q + ") mod 256");
    one("lanes").replaceChildren(
      ...next.map((v, i) => {
        const b = node("button", "lanerow");
        b.type = "button";
        const label = C.methods[g.roles[i]],
          j = i + 6;
        b.dataset.lane = j;
        b.setAttribute("aria-pressed", String(state.lane === j));
        b.setAttribute(
          "aria-label",
          "Trace lane " +
            j +
            ", " +
            label +
            ", byte " +
            v +
            ", " +
            (v === expected ? "correct" : "incorrect"),
        );
        const bin = node("span", "digit");
        for (let k = 7; k >= 0; k--)
          bin.append(bitCell((v >> k) & 1, ((v ^ expected) >> k) & 1));
        b.append(
          node("span", "addr", j),
          node("span", "method", label),
          bin,
          node("span", "byte" + (v !== expected ? " bad" : ""), v),
        );
        return b;
      }),
    );
    for (const [j, id] of ["direct", "inverse"].entries()) {
      set(id, echoes[j] + " · " + (echoOK[j] ? "Pass" : "Fail"));
      one(id).className = echoOK[j] ? "good" : "bad";
    }
    const fail = serial && serial.grade === "rejected";
    set(
      "status",
      serial
        ? "0x" + serial.status + " · " + (fail ? "Fail" : "Pass")
        : "No trial",
    );
    one("status").className = serial ? (fail ? "bad" : "good") : "";
    let comment = wrong.length
      ? agree
        ? "All lanes kept Q. Checking agreement would miss this error."
        : "The reference detects a mismatch at " +
          (wrong.length === 1 ? "lane " : "lanes ") +
          wrong.join(", ") +
          "."
      : state.site
        ? "The inversion is hidden at this input. One clean answer cannot rule it out."
        : "Every lane returned the low byte of the reference.";
    if (fail)
      comment +=
        " Reject this capture. The unexpected-command flag is set" +
        (serial.status === "A8" ? " and the count is wrong." : ".");
    else if (!serial)
      comment += " No serial trial was recorded for this input.";
    else if (!wrong.length) comment += " Both echoes and status match.";
    set("verdict", comment);
    one("verdict").classList.toggle("reject", !!wrong.length);
    const target = g.targets[state.site];
    const sample = g.stats[state.site];
    const tie = g.classes.find((group) => group.includes(state.site));
    const related = tie ? tie.filter((n) => n !== state.site) : [];
    const result = target
      ? target[0] +
        " " +
        target[5] +
        " feeds the data pins of " +
        target[4].length +
        " lane" +
        (target[4].length === 1 ? "" : "s") +
        ". Inverting it changes arithmetic on " +
        (65536 - sample[0]).toLocaleString("en-US") +
        " of 65,536 inputs."
      : "No intervention. The full arithmetic table matches the reference.";
    set(
      "observation",
      result +
        (related.length
          ? " Scenario " +
            state.site +
            " has identical eight-byte outputs to " +
            related.join(", ") +
            " on the full input table."
          : ""),
    );
  }
  function historyPanel() {
    const r = C.trace(data, state);
    one("lane").value = state.lane;
    one("bit").value = state.bit;
    one("series").value = state.series;
    one("word").replaceChildren(
      ...Array.from({ length: 4 }, (_, i) => {
        const div = node("div", "group"),
          line = node("div");
        const names = ["Reset", "Broadcast", "Private write", "Arm", "Capture"];
        r.sequence.slice(i * 5, i * 5 + 5).forEach((bit, k) => {
          const n = bitCell(bit);
          n.title = names[k] + " · " + bit;
          line.append(n);
        });
        div.append(node("span", "", "Transaction " + (i + 1)), line);
        return div;
      }),
    );
    set("identified", r.unique + " / 64");
    set("distinct", r.distinct + " / 64");
    const site = r.location.slice(0, 3).join(", ");
    const lead = "Address " + state.lane + ", bit " + state.bit + " · ";
    set(
      "found",
      lead +
        (r.copies === 1
          ? "Only the register at (" + site + ") matches."
          : r.copies +
            " registers match. The history alone cannot identify this bit."),
    );
    one("found").className = r.copies === 1 ? "good" : "bad";
  }
  function solve() {
    const r = C.resolve(data, raw, state.chosen);
    for (const btn of document.querySelectorAll("[data-input]"))
      btn.setAttribute(
        "aria-pressed",
        String(state.chosen.includes(+btn.dataset.input)),
      );
    set("distances", r.separate + " / 993 pairs separated");
    const undetected = C.images.reduce((n, m) => n + r.scores[m].undetected, 0);
    set(
      "foundCount",
      undetected
        ? undetected + " of the 82 shared inversions still look healthy."
        : r.left
          ? "All shared inversions detected. " +
            r.left +
            " group pairs still look alike."
          : "Every distinguishable group is separated in both images.",
    );
    one("counts").replaceChildren(
      ...C.images.map((m) => {
        const x = r.scores[m],
          div = node("div", "count");
        div.append(
          node("span", "", C.label(m)),
          node(
            "strong",
            "",
            x.observed + " of " + x.groups + " patterns distinct",
          ),
        );
        return div;
      }),
    );
    one("pairs").replaceChildren(
      ...r.tests.map((t) => {
        const x = node("div", "pairline");
        x.append(
          node("span", "", "Cases " + t.i + " and " + t.j),
          node(
            "strong",
            t.hits.length ? "good" : "bad",
            t.hits.length ? "A = " + t.hits.join(", ") : "Still tied",
          ),
        );
        return x;
      }),
    );
  }
  function update() {
    C.normalize(state);
    one("a").value = state.a;
    one("q").value = state.q;
    one("site").value = state.site;
    for (const b of document.querySelectorAll("[data-mode]"))
      b.setAttribute("aria-pressed", String(b.dataset.mode === state.mode));
    one("invalid").hidden = true;
    table();
    diagram();
    historyPanel();
    solve();
  }
  function selectLane(value) {
    state.lane = value;
    for (const b of document.querySelectorAll("[data-lane]"))
      b.setAttribute("aria-pressed", String(+b.dataset.lane === state.lane));
    diagram();
    historyPanel();
  }
  function choose(group) {
    state.chosen = group;
    solve();
  }
  function bind() {
    for (const a of C.inputs) {
      const b = node("button", "", "A " + a);
      b.dataset.input = a;
      b.type = "button";
      b.onclick = () =>
        choose(
          state.chosen.includes(a)
            ? state.chosen.filter((n) => n !== a)
            : [...state.chosen, a],
        );
      document.querySelector(".challenge").append(b);
    }
    one("images").onclick = (e) => {
      if (!e.target.dataset.mode || state.mode === e.target.dataset.mode)
        return;
      state.mode = e.target.dataset.mode;
      state.site = C.defaultSite(state.mode);
      populate();
      update();
    };
    one("site").onchange = () => {
      state.site = +one("site").value;
      update();
    };
    for (const k of ["a", "q"]) {
      one(k).oninput = () => {
        const ok = one("a").validity.valid && one("q").validity.valid;
        one("invalid").hidden = ok;
        if (!ok) return;
        state.a = Number(one("a").value);
        state.q = Number(one("q").value);
        table();
      };
    }
    one("lane").onchange = () => selectLane(+one("lane").value);
    one("lanes").onclick = (e) => {
      const b = e.target.closest("button");
      if (b) selectLane(+b.dataset.lane);
    };
    one("bit").onchange = () => {
      state.bit = +one("bit").value;
      diagram();
      historyPanel();
    };
    one("series").onchange = () => {
      state.series = one("series").value;
      historyPanel();
    };
    one("detect").onclick = () => choose([6]);
    one("diagnose").onclick = () => choose([19, 30, 47]);
    one("none").onclick = () => choose([]);
    one("reset").onclick = () => {
      Object.assign(state, C.initial);
      populate();
      update();
    };
    for (const id of ["missed", "mask", "isolated", "healthy"])
      one(id).onclick = () => {
        const [site, a] = {
          missed: [C.defaultSite(state.mode), 19],
          mask: [state.mode === "four" ? 1 : 22, 0],
          isolated: [42, 6],
          healthy: [0, 19],
        }[id];
        Object.assign(state, { site, a, q: 0 });
        update();
      };
    one("save").onclick = () => {
      if (!one("invalid").hidden) {
        one(one("a").validity.valid ? "q" : "a").reportValidity();
        return;
      }
      const report = C.record(data, raw, state);
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(report, null, 2) + "\n"], {
          type: "application/json",
        }),
      );
      const a = node("a");
      a.href = url;
      a.download = "shared-logic-" + state.mode + "-" + state.site + ".json";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1200);
    };
  }
  try {
    const compressed = Uint8Array.from(atob(data.columns), (c) =>
      c.charCodeAt(0),
    );
    const stream = new Blob([compressed])
      .stream()
      .pipeThrough(new DecompressionStream("gzip"));
    raw = new Uint8Array(await new Response(stream).arrayBuffer());
    if (
      raw.length !== 44 * 65536 ||
      data.decision !== "HOLD" ||
      data.measured !== false
    )
      throw Error("data");
    if (window.crypto?.subtle) {
      const hash = new Uint8Array(
        await window.crypto.subtle.digest("SHA-256", raw),
      );
      if (Array.from(hash, h).join("").toLowerCase() !== data.rawDigest)
        throw Error("content");
    }
    populate();
    bind();
    update();
    one("progress").hidden = true;
    one("tool").hidden = false;
  } catch (error) {
    set(
      "progress",
      "Unable to verify the data. Use a current browser with gzip decompression or open the raw files below.",
    );
    console.error(error);
  }
})();
