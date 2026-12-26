"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  const data = globalThis.SV_FILTERS;
  const fmt = (fs, sign = false, precision = 3) =>
    (fs < 0 ? "−" : fs > 0 && sign ? "+" : "") +
    (Math.abs(fs) / 1000).toFixed(precision);
  const n = (x) => x.toLocaleString("en-US");
  const cls = (x) => (x < 0 ? "negative" : x > 0 ? "positive" : "tie");
  const option = (id, val, desc) => $(id).add(new Option(desc, val));
  const opt = (id, raw) => {
    if ([...$(id).options].some((x) => x.value === raw)) $(id).value = raw;
  };
  const choose = (id, val) => {
    $(id).checked = val;
  };
  const link = (name, text) => {
    const a = document.createElement("a"),
      url = URL.createObjectURL(
        new Blob([text], { type: "text/csv;charset=utf-8;" }),
      );
    a.download = name;
    a.href = url;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  };
  const notes = {
    fitted:
      "Primary test. The correction learned from 32 three-term tasks. All filter choices were frozen before routing.",
    updated:
      "The updated fit adds 24 four-term accumulators to training. It has never seen a filter layout.",
    conservative:
      "Take the worse predicted loss from mapping and the updated fit. Here it selected exactly the same sources as the updated fit.",
    unit: "Choose the earliest final change over 65,536 input transitions using unit gate delays.",
    area: "Select the smallest mapped cell area with no timing information.",
    direct:
      "Use one expression with four constant products. This is a fixed conventional implementation.",
    controls:
      "Use the shortest mapped period from the six conventional sources only.",
    plus_sparse:
      "Add the Sparse implementation to the six conventional sources and use mapped period.",
    conventional_oracle:
      "Hindsight only. Use all six routed settings to select a minimax source from just the conventional designs.",
  };
  let model;
  const preset = new URLSearchParams(location.search);
  const pairs = [
    "1, 4",
    "2, 3",
    "1, 5",
    "1, 6",
    "2, 5",
    "3, 4",
    "1, 7",
    "3, 5",
  ];
  function showMatrix() {
    const results = model.compare("fitted").decisions;
    let body =
      "<span>±</span>" +
      Array.from({ length: 8 }, (_, i) => "<span>v" + i + "</span>").join("");
    for (let i = 0; i < 8; i++) {
      body += '<span class="row">' + pairs[i] + "</span>";
      for (const item of results.filter(
        (row) => model.tasks[row.key].magnitude === i,
      )) {
        const cost = item.cost;
        body +=
          '<i title="' +
          item.key +
          "  " +
          fmt(cost, true) +
          ' ps" class="' +
          (cost > 0 ? "harm" : cost < 0 ? "help" : "") +
          '">' +
          (cost > 0 ? "+" : cost < 0 ? "−" : "") +
          "</i>";
      }
    }
    $("matrix").innerHTML = body;
  }
  function saveState() {
    const s = new URLSearchParams();
    for (const id of [
      "task",
      "rule",
      "omit",
      "context",
      "sample",
      "radius",
      "share",
    ])
      if ($(id).value) s.set(id, $(id).value);
    for (const id of ["clean", "unique", "sameMap"])
      if ($(id).checked) s.set(id, "1");
    if (gap()) s.set("gap", "1");
    if (location.protocol !== "file:")
      history.replaceState(null, "", "?" + s + location.hash);
  }
  const gap = () =>
    document.querySelector("input[name=mode]:checked").value === "gap";
  function showPolicy() {
    const rule = $("rule").value,
      omit = $("omit").value,
      result = model.compare(rule, omit);
    $("ruleNote").textContent = notes[rule];
    const amount = (id, value) => {
      $(id).innerHTML =
        fmt(value / result.total, id === "delta") + " <small>ps</small>";
    };
    amount("meanA", result.mapped);
    amount("meanB", result.chosen);
    amount("delta", result.cost);
    $("deltaWrap").className = cls(result.cost);
    $("switched").textContent = result.better + " / " + result.worse;
    const same = result.total - result.changed.length,
      tied = result.changed.length - result.better - result.worse;
    $("heading").textContent =
      result.changed.length + " changes in " + result.total + " tasks";
    $("quiet").textContent =
      same +
      " unchanged selections. " +
      (tied ? tied + " switches tie on loss. " : "") +
      "Change is the alternative loss minus the mapped loss. Select a row to see the settings.";
    const max = Math.max(1, ...result.changed.map((d) => Math.abs(d.cost)));
    const current = $("task").value;
    $("task").replaceChildren();
    for (const row of result.decisions) option("task", row.key, row.key);
    $("changed").replaceChildren();
    for (const row of result.changed) {
      const b = document.createElement("button");
      b.className = "pick";
      b.type = "button";
      b.dataset.key = row.key;
      b.setAttribute("aria-controls", "detail");
      const width = ((48 * Math.abs(row.cost)) / max).toFixed(4);
      b.setAttribute(
        "aria-label",
        row.key +
          ", " +
          model.labels[row.a.key] +
          " to " +
          model.labels[row.b.key] +
          ", " +
          fmt(row.cost, true) +
          " ps",
      );
      b.innerHTML =
        "<span>" +
        row.key +
        '</span><span class="track" aria-hidden="true"><i class="' +
        cls(row.cost) +
        '" ' +
        (row.cost ? 'style="width:' + width + '%"' : "") +
        '></i></span><strong class="' +
        cls(row.cost) +
        '">' +
        fmt(row.cost, true) +
        "</strong>";
      b.addEventListener("click", () => {
        $("task").value = row.key;
        showTask();
        if (matchMedia("(max-width:850px)").matches) {
          $("task").focus({ preventScroll: true });
          $("detail").scrollIntoView({ block: "start" });
        }
      });
      $("changed").append(b);
    }
    opt("task", result.changed[0]?.key);
    opt("task", current || "f2v0");
    showTask();
  }
  function showTask() {
    const key = $("task").value,
      t = model.tasks[key],
      rule = $("rule").value;
    for (const b of document.querySelectorAll("#changed button"))
      b.setAttribute("aria-pressed", String(b.dataset.key === key));
    const chosen = $("changed").querySelector('[aria-pressed="true"]');
    if (chosen) {
      const box = $("changed"),
        diff =
          chosen.getBoundingClientRect().top - box.getBoundingClientRect().top;
      if (diff < 0 || diff + chosen.offsetHeight > box.clientHeight)
        box.scrollTop += diff - box.clientHeight / 2;
    }
    const a = t.jobs[t.choices.mapped],
      b = t.jobs[t.choices[rule]];
    $("weights").textContent =
      "Weights   [ " +
      t.coefficients.map((x) => (x < 0 ? "−" + -x : String(x))).join(", ") +
      " ]";
    $("race").innerHTML = [a, b]
      .map(
        (row, i) =>
          "<div><span>" +
          (i ? "Alternative" : "Mapped choice") +
          "</span><b>" +
          model.labels[row.key] +
          "</b><strong>" +
          fmt(row.loss) +
          " ps</strong></div>",
      )
      .join("");
    const entry = (name, j, i) =>
      '<span class="' +
      (j.extras[i] === j.loss && j.loss > 0 ? "peak" : "") +
      '" title="' +
      name +
      ' extra period">' +
      fmt(j.extras[i]) +
      "</span>";
    $("arrivals").innerHTML =
      "<div><span>Gap in ps</span><span>Mapped</span><span>Alternative</span></div>" +
      model.contexts
        .map(
          (c, i) =>
            "<div><span>" +
            c +
            "</span>" +
            entry("Mapped", a, i) +
            entry("Alternative", b, i) +
            "</div>",
        )
        .join("");
    const wins = b.periods.filter((x, i) => x < a.periods[i]).length,
      losses = b.periods.filter((x, i) => x > a.periods[i]).length;
    const message =
      a.key === b.key
        ? "Both rules chose " + model.labels[a.key] + "."
        : model.labels[b.key] +
          " wins " +
          wins +
          " settings, loses " +
          losses +
          " and ties " +
          (6 - wins - losses) +
          ". " +
          (a.loss === b.loss
            ? "The losses tie."
            : "Loss " +
              (b.loss > a.loss ? "rises" : "falls") +
              " by " +
              fmt(Math.abs(b.loss - a.loss)) +
              " ps.");
    $("explanation").textContent =
      key +
      " · " +
      message +
      " " +
      (t.optimum === 0
        ? "One choice can win everywhere."
        : "Even the best fixed choice gives up " + fmt(t.optimum) + " ps.") +
      " L and R denote opposite pin assignments.";
    $("ledger-title").textContent = "All ten sources for " + key;
    showTable();
  }
  function showTable() {
    const t = model.tasks[$("task").value],
      i = Number($("context").value);
    const m = gap(),
      rule = $("rule").value;
    const start = Math.min(...t.candidates.map((r) => r.mapped));
    $("unitNote").textContent =
      (m
        ? "Subtract each column’s own minimum."
        : "The mapped estimate uses typical cells and ideal wires.") +
      " Loss always covers six routed settings. Green marks the column minima.";
    const cell = (x, best) =>
      "<td" + (x === best ? ' class="win"' : "") + ">" + fmt(x) + "</td>";
    document.querySelector("#times tbody").innerHTML = [...t.candidates]
      .sort((a, b) => a.loss - b.loss)
      .map((r) => {
        const codes = [];
        if (r.key === t.choices.mapped) codes.push("Mapped");
        if (r.key === t.choices[rule]) codes.push("Other");
        if (r.repeat) codes.push("Repeated map");
        if (r.warning)
          codes.push(r.warning + " flag" + (r.warning === 1 ? "" : "s"));
        return (
          '<tr><th scope="row">' +
          model.labels[r.key] +
          (codes.length ? "<span>" + codes.join(" · ") + "</span>" : "") +
          "</th>" +
          cell(m ? r.mapped - start : r.mapped, m ? 0 : start) +
          cell(m ? r.extras[i] : r.periods[i], m ? 0 : t.minima[i]) +
          cell(r.loss, t.optimum) +
          '<td class="' +
          (r.warning ? "flag" : "") +
          '">' +
          r.warning +
          "</td></tr>"
        );
      })
      .join("");
    const repeat = t.candidates
      .filter((r) => r.repeat)
      .map(
        (r) =>
          model.labels[r.key] +
          " shares its mapped file with " +
          model.labels[t.candidates.find((o) => o.map === r.map).key] +
          ".",
      );
    $("aliases").textContent = repeat.join(" ");
    $("aliases").hidden = !repeat.length;
    saveState();
  }
  function selectedPairs() {
    return model.panel(
      $("clean").checked,
      $("unique").checked,
      $("sample").value,
    );
  }
  function showPairs() {
    const v = selectedPairs(),
      count = v.pairs.length;
    $("pairResult").textContent =
      n(v.reversals) +
      " reversals in " +
      n(count) +
      " pairs (" +
      ((100 * v.reversals) / count).toFixed(2) +
      "%).";
    const pieces = [v.reversals, v.ties, count - v.reversals - v.ties];
    document
      .querySelectorAll(".mix i")
      .forEach((it, i) => (it.style.width = (100 * pieces[i]) / count + "%"));
    $("mixKey").innerHTML = ["reversed", "tied", "preserved"]
      .map((key, i) => "<span>" + n(pieces[i]) + " " + key + "</span>")
      .join("");
    $("wideNote").textContent = v.wide.length
      ? "Differences in ps, first minus second. Select a pair to see the full task. The task selector resets any family omission."
      : "No wide reversal occurs in this subset.";
    $("wide").replaceChildren();
    for (const p of v.wide) {
      const b = document.createElement("button");
      b.className = "wide";
      b.type = "button";
      b.innerHTML =
        "<span>" +
        p.key +
        "</span><span>" +
        model.labels[p.a] +
        " vs. " +
        model.labels[p.b] +
        '</span><span class="swap">' +
        fmt(p.before, true) +
        " → " +
        fmt(p.after, true) +
        " ps</span><span>" +
        (p.warning ? "Early warning" : "Open task ↑") +
        "</span>";
      b.addEventListener("click", () => {
        $("omit").value = "";
        showPolicy();
        $("task").value = p.key;
        $("context").value = "0";
        document.querySelector('input[value="absolute"]').checked = true;
        showTask();
        $("ledger").focus({ preventScroll: true });
        $("ledger").scrollIntoView({ block: "start" });
      });
      $("wide").append(b);
    }
    saveState();
  }
  function showInterval() {
    const id =
      ($("sameMap").checked ? "mapped" : "source") + "-" + $("share").value;
    const r = +$("radius").value;
    const hit = data.intervals.find((z) => z.radius === r && z.group === id);
    const [start, end] = hit.bounds.map((u) => -u / 256).reverse();
    $("range").textContent =
      (start === end
        ? fmt(start, true)
        : fmt(start, true) + " to " + fmt(end, true)) + " ps";
    const [a, b = 1] = data.roots[id].split("/").map(Number);
    $("threshold").textContent =
      (start > 0
        ? "The correction still costs more. "
        : "A tie is possible. ") +
      "The first possible tie is at ±" +
      (a / b).toFixed(6).replace(/0+$/, "") +
      " ps per estimate.";
    saveState();
  }
  function reset(query) {
    $("rule").value = "fitted";
    $("omit").value = "";
    $("context").value = "0";
    $("sample").value = "all";
    $("radius").value = "10";
    $("share").value = "free";
    for (const id of ["rule", "omit", "context", "sample", "radius", "share"])
      if (query.has(id)) opt(id, query.get(id));
    for (const id of ["clean", "unique", "sameMap"])
      choose(id, query.get(id) === "1");
    document.querySelector(
      'input[value="' + (query.get("gap") === "1" ? "gap" : "absolute") + '"]',
    ).checked = true;
    $("task").replaceChildren();
    showPolicy();
    if (query.has("task")) opt("task", query.get("task"));
    showTask();
    showPairs();
    showInterval();
  }
  try {
    model = globalThis.filterStudy(data);
    for (const [id, name] of Object.entries(model.rules))
      option("rule", id, name);
    option("omit", "", "Keep all eight pairs");
    pairs.forEach((x, i) => option("omit", i, "Omit " + x));
    model.contexts.forEach((x, i) =>
      option(
        "context",
        i,
        x.endsWith("L") ? x.slice(0, -1) + "left" : x.slice(0, -1) + "right",
      ),
    );
    for (const x of [0, 2, 5, 10, 25, 50])
      option("radius", x, x ? "±" + x + " ps" : "No error");
    showMatrix();
    $("ready").hidden = false;
    reset(preset);
    for (const id of ["rule", "omit"])
      $(id).addEventListener("change", showPolicy);
    $("restore").addEventListener("click", () => reset(new URLSearchParams()));
    $("task").addEventListener("change", showTask);
    $("context").addEventListener("change", showTable);
    document
      .querySelectorAll('input[name="mode"]')
      .forEach((el) => el.addEventListener("change", showTable));
    for (const id of ["clean", "unique", "sample"])
      $(id).addEventListener("change", showPairs);
    for (const id of ["radius", "share", "sameMap"])
      $(id).addEventListener("change", showInterval);
    $("save").addEventListener("click", () =>
      link(
        "silicon-verdict-" + $("task").value + "-" + $("rule").value + ".csv",
        model.csv($("task").value, $("rule").value),
      ),
    );
    $("pairSave").addEventListener("click", () =>
      link(
        "silicon-verdict-pairs-" +
          $("sample").value +
          ($("clean").checked ? "-clean" : "") +
          ($("unique").checked ? "-unique" : "") +
          ".csv",
        model.pairCsv(selectedPairs()),
      ),
    );
  } catch (e) {
    $("error").hidden = false;
    $("ready").hidden = true;
    throw e;
  }
})();
