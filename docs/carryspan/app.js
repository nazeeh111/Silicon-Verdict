"use strict";
(() => {
  const data = window.placementData;
  const $ = (id) => document.getElementById(id);
  const names = {
    default: "Direct",
    neural: "Neural",
    skip8: "Skip 8",
    stagger: "Stagger",
  };
  const programs = Object.keys(names);
  const colors = {
    default: ["#ae4e27", "#943912", "#fff0e8", "#ffa879"],
    neural: ["#295dc8", "#204ead", "#eaf1ff", "#80b1ff"],
    skip8: ["#00755f", "#006652", "#e1f5eb", "#5ee5ba"],
    stagger: ["#8259af", "#73439c", "#f3edfa", "#cca3ff"],
  };
  const corners = {
    ff: "Fast · 1.32 V · −40 °C",
    tt: "Typical · 1.20 V · 25 °C",
    ss: "Slow · 1.08 V · 125 °C",
  };
  const repo = "https://github.com/nazeeh111/Silicon-Verdict";
  const root = repo + "/tree/" + data.revision + "/asic/carryjoint";
  const num = (n) => n.toLocaleString("en-US");
  const ps = (n) => (n / 1000).toFixed(3).replace(/\.?0+$/, "") + " ps";
  const ns = (n) => (n / 1e6).toFixed(3);
  const binary = (h) => BigInt("0x" + h);
  const pop = (n) => n.toString(2).replaceAll("0", "").length;
  const style = (m) =>
    "--key:" +
    colors[m][0] +
    ";--label:" +
    colors[m][1] +
    ";--shade:" +
    colors[m][2];
  const choose = (name) =>
    document.querySelector('input[name="' + name + '"]:checked').value;
  const titles = ["Primary", "Exchange"];
  let selected = 0,
    lastView = "";
  function state() {
    const density = choose("density"),
      corner = choose("corner"),
      layout = Number(choose("layout")),
      sign = choose("sign");
    const trial = data.experiments[density],
      chip = trial.layouts[layout],
      section = chip.views[corner].paths[sign];
    const a = $("left").value,
      b = $("right").value,
      r = Number($("radius").value);
    return { trial, chip, section, density, corner, layout, sign, a, b, r };
  }
  for (const id of ["left", "right"]) {
    $(id).replaceChildren(...programs.map((m) => new Option(names[m], m)));
  }
  $("left").value = "neural";
  $("right").value = "default";
  function geometry({ trial, density }) {
    if (lastView === density) return;
    lastView = density;
    $("chips").innerHTML = trial.layouts
      .map((chip, i) => {
        const [w, h] = chip.size;
        const grid = "grid" + i;
        const line = chip.line.map(([x, y]) => x + "," + (h - y)).join(" ");
        let origins = chip.positions
          .map(([x, y], j) => {
            const method = chip.programs[Math.floor(j / 32)];
            return (
              '<rect x="' +
              (x - 2700) +
              '" y="' +
              (h - y - 2200) +
              '" width="7100" height="5250" rx="800" fill="' +
              colors[method][3] +
              '"/>'
            );
          })
          .join("");
        const taps = chip.taps
          .map((t) => {
            const [x, y] = chip.line[t - 1];
            return (
              '<circle cx="' +
              x +
              '" cy="' +
              (h - y) +
              '" r="3030" fill="#efc869"/>'
            );
          })
          .join("");
        return (
          '<div class="chip"><h3>' +
          titles[i] +
          "<span>" +
          density +
          '%</span></h3><svg viewBox="0 0 ' +
          w +
          " " +
          h +
          '" role="img" aria-label="' +
          titles[i] +
          ' assignment of 256 registers and 140 delay stages. Gold circles mark the reference taps."><defs><pattern id="' +
          grid +
          '" width="21000" height="21000" patternUnits="userSpaceOnUse"><path d="M0 21000V0H21000" fill="none" stroke="#355565" stroke-width="800"/></pattern></defs><rect width="100%" height="100%" fill="url(#' +
          grid +
          ')"/><polyline points="' +
          line +
          '" fill="none" stroke="#d5bd83" stroke-width="1100" opacity=".65"/>' +
          origins +
          taps +
          "</svg></div>"
        );
      })
      .join("");
  }
  function winner(periods) {
    return programs.toSorted((l, r) => periods[l] - periods[r]);
  }
  function drawRank(view) {
    const { trial, corner, a, b, r } = view;
    const ranges = trial.layouts.map((o) => o.views[corner].periods);
    const ordered = ranges.map(winner);
    const gap = ranges.map((t) => t[a] - t[b]);
    const contrast = a + "|" + b;
    const highlight = (k) => contrast.split("|").includes(k);
    const rankItem = (k, i, side) =>
      '<button type="button" data-method="' +
      k +
      '" data-side="' +
      side +
      '" style="' +
      style(k) +
      '" class="' +
      (highlight(k) ? "on" : "") +
      '" aria-pressed="' +
      highlight(k) +
      '" aria-label="' +
      titles[side] +
      ", rank " +
      (i + 1) +
      ", " +
      names[k] +
      ", " +
      ns(ranges[side][k]) +
      ' nanoseconds"><span class="num">' +
      (i + 1) +
      '</span><span class="badge"></span><span class="name">' +
      names[k] +
      '</span><span class="period">' +
      ns(ranges[side][k]) +
      "</span></button>";
    const items = ordered.map(
      (list, side) =>
        '<div class="rankList ' +
        (side ? "end" : "") +
        '">' +
        list.map((k, i) => rankItem(k, i, side)).join("") +
        "</div>",
    );
    const links = programs
      .toSorted((l, r) => Number(highlight(l)) - Number(highlight(r)))
      .map((m) => {
        const y = 27 + 54 * ordered[0].indexOf(m),
          z = 27 + 54 * ordered[1].indexOf(m),
          c = colors[m][0];
        return (
          '<g opacity="' +
          (highlight(m) ? "1" : ".53") +
          '"><path d="M0 ' +
          y +
          "C 38 " +
          y +
          ",62 " +
          z +
          ",100 " +
          z +
          '" fill="none" stroke="#fff" stroke-width="8" vector-effect="non-scaling-stroke"/><path d="M0 ' +
          y +
          "C 38 " +
          y +
          ",62 " +
          z +
          ",100 " +
          z +
          '" fill="none" stroke="' +
          c +
          '" stroke-width="' +
          (highlight(m) ? "3" : "2") +
          '" vector-effect="non-scaling-stroke"/></g>'
        );
      });
    $("slope").innerHTML =
      items[0] +
      '<svg aria-hidden="true" viewBox="0 0 100 216" preserveAspectRatio="none">' +
      links.join("") +
      "</svg>" +
      items[1];
    $("cornerInfo").textContent = corners[corner];
    $("amount").textContent = r + " ps";
    const reverse = gap[0] * gap[1] < 0,
      resolved = gap.every((v) => Math.abs(v) > r * 2000);
    const excluded = trial.layouts.some((v) => v.exception);
    $("status").className = excluded ? "notice warn" : "notice";
    $("status").textContent = excluded
      ? "Failure analysis only. The exchange has nine loads on a driver limited to eight. Both original streams also have density markers."
      : "Both layouts pass the macro electrical checks. Four density markers on each original still block release.";
    $("decisionTag").textContent = !resolved
      ? "Unresolved at ±" + r + " ps"
      : reverse
        ? "The order reverses"
        : "The order holds";
    $("decisionTag").className = !resolved ? "warn" : "";
    $("swing").innerHTML = gap
      .map(
        (v, i) =>
          "<div><span>" +
          titles[i] +
          "</span><strong>" +
          (!v ? "Tie" : names[v < 0 ? a : b] + " by " + ps(Math.abs(v))) +
          "</strong></div>",
      )
      .join("");
    const moved = reverse ? Math.abs(gap[1]) : 0,
      first = gap[0] < 0 ? a : b;
    const cost =
      gap[0] === 0
        ? "A primary tie leaves the decision open."
        : moved
          ? "Taking " +
            names[first] +
            " from the primary pair into the exchange costs " +
            ps(moved) +
            " at the nominal scores."
          : names[first] + " has the lower nominal period in both assignments.";
    const why =
      "Gaps must exceed " +
      num(2 * r) +
      " ps for this comparison to be resolved.";
    $("consequence").textContent = cost + " " + why;
    const possible = ranges.map((p, i) =>
      ordered[i].filter((k) => p[k] - p[ordered[i][0]] <= 2 * r * 1000),
    );
    let overall = "Skip 8 is first in both at nominal scores.";
    if (possible.every((t) => t.length === 1))
      overall += " It remains the only possible winner at this radius.";
    else
      overall +=
        " Within the radius, " +
        possible[0].length +
        " methods can win in the primary layout and " +
        possible[1].length +
        " in the exchange.";
    $("overall").textContent = overall;
  }
  function legend(section) {
    const n = section.rows.filter((v) => binary(v[4]) !== 0n).length;
    $("legend").innerHTML =
      '<span><i class="yes"></i>Stable sides <b>' +
      n +
      '</b></span><span><i class="no"></i>Cofactor only <b>' +
      (256 - n) +
      "</b></span>";
    $("gap").disabled = n === 256;
  }
  function grid(view) {
    const { chip, section, corner, density } = view;
    legend(section);
    $("activeView").textContent = density + "% · " + corners[corner];
    let html =
      '<div class="lane" aria-hidden="true"><span class="laneLabel"></span>' +
      Array.from(
        { length: 32 },
        (_, i) => '<span class="bit">' + i + "</span>",
      ).join("") +
      "</div>";
    for (let lane = 0; lane < 8; lane++) {
      const method = chip.programs[lane];
      html +=
        '<div class="lane"><span class="laneLabel" style="' +
        style(method) +
        '"><i>' +
        lane +
        "</i><b></b>" +
        names[method] +
        "</span>";
      for (let bit = 0; bit < 32; bit++) {
        const idx = lane * 32 + bit;
        const strict = !!binary(section.rows[idx][4]);
        const label =
          "Lane " +
          lane +
          ", " +
          names[method] +
          ", bit " +
          bit +
          ", " +
          (strict ? "stable sides" : "cofactor only");
        html +=
          '<button type="button" title="' +
          label +
          '" aria-label="' +
          label +
          '" data-idx="' +
          idx +
          '" class="' +
          (strict ? "yes" : "no") +
          '" tabindex="-1"></button>';
      }
      html += "</div>";
    }
    $("grid").innerHTML = html;
    inspect(view);
  }
  function inspect({ section, chip, sign }) {
    const current = $("grid").querySelector(".current");
    if (current) {
      current.classList.remove("current");
      current.tabIndex = -1;
      current.setAttribute("aria-pressed", "false");
    }
    const btn = $("grid").querySelector('[data-idx="' + selected + '"]');
    btn.tabIndex = 0;
    btn.classList.add("current");
    btn.setAttribute("aria-pressed", "true");
    const [time, copy, end, count, strictHex, requires, panels] =
      section.rows[selected];
    const bit = selected % 32,
      lane = Math.floor(selected / 32),
      strict = binary(strictHex),
      hits = binary(requires);
    $("bitTitle").textContent =
      names[chip.programs[lane]] + " · Lane " + lane + " · Bit " + bit;
    $("bitState").textContent = strict ? "Stable sides" : "Cofactor only";
    $("bitState").className = strict ? "" : "gap";
    const lo = section.taps[0],
      hi = section.taps.at(-1);
    const percent = (t) =>
      Math.min(100, Math.max(0, (100 * (t - lo)) / (hi - lo)));
    const scale = $("tapScale");
    scale.setAttribute(
      "aria-label",
      "Calibration range " +
        ns(lo) +
        " to " +
        ns(hi) +
        " nanoseconds. Arithmetic endpoint " +
        ns(time) +
        " nanoseconds.",
    );
    scale.innerHTML =
      section.taps
        .map(
          (v, i) =>
            '<span class="tick" title="Stage ' +
            chip.taps[i] +
            ", " +
            ns(v) +
            ' ns" style="left:' +
            percent(v) +
            '%"></span>',
        )
        .join("") +
      '<span class="tick em" style="left:' +
      percent(time) +
      '%"></span><span class="edge">' +
      ns(lo) +
      ' ns</span><span class="edge">' +
      ns(hi) +
      " ns</span>";
    const next = section.taps.findIndex((v) => time <= v);
    $("tapCaption").textContent =
      next === -1
        ? "The endpoint is above all 16 reference taps."
        : time < lo
          ? "The endpoint is below all 16 reference taps."
          : section.taps[next] === time
            ? "The endpoint coincides with reference stage " +
              chip.taps[next] +
              "."
            : "The arithmetic endpoint falls between reference stages " +
              chip.taps[next - 1] +
              " and " +
              chip.taps[next] +
              ".";
    const values = [
      ["Arithmetic / bypass", ns(time) + " / " + ns(copy) + " ns"],
      ["Stable paired inputs", num(BigInt(count))],
      ["Cofactor inputs", num(1n << BigInt(63 - bit))],
      ["Stable hits in the 104-input panel", pop(binary(panels)) + " of 104"],
    ];
    $("bitDetail").innerHTML = values
      .map(
        ([key, val]) => "<div><dt>" + key + "</dt><dd>" + val + "</dd></div>",
      )
      .join("");
    const index = (strict || hits).toString(2).split("").reverse().indexOf("1");
    const [policy, words, pair] = chip.commands[sign][index];
    const hex = (n) => "0x" + n.toString(16).padStart(8, "0");
    $("chosen").innerHTML =
      "<h3>" +
      (policy === "private" ? "Private load" : "Broadcast") +
      " · " +
      hex(words[lane]) +
      "</h3><p>Operand A is zero. The carry " +
      (sign === "rise" ? "rises" : "falls") +
      ". The selected sum bit " +
      (end ? "falls" : "rises") +
      ".</p>";
    $("response").textContent =
      pop(hits) +
      " of " +
      chip.commands[sign].length +
      " input pairs hit the signed cofactor target. " +
      (pop(strict) === 1
        ? "One also meets"
        : pop(strict) === 0
          ? "None meet"
          : pop(strict) + " also meet") +
      " the stable-side rule. The reference and routed models returned identical bytes.";
    $("raw").innerHTML = pair
      .map(
        ([i, cmd, reply], pos) =>
          "<p>" +
          (pos ? "Bypass" : "Arithmetic") +
          " · transaction " +
          i +
          " · request</p><code>" +
          cmd +
          "</code><p>Reply · " +
          reply.length / 2 +
          " bytes</p><code>" +
          reply +
          "</code>",
      )
      .join("");
  }
  function evidence({ trial, density }) {
    const t = trial.totals,
      second = density === "60";
    const path = root + "/records/" + density + "/";
    $("evidenceName").textContent = second
      ? "A new gap on the retry"
      : "Two gaps in the first proof";
    $("outcome").textContent = second
      ? "The revised rule certified 77 of 78 budgets. The registered test stopped without a complete schedule. A separate enumeration ruled out 177,100 possible sets of 19 broadcasts and verified a 20-word solution."
      : "The original schedule rule certified 73 of 75 budgets. A revised proof resolved both remaining cases. It was developed on these layouts, including one with a fanout failure.";
    $("caveat").textContent =
      num(t.expected_hits) +
      " predicted cofactor hits matched in simulation. " +
      num(t.no_strict) +
      " of " +
      num(t.pairs) +
      " endpoint pairs still lacked a stable-side example.";
    const bars = [
      ["Better pure strategy per group", t.best_pure],
      [second ? "Exploratory schedule" : "Revised schedule", t.mixed],
    ];
    $("cost").innerHTML =
      bars
        .map(
          ([heading, val], i) =>
            '<div class="caption"><span>' +
            heading +
            "</span><strong>" +
            num(val) +
            ' clocks</strong></div><div class="bar"><i class="' +
            (i ? "active" : "") +
            '" style="width:' +
            (100 * val) / t.best_pure +
            '%"></i></div>',
        )
        .join("") +
      "<figcaption>Modeled test clocks cover both assignments. " +
      num(t.transactions) +
      " transactions returned " +
      num(t.bytes_per_build) +
      " bytes per implementation.</figcaption>";
    const links = [
      ["Initial forecast", root + "/plan.md"],
      ["Routed scores", path + "assessment.json"],
      [
        second ? "Stopping record" : "Uncertified budgets",
        path + (second ? "stopped.json" : "original.json"),
      ],
      [
        "Frozen commands",
        path + (second ? "exploratory.json" : "trial-book.json"),
      ],
      ["Gate replay", repo + "/actions/runs/" + trial.assay],
      ["Independent check", root + "/independent.py"],
    ];
    $("source").href = root;
    $("links").innerHTML = links
      .map(([key, url]) => '<a href="' + url + '">' + key + " ↗</a>")
      .join("");
  }
  function render() {
    const v = state();
    geometry(v);
    drawRank(v);
    grid(v);
    evidence(v);
  }
  function setBit(i, focus = false) {
    selected = i;
    inspect(state());
    if (focus) {
      const btn = $("grid").querySelector(".current");
      btn.focus({ preventScroll: true });
      const area = btn.closest(".gridScroll");
      const rect = area.getBoundingClientRect(),
        here = btn.getBoundingClientRect();
      if (here.left < rect.left + 111 || here.right > rect.right - 4)
        area.scrollLeft += here.left - rect.left - 134;
    }
  }
  $("grid").addEventListener("click", (e) => {
    const btn = e.target.closest("button");
    if (btn) setBit(Number(btn.dataset.idx), true);
  });
  $("grid").addEventListener("keydown", (e) => {
    const movement = {
      ArrowRight: 1,
      ArrowLeft: -1,
      ArrowDown: 32,
      ArrowUp: -32,
      Home: -(selected % 32),
      End: 31 - (selected % 32),
    };
    if (Object.hasOwn(movement, e.key)) {
      e.preventDefault();
      setBit(Math.max(0, Math.min(255, selected + movement[e.key])), true);
    }
  });
  $("gap").onclick = () => {
    const v = state();
    for (let i = 1; i <= 256; i++) {
      const idx = (selected + i) % 256;
      if (!binary(v.section.rows[idx][4])) {
        setBit(idx, true);
        return;
      }
    }
  };
  $("worst").onclick = () => {
    const vals = state().section.rows.map((v) => v[0]);
    setBit(vals.indexOf(Math.max(...vals)), true);
  };
  $("slope").addEventListener("click", (e) => {
    const btn = e.target.closest("button");
    if (!btn) return;
    const k = btn.dataset.method;
    if (k !== $("left").value) {
      $("right").value = $("left").value;
      $("left").value = k;
    } else {
      const r = $("right").value;
      $("right").value = k;
      $("left").value = r;
    }
    drawRank(state());
    $("slope")
      .querySelector(
        '[data-method="' + k + '"][data-side="' + btn.dataset.side + '"]',
      )
      .focus({ preventScroll: true });
  });
  for (const id of ["left", "right"]) {
    $(id).addEventListener("change", () => {
      const other = id === "left" ? "right" : "left";
      if ($(other).value === $(id).value)
        $(other).value = programs.find((k) => k !== $(id).value);
      drawRank(state());
    });
  }
  document
    .querySelectorAll('input[type="radio"]')
    .forEach((r) => r.addEventListener("change", render));
  $("radius").oninput = () => drawRank(state());
  $("reset").onclick = () => {
    document
      .querySelectorAll('input[type="radio"]')
      .forEach((r) => (r.checked = r.defaultChecked));
    $("radius").value = 25;
    $("left").value = "neural";
    $("right").value = "default";
    selected = 0;
    document.querySelector(".gridScroll").scrollLeft = 0;
    render();
  };
  $("csv").onclick = () => {
    const rows = [
      [
        "layout",
        "density_percent",
        "electrical_exclusion",
        "corner",
        "method",
        "period_fs",
        "rank",
        "evidence",
        "source",
      ],
    ];
    for (const [d, v] of Object.entries(data.experiments))
      for (const chip of v.layouts)
        for (const [c, p] of Object.entries(chip.views)) {
          const order = winner(p.periods);
          for (const [i, k] of order.entries())
            rows.push([
              chip.mode,
              d,
              chip.exception,
              c,
              k,
              p.periods[k],
              i + 1,
              "routed_asic_model",
              data.revision,
            ]);
        }
    const file = new Blob(
      [rows.map((r) => r.join(",")).join("\r\n") + "\r\n"],
      { type: "text/csv;charset=utf-8" },
    );
    const link = document.createElement("a");
    link.href = URL.createObjectURL(file);
    link.download = "silicon-verdict-periods.csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  render();
})();
