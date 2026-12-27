"use strict";

(() => {
  const {
    programs,
    layouts,
    menus,
    titles,
    corners,
    parse,
    hex,
    bit,
    evaluate,
    rowStatus,
  } = globalThis.verdictModel;
  const el = (id) => document.getElementById(id);
  const familyNames = ["Zeros", "Alternating", "Ones"];
  const statusText = {
    both: "both branches",
    sum: "addition only",
    copy: "bypass only",
    neither: "neither branch",
    absent: "missing endpoint",
  };
  const number = (n) => n.toLocaleString("en-US");
  const name = (index) => {
    const [g, , x, y] = layouts[index];
    return (
      programs[x] +
      " / " +
      programs[y] +
      (g === "transfer" ? " · 82%" : " · original")
    );
  };
  const byteOf = (n, pos) => (n >>> (Math.floor(pos / 8) * 8)) & 255;
  const byteHex = (n) => n.toString(16).toUpperCase().padStart(2, "0");
  const cells = [];
  let state = parse(location.hash);
  let gridKey = "";
  let statuses = [];

  for (let i = 0; i < 8; i++) el("layout").add(new Option(name(i), i));
  titles.forEach((label, j) => {
    el("schedule").add(
      new Option(label + " · " + number(menus[j].cost) + " trials", j),
    );
    const row = document.createElement("button");
    row.type = "button";
    row.className = "price";
    row.innerHTML =
      "<b>" +
      label +
      "</b><span>" +
      number(menus[j].cost) +
      "</span><strong>" +
      number(menus[j].both) +
      '</strong><i style="width:' +
      (100 * menus[j].both) / 4536 +
      '%"></i>';
    row.setAttribute(
      "aria-label",
      label +
        ", " +
        menus[j].cost +
        " trials per layout, " +
        menus[j].both +
        " comparisons covered. Inspect this choice.",
    );
    row.addEventListener("click", () => {
      select(4, j);
      focusTrial();
    });
    el("prices").append(row);
  });

  familyNames.forEach((label, family) => {
    const line = document.createElement("div");
    line.className = "strip";
    const title = document.createElement("b");
    title.textContent = label;
    line.append(title);
    for (let k = 0; k <= 32; k++) {
      const row = 33 * family + k;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = k;
      btn.addEventListener("click", () => select(3, row));
      btn.addEventListener("keydown", (event) => {
        const move = {
          ArrowLeft: -1,
          ArrowRight: 1,
          ArrowUp: -33,
          ArrowDown: 33,
        }[event.key];
        const j =
          event.key === "Home"
            ? 33 * family
            : event.key === "End"
              ? 33 * family + 32
              : row + move;
        if (!Number.isInteger(j)) return;
        event.preventDefault();
        const next = Math.max(0, Math.min(98, j));
        select(3, next);
        cells[next].focus();
      });
      line.append(btn);
      cells.push(btn);
    }
    el("grid").append(line);
  });

  function focusTrial() {
    el("schedule").focus({ preventScroll: true });
    el("trial").scrollIntoView({ block: "start" });
  }

  function updateGrid() {
    const [l, c, t, row, menu] = state;
    const key = [l, c, t, menu].join(".");
    if (gridKey !== key) {
      statuses = cells.map((btn, i) => {
        const code = rowStatus(l, c, t, i, menu);
        btn.className = code;
        btn.title =
          familyNames[Math.floor(i / 33)] +
          ", length " +
          (i % 33) +
          ", " +
          statusText[code];
        btn.setAttribute("aria-label", btn.title);
        return code;
      });
      gridKey = key;
    }
    cells.forEach((btn, i) => {
      btn.tabIndex = i === row ? 0 : -1;
      btn.setAttribute("aria-pressed", i === row);
    });
    const complete = statuses.filter((k) => k === "both").length;
    const absent = statuses.filter((k) => k === "absent").length;
    el("mapNote").textContent =
      titles[menu] +
      " covers " +
      complete +
      " of " +
      (99 - absent) +
      " eligible rows here. " +
      absent +
      " unavailable.";
    el("grid").setAttribute(
      "aria-label",
      name(l) +
        ", " +
        corners[c] +
        " corner, " +
        (t ? "falling" : "rising") +
        " carry. Use the arrow keys to move.",
    );
  }

  function byteRow(word, j, label, kind) {
    const top = Math.floor(j / 8) * 8 + 7;
    let s = '<div class="word ' + kind + '"><span>' + label + "</span>";
    for (let offset = 0; offset < 8; offset++) {
      const pos = top - offset;
      const value = bit(word, pos);
      s +=
        "<i " +
        (pos === j ? 'class="target"' : "") +
        ' title="Bit ' +
        pos +
        '">' +
        value +
        "</i>";
    }
    return s + "<b>" + byteHex(byteOf(word, j)) + "</b></div>";
  }

  function laneBlock(side, program, entry, trial, held) {
    const tag = "Lane " + side + " · " + program;
    if (entry === null)
      return (
        '<section class="lane missing"><h3>' +
        tag +
        "</h3><p>No strict timing target in this lane.</p></section>"
      );
    const pos = entry.j;
    const word = held ? entry.held : trial.target;
    const marker = !held ? "Expected" : entry.visible ? "Detected" : "Hidden";
    const spex = (entry.period / 1000000).toFixed(3);
    return (
      '<section class="lane ' +
      (entry.visible ? "contrast" : "blind") +
      '">' +
      '<div class="line laneTitle"><h3>' +
      tag +
      "</h3><span>" +
      marker +
      "</span></div>" +
      "<p>Bit " +
      pos +
      " · Address " +
      entry.address +
      " · " +
      spex +
      " ns estimate</p>" +
      '<div class="digits" aria-hidden="true">' +
      byteRow(trial.q, pos, "Stored", "stored") +
      byteRow(trial.target, pos, "Correct", "correct") +
      byteRow(word, pos, "Read", "read") +
      '</div><p class="explain">' +
      (entry.visible
        ? "Bit " +
          pos +
          " must change from " +
          entry.stored +
          " to " +
          entry.correct +
          "."
        : "Bit " +
          pos +
          " already holds " +
          entry.correct +
          ". A miss is invisible.") +
      '</p><p class="sr">Read word ' +
      hex(word) +
      ", target bit " +
      bit(word, pos) +
      ".</p></section>"
    );
  }

  function select(field, value) {
    state[field] = value;
    if (field < 6) state[6] = -1;
    render();
  }

  function render() {
    const [l, c, t, row, menu, branch, chosen, requested] = state;
    const page = evaluate(l, c, t, row, menu, branch);
    const variants = page.variants;
    const index = chosen < 0 || chosen >= variants.length ? page.best : chosen;
    const trial = variants[index];
    const held = Boolean(requested && page.eligible);
    state[6] = index;
    el("hold").disabled = !page.eligible;
    el("hold").checked = held;
    const selected = {
      layout: l,
      corner: c,
      carry: t,
      family: Math.floor(row / 33),
      length: row % 33,
      schedule: menu,
    };
    for (const [id, value] of Object.entries(selected))
      el(id).value = String(value);
    el("length-value").value = row % 33;
    document.querySelectorAll('[name="branch"]').forEach((n) => {
      n.checked = +n.value === branch;
    });
    el("serial").textContent =
      "Row " + String(row).padStart(2, "0") + " / Trial " + trial.transaction;
    el("verdict").textContent = !page.eligible
      ? "One comparison is unavailable"
      : !held
        ? "Both lanes write the correct answer"
        : [
            "Both missed writes look correct",
            "Only one miss is visible",
            "Both missed writes are visible",
          ][trial.n];
    for (const [id, word] of [
      ["a", trial.a],
      ["q", trial.q],
      ["want", trial.target],
    ])
      el(id).textContent = hex(word);
    el("lanes").innerHTML = trial.lanes
      .map((entry, i) =>
        laneBlock(i, programs[layouts[l][i + 2]], entry, trial, held),
      )
      .join("");
    el("attempt").replaceChildren(
      ...variants.map(
        (v, i) =>
          new Option(
            "#" + v.transaction + " · " + (page.eligible ? v.n + "/2" : "N/A"),
            i,
          ),
      ),
    );
    el("attempt").value = index;
    el("trialNote").textContent = !page.eligible
      ? "A timing endpoint is missing."
      : page.first < 0
        ? "No input in this schedule exposes both targets on this branch."
        : page.first === index
          ? "First joint test in this schedule. Both target bits were checked together in the gate model."
          : "This view computes the answer directly. The gate check used trial " +
            variants[page.first].transaction +
            ".";
    el("first").hidden = page.first < 0 || page.first === index;
    el("compare").innerHTML =
      (menu === 1
        ? "Try the eight-layout choice"
        : "Try the six-layout choice") + ' <span aria-hidden="true">→</span>';
    el("caption").textContent = page.eligible
      ? "Each lane shows the byte containing its target, from high bit to low bit. The last column is hexadecimal. " +
        (branch
          ? "Bypass copies the final carry into every position."
          : "Addition keeps the low 32 bits of A + Q + the final carry.")
      : "Both lanes need a qualifying path before a joint test can be selected. This case stays in the denominator of all comparisons.";
    document
      .querySelectorAll(".price")
      .forEach((button, i) => button.setAttribute("aria-pressed", i === menu));
    el("costNote").textContent =
      titles[menu] +
      " supplies " +
      number(menus[menu].views) +
      " branch comparisons from " +
      number(menus[menu].distinct) +
      " distinct joint overrides. The same target pair can appear at more than one corner.";
    updateGrid();
    const hash = "#" + state.join(".");
    if (location.hash !== hash) history.replaceState(null, "", hash);
  }

  el("layout").onchange = (e) => select(0, +e.target.value);
  el("corner").onchange = (e) => select(1, +e.target.value);
  el("carry").onchange = (e) => select(2, +e.target.value);
  el("family").onchange = (e) =>
    select(3, 33 * +e.target.value + (state[3] % 33));
  el("length").oninput = (e) =>
    select(3, 33 * Math.floor(state[3] / 33) + +e.target.value);
  el("schedule").onchange = (e) => select(4, +e.target.value);
  document.querySelectorAll('[name="branch"]').forEach((r) => {
    r.onchange = () => select(5, +r.value);
  });
  el("attempt").onchange = (e) => select(6, +e.target.value);
  el("hold").onchange = (e) => select(7, Number(e.target.checked));
  el("first").onclick = () => {
    select(6, -1);
    el("attempt").focus();
  };
  el("compare").onclick = () => select(4, state[4] === 1 ? 2 : 1);
  el("reset").onclick = () => {
    state = parse("");
    render();
  };
  window.addEventListener("hashchange", () => {
    if (location.hash === "#cost" || location.hash === "#trial") {
      history.replaceState(null, "", "#" + state.join("."));
      return;
    }
    state = parse(location.hash);
    render();
  });
  el("nextMiss").onclick = () => {
    const start = ((state[0] * 3 + state[1]) * 2 + state[2]) * 99 + state[3];
    for (let n = 1; n <= 4752; n++) {
      const j = (start + n) % 4752;
      const fields = [
        Math.floor(j / 594),
        Math.floor(j / 198) % 3,
        Math.floor(j / 99) % 2,
        j % 99,
      ];
      const status = rowStatus(...fields, 1);
      if (status === "absent" || status === "both") continue;
      state = [...fields, 1, status === "sum" ? 1 : 0, -1, 1];
      render();
      focusTrial();
      break;
    }
  };
  el("download").onclick = () => {
    const [l, c, t, , menu] = state;
    const header =
      "group,mode,corner,initial_carry,row,family,low_ones,schedule,lane_0_bit,lane_1_bit,addition_trial,bypass_trial,classification";
    const rows = statuses.map((code, i) => {
      const branches = [0, 1].map((b) => evaluate(l, c, t, i, menu, b));
      const first = branches.map((v) =>
        !v.eligible
          ? "absent"
          : v.first < 0
            ? "miss"
            : v.variants[v.first].transaction,
      );
      return [
        layouts[l][0],
        layouts[l][1],
        ["ff", "tt", "ss"][c],
        t,
        i,
        Math.floor(i / 33),
        i % 33,
        menus[menu].key,
        ...branches[0].bits,
        ...first,
        code,
      ].join(",");
    });
    const url = URL.createObjectURL(
      new Blob([[header, ...rows, ""].join("\n")], { type: "text/csv" }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download =
      "silicon-verdict-" +
      [layouts[l][0], layouts[l][1], corners[c], t, menus[menu].key].join("-") +
      ".csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
  };
  render();
})();
