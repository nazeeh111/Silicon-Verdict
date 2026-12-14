/* Compare a saved clock input with two directly connected register networks. */
(() => {
  "use strict";
  const data = globalThis.SV_LOAD;
  if (
    !data ||
    data.schema !== "sv5-receiver-1" ||
    data.physical !== false ||
    data.approved !== false ||
    data.evidence !== "transistor_simulation"
  )
    return;
  const paths = {
    "high-current": "34 · Project era",
    "low-current": "26 · Project era",
    "high-legacy": "34 · Earlier",
    "low-legacy": "26 · Earlier",
    direct: "Direct clock",
  };
  const meshes = { base: "Nominal", fine: "Finer" };
  const titles = { direct: "Direct", "high-current": "Replay", slice: "36 bits", bank: "124 bits" };
  const orders = {
    skew: "Skew only",
    binary: "Binary only",
    both: "Both",
    neither: "Neither",
    mixed: "Mixed",
    withheld: "Withheld",
    ambiguous: "Unclear",
    invalid: "Invalid",
    guard: "Guard",
  };
  const sources = (corner) =>
    Object.fromEntries(Object.entries(paths).filter(([k]) => data.corners[corner].sources[k]));
  const retained = (item) => item && item.qualified && item.sampling.stable;
  const label = (x) => orders[x] ?? "Withheld";
  function readWord(bits, base, index) {
    let value = 0;
    for (let i = 0; i < (base === 120 ? 4 : 8); i++) {
      const bit = bits[base + i]?.[index];
      if (bit !== 0 && bit !== 1) return null;
      value += bit << i;
    }
    return value;
  }
  function exportRows() {
    const rows = [
      [
        "corner",
        "drive",
        "condition",
        "register",
        "expected",
        "preload",
        "after_first",
        "read_one",
        "read_two",
        "pin_interval_fs",
        "qualified",
        "grid_stable",
        "label",
        "decision",
        "run_id",
        "commit",
        "archive_file",
        "source_sha256",
        "evidence",
      ],
    ];
    for (const [c, group] of Object.entries(data.corners)) {
      for (const [drive, scenarios] of Object.entries({ ...group.sources, ...group.joint })) {
        for (const [quality, item] of Object.entries(scenarios)) {
          const evidence =
            drive === "direct"
              ? "core_simulation"
              : drive === "slice" || drive === "bank"
                ? "joint_circuit_simulation"
                : "clock_replay_simulation";
          for (const [key, state] of Object.entries(item.states)) {
            rows.push([
              c,
              drive,
              quality,
              key,
              data.reference[2][key],
              ...state,
              item.period_fs,
              item.qualified,
              item.sampling.stable,
              item.label,
              item.decision,
              item.run.run,
              item.run.commit,
              item.name,
              item.source,
              evidence,
            ]);
          }
        }
      }
    }
    if (rows.length !== data.bits + 1) throw new Error("Missing state record");
    return rows;
  }

  function show({
    s,
    node,
    n,
    ps,
    toolbar,
    option,
    strip,
    table,
    meta,
    source,
    smallLink,
    repo,
    scopeTrial,
    showCode,
    button,
  }) {
    const group = data.corners[s.corner],
      trials = group.sources,
      result = group.results;
    const mode = data.modes[s.mesh],
      chosen = trials[s.drive]?.[s.mesh],
      nominal = s.mesh === "base";
    const held = group.joint;
    const inputs = Boolean(chosen);
    toolbar(
      (inputs ? option("drive", "Clock input", sources(s.corner)) : "") +
        option("mesh", "Resolution", meshes),
      inputs,
    );
    const plotted = Boolean(chosen?.traces_as);
    const rail = chosen?.period_fs;
    const header = strip([
      ["Requested spacing", n(result.input_ps) + " ps", "Between external rises"],
      [
        "At the project pin",
        rail != null ? ps(rail) + " ps" : "—",
        plotted ? paths[s.drive] : "No replay available",
      ],
      ["At bit 1", label(chosen?.decision), "Two copies at both resolutions"],
    ]);
    const sourcesFor = (entry) => (entry ? source(entry.run, entry.name, entry.source) : "");
    const raw = (entry, txt) =>
      entry
        ? smallLink(repo + "/blob/" + entry.run.commit + "/audit/transient/reports/" + entry.name, txt)
        : "—";
    let waveform = "";
    if (plotted) {
      const points = Object.fromEntries(
        Object.entries(chosen.traces_as).map(([k, v]) => [k, v.map(([t, z]) => [t / 1000, z])]),
      );
      const caption =
        s.drive === "direct" ? "Direct clock at the circuit" : "Replayed clock at the circuit";
      const chart = scopeTrial({ period_ps: rail / 1000, traces: points }, caption, rail / 1000 + 450);
      const labels = [10, 11, 12, 13].map((i) => [
        (i === 10 || i === 13 ? "Binary " : "Skew ") + i,
        showCode(chosen.observed[i].low),
        showCode(chosen.observed[i].target),
      ]);
      waveform = `<div class="pair">${chart}<section class="card aside" id="receiverRead">
       <h2>What the second edge stored</h2>
       <p>The four lanes start at 2, advance to 3 and should finish at 28. The two low bits of 28 are zero. Both reads must agree.</p>
       ${table(["Lane", "Bit 0", "Bit 1"], labels, "Low and target bit classifications")}
       ${meta("Timing at the input", [
         ["First high", ps(chosen.highs_fs[0]) + " ps"],
         ["Second high", ps(chosen.highs_fs[1]) + " ps"],
         ["Checks on the voltage grid", n(chosen.sampling.checked)],
         ["References", chosen.qualified ? "Passed" : "Unqualified"],
       ])}
       <p class="hint">${s.drive === "direct" ? "A prescribed linear clock drives the macro directly." : "The earlier delivery run supplies the clock voltage. Receiver current cannot change that saved waveform."} The plot covers a 36-register circuit.</p>
       ${sourcesFor(chosen)}</section></div>`;
    } else {
      waveform = `<section class="card"><h2>No replay in this snapshot</h2><p>Only published, checked records can appear here. Unavailable runs carry no score.</p></section>`;
    }
    const rows = Object.keys(titles).map((key) => {
      const item = trials[key]?.[s.mesh] ?? held[key]?.[mode];
      return [titles[key], ps(item?.period_fs), label(item?.decision), raw(item, "Raw")];
    });
    const note = (k) => {
      const report = result.groups[k];
      const guard = held[k].guard;
      const status = report.missing.length
        ? "Missing " +
          report.missing
            .map((z) => ({ probe: "nominal", refined: "finer", guard: "guard" })[z])
            .join(", ")
        : report.flags.length
          ? "Withheld · " + report.flags.join(", ").replaceAll("_", " ")
          : "Largest shift " + ps(report.max_change_fs) + " ps";
      const text = guard
        ? retained(guard) && guard.guard_clear
          ? "All bits passed"
          : "Guard failed"
        : "Unavailable";
      return `<div class="load-check"><strong>${k === "slice" ? "36" : "124"} registers</strong><span>${status}</span><span>${raw(guard, text)}</span></div>`;
    };
    const compare = `<div class="pair"><section class="card" id="clockStages">
     <h2>Does the order survive the connection?</h2>
     <p>Compare a direct input with the project-era pad at stub 34. Replay uses the saved voltage. The last two rows connect the carrier to the circuit, so its load can change the clock.</p>
     ${table(["Model", "Pin gap (ps)", "Bit 1", "Data"], rows, "Matched project input and paired register outcome")}
     <p class="hint">The gap column shows the ${nominal ? "nominal" : "finer"} solution. “Skew only” requires both Skew copies correct, both Binary copies wrong, correct low bits and valid controls. An order needs agreement across resolutions.</p>
     ${note("slice")}${note("bank")}
     </section>
     <section class="card aside"><h2>How far the test reaches</h2>
     <p>The smaller circuit includes the two low bits of each chosen lane and 28 control bits. The larger circuit includes all 124 stored bits. Both use the same coupled external stimulus.</p>
     <p>Only these two rows isolate the effect of including neighboring logic. The one-way replay also uses a different preparation sequence.</p>
     <p>One spacing cannot locate a speed limit. The wiring comes from an earlier shuttle. No package, real supply noise or device variation was measured.</p>
     ${smallLink(repo + "/blob/main/characterization/carrier/joint.md", "Read the decision rules")}<br>
     ${button("clock", "Inspect the delivery path")}
     </section></div>`;
    const complete = held.bank[mode],
      bank = complete?.states;
    let matrix = "";
    if (bank) {
      const display = (x, expected) =>
        x == null
          ? '<span class="state ambiguous">?</span>'
          : x === expected
            ? n(x)
            : `<strong class="state wrong">${n(x)} ≠</strong>`;
      const values = Array.from({ length: 16 }, (_, i) => {
        const expected = readWord(
          data.reference[2].map((v) => [v]),
          i * 8,
          0,
        );
        return [
          i === 15 ? "Monitor" : i === 0 ? "Echo" : "Lane " + i,
          n(expected),
          display(readWord(bank, i * 8, 2), expected),
          display(readWord(bank, i * 8, 3), expected),
        ];
      });
      matrix = `<div class="pair"><section class="card" id="wholeBank">
        <h2>All stored words</h2>
        <p class="hint">${nominal ? "Nominal" : "Finer"} coupled run at stub 34 · Decimal values · ≠ marks disagreement · ? marks an ambiguous bit</p>
        ${table(["Lane", "Expected", "Read 1", "Read 2"], values, "All stored register words")}
        <p class="hint">The monitor row holds the four stored status bits. The upper nibble is fixed by the readout logic.</p>
        </section><section class="card aside">
        <h2>Beyond bit 1</h2><p>These reads test the full stored state. A correct target bit alone cannot establish a correct byte.</p>
        ${meta("All 124 registers", [
          ["Checks on the voltage grid", n(complete.sampling.checked)],
          ["Incorrect stable bits", n(complete.wrong.length)],
          ["Unsettled or ambiguous", n(complete.ambiguous.length)],
          ["Preparation and controls", retained(complete) ? "Passed" : "Unqualified"],
          [
            "Changed across resolutions",
            result.groups.bank.missing.length ? "—" : n(result.groups.bank.changed_bits.length),
          ],
        ])}
        <p>The two observations are taken 2.7 and 3.3 ns after the second project rise. A wrong neighboring arithmetic bit remains visible even when it does not disqualify the selected bit.</p>
        ${sourcesFor(complete)}</section></div>`;
    }
    node.innerHTML = header + waveform + compare + matrix;
    return exportRows;
  }
  globalThis.SV_RECEIVER = { show, meshes, sources, exportRows, readWord };
})();
