// The non-script version is part of the public evidence handoff.
const { chromium } = require("playwright");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const { mkdirSync, readFileSync } = require("node:fs");
const assert = require("node:assert/strict");

(async function verify() {
  const shots = resolve("build/ui");
  mkdirSync(shots, { recursive: true });
  const browser = await chromium.launch({ headless: true, executablePath: process.env.SV_CHROMIUM });
  try {
    const live = process.argv.includes("--live");
    const origin = live
      ? "https://nazeeh111.github.io/Silicon-Verdict/"
      : pathToFileURL(resolve("docs") + "/").href;
    const url = origin + "feedback/index.html";
    const ctx = await browser.newContext({ offline: !live, javaScriptEnabled: false });
    if (live)
      for (const name of [
        "feedback/index.html",
        "feedback/pulse.css",
        "feedback/pulses.js",
        "feedback/data.js",
        "feedback/serial.js",
        "feedback/serial-data.js",
        "feedback/receiver.js",
        "feedback/load-data.js",
      ]) {
        const response = await ctx.request.get(origin + name + "?build=" + process.env.GITHUB_SHA);
        assert.equal(response.status(), 200, name);
        assert.deepEqual(await response.body(), readFileSync(resolve("docs", name)));
      }
    const page = await ctx.newPage();
    await page.goto(url);
    assert.match(await page.title(), /Pulse inspector/);
    assert.equal(await page.locator("h1").count(), 1);
    assert.match(await page.locator("#stage").textContent(), /1,380 ps/);
    for (const width of [1440, 768, 390, 320]) {
      await page.setViewportSize({ width, height: 900 });
      const result = await page.evaluate(() => [innerWidth, document.body.scrollWidth]);
      assert.equal(result[0], result[1]);
      await page.screenshot({ path: resolve(shots, "scope-print-" + width + ".png"), fullPage: true });
    }
    await ctx.close();
    console.log("PASS pulse record without scripts");
    const active = await browser.newContext({ offline: !live, acceptDownloads: true });
    const p = await active.newPage();
    const failures = [];
    p.on("pageerror", (e) => failures.push(e.message));
    p.on("response", (r) => {
      if (r.status() >= 400) failures.push(r.url() + " " + r.status());
    });
    p.setDefaultTimeout(5500);
    await p.goto(url + (live ? "?build=" + process.env.GITHUB_SHA : ""));
    await p.waitForSelector("#scope .voltage");
    const app = await p.evaluate(() => globalThis.SV_PULSES);
    assert.equal(app.physical, false);
    assert.equal(app.approved, false);
    const count = Object.values(app.capture).reduce((t, s) => t + Object.keys(s.trials).length, 0);
    const stored = await p.evaluate(() => globalThis.SV_LOAD.bits);
    const rows = { capture: 4 * count, preload: 36, clock: 660, rank: 6, uart: 96, receiver: stored };
    const text = async (k) => p.locator(k).innerText();
    const grab = async (name, width) => {
      await p.evaluate(() => window.scrollTo(0, 0));
      await p.setViewportSize({ width, height: width > 600 ? 960 : 844 });
      await p.waitForFunction(
        () =>
          !document.querySelector("#scope") ||
          Math.abs(
            document.querySelector("#scope").clientWidth -
              document.querySelector("#scope svg").clientWidth,
          ) < 1,
      );
      const [w, pageW, appW, rect] = await p.evaluate(() => [
        innerWidth,
        document.body.scrollWidth,
        document.querySelector("main").scrollWidth,
        Array.from(document.querySelectorAll(".card, .facts, #filters, .views")).map((el) => [
          el.className,
          el.scrollWidth - el.clientWidth,
        ]),
      ]);
      await p.screenshot({
        path: resolve(shots, "scope-" + name + "-" + width + ".png"),
        fullPage: true,
      });
      if (!["rank", "uart", "rejected-log"].includes(name) && width <= 390) {
        await p.locator("#scope").evaluate((el) => el.scrollIntoView({ block: "center" }));
        const frame = await p.locator("#scope").boundingBox();
        const nav = await p.locator(".rail").boundingBox();
        assert(frame.y >= 0 && frame.y + frame.height < nav.y, "navigation covers the plot");
        assert(
          !(await p.locator("#scope text").evaluateAll((a) => a.some((t) => t.textContent === "−0"))),
        );
        assert((await p.locator("#scope .vert").count()) >= 2, "insufficient time scale");
        await p.screenshot({ path: resolve(shots, "plot-" + name + "-" + width + ".png") });
        await p.evaluate(() => window.scrollTo(0, 0));
      }
      assert.equal(pageW, w, name + " at " + width);
      assert(appW <= w);
      assert(!rect.some(([, dx]) => dx > 1), JSON.stringify(rect));
      assert.doesNotMatch(await text("#stage"), /NaN|undefined|Infinity/);
      assert.deepEqual(failures, []);
    };
    const exercise = async (name) => {
      for (const width of [1440, 768, 390, 320]) await grab(name, width);
      const [file] = await Promise.all([p.waitForEvent("download"), p.click("#download")]);
      assert.equal(file.suggestedFilename(), "sv5-" + name + ".csv");
      const raw = readFileSync(await file.path(), "utf8");
      assert.equal(raw.trim().split(/\r?\n/).length, rows[name] + 1, raw.slice(0, 120));
      assert(raw.includes('"evidence"') && !raw.includes('"undefined"') && !raw.includes('"NaN"'));
      assert(!raw.includes("silicon_measurement"));
      const hash = new URL(p.url()).hash;
      assert(hash.startsWith("#view=" + name));
      const before = await text(".facts");
      await p.reload();
      await p.waitForSelector(".facts");
      assert.equal(await text(".facts"), before);
    };
    await exercise("capture");
    assert.match(await text(".facts"), /210–240 ps/);
    assert.match(await text(".facts"), /0 · correct/);
    assert.equal(await p.locator("#scope .voltage").count(), 7);
    const value = await p.inputValue("#cursor");
    await p.press("#cursor", "ArrowRight");
    assert.equal(+(await p.inputValue("#cursor")), +value + 1);
    await p.click('[data-pick="read"]');
    assert.equal(+(await p.inputValue("#cursor")), 4080);
    await p.click('[data-trial="fine-1320"]');
    assert.equal(await p.inputValue("#pulse"), "fine-1320");
    await p.selectOption("#copy", "2");
    assert.match(await text(".facts"), /lane 13/);
    await p.selectOption("#corner", "ss");
    await p.selectOption("#pulse", "base-5000");
    assert.match(await text(".facts"), /Invalid/);
    assert.match(await text(".plot + .aside"), /guard failed/);
    await grab("guard", 1280);
    await p.click('[data-open="preload"]');
    assert.match(await text(".facts"), /1 of 4/);
    await exercise("preload");
    await p.click('[data-open="preload"][data-prep="patient"]');
    assert.match(await text(".facts"), /4 of 4/);
    await grab("revised", 1450);
    await p.click('[data-view="rank"]');
    await exercise("rank");
    await p.selectOption("#extra", "50");
    await p.selectOption("#grid", "10");
    assert.match(await text("#stage"), /No complete set/);
    await p.click('[data-view="clock"]');
    await exercise("clock");
    assert.match(await text(".facts"), /One rise/);
    assert.match(await text(".plot + .aside"), /40.9%/);
    await p.selectOption("#run", "ideal");
    assert.match(await text(".plot + .aside"), /Both pulses arrived/);
    await p.selectOption("#run", "base");
    await p.selectOption("#pad", "current");
    assert.match(await text(".facts"), /1,414.123/);
    await p.selectOption("#focus", "slot_gate");
    assert.equal(await p.locator("#scope .focusSeries .channel").textContent(), "Slot");
    await p.click("#reset");
    assert.equal(await p.inputValue("#focus"), "project");
    await p.goto(url + "#view=clock&site=invalid&pad=none&corner=ss&run=fine");
    await p.waitForFunction(() => document.querySelector("#corner").value === "ss");
    assert.equal(await p.inputValue("#site"), "low");
    assert.equal(await p.inputValue("#pad"), "legacy");
    assert.match(await text(".facts"), /2,200.356/);
    assert.deepEqual(failures, []);
    console.log("PASS pulse filters, exports, time cursor, raw lookup and mobile layout", count);
    await p.click('[data-view="receiver"]');
    await exercise("receiver");
    assert.match(await text(".facts"), /1,413\.939 ps/);
    assert.match(await text("#receiverRead"), /Binary 10/);
    assert.equal(await p.locator("#receiverRead td .state.wrong").count(), 2);
    assert.equal(await p.locator("#receiverRead td .state.good").count(), 6);
    assert.match(await text("#clockStages"), /Skew only/);
    await p.selectOption("#drive", "direct");
    assert.match(await text(".facts"), /1,462\.5 ps/);
    await p.selectOption("#mesh", "fine");
    await p.selectOption("#copy", "2");
    await p.click('[data-choose="zoom"][data-pick="read"]');
    await p.locator("#cursor").press("ArrowLeft");
    assert.equal(await p.locator("#scope .channel").count(), 7);
    await p.selectOption("#corner", "ff");
    assert.match(await text(".facts"), /965 ps/);
    if (await p.evaluate(() => !!globalThis.SV_LOAD.corners.ff.joint.bank.refined)) {
      assert.equal(await p.locator("#wholeBank tbody tr").count(), 16);
    }
    await p.click("#reset");
    await p.selectOption("#corner", "ss");
    const available = await p.evaluate(() => !!globalThis.SV_LOAD.corners.ss.sources.direct);
    if (available) {
      await p.selectOption("#drive", "high-legacy");
      assert.match(await text(".facts"), /2,199\.897 ps/);
    } else {
      assert.match(await text("#stage"), /No replay/);
    }
    console.log("PASS direct, replay and coupled comparison", stored, "stored bits");
    await p.click('[data-view="uart"]');
    await exercise("uart");
    assert.equal(await text("#selectedHex"), "0x1C · 28");
    assert.equal(await p.locator(".octets button").count(), 32);
    await p.selectOption("#speed", "1");
    assert.match(await text("#uartReport"), /41\.18 cycles/);
    await p.click('.octets [data-pick="31"]');
    assert.equal(await text("#selectedHex"), "0xAD · 173");
    await p.selectOption("#speed", "2");
    assert.match(await text("#uartReport"), /67\.5 cycles/);
    const ex = await p.evaluate(() => globalThis.SV_SERIAL.examples);
    const upload = async (pane, incorrect = false) => {
      const payload = ex[pane];
      const rows = payload.requests.map(([request_hex, reply_hex]) => ({
        panel: pane,
        device_id: "synthetic",
        image_sha256: payload.images["linux-x64"],
        evidence: "declared_fpga_serial",
        request_hex,
        reply_hex,
      }));
      if (incorrect) {
        const b = Buffer.from(rows[6].reply_hex, "hex");
        b[17] ^= 2;
        let crc = 0;
        for (const v of b.subarray(0, -1)) {
          crc ^= v;
          for (let j = 0; j < 8; j++) crc = ((crc << 1) ^ (crc & 128 ? 7 : 0)) & 255;
        }
        b[23] = crc;
        rows[6].reply_hex = b.toString("hex");
      }
      const file = Buffer.from(rows.map((x) => JSON.stringify(x)).join("\n"));
      await p
        .locator("#boardLog")
        .setInputFiles({ name: "sample.jsonl", mimeType: "application/x-ndjson", buffer: file });
      const value = incorrect
        ? "Lane 10 differs at line 7, despite a valid checksum."
        : pane === "dsp"
          ? "39 DSP replies match"
          : "43 accumulator replies match";
      await p.waitForFunction(
        (s) => document.querySelector("#localResult").textContent.startsWith(s),
        value,
      );
    };
    await upload("legacy");
    await upload("dsp");
    await upload("dsp", true);
    await grab("rejected-log", 390);
    await p.click('[data-view="capture"]');
    await p.selectOption("#corner", "ss");
    if (app.capture["ss-capture"]) {
      await p.selectOption("#prep", "patient");
      assert.match(await text(".facts"), /340–380 ps/);
      await p.selectOption("#copy", "2");
      assert.match(await text(".facts"), /360–400 ps/);
    }
    assert.deepEqual(failures, []);
    await active.close();
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
