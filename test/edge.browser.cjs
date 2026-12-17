"use strict";
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const fs = require("node:fs");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const { execFileSync } = require("node:child_process");

async function main() {
  const online = process.argv.includes("--live");
  const root = online
    ? "https://nazeeh111.github.io/Silicon-Verdict/"
    : pathToFileURL(resolve("docs") + "/").href;
  const suffix = online ? "?rev=" + process.env.GITHUB_SHA : "";
  const address = root + "edge/index.html" + suffix;
  const folder = resolve("build/ui");
  const experience = online ? "public" : "offline";
  fs.mkdirSync(folder, { recursive: true });
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
  });
  const context = await browser.newContext({ acceptDownloads: true });
  const page = await context.newPage();
  page.setDefaultTimeout(12500);
  const issues = [];
  page.on("pageerror", (e) => issues.push(e.message));
  page.on("response", (r) => {
    if (r.status() >= 400) issues.push(r.url() + " " + r.status());
  });
  const loc = (s) => page.locator(s);
  const show = (s) => loc(s).textContent();
  const photo = async (name, fullPage = false) =>
    page.screenshot({
      path: resolve(folder, "edge-" + experience + "-" + name + ".png"),
      fullPage,
    });
  const widths = [
    320, 360, 375, 390, 414, 535, 720, 731, 768, 881, 1000, 1120, 1151, 1280,
    1440,
  ];
  const inspect = async (width) => {
    await page.setViewportSize({ width, height: 990 });
    await page.evaluate(
      () =>
        new Promise((r) =>
          requestAnimationFrame(() => requestAnimationFrame(r)),
        ),
    );
    const overflow = await page.evaluate(() => {
      const problems = [];
      if (document.documentElement.scrollWidth > innerWidth)
        problems.push("document");
      for (const el of document.querySelectorAll(
        "header,.wrap,.control,.intro,.lead,.selectors,.buttons,button,.screen,.plot,.caption,.report,.range,.readback,.rangetop,.pair,.sethead,.set,.edit,.comparison,table,footer",
      )) {
        if (el.scrollWidth > el.clientWidth + 1)
          problems.push(
            (el.id || el.className || el.tagName) +
              ":" +
              (el.scrollWidth - el.clientWidth),
          );
      }
      for (const svg of document.querySelectorAll("svg")) {
        const p = svg.getBoundingClientRect();
        for (const t of svg.querySelectorAll("text")) {
          const b = t.getBoundingClientRect();
          if (b.left < p.left - 2 || b.right > p.right + 2)
            problems.push("svg:" + t.textContent);
        }
      }
      return problems;
    });
    assert.deepEqual(overflow, [], String(width) + " px");
  };
  try {
    if (online)
      for (const p of [
        "edge/index.html",
        "edge/panel.js",
        "edge/data.js",
        "edge/replay.js",
        "edge/view.css",
        "mark.svg",
      ]) {
        const f = await context.request.get(root + p + suffix);
        assert.equal(f.status(), 200, p);
        assert((await f.body()).equals(fs.readFileSync("docs/" + p)), p);
      }
    await page.goto(address);
    await loc("#lab").waitFor({ state: "visible" });
    assert.match(await show("#current"), /1,567.*1,588/);
    assert.match(await show("#meets"), /14\.5 ps .*within/);
    assert.equal(await loc("#pickers select").count(), 3);
    const optionValues = async (k) =>
      loc("#" + k + " option").evaluateAll((list) =>
        list.map((el) => [el.value, el.textContent]),
      );
    assert.deepEqual(await optionValues("setting"), [
      ["fine", "3 ps"],
      ["base", "6 ps"],
    ]);
    const commands = await optionValues("command");
    assert.deepEqual(commands, [
      ["a", "Plain · 1,532 ps"],
      ["b", "Fixed · 1,567 ps"],
      ["c", "Inverse · 1,574 ps"],
    ]);
    for (const [cmd, label] of commands) {
      const actual = await page.evaluate(
        (k) =>
          window.edgeEvidence.trials["four/original/" + k + "/fine/pad"].target,
        cmd,
      );
      assert.equal(Number(label.replace(/[^0-9]/g, "")) * 1000, actual);
    }
    for (const width of widths) await inspect(width);
    await photo("primary", true);
    await inspect(390);
    await photo("phone", true);
    await inspect(1280);
    const initial = await show("#current");
    await loc("#sample0").focus();
    await page.keyboard.press("ArrowUp");
    await page.keyboard.press("Enter");
    await page.waitForFunction(() => location.hash.includes("bins="));
    assert.notEqual(await show("#current"), initial);
    const saved = await show("#current");
    await page.reload();
    assert.equal(await show("#current"), saved);
    assert.equal(await loc("#sample0").inputValue(), "45");
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      loc("#export").click(),
    ]);
    const file = await download.path();
    const doc = JSON.parse(fs.readFileSync(file, "utf8"));
    assert.equal(doc.bins[99], 45);
    assert.deepEqual(Object.keys(doc).sort(), [
      "bins",
      "calibration_sha256",
      "channel",
      "rate",
    ]);
    const py = JSON.parse(
      execFileSync(
        "python3",
        ["-B", "-m", "characterization.edgecal.reader", file],
        { encoding: "utf8" },
      ),
    );
    assert.equal(py.physical, false);
    const expected =
      py.period_fs
        .map((v) =>
          (v / 1000).toLocaleString("en-US", { maximumFractionDigits: 3 }),
        )
        .join(" – ") + " ps";
    assert.equal(saved, expected);
    await loc("#reset").click();
    assert.equal(await show("#current"), initial);
    await loc("[data-side='0']").click();
    assert.match(await show("#current"), /1,559\.5/);
    await loc("#input").selectOption("draw0");
    await loc("#setting").selectOption("base");
    await loc("#layout").selectOption("exchange4");
    await loc("#command").selectOption("a");
    await loc("#channel").selectOption("clk");
    assert.match(await show("#meets"), /outside/);
    assert.match(await show("#aggregate"), /16 of 24/);
    await photo("internal", true);
    await loc("[data-rate='32']").click();
    await loc("[data-rate='64']").click();
    assert.equal(
      await loc("[data-rate='64']").getAttribute("aria-pressed"),
      "true",
    );
    for (const width of widths) await inspect(width);
    await loc("#channel").selectOption("pad");
    await loc("#command").selectOption("b");
    for (const width of [320, 390, 740, 990, 1190, 1440]) await inspect(width);
    assert((await loc("#pickers select").count()) > 10);
    await loc("#pickers select").last().selectOption({ index: 1 });
    await inspect(768);
    await photo("tablet", true);
    await page.goto(
      address + "#layout=__proto__&channel=constructor&side=8&bins=10&rate=-1",
    );
    await page.waitForFunction(
      () => document.querySelector("#layout").value === "four",
    );
    assert.equal(await show("#current"), initial);
    assert.equal(await loc("button[aria-pressed=true]").count(), 2);
    assert.deepEqual(issues, []);
    console.log(
      "Clock calibration reader",
      experience,
      widths.length,
      "widths, 2 channels, all selectors, keyboard edit, reload, Python replay, malformed state and sample export",
    );
  } catch (error) {
    await photo("failure", true).catch(() => {});
    throw error;
  } finally {
    await browser.close();
  }
}
main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
