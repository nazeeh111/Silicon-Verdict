"use strict";
(() => {
  const M = svInputs;
  const data = window.SV_INPUTS;
  const byId = (id) => document.getElementById(id);
  const write = (id, value) => {
    byId(id).textContent = value;
  };
  const count = (n) => BigInt(n).toLocaleString("en-US");
  const percentage = new Intl.NumberFormat("en-US", {
    style: "percent",
    maximumSignificantDigits: 6,
  });
  const pct = (n, total) => percentage.format(Number(n) / Number(total));
  const color = (gap) => M.winner(gap).toLowerCase();
  const lead = (gap) => (gap === 0 ? "Tied" : M.winner(gap) + " leads");
  const scored = (node, gap) => {
    node.textContent = gap === null ? "Unscored" : M.signed(gap);
    node.className = gap === null ? "" : color(gap);
  };
  let state = M.parse(location.hash);
  let panel;
  const share = byId("share"),
    url = byId("url"),
    link = byId("permalink");
  const controls = document.querySelectorAll('input[name="corner"]');

  function save() {
    const hash = M.serialize(state);
    if (location.hash !== hash) history.replaceState(null, "", hash);
    url.value = location.href;
  }

  function chart() {
    const { earlier, rescored, complete } = panel;
    const coverage = pct(earlier.count, complete.count);
    write(
      "headline",
      ["The lead stays put", "The lead changes once", "The lead changes twice"][
        panel.changes
      ],
    );
    write(
      "coverage",
      panel.rows.length - panel.added.length + " of 66 carry classes",
    );
    write("fraction", coverage + " of uniform inputs");
    const limit =
      Math.ceil(
        Math.max(...[earlier, rescored, complete].map((r) => Math.abs(r.gap))) /
          50000,
      ) * 50;
    byId("axis").innerHTML = [-1, -0.5, 0, 0.5, 1]
      .map(
        (t) =>
          "<span>" +
          (t < 0 ? "−" : t > 0 ? "+" : "") +
          Math.abs(t * limit) +
          "</span>",
      )
      .join("");
    for (const [key, caption] of [
      ["earlier", coverage + " of inputs"],
      ["rescored", "Same " + coverage],
      ["complete", "100% of inputs"],
    ]) {
      const row = byId(key),
        gap = panel[key].gap;
      row.className = color(gap);
      row.querySelector("small").textContent = caption;
      row.querySelector("b").textContent = M.signed(gap);
      row.querySelector(".result small").textContent = lead(gap);
      row.querySelector("i").style.width =
        (50 * Math.abs(gap)) / (1000 * limit) + "%";
    }
    write(
      "steps",
      "Rescoring the same inputs shifts the gap by " +
        M.signed(rescored.gap - earlier.gap) +
        ". Adding the rest shifts it by " +
        M.signed(complete.gap - rescored.gap) +
        ". Changes use unrounded means.",
    );
  }

  function mixture() {
    const { percent, gap } = M.mix(panel, state.share);
    share.value = percent;
    share.setAttribute("aria-valuetext", percent + "% recovered inputs");
    write("percent", percent + "%");
    scored(byId("mix-gap"), gap);
    write("mix-lead", lead(gap));
    for (const [id, preset] of [
      ["none", 0],
      ["natural", panel.natural / 100],
      ["all", 100],
    ])
      byId(id).setAttribute("aria-pressed", percent === preset);
  }

  function setupMixture() {
    const { recovered, crossing, rescored } = panel;
    write(
      "recovery",
      "The recovered inputs alone average " +
        M.signed(recovered.gap) +
        ". Adjust their share while keeping both group means fixed.",
    );
    write("natural", "Natural " + panel.natural / 100 + "%");
    const track = document.querySelector(".track");
    track.style.setProperty("--left", "var(--" + color(rescored.gap) + ")");
    track.style.setProperty("--right", "var(--" + color(recovered.gap) + ")");
    track.style.setProperty("--tie", (crossing ?? 0) + "%");
    byId("marker").hidden = crossing === null;
    byId("neighbors").hidden = crossing === null;
    if (crossing !== null) {
      const lower = Math.floor(crossing * 100);
      for (const [id, share] of [
        ["below", lower],
        ["above", lower + 1],
      ]) {
        const button = byId(id);
        button.textContent = "Try " + share / 100 + "%";
        button.onclick = () => setShare(share);
      }
    }
    write(
      "crossing",
      crossing === null
        ? M.winner(rescored.gap) + " leads at every mix. There is no crossover."
        : "The lead changes at about " +
            crossing.toFixed(3) +
            "% recovered inputs.",
    );
    mixture();
  }

  function setShare(value) {
    state.share = value;
    mixture();
    save();
  }

  function changeClass(carry, k) {
    state.carry = carry;
    state.k = k;
    inspect();
    save();
  }
  function classList() {
    const { added, recovered, complete, earlier } = panel;
    write(
      "breakdown",
      added.length + " classes cover " + panel.natural / 100 + "% of inputs",
    );
    write(
      "recovered-note",
      "The earlier query scored " +
        count(earlier.count) +
        " inputs. These classes account for the remaining " +
        count(recovered.count) +
        ". Select one to inspect it.",
    );
    byId("recovered").replaceChildren(
      ...added.map((row) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "class-grid";
        const mass = pct(row.total, complete.count);
        button.setAttribute(
          "aria-label",
          "Starting carry " +
            row.carry +
            ", run length " +
            row.k +
            ", " +
            mass +
            " of inputs, gap " +
            M.signed(row.gap_fs),
        );
        button.innerHTML =
          "<span>" +
          row.carry +
          "</span><span>" +
          row.k +
          '</span><span class="mass"><i style="width:' +
          mass +
          '"></i>' +
          mass +
          "</span><b></b>";
        scored(button.querySelector("b"), row.gap_fs);
        button.addEventListener("click", () => changeClass(row.carry, row.k));
        return button;
      }),
    );
    const example = panel.rows
      .filter(
        (r) =>
          r.old_gap_fs * r.gap_fs < 0 &&
          Math.min(Math.abs(r.old_gap_fs), Math.abs(r.gap_fs)) > 50000,
      )
      .sort((a, b) => Number(b.total) - Number(a.total))[0];
    const line = byId("example");
    line.replaceChildren();
    if (example) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = "Try c = " + example.carry + ", k = " + example.k;
      button.addEventListener("click", () =>
        changeClass(example.carry, example.k),
      );
      line.append("An earlier class also switched leaders. ", button, ".");
    }
  }

  function inspect() {
    byId("carry").value = state.carry;
    byId("k").value = state.k;
    const { row, direct, neural } = M.inspect(panel, state);
    for (const [i, button] of Array.from(byId("recovered").children).entries())
      button.setAttribute("aria-pressed", panel.added[i] === row);
    write(
      "class-coverage",
      count(row.total) +
        " inputs · " +
        pct(row.total, panel.complete.count) +
        " of all triples",
    );
    scored(byId("old-gap"), row.old_gap_fs);
    scored(byId("new-gap"), row.gap_fs);
    byId("endpoints").innerHTML = [
      ["Direct", direct],
      ["Neural", neural],
    ]
      .map(
        ([name, endpoint]) =>
          '<tr><th scope="row">' +
          name +
          "</th><td>" +
          endpoint.bit +
          "</td><td>" +
          (endpoint.rise ? "Rise" : "Fall") +
          "</td><td>" +
          (endpoint.period / 1000).toFixed(3) +
          "</td></tr>",
      )
      .join("");
    write(
      "class-note",
      "Bit 0 is the lowest bit. Both selected writes would change stored bits on " +
        count(row.visible) +
        " inputs in this class (" +
        pct(row.visible, row.total) +
        ").",
    );
  }

  function averages() {
    const { complete, visible, equal, peak } = panel;
    byId("averages").replaceChildren(
      ...[
        ["Natural", count(complete.count) + " equally likely inputs", complete],
        ["Equal classes", "1/66 per carry class", equal],
        [
          "Visible writes",
          count(visible.count) + " inputs with both changes",
          visible,
        ],
      ].map(([title, note, result]) => {
        const entry = document.createElement("div");
        entry.innerHTML =
          "<dt>" + title + "<small>" + note + "</small></dt><dd></dd>";
        scored(entry.querySelector("dd"), result.gap);
        return entry;
      }),
    );
    write(
      "peak",
      "The gap between the two peak periods is " +
        M.signed(peak) +
        ". Each peak can come from a different input.",
    );
  }

  function render() {
    panel = M.report(data, state);
    byId("layout").value = state.layout;
    for (const radio of controls) radio.checked = radio.value === state.corner;
    chart();
    setupMixture();
    classList();
    inspect();
    averages();
    save();
  }

  for (const [value, label] of Object.entries(M.layouts))
    byId("layout").add(new Option(label, value));
  for (let k = 0; k <= 32; k++) byId("k").add(new Option(k, k));
  byId("layout").addEventListener("change", (e) => {
    state.layout = e.target.value;
    state.share = "natural";
    render();
  });
  for (const radio of controls)
    radio.addEventListener("change", () => {
      state.corner = radio.value;
      render();
    });
  for (const key of ["carry", "k"])
    byId(key).addEventListener("change", () => {
      changeClass(Number(byId("carry").value), Number(byId("k").value));
    });
  share.addEventListener("input", () => {
    state.share = Math.round(share.valueAsNumber * 100);
    mixture();
  });
  share.addEventListener("change", save);
  for (const [id, value] of [
    ["none", 0],
    ["natural", "natural"],
    ["all", 10000],
  ])
    byId(id).addEventListener("click", () => setShare(value));
  function expose(visible) {
    url.hidden = !visible;
    link.setAttribute("aria-expanded", visible);
    if (visible) {
      url.focus();
      url.select();
    }
  }
  link.addEventListener("click", () => expose(url.hidden));
  url.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      expose(false);
      link.focus();
    }
  });
  window.addEventListener("hashchange", () => {
    state = M.parse(location.hash);
    render();
  });
  document.querySelector(".jump").addEventListener("click", (e) => {
    e.preventDefault();
    byId("comparison").focus();
    byId("comparison").scrollIntoView();
  });
  render();
  for (const section of document.querySelectorAll("section[hidden]"))
    section.hidden = false;
})();
