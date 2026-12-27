"use strict";
(() => {
  const $ = (id) => document.getElementById(id),
    alert = $("problem");
  let app;
  try {
    app = globalThis.polarityStudy(globalThis.SV_POLARITY);
  } catch (err) {
    alert.textContent =
      "The signed timing data did not pass validation. Reload the complete study.";
    console.error(err);
    return;
  }
  alert.hidden = true;
  const {
    labels,
    rules,
    studies,
    orders,
    models,
    contexts,
    group,
    tasks,
    featured,
    typical,
  } = app;
  const fmt = (n) =>
    (n / 1000).toLocaleString("en-US", {
      minimumFractionDigits: 3,
      maximumFractionDigits: 3,
    });
  const signed = (n) => (n < 0 ? "−" : n > 0 ? "+" : "") + fmt(Math.abs(n));
  const limit = (tick) => String(tick / 10000);
  const count = (n) => n.toLocaleString("en-US");
  function options(id, items) {
    $(id).replaceChildren(
      ...Object.entries(items).map(
        ([value, title]) => new Option(title, value),
      ),
    );
  }
  const members = (keys) => Object.fromEntries(keys.map((k) => [k, k]));
  options("method", { all: "All searches", ...orders });
  options("task", { all: "All tasks", ...members(group("consensus")) });
  options("model", models);
  options("period", members(["Mapped", ...contexts]));
  options(
    "sample",
    Object.fromEntries(
      Object.entries(studies).map(([k, v]) => [k, v + " · " + group(k).length]),
    ),
  );
  const controls = [...document.querySelectorAll("[data-tab]")];
  let tab = "search",
    active = "pooled",
    pairId = featured.id,
    list = [],
    index = 0;
  const pkey = () => $("method").value;
  const sample = () => $("sample").value;
  function remember() {
    const params = new URLSearchParams({ view: tab });
    if (tab === "choice") {
      params.set("sample", sample());
      params.set("rule", active);
      params.set("case", $("selected").value);
      params.set("period", $("period").value);
    } else {
      for (const key of ["method", "outcome", "task", "model", "error"])
        params.set(key, $(key).value);
      if (pairId) params.set("pair", pairId);
      if ($("dedup").checked) params.set("first", "1");
    }
    const hash = "#" + params;
    if (location.hash !== hash) history.replaceState(null, "", hash);
  }
  function show() {
    $("search-view").hidden = tab !== "search";
    $("choice-view").hidden = tab !== "choice";
    controls.forEach((b) =>
      b.setAttribute("aria-pressed", String(b.dataset.tab === tab)),
    );
    $("report").textContent =
      tab === "search"
        ? "37 tasks · 1,665 pairs · 118 reversals · 46 ties"
        : "64 tasks · 640 sources · 627 distinct mapped netlists";
    remember();
  }
  function save(filename, body) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob([body], { type: "text/csv;charset=utf-8" }),
    );
    a.download = filename;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  }
  function scores() {
    const drop = $("dedup").checked;
    const rows = Object.entries(orders).map(([k, name]) => {
      const r = app.score(k, drop);
      return (
        '<button type="button" data-search="' +
        k +
        '" class="bar" aria-pressed="' +
        (k === pkey()) +
        '" aria-label="Inspect ' +
        name +
        " pairs, " +
        r.found +
        " reversals in " +
        r.size +
        ' pairs"><span>' +
        name +
        '</span><span class="rail"><i style="width:' +
        (100 * r.found) / r.size +
        '%"></i></span><strong>' +
        r.found +
        "<span> / " +
        r.size +
        "</span></strong></button>"
      );
    });
    $("bars").innerHTML = rows.join("");
    const overlap = app
      .search("scenarios", "all", "all", drop)
      .filter((p) => p.methods.includes("margin"));
    const size = overlap.length,
      hits = overlap.filter((p) => p.kind === "flip").length;
    $("shared").textContent =
      "Scenarios and Margin shared " +
      size +
      " pairs, with " +
      hits +
      " reversals in common. Only Reference found a flip above 50 ps on both margins.";
  }
  function endpoint(key, value, top) {
    return (
      '<div class="end ' +
      (top ? "above" : "below") +
      '"><span>' +
      labels[key] +
      "</span><strong>" +
      fmt(value) +
      "</strong></div>"
    );
  }
  function diagram(p) {
    const path = (key, first) => {
      const a = p.x === 0 ? 50 : p.x < 0 === first ? 12 : 88,
        b = p.y === 0 ? 50 : p.y < 0 === first ? 12 : 88;
      return (
        '<g class="' + key + '"><path d="M 1 ' + a + " L 99 " + b + '"/></g>'
      );
    };
    const points = (a, b) =>
      [a, b].map((v) => (v < 0 ? "first" : v > 0 ? "second" : "tie"));
    const [x, y] = points(p.x, p.y);
    const cost = (v, a, b) =>
      v === 0
        ? "Tied"
        : labels[v < 0 ? a : b] + " by " + fmt(Math.abs(v)) + " ps";
    return (
      '<figure class="trace-chart"><figcaption class="sr">Period in picoseconds. Mapped, ' +
      cost(p.x, p.a, p.b) +
      ". Routed, " +
      cost(p.y, p.a, p.b) +
      ".</figcaption>" +
      '<div class="stage"><span>Mapped · ps</span><span>Routed · ps</span></div>' +
      '<div class="slope" aria-hidden="true"><div class="rulers ' +
      x +
      '">' +
      endpoint(p.a, p.left.mapped, p.x <= 0) +
      endpoint(p.b, p.right.mapped, p.x > 0) +
      "</div>" +
      '<div class="lines"><svg viewBox="0 0 100 100" preserveAspectRatio="none"><path class="axis" d="M1 12H99 M1 88H99"/>' +
      path("line-a", true) +
      path("line-b", false) +
      "</svg></div>" +
      '<div class="rulers ' +
      y +
      '">' +
      endpoint(p.a, typical(p.left), p.y <= 0) +
      endpoint(p.b, typical(p.right), p.y > 0) +
      "</div></div>" +
      '<div class="stage winners"><span>' +
      cost(p.x, p.a, p.b) +
      "</span><span>" +
      cost(p.y, p.a, p.b) +
      "</span></div></figure>"
    );
  }
  function trace() {
    const p = list[index];
    pairId = p?.id || "";
    $("count").textContent = "of " + count(list.length);
    $("index").value = p ? String(index + 1) : "";
    $("index").max = String(Math.max(1, list.length));
    for (const name of ["index", "prev", "next", "pairs-csv"])
      $(name).disabled =
        !p || (list.length === 1 && ["prev", "next"].includes(name));
    if (!p) {
      $("trace").innerHTML =
        '<div class="blank"><b>No pairs match.</b><p>Change the outcome, task or search to widen the comparison.</p><button type="button" id="clear">Clear filters</button></div>';
      return;
    }
    const description = {
      flip: "Order reversed",
      same: "Order held",
      tie: "Tie",
    }[p.kind];
    const methods =
      p.methods.map((k) => orders[k] + " #" + p.nominations[k]).join(" · ") ||
      "None";
    const txt =
      p.id === featured.id
        ? "The only reversal above 50 ps on both margins. "
        : p.left.hash === p.right.hash
          ? "The mapped netlists are identical. "
          : "";
    $("trace").innerHTML =
      '<div class="trace-title"><span><code>' +
      p.task +
      "</code> · " +
      labels[p.a] +
      " vs " +
      labels[p.b] +
      "</span><strong>" +
      description +
      "</strong></div>" +
      diagram(p) +
      '<p class="nominations"><b>Nominated by</b> ' +
      methods +
      '</p><p class="explain">' +
      txt +
      p.votes +
      " of 64 scenarios predicted a reversal.</p>" +
      '<p class="hint">Lines show rank. Routed timing uses the slower of two typical pin assignments.</p>';
    $("trace").setAttribute(
      "aria-label",
      p.task +
        " " +
        labels[p.a] +
        " versus " +
        labels[p.b] +
        ". " +
        description +
        ".",
    );
  }
  function search(target) {
    list = app.search(
      pkey(),
      $("outcome").value,
      $("task").value,
      $("dedup").checked,
    );
    index = Math.max(
      0,
      list.findIndex((p) => p.id === target),
    );
    scores();
    trace();
  }
  function reset(task = "all") {
    $("task").value = task;
    $("method").value = "all";
    $("outcome").value = "all";
    $("dedup").checked = false;
    search(task === "all" ? featured.id : "");
  }
  function slide() {
    const mode = $("model").value,
      tick = Number($("error").value);
    const { low, high, scores, tie, negative } = app.range(mode, tick);
    $("assumptions").textContent = {
      routed:
        "Mapped periods stay fixed. Each mapped netlist can shift independently after routing.",
      separate:
        "Each netlist can have different errors before and after routing. Duplicate maps share errors.",
      persistent:
        "One shift per netlist affects mapped and routed periods together. Duplicate maps share it.",
    }[mode];
    $("error").setAttribute("aria-valuetext", limit(tick) + " picoseconds");
    $("exact").value = limit(tick);
    const sign = (n) => (n > 0 ? "+" + n : n < 0 ? "−" + -n : "0");
    const pos = (n) => 50 + (n * 100) / 80;
    const phrase =
      low > 0
        ? "Scenarios keeps its lead."
        : low === 0
          ? "Margin can tie."
          : "Margin can take the lead.";
    const bound = (t) => (t.open ? "> " : "≥ ") + limit(t.at) + " ps";
    const interval = low === high ? sign(low) : sign(low) + " to " + sign(high);
    $("sensitivity").innerHTML =
      '<div class="estimate"><strong>' +
      interval +
      "</strong><span>" +
      phrase +
      "</span></div>" +
      '<div class="spread" aria-hidden="true"><i></i><b style="left:' +
      pos(low) +
      "%;width:" +
      (pos(high) - pos(low)) +
      '%"></b>' +
      scores.map((n) => '<u style="left:' + pos(n) + '%"></u>').join("") +
      '</div><div class="endpoints"><span>−40</span><span>0</span><span>+40</span></div>' +
      "<p>" +
      scores.length +
      " attainable " +
      (scores.length === 1 ? "score" : "scores") +
      " at " +
      limit(tick) +
      " ps. Positive counts favor Scenarios.</p>";
    $("tie-bound").textContent = "Tie possible at r " + bound(tie);
    $("win-bound").textContent = "Margin can win at r " + bound(negative);
    $("tie-bound").dataset.at = tie.at;
    $("win-bound").dataset.at = negative.at;
    $("boundary-note").textContent = tie.open
      ? "The limits are strict. Select a boundary, then move 0.0001 ps higher to cross it."
      : "Both limits include equality. Select either to inspect the exact boundary.";
  }

  function choices(pick) {
    const study = sample(),
      summary = app.summary(study, active);
    const max = Math.max(
      ...Object.keys(rules).map((r) => app.summary(study, r).average),
    );
    const rows = Object.entries(rules)
      .map(([key, title]) => {
        const a = app.summary(study, key);
        return (
          '<tr class="' +
          (active === key ? "chosen" : "") +
          '"><th scope="row"><button type="button" data-rule="' +
          key +
          '" aria-pressed="' +
          (key === active) +
          '">' +
          title +
          '</button></th><td><div class="loss-cell"><span class="rail"><i style="width:' +
          (100 * a.average) / max +
          '%"></i></span>' +
          fmt(a.average) +
          "</div></td><td>" +
          signed(a.gain) +
          "</td><td>" +
          a.optima +
          " / " +
          a.count +
          "</td><td>" +
          a.switches +
          "</td></tr>"
        );
      })
      .join("");
    $("rules").innerHTML =
      '<table class="policy"><thead><tr><th scope="col">Rule</th><th scope="col">Mean loss (ps)</th><th scope="col">Total saving (ps)</th><th scope="col">Best choices</th><th scope="col">Switches</th></tr></thead><tbody>' +
      rows +
      "</tbody></table>";
    $("decision-note").textContent =
      rules[active] +
      " selected a different netlist on " +
      summary.changes +
      " of " +
      summary.count +
      " tasks. Total loss was " +
      fmt(summary.loss) +
      " ps. Savings compare with Mapped on the same tasks.";
    const ids = summary.decisions.map((d) => d.key);
    options("selected", members(ids));
    $("selected").value = ids.includes(pick)
      ? pick
      : (summary.decisions.find((d) => d.switched)?.key ?? ids[0]);
    $("next-change").disabled = !summary.switches;
    details();
  }
  function details() {
    const key = $("selected").value;
    const d = app.inspect(key, active);
    const { t, chosen, baseline, people } = d;
    $("to-pairs").hidden = t.group !== "consensus";
    $("case-head").textContent = "Routed timing · " + key;
    $("case-note").textContent =
      studies[t.group] + " · Coefficients " + t.coeff.join(", ");
    $("cost-text").textContent =
      rules[active] +
      " chose " +
      labels[chosen] +
      ". " +
      (chosen === baseline
        ? "Mapped chose the same circuit."
        : (d.gain === 0
            ? "It tied "
            : d.gain > 0
              ? "It saved " + fmt(d.gain) + " ps against "
              : "It lost " + fmt(-d.gain) + " ps against ") +
          labels[baseline] +
          ".") +
      " Best available loss was " +
      fmt(people[0].loss) +
      " ps.";
    const contrast = (k) =>
      "period" + (k === $("period").value ? " current" : "");
    const heading = (k) =>
      '<th scope="col" class="' + contrast(k) + '">' + k + "</th>";
    function row(c) {
      const tags =
        (c.name === chosen ? "Selected" : "") +
        (c.name === baseline
          ? c.name === chosen
            ? " · Mapped"
            : "Mapped"
          : "");
      return (
        '<tr class="' +
        (c.name === chosen ? "chosen" : "") +
        '"><th scope="row">' +
        labels[c.name] +
        (tags ? "<small>" + tags + "</small>" : "") +
        '</th><td class="' +
        contrast("Mapped") +
        '">' +
        fmt(c.mapped) +
        "</td>" +
        c.fs
          .map(
            (n, i) =>
              '<td class="' +
              contrast(contexts[i]) +
              (n === t.floor[i] ? " fastest" : "") +
              '">' +
              fmt(n) +
              "</td>",
          )
          .join("") +
        "<td><b>" +
        fmt(c.loss) +
        "</b></td></tr>"
      );
    }
    $("periods").innerHTML =
      '<div class="scroll" role="region" aria-label="Timing and loss in picoseconds"><table class="timings"><thead><tr><th scope="col">Circuit</th>' +
      ["Mapped", ...contexts].map(heading).join("") +
      '<th scope="col">Loss</th></tr></thead><tbody>' +
      people.map(row).join("") +
      "</tbody></table></div><small>Underlining marks the fastest routed period in each column. Mapped screening reported " +
      d.pick.limits +
      " electrical limit violations on " +
      labels[chosen] +
      ".</small>";
  }
  function switchTab(next, write = true) {
    tab = next;
    if (tab === "choice") choices($("selected").value);
    else {
      search(pairId);
      slide();
    }
    if (write) show();
  }
  function restore() {
    const p = new URLSearchParams(location.hash.slice(1));
    function assign(id, fallback) {
      const v = p.get(id);
      $(id).value = [...$(id).options].some((o) => o.value === v)
        ? v
        : fallback;
    }
    assign("method", "all");
    assign("outcome", "all");
    assign("task", "all");
    assign("model", "routed");
    assign("sample", "all");
    assign("period", "Typical L");
    $("dedup").checked = p.get("first") === "1";
    const e = p.get("error");
    $("error").value = e && /^\d+$/.test(e) && Number(e) <= 250000 ? e : "0";
    search(p.get("pair") || featured.id);
    slide();
    active = Object.hasOwn(rules, p.get("rule")) ? p.get("rule") : "pooled";
    choices(p.get("case") || "p4v3");
    tab = p.get("view") === "choice" ? "choice" : "search";
    show();
  }
  controls.forEach((b) =>
    b.addEventListener("click", () => switchTab(b.dataset.tab)),
  );
  for (const id of ["task", "outcome", "method", "dedup"])
    $(id).onchange = () => {
      search("");
      remember();
    };
  $("bars").onclick = (e) => {
    const btn = e.target.closest("[data-search]");
    if (!btn) return;
    const k = btn.dataset.search;
    $("method").value = pkey() === k ? "all" : k;
    $("outcome").value = "all";
    $("task").value = "all";
    search("");
    remember();
    document
      .querySelector('[data-search="' + k + '"]')
      .focus({ preventScroll: true });
    if (matchMedia("(max-width: 800px)").matches)
      $("trace").scrollIntoView({ block: "center" });
  };
  $("trace").onclick = (e) => {
    if (e.target.id === "clear") {
      reset();
      remember();
      $("method").focus();
    }
  };
  $("example").onclick = () => {
    reset();
    remember();
  };
  function move(i) {
    if (!list.length) return;
    index = (i + list.length) % list.length;
    trace();
    remember();
  }
  $("prev").onclick = () => move(index - 1);
  $("next").onclick = () => move(index + 1);
  $("index").onchange = (e) =>
    move(
      e.target.validity.valid && e.target.value
        ? Number(e.target.value) - 1
        : index,
    );
  $("pairs-csv").onclick = () =>
    save("signed-pairs.csv", app.comparisonCsv(list));
  $("model").onchange = $("error").oninput = () => {
    slide();
    remember();
  };
  $("exact").onchange = (e) => {
    if (e.target.value && e.target.validity.valid)
      $("error").value = String(Math.round(Number(e.target.value) * 10000));
    slide();
    remember();
  };
  for (const key of ["tie-bound", "win-bound"])
    $(key).onclick = () => {
      $("error").value = $(key).dataset.at;
      slide();
      remember();
    };
  $("sample").onchange = () => {
    choices("");
    remember();
  };
  $("rules").onclick = (e) => {
    const b = e.target.closest("[data-rule]");
    if (!b) return;
    active = b.dataset.rule;
    choices($("selected").value);
    remember();
    document
      .querySelector('[data-rule="' + active + '"]')
      .focus({ preventScroll: true });
  };
  $("period").onchange = $("selected").onchange = () => {
    details();
    remember();
  };
  $("next-change").onclick = () => {
    const cases = app.summary(sample(), active).decisions;
    const i = cases.findIndex((d) => d.key === $("selected").value);
    const d = [...cases.slice(i + 1), ...cases.slice(0, i + 1)].find(
      (v) => v.switched,
    );
    if (d) {
      $("selected").value = d.key;
      details();
      remember();
    }
  };
  $("to-pairs").onclick = () => {
    reset($("selected").value);
    switchTab("search");
    $("method").focus();
  };
  $("tasks-csv").onclick = () =>
    save(
      "signed-" + sample() + "-" + active + ".csv",
      app.timingCsv(sample(), active),
    );
  $("share").onclick = async () => {
    try {
      await navigator.clipboard.writeText(location.href);
      $("report").textContent = "View link copied.";
    } catch {
      $("report").textContent = "Copy this view’s link from the address bar.";
    }
  };
  document.querySelector(".skip").onclick = (event) => {
    event.preventDefault();
    $("workspace").focus();
  };
  window.addEventListener("hashchange", () => {
    if (location.hash !== "#workspace") restore();
  });
  restore();
})();
