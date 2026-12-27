"use strict";
(() => {
  const byId = (id) => document.getElementById(id);
  const M = svTag,
    data = svTagData;
  if (
    data.physical !== false ||
    data.approved !== false ||
    data.evidence !== "extracted_model"
  )
    throw Error("Wrong evidence class");
  let state = M.parse(location.hash);
  const ps = (v, d = 3) => Math.abs(v / 1000).toFixed(d);
  const signed = (v, d = 3) => (v < 0 ? "−" : v > 0 ? "+" : "") + ps(v, d);
  const winner = (v) => (v === 0 ? "Tied" : v < 0 ? "Direct" : "Neural");
  const group = (v) =>
    Math.abs(v) <= 50000 ? "close" : v < 0 ? "direct" : "neural";
  const describe = (v) =>
    v === 0 ? "Tie" : winner(v) + " by " + ps(v) + " ps";
  function layout(item, key) {
    const title =
      state.factor === "request"
        ? item.request + "% request"
        : M.names[item.tag];
    const colors = {
      control: "#658284",
      delay: "#324e52",
      direct: "#7defc4",
      neural: "#ffb77e",
    };
    let points = "";
    for (const cls of ["delay", "control", "direct", "neural"]) {
      const radius = cls === "delay" ? 1.15 : cls === "control" ? 1.5 : 2.5;
      const marks = item[cls]
        .map(
          ([x, y]) =>
            '<circle cx="' +
            x / 1000 +
            '" cy="' +
            (154980 - y) / 1000 +
            '" r="' +
            radius +
            '"/>',
        )
        .join("");
      points += '<g fill="' + colors[cls] + '">' + marks + "</g>";
    }
    const lab =
      "Register locations in " +
      title +
      " for " +
      (item.order ? "exchanged" : "original") +
      " order";
    const value = item.gaps[state.corner];
    const outline =
      '<svg role="img" aria-label="' +
      lab +
      '" viewBox="-4 -4 210.08 162.98"><defs><pattern id="grid' +
      key +
      '" patternUnits="userSpaceOnUse" width="20.208" height="15.498"><path d="M0 15.498V0H20.208" fill="none" stroke="#365459" stroke-width=".65"/></pattern></defs><rect width="202.08" height="154.98" fill="url(#grid' +
      key +
      ')" stroke="#719194" stroke-width=".7"/>' +
      points +
      "</svg>";
    return (
      '<div class="die"><h3>' +
      title +
      "</h3>" +
      outline +
      '<b class="' +
      group(value) +
      '">' +
      signed(value) +
      " ps</b><small>" +
      Number(item.initial) * 100 +
      '% initial density</small><a target="_blank" rel="noopener" href="https://github.com/nazeeh111/Silicon-Verdict/actions/runs/' +
      item.run +
      '">Build ' +
      item.run +
      " ↗</a></div>"
    );
  }
  function drawDetail(row) {
    const a = row.a,
      b = row.b,
      shift = signed(row.shift);
    byId("selection").textContent = row.order + " · " + row.label;
    byId("finding").textContent = row.flip
      ? winner(row.from) + " to " + winner(row.to)
      : Math.min(Math.abs(row.from), Math.abs(row.to)) <= 50000
        ? "Within the 50 ps band"
        : winner(row.to) + " leads both";
    byId("dies").innerHTML = layout(a, 0) + layout(b, 1);
    const note = {
      tag: "Only the status digit changes in the RTL.",
      bypass: "Two existing bits now invert the bypass lanes independently.",
      request: "Only the requested placement density changes.",
    }[state.factor];
    byId("description").textContent =
      note +
      " The signed gap moves by " +
      shift +
      " ps. Signal wire length changes from " +
      (a.route_um / 1000).toFixed(3) +
      " to " +
      (b.route_um / 1000).toFixed(3) +
      " mm.";
  }
  function drawRows(rows) {
    const limit = { ff: 500000, tt: 800000, ss: 1200000 }[state.corner];
    const pos = (v) => 50 + (50 * v) / limit;
    const fmt = (n) => (n === 0 ? "0" : (n < 0 ? "−" : "+") + Math.abs(n));
    const type = state.factor;
    byId("keyA").textContent =
      type === "tag"
        ? "D broadcast"
        : type === "bypass"
          ? "E broadcast"
          : "76% request";
    byId("keyB").textContent =
      type === "tag"
        ? "E broadcast"
        : type === "bypass"
          ? "E inversion"
          : "82% request";
    byId("axis").innerHTML = [-1, -0.5, 0, 0.5, 1]
      .map((n) => "<span>" + fmt((n * limit) / 1000) + "</span>")
      .join("");
    const root = byId("rows");
    root.style.setProperty("--band", pos(50000) - 50 + "%");
    const nodes = rows.map((r, i) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "track";
      const u = pos(r.from),
        v = pos(r.to);
      const mark = (value, p, a) =>
        '<span class="point ' +
        group(value) +
        " " +
        (a ? "before" : "after") +
        '" style="--x:' +
        p +
        '%"><i></i><span style="--label:' +
        Math.min(91, Math.max(9, p)) +
        '%">' +
        signed(value) +
        "</span></span>";
      const isSmall = Math.min(Math.abs(r.from), Math.abs(r.to)) <= 50000;
      button.innerHTML =
        '<span class="identify"><b>' +
        r.order +
        "</b><small>" +
        r.label +
        '</small></span><span class="rail" aria-hidden="true"><svg class="join" preserveAspectRatio="none" viewBox="0 0 100 14"><line x1="' +
        u +
        '" y1="0" x2="' +
        v +
        '" y2="14" stroke="currentColor" vector-effect="non-scaling-stroke" stroke-width="1.7"/></svg>' +
        mark(r.from, u, true) +
        mark(r.to, v, false) +
        '</span><span class="result">' +
        (r.flip ? "Flips" : isSmall ? "Close" : "Holds") +
        "</span>";
      button.setAttribute(
        "aria-label",
        r.order +
          ", " +
          r.label +
          ". " +
          byId("keyA").textContent +
          ", " +
          describe(r.from) +
          ". " +
          byId("keyB").textContent +
          ", " +
          describe(r.to) +
          ". " +
          (r.flip ? "Reversal" : "No strict reversal") +
          ".",
      );
      button.setAttribute("aria-pressed", i === state.index);
      button.addEventListener("click", () => {
        state.index = i;
        for (const other of root.children)
          other.setAttribute("aria-pressed", button === other);
        drawDetail(r);
        updateURL();
      });
      return button;
    });
    root.replaceChildren(...nodes);
    drawDetail(rows[state.index]);
  }
  function drawCost() {
    const result = M.report(data, state);
    byId("rule").value = state.rule;
    byId("explain").textContent = M.rules[state.rule];
    const display = [
      ["Mean loss", ps(result.mean) + " ps"],
      ["Worst loss", ps(result.max) + " ps"],
      ["Wrong picks", result.misses + " of 6"],
      [
        "Mean absolute gap error",
        result.error === null ? "No forecast" : ps(result.error) + " ps",
      ],
    ];
    byId("summary").innerHTML = display
      .map(([k, v]) => "<div><dt>" + k + "</dt><dd>" + v + "</dd></div>")
      .join("");
    byId("title").textContent =
      M.corners[state.corner] + " corner · periods and gaps in picoseconds";
    byId("decisions").innerHTML = result.rows
      .map((r) => {
        const vals = [
          r.name,
          r.order,
          r.predicted === null
            ? "—"
            : signed(r.predicted, r.predicted % 1 ? 4 : 3),
          signed(r.observed),
          r.pick,
          ps(r.extra),
        ];
        const headings = [
          "Layout",
          "Order",
          "Prediction",
          "Routed gap",
          "Pick",
          "Loss",
        ];
        return (
          "<tr>" +
          vals
            .map((v, i) =>
              i
                ? '<td data-label="' +
                  headings[i] +
                  '" class="' +
                  (i === 5 && r.extra ? "lost" : "") +
                  '">' +
                  v +
                  "</td>"
                : '<th scope="row">' + v + "</th>",
            )
            .join("") +
          "</tr>"
        );
      })
      .join("");
    byId("lesson").textContent =
      "Midpoint and original D76 made the same six choices. Their losses must tie, even when their gap predictions differ.";
    const exportLink = byId("export");
    exportLink.href =
      "data:text/csv;charset=utf-8," + encodeURIComponent(M.csv(data, state));
    exportLink.download =
      "silicon-verdict-" + state.corner + "-" + state.rule + ".csv";
  }
  function updateURL() {
    const target = M.serialize(state);
    if (location.hash !== target) history.replaceState(null, "", target);
    byId("share").value = location.href;
  }
  function render() {
    for (const radio of document.querySelectorAll('input[type="radio"]'))
      radio.checked = state[radio.name] === radio.value;
    drawRows(M.pairs(data, state));
    drawCost();
    updateURL();
  }
  for (const input of document.querySelectorAll('input[type="radio"]')) {
    input.addEventListener("change", () => {
      if (input.name === "factor") state.index = 0;
      state[input.name] = input.value;
      render();
    });
  }
  byId("rule").addEventListener("change", (ev) => {
    state.rule = ev.target.value;
    drawCost();
    updateURL();
  });
  const share = byId("share");
  const link = byId("permalink");
  function expose(visible) {
    share.hidden = !visible;
    link.setAttribute("aria-expanded", String(visible));
    if (visible) {
      share.focus();
      share.select();
    }
  }
  link.addEventListener("click", () => expose(share.hidden));
  share.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") {
      expose(false);
      link.focus();
    }
  });
  document.querySelector(".jump").addEventListener("click", (ev) => {
    ev.preventDefault();
    byId("comparison").focus();
    byId("comparison").scrollIntoView();
  });
  window.addEventListener("hashchange", () => {
    state = M.parse(location.hash);
    render();
  });
  render();
})();
