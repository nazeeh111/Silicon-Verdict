/* Offline UART proof reader. Only the selected file's bytes are read locally. */
(() => {
  "use strict";
  const source = globalThis.SV_SERIAL;
  if (
    !source ||
    source.schema !== "sv-serial-view-1" ||
    source.physical !== false ||
    source.approved !== false
  )
    return;
  const speeds = { 0: "Nominal", 1: "Short symbols", 2: "Long symbols" };
  const slots = Object.fromEntries(Array.from({ length: 32 }, (_, k) => [k, k]));
  const hex = (n) => n.toString(16).padStart(2, "0").toUpperCase();
  const bytes = (s) => s.match(/../g).map((x) => parseInt(x, 16));
  const words = (dir, k) => {
    if (k === 0) return "Header";
    if (k <= 6) return ["", "Tag", "Mode", "Operand A", "Preload B", "Repeat A", "Override"][k];
    if ((k === 7 && dir === "rx") || k === 23) return "CRC";
    if (k === 22) return "Burst status";
    return "Lane " + (k - 7);
  };
  function crc(values) {
    let r = 0;
    for (const n of values) {
      r ^= n;
      for (let i = 0; i < 8; i++) r = ((r << 1) ^ (r & 128 ? 7 : 0)) & 255;
    }
    return r;
  }
  function check(text) {
    const lines = text.trimEnd().split(/\r?\n/);
    if (![39, 43].includes(lines.length))
      throw new Error("Expected all 39 DSP or 43 accumulator replies.");
    const panel = lines.length === 39 ? "dsp" : "legacy";
    const data = source.examples[panel];
    let device, image;
    for (const [j, line] of lines.entries()) {
      let row;
      try {
        row = JSON.parse(line);
      } catch {
        throw new Error("Invalid JSON at line " + (j + 1) + ".");
      }
      if (
        !row ||
        line.includes("\\") ||
        (line.match(/"\s*:/g) || []).length !== 6 ||
        Object.keys(row).sort().join(",") !==
          "device_id,evidence,image_sha256,panel,reply_hex,request_hex" ||
        row.evidence !== "declared_fpga_serial" ||
        row.panel !== panel ||
        typeof row.device_id !== "string" ||
        !/^[A-Za-z0-9_-]{1,40}$/.test(row.device_id) ||
        !Object.values(data.images).includes(row.image_sha256)
      )
        throw new Error("Unknown board-log format or image at line " + (j + 1) + ".");
      if (j === 0) {
        device = row.device_id;
        image = row.image_sha256;
      }
      if (device !== row.device_id || image !== row.image_sha256)
        throw new Error("Device or image changed at line " + (j + 1) + ".");
      const [request, reply] = data.requests[j];
      if (row.request_hex !== request)
        throw new Error("Request or order differs at line " + (j + 1) + ".");
      if (typeof row.reply_hex !== "string" || !/^[0-9a-f]{48}$/.test(row.reply_hex))
        throw new Error("Incomplete reply at line " + (j + 1) + ".");
      if (crc(bytes(row.reply_hex))) throw new Error("Reply checksum failed at line " + (j + 1) + ".");
      if (row.reply_hex !== reply) {
        const pos = bytes(row.reply_hex).findIndex((x, k) => x !== bytes(reply)[k]);
        throw new Error(
          words("tx", pos) + " differs at line " + (j + 1) + ", despite a valid checksum.",
        );
      }
    }
    return (
      lines.length +
      " " +
      (panel === "dsp" ? "DSP" : "accumulator") +
      " replies match. Local file only. Hardware origin remains unverified."
    );
  }
  async function openFile(event) {
    const output = document.querySelector("#localResult");
    const file = event.target.files[0];
    if (!file || !output) return;
    try {
      if (!file.size || file.size > 65536)
        throw new Error("Select one complete JSONL log under 64 KiB.");
      const result = check(await file.text());
      if (event.target.files[0] === file) output.textContent = result;
    } catch (e) {
      if (event.target.files[0] === file) output.textContent = e.message;
    }
  }
  function channel(record, direction, index) {
    const period = direction === "tx" ? 104 * source.trace.clock : record.symbol;
    const start = record[direction + "_start"][index];
    const edges = record[direction].filter(([t]) => t >= start && t < start + 10 * period);
    const data = bytes(record[direction + "_hex"])[index];
    const bits = record[direction + "_symbols"][index];
    let prev = 1;
    let points = ["0,16"];
    for (const [t, b] of edges) {
      const x = ((t - start) / period) * 100;
      points.push(x + "," + (prev === 1 ? 16 : 94), x + "," + (b === 1 ? 16 : 94));
      prev = b;
    }
    points.push("1000,16");
    return `<div class="uart-grid">${["Start", 0, 1, 2, 3, 4, 5, 6, 7, "Stop"].map((x) => `<span>${x}</span>`).join("")}</div>
   <div class="uart-trace"><svg viewBox="0 0 1000 110" preserveAspectRatio="none" role="img" aria-label="${words(direction, index)}, start low, ${bits.slice(1, 9).join(", ")}, stop high">
   ${Array.from({ length: 11 }, (_, k) => `<path d="M${k * 100} 0v110"/>`).join("")}
   <polyline points="${points.join(" ")}"/></svg></div>
   <div class="uart-grid levels">${bits.map((b) => `<span>${b}</span>`).join("")}</div>
   <p class="hint">The eight middle bits arrive least significant first. They decode to 0x${hex(data)} (${data}). The start and stop bits frame the byte.</p>`;
  }
  function serial({ s, n, filters, node, option, pill, strip, table, meta, smallLink, repo }) {
    const trial = source.trace.bursts[+s.speed],
      j = +s.byte;
    const dir = j < 8 ? "rx" : "tx",
      pos = dir === "rx" ? j : j - 8;
    const hz = source.trace.clock,
      delta = trial.first_tx_minus_last_stop_end_ticks / hz;
    const lag = trial[dir + "_start"][pos] / hz;
    const value = bytes(trial[dir + "_hex"])[pos];
    const request = bytes(trial.rx_hex),
      reply = bytes(trial.tx_hex);
    const section = dir === "rx" ? "Request" : "Reply";
    const rates = option("speed", "Host timing", speeds);
    const octet = option(
      "byte",
      "Selected byte",
      Object.fromEntries(
        Object.keys(slots).map((k) => [
          k,
          `${k < 8 ? "RX" : "TX"} ${words(k < 8 ? "rx" : "tx", k < 8 ? +k : k - 8)}`,
        ]),
      ),
    );
    filters.innerHTML = `<div class="rowFilters">${rates}${octet}
 <div class="actions"><button class="primary" type="button" id="download">Export CSV</button><button class="reset" type="button" id="reset">Reset</button></div></div>`;
    const stats = strip([
      ["Captures", "2", "A = 205 · Preload = 2"],
      ["Lanes 10 to 13", "28", "Both Binary and Skew copies"],
      ["Reply CRC", crc(reply) ? "Failed" : "Valid", "24 bytes including status"],
    ]);
    const packet = (values, offset) =>
      `<div class="octets">${values.map((v, i) => `<button type="button" data-choose="byte" data-pick="${i + offset}" aria-pressed="${s.byte === String(i + offset)}" aria-label="${offset ? "Reply" : "Request"} ${words(offset ? "tx" : "rx", i)}, hex ${hex(v)}" title="${words(offset ? "tx" : "rx", i)}">${hex(v)}</button>`).join("")}</div>`;
    const board = `<section class="card">
  <div class="sectionTitle"><h2>${section} · ${words(dir, pos)}</h2><span id="selectedHex">0x${hex(value)} · ${value}</span></div>
  <p class="hint">${dir === "rx" ? "Host to FPGA" : "FPGA to host"} · Byte ${pos + 1} of ${dir === "rx" ? 8 : 24} · Begins ${n(lag, 3)} cycles after the request starts</p>
  ${channel(trial, dir, pos)}
  <h3>Request · RX</h3>${packet(request, 0)}
  <h3>Reply · TX</h3>${packet(reply, 8)}
  <p class="hint">Select a byte to inspect its actual digital transitions. The two decoded images and RTL agree at this host timing.</p>
  </section>`;
    const side = `<section class="card aside" id="uartReport" aria-labelledby="uartHeading"><h2 id="uartHeading">What the board model did</h2>
 <p>It loaded 2, captured 3 and then 28 in the four selected lanes. Two scans verified each of the fifteen outputs. The status went from 0xA3 to 0xAB as scanning set the extra-edge flag.</p>
 ${meta("Serial timing", [
   ["Receiver cycles per bit", n(trial.symbol / hz, 4)],
   ["Transmitter cycles per bit", 104],
   ["Closest input sample to edge", n(trial.stop_margin_ticks / hz, 5) + " cycles"],
   ["Reply versus end of request", (delta > 0 ? "+" : "") + n(delta, 3) + " cycles"],
 ])}
 <p class="hint">${delta >= 0 ? "The first reply follows the last input stop bit." : "The first reply begins before the last input stop bit ends. The two wires carry data at the same time."}</p>
 <p>These are digital pin values for an iCEBreaker model. The 12 MHz demonstration cannot rank ASIC paths.</p>
 ${smallLink(repo + "/tree/main/fpga/scope/raw", "Original transition logs")}</section>`;
    const list = trial.bus
      .slice(7, 22)
      .map((row, k) => [
        pill("byte", String(k + 15), "Lane " + k),
        "0x" + hex(row[4]),
        "0x" + hex(trial.bus[23 + k][4]),
        reply[7 + k],
      ]);
    const lower = `<div class="pair"><section class="card">
 <h2>Read each lane twice</h2><p class="hint">Both columns are from the RTL bus. The final column decodes the returned byte as an unsigned integer.</p>
 ${table(["Address", "First scan", "Second scan", "Reply"], list, "Repeats and packet arithmetic")}
 </section><section class="card aside"><h2>Check a local board log</h2>
 <p>Compare the JSONL recorded by the snapshot host with all 39 DSP or 43 accumulator replies. The file stays in this browser. A match verifies bytes only.</p>
 <label class="fileLabel" for="boardLog">Choose an iCEBreaker log</label>
 <input type="file" id="boardLog" accept=".jsonl">
 <p id="localResult" role="status">No file selected.</p>
 ${smallLink(repo + "/blob/main/fpga/snapshot.md", "Board and operator instructions")}
 ${meta("Limits of the check", [
   ["Device access", "None"],
   ["Timing measurement", "None"],
   ["Origin", "Unverified"],
 ])}
 <p>The comparison uses the same serial request order and image digest as the host. It neither programs a board nor submits a record.</p>
 </section></div>`;
    node.innerHTML = stats + `<div class="pair">${board}${side}</div>` + lower;
    document.querySelector("#boardLog").onchange = openFile;
    return () => [
      [
        "case",
        "direction",
        "byte_zero_based",
        "field",
        "decimal",
        "hex",
        "start_tick",
        "symbol_ticks",
        "ticks_per_clock",
        "source",
        "evidence",
      ],
      ...source.trace.bursts.flatMap((x, i) =>
        ["rx", "tx"].flatMap((ch) =>
          bytes(x[ch + "_hex"]).map((z, k) => [
            speeds[i],
            ch,
            k,
            words(ch, k),
            z,
            hex(z),
            x[ch + "_start"][k],
            ch === "rx" ? x.symbol : hz * 104,
            hz,
            source.trace.record,
            source.trace.evidence,
          ]),
        ),
      ),
    ];
  }
  globalThis.SV_UART = { serial, check, speeds, slots };
})();
