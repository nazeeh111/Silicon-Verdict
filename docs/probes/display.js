"use strict";
(async () => {
  const $ = (id) => document.getElementById(id);
  const db = globalThis.SV_PROBES,
    math = globalThis.SV_probes;
  const text = (id, v) => {
    $(id).textContent = v;
  };
  const html = (id, v) => {
    $(id).innerHTML = v;
  };
  const val = (id) => $(id).value;
  const option = (id, n, words) => $(id).add(new Option(words, n));
  const big = (n, places = 0) =>
    new Intl.NumberFormat("en-US", {
      maximumFractionDigits: places,
      minimumFractionDigits: places,
    }).format(n);
  const ps = (n) => big(n / 1000, 3);
  const span = (pair) =>
    pair[0] === pair[1] ? ps(pair[0]) : ps(pair[0]) + "–" + ps(pair[1]);
  const cap = (s) => s[0].toUpperCase() + s.slice(1);
  const layoutNames = { four: "Original", exchange4: "Exchanged" };
  const tests = {
    low: "Low",
    middle: "Middle",
    high: "High",
    guard: "Slow guard",
    sham: "Control",
  };
  const rules = {
    nominal: "Nominal",
    conservative: "Unadjusted",
    fitted: "Fitted",
  };
  const flags = { true: "Pass", false: "Fail", null: "Withheld" };
  const focus = (x) => (x ? "match" : "wrong");
  const repository = "https://github.com/nazeeh111/Silicon-Verdict/";
  const monitor =
    "26af71e5436603cbb69345a44b0ee85ffe7d16be/characterization/monitor/";
  const paths =
    "130ea95085783a70346695868f318089bb50787d/characterization/variation/";
  const row = (label, v) =>
    '<div class="stat"><dt>' + label + "</dt><dd>" + v + "</dd></div>";
  const mini = (label, k) =>
    '<div class="bitnote"><small>' +
    label +
    "</small><strong>" +
    k +
    "</strong></div>";
  const orig = (e, label) =>
    "<li>" +
    label +
    ' · <a href="' +
    repository +
    "actions/runs/" +
    e.run +
    '">Run ' +
    e.run +
    ' ↗</a> · <a href="' +
    repository +
    "tree/" +
    e.archive +
    '/audit/transient/reports">Raw archive ' +
    e.archive.slice(0, 8) +
    " ↗</a></li>";
  const link = (path, label) =>
    '<a href="' + repository + "blob/" + path + '">' + label + " ↗</a>";
  const source = (base, files) => {
    return (
      '<div class="refs">' +
      link(base + (base === monitor ? "plan.md" : "paths.md"), "Plan") +
      " · " +
      link(base + "schedule.json", "Input freeze") +
      " · " +
      files.map(([file, label]) => link(base + file, label)).join(" · ") +
      "</div>"
    );
  };
  const legend = (style, words) =>
    '<span><i class="' + style + '"></i>' + words + "</span>";
  let lane = 6,
    mode = "capture",
    current = null,
    totals,
    signature;
  const ids = () =>
    mode === "capture"
      ? ["layout", "probe", "trial", "rule"]
      : ["arm", "card", "draw", "policy"];
  const dig = (e, seq, style = "") =>
    [...seq]
      .map((v, j) => {
        const n = 7 - j;
        return (
          '<span class="digit ' +
          (n === e.bit ? "target " : "") +
          (style ||
            (v === "?"
              ? "unknown"
              : focus(v === ((e.expected >> n) & 1).toString()))) +
          '">' +
          v +
          "</span>"
        );
      })
      .join("");
  function fillPeriods() {
    const t = val("trial");
    $("trial").replaceChildren();
    for (const [k, label] of Object.entries(tests)) {
      const period = db.captures.find(
        (e) => e.layout === val("layout") && e.trial === k,
      ).period;
      option("trial", k, label + " · " + big(period) + " ps");
    }
    $("trial").value = t || "low";
  }
  function fillDraws() {
    const keep = Number(val("draw"));
    const n = db.paths.find((p) => p.arm === val("arm")).layouts.four.draws[
      val("card")
    ].length;
    $("draw").replaceChildren();
    for (let j = 0; j < n; j++)
      option("draw", String(j), n === 1 ? "Single case" : j + 1 + " of " + n);
    $("draw").value = String(keep < n ? keep : 0);
    $("draw").disabled = n === 1;
  }
  function captureDetail(e, v) {
    const forecast = v.predictions[val("rule")];
    const count = v.changed.length;
    const verdict =
      v.byte === null
        ? "Byte withheld"
        : v.byte
          ? "Correct byte"
          : v.bit
            ? "Correct bit, wrong byte"
            : "Target bit missed";
    html(
      "details",
      '<p class="kicker">' +
        cap(v.method) +
        " · Lane " +
        v.lane +
        '</p><h2 id="verdict">' +
        verdict +
        "</h2>" +
        '<div class="compare">' +
        mini("Expected", e.expected) +
        mini("Stored", v.byte === null ? "?" : parseInt(v.bits, 2)) +
        "</div>" +
        "<dl>" +
        row("Bit " + e.bit + " forecast", flags[forecast]) +
        row("Bit " + e.bit + " observed", flags[v.bit]) +
        row("Whole byte", flags[v.byte]) +
        row("Changed bits", count ? v.changed.join(", ") : "None") +
        "</dl>" +
        (v.byte === null
          ? '<p class="warning">The two settings disagree on bit ' +
            v.unknown.join(", ") +
            ". A known error still rules out the expected byte.</p>"
          : "<p>The " +
            rules[val("rule")].toLowerCase() +
            " rule requires " +
            ps(e.thresholds[val("rule")][v.lane - 6]) +
            " ps for this bit. The selected spacing is " +
            big(e.period) +
            " ps.</p>") +
        '<div class="traces"><span>Base step</span><code>' +
        v.base +
        "</code><span>Fine step</span><code>" +
        v.fine +
        "</code></div>",
    );
  }
  function register() {
    const e = db.captures.find(
      (r) =>
        r.layout === val("layout") &&
        r.id === val("probe") &&
        r.trial === val("trial"),
    );
    const rows = math.decode(db, e);
    const selected = rows[lane - 6];
    text("plotTitle", "Register readout");
    text("tag", "TARGET BIT " + e.bit);
    html(
      "screen",
      '<div class="matrix">' +
        '<div class="line labels"><span>Lane</span><span>Method</span>' +
        dig(e, "76543210", "legendBit") +
        '<span class="whole">Byte</span></div>' +
        '<div class="line reference"><span>Ref</span><span>Expected</span>' +
        dig(e, rows[0].expected, "standard") +
        '<span class="whole">' +
        e.expected +
        "</span></div>" +
        rows
          .map((v) => {
            const value = v.byte === null ? "?" : parseInt(v.bits, 2);
            return (
              '<button class="line data" type="button" data-lane="' +
              v.lane +
              '" aria-pressed="' +
              (lane === v.lane) +
              '" aria-label="' +
              cap(v.method) +
              " lane " +
              v.lane +
              ", target " +
              flags[v.bit] +
              ", byte " +
              flags[v.byte] +
              ", value " +
              (v.byte === null ? "withheld" : value) +
              '"><span>' +
              v.lane +
              "</span><span>" +
              cap(v.method) +
              "</span>" +
              dig(e, v.bits) +
              '<span class="whole">' +
              value +
              "</span></button>"
            );
          })
          .join("") +
        "</div>",
    );
    html(
      "legend",
      legend("ok", "Matches") +
        legend("miss", "Wrong bit") +
        legend("unsure", "Withheld") +
        legend("outline", "Target"),
    );
    captureDetail(e, selected);
    text(
      "guide",
      "Two captures compute (546A + 625Q) mod 256. The extra write sets address 3 to " +
        e.write +
        ". " +
        (e.trial === "sham"
          ? "This control keeps the original value."
          : e.trial === "guard"
            ? "All copies must pass this guard."
            : "Both copies must pass a method test."),
    );
    const cells = (s) => (s[0] === s[1] ? s[0] : s.join("–"));
    html(
      "outcomes",
      '<div><p class="kicker">Held-out inputs</p><h2>Do better forecasts improve the choice?</h2><p>Four new words on the same gates give 192 lane forecasts. For each rule we keep one method per layout. A choice fails if either copy fails. Count excess failures over the best fixed method in each layout across 24 tests.</p></div>' +
        '<div class="tablearea"><table><caption>Errors and extra failures on the four held-out words</caption><thead><tr><th rowspan="2">Rule</th><th colspan="2">Lane errors</th><th colspan="2">Excess failures</th></tr><tr><th>Bit</th><th>Byte</th><th>Bit</th><th>Byte</th></tr></thead><tbody>' +
        totals.scores
          .map(
            (v) =>
              '<tr class="' +
              (val("rule") === v.rule ? "picked" : "") +
              '"><th>' +
              rules[v.rule] +
              "</th><td>" +
              cells(v.errors.bit) +
              "</td><td>" +
              cells(v.errors.byte) +
              "</td><td>" +
              v.loss.bit +
              "</td><td>" +
              v.loss.byte +
              "</td></tr>",
          )
          .join("") +
        '</tbody></table><p id="picks">' +
        rules[val("rule")] +
        " selects " +
        cap(e.choice[val("rule")]) +
        " for the " +
        layoutNames[e.layout].toLowerCase() +
        " placement. The ranges leave one byte unresolved. The selected bit was the forecast target.</p></div>",
    );
    html(
      "receipts",
      "<p>" +
        e.id +
        " · All clocks and controls passed. Whole-bank supply integrals were " +
        e.rail.map((i) => big(i / 1000000, 6)).join(" and ") +
        " pJ in the two simulation settings. They include switching outside the selected lane.</p><ul>" +
        orig(e, layoutNames[e.layout]) +
        "</ul>" +
        source(monitor, [
          ["records/lanes.csv", "Lane records"],
          ["recount.py", "Standalone recount"],
        ]),
    );
    current = { record: e, selected, rule: val("rule"), readings: rows };
  }
  function path() {
    const v = math.evaluate(
      db,
      val("arm"),
      val("card"),
      Number(val("draw")),
      val("policy"),
    );
    text("plotTitle", "Delay to the data input");
    text("tag", "WORST COPY · ps");
    const endpoints = v.both.flatMap((q) => Object.values(q.bounds).flat());
    const floor = Math.max(
      0,
      Math.floor((Math.min(...endpoints) - 10000) / 200000) * 200000,
    );
    const ceiling =
      Math.ceil((Math.max(...endpoints) + 10000) / 200000) * 200000;
    const pct = (t) => (100 * (t - floor)) / (ceiling - floor);
    const names = math.names;
    const graph = v.both
      .map((p) => {
        return (
          '<div class="group"><div class="gtitle"><strong>' +
          layoutNames[p.mode] +
          "</strong><span>Selected · " +
          cap(p.pick) +
          "</span></div>" +
          names
            .map((n) => {
              const [l, h] = p.bounds[n];
              const cls =
                n === p.pick
                  ? "chosen"
                  : p.best.includes(n)
                    ? "viable"
                    : "other";
              return (
                '<div class="trace ' +
                cls +
                '"><div>' +
                cap(n) +
                '</div><div class="track"><div style="left:' +
                pct(l) +
                "%;width:" +
                (pct(h) - pct(l)) +
                '%"></div></div><span>' +
                span([l, h]) +
                "</span></div>"
              );
            })
            .join("") +
          "</div>"
        );
      })
      .join("");
    html(
      "screen",
      '<div class="delays"><div class="axis">' +
        [0, 1, 2, 3, 4]
          .map(
            (i) =>
              "<span>" +
              big((floor + ((ceiling - floor) * i) / 4) / 1000) +
              "</span>",
          )
          .join("") +
        "</div>" +
        graph +
        "</div>",
    );
    html(
      "legend",
      legend("ok", "Selected") +
        legend("yellow", "Other possible best") +
        legend("neutral", "Slower rival"),
    );
    const forced = v.excess[0] > 0;
    html(
      "details",
      '<p class="kicker">Sum over two choices</p><h2 id="verdict">' +
        (forced
          ? "A slower choice"
          : v.excess[1] === 0
            ? "No excess delay"
            : "Too close to decide") +
        "</h2>" +
        '<div class="cost"><small>Excess delay</small><b id="loss">' +
        span(v.excess) +
        " ps</b></div>" +
        v.both
          .map(
            (p) =>
              '<div class="winner"><b>' +
              layoutNames[p.mode] +
              "</b><span>" +
              span(p.excess) +
              " ps extra</span><p>" +
              (p.best.length > 1 ? "Possible leaders" : "Fastest") +
              " · " +
              p.best.map(cap).join(" or ") +
              "</p></div>",
          )
          .join("") +
        "<p>" +
        (val("policy") === "pair_only"
          ? "This follow-up chooses only between Skew and Binary. Both are compared with all four candidates."
          : "Each layout contributes the delay of the selected method minus the shortest available delay.") +
        "</p>",
    );
    text(
      "guide",
      "Both plots use the same time axis. The bars mark the range between saved solver samples across two numerical settings. Earlier arrival is better.",
    );
    const all = db.paths
      .find((g) => g.arm === v.arm)
      .layouts.four.draws[v.card].map((_, i) =>
        math.evaluate(db, v.arm, v.card, i, v.rule),
      );
    const n = all.length;
    const lost = all.filter((a) => a.excess[0] > 0).length;
    const safe = all.filter((a) => a.excess[1] === 0).length;
    html(
      "outcomes",
      '<div><p class="kicker">Selected model and probe</p><h2>' +
        (n === 1
          ? lost
            ? "The nominal choice costs time"
            : safe
              ? "The nominal choice is optimal"
              : "The nominal result is unresolved"
          : lost + " of " + n + " draws with a definite loss") +
        "</h2><p>" +
        (n === 1
          ? "The nominal run provides one comparison without device variation."
          : safe +
            " draws have zero excess delay and " +
            (n - lost - safe) +
            " remain unresolved.") +
        " The placements share a seed for comparison. No physical devices were paired.</p></div>" +
        '<div class="tablearea"><table><caption>Time of Binary minus time of Skew for this draw</caption><thead><tr><th>Placement</th><th>Earlier method</th><th>Lead (ps)</th></tr></thead><tbody>' +
        v.both
          .map(
            (p) =>
              "<tr><th>" +
              layoutNames[p.mode] +
              "</th><td>" +
              (p.gap[0] > 0 ? "Skew" : "Binary") +
              "</td><td>" +
              span(p.gap[0] > 0 ? p.gap : [-p.gap[1], -p.gap[0]]) +
              "</td></tr>",
          )
          .join("") +
        "</tbody></table><p>The path model drives each Q pin directly and stops at the D input. A shorter path alone cannot guarantee a correct capture.</p></div>",
    );
    html(
      "receipts",
      "<p>" +
        v.probe +
        " · Bit 4 · Seed " +
        v.seed +
        " · 1.20 V · 25 °C. The cards for global variation and local mismatch run separately. The pair winner is a diagnostic added after the planned comparison.</p><ul>" +
        v.both.map((p) => orig(p, layoutNames[p.mode])).join("") +
        "</ul>" +
        source(paths, [
          ["records/paths/lanes.csv", "Lane intervals"],
          ["records/paths/decisions.csv", "Decisions"],
          ["corners.py", "Standalone recount"],
        ]),
    );
    current = v;
  }
  function show() {
    const capture = mode === "capture";
    $("inputs").hidden = !capture;
    $("pathFilters").hidden = capture;
    for (const m of ["path", "capture"]) {
      if (m === mode) $(m + "Link").setAttribute("aria-current", "page");
      else $(m + "Link").removeAttribute("aria-current");
    }
    text("title", capture ? "When one bit passes" : "What a win costs");
    text(
      "lead",
      capture
        ? "In " +
            totals.misleading +
            " of " +
            totals.correct +
            " cases with a correct target bit, the full answer was wrong. Select a row to check what each register stored."
        : "Skew beat Binary on one placement and lost on the other. Compare that pair with all four designs across the same two placements.",
    );
    if (capture) register();
    else path();
    const query = new URLSearchParams(ids().map((key) => [key, val(key)]));
    if (capture) query.set("lane", lane);
    $("share").href = "#" + mode + "?" + query;
  }
  function load() {
    const [part, search] = location.hash.slice(1).split("?");
    mode = part === "path" ? "path" : "capture";
    const params = new URLSearchParams(search);
    for (const key of ids()) {
      if (key === "trial") fillPeriods();
      if (key === "draw") fillDraws();
      const pick = params.get(key);
      if ([...$(key).options].some((o) => o.value === pick))
        $(key).value = pick;
    }
    if (mode === "capture" && /^(?:[6-9]|1[0-3])$/.test(params.get("lane")))
      lane = Number(params.get("lane"));
    show();
  }
  function save() {
    const record = {
      schema: "sv-probe-view-1",
      evidence: "ngspice",
      physical: false,
      approved: false,
      training: false,
      sources: mode === "capture" ? db.sources.captures : db.sources.paths,
      study: mode,
      link: $("share").hash,
      book_sha256: signature,
      case: current,
    };
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob([JSON.stringify(record, null, 2) + "\n"], {
        type: "application/json",
      }),
    );
    a.download =
      "sv-" +
      mode +
      "-" +
      (mode === "capture" ? current.record.id : current.probe) +
      ".json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1500);
  }
  try {
    signature = await math.validate(db);
    totals = math.summary(db);
    for (const r of db.captures.filter(
      (e) => e.layout === "four" && e.trial === "low",
    ))
      option(
        "probe",
        r.id,
        "A " + r.word + " · Q " + r.initial + " · Bit " + r.bit,
      );
    for (const [i, a] of db.paths.entries())
      option(
        "arm",
        a.arm,
        ["Reference", "Largest reversal", "Closest reversal"][i] + " · " + a.id,
      );
    $("arm").value = "b";
    $("layout").value = "exchange4";
    $("probe").value = "w03035-3";
    fillPeriods();
    fillDraws();
    $("controls").addEventListener("change", (event) => {
      if (event.target.id === "layout") fillPeriods();
      if (event.target.id === "card") fillDraws();
      show();
    });
    $("screen").addEventListener("click", (event) => {
      const el = event.target.closest("[data-lane]");
      if (!el) return;
      lane = Number(el.dataset.lane);
      show();
      $("screen")
        .querySelector("button[aria-pressed=true]")
        .focus({ preventScroll: true });
    });
    $("save").addEventListener("click", save);
    window.addEventListener("hashchange", load);
    for (const k of ["capture", "path"])
      $(k + "Link").addEventListener("click", () => {
        if (location.hash === "#" + k) load();
      });
    load();
    $("loading").hidden = true;
    $("lab").hidden = false;
  } catch (err) {
    text(
      "loading",
      "The saved records could not be verified. Use the study links below to check the originals.",
    );
    $("lab").hidden = true;
    console.error(err);
  }
})();
