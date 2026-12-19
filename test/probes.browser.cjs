"use strict";
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const { pathToFileURL } = require("node:url");
const { mkdirSync, readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const live = process.argv.includes("--live");
const site = live
  ? "https://nazeeh111.github.io/Silicon-Verdict/probes/"
  : pathToFileURL(resolve("docs/probes") + "/").href;
const rev = live ? "?rev=" + process.env.GITHUB_SHA : "";
const folder = resolve("build/ui");
const label = "probes-" + (live ? "public-" : "offline-");
const sizes = [
  320, 359, 375, 390, 420, 440, 534, 625, 626, 738, 768, 895, 896, 960, 1024,
  1050, 1051, 1180, 1320, 1440,
];
async function check() {
  mkdirSync(folder, { recursive: true });
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
  });
  const context = await browser.newContext({ acceptDownloads: true });
  const page = await context.newPage();
  page.setDefaultTimeout(9000);
  const trouble = [];
  page.on("pageerror", (e) => trouble.push(e.message));
  page.on("response", (r) => {
    if (r.status() >= 400) trouble.push(r.status() + " " + r.url());
  });
  const el = (s) => page.locator(s);
  const content = (id) => el("#" + id).textContent();
  const select = (name, value) => el("#" + name).selectOption(value);
  const open = async (hash = "") => {
    await page.goto(site + "index.html" + rev + hash);
    await el("#lab").waitFor({ state: "visible" });
  };
  const shot = (what) =>
    page.screenshot({
      fullPage: true,
      path: resolve(folder, label + what + ".png"),
    });
  async function inspect(width) {
    await page.setViewportSize({ width, height: 945 });
    await page.evaluate(
      () =>
        new Promise((r) =>
          requestAnimationFrame(() => requestAnimationFrame(r)),
        ),
    );
    const over = await page.evaluate(() => {
      const errors = [];
      if (document.documentElement.scrollWidth > innerWidth + 1)
        errors.push("document");
      for (const node of document.querySelectorAll(
        ".mast,.brand,.intro,nav,main,.filters,label,select,button,.plot,.workbench,.matrix,.line,.line>span,.reader,.under,.actions,.lower,table,.trace,.trace>span,.delays,.gtitle,.winner,.cost,.track,.stat,.legend,.tablearea,footer,.refs,p",
      )) {
        const rect = node.getBoundingClientRect();
        if (!rect.width || !rect.height) continue;
        if (node.scrollWidth > node.clientWidth + 1 && node.clientWidth)
          errors.push([
            node.id ||
              node.className ||
              node.localName + " " + node.textContent.slice(0, 28),
            node.scrollWidth - node.clientWidth,
          ]);
      }
      const labels = [...document.querySelectorAll(".axis span")].filter(
        (s) => getComputedStyle(s).visibility === "visible",
      );
      for (let j = 1; j < labels.length; j++)
        if (
          labels[j].getBoundingClientRect().left -
            labels[j - 1].getBoundingClientRect().left <
          30
        )
          errors.push("crowded axis");
      return errors;
    });
    assert.deepEqual(
      over,
      [],
      width + " px " + JSON.stringify(over.slice(0, 7)),
    );
  }
  async function download() {
    const waiting = page.waitForEvent("download");
    await el("#save").click();
    const item = await waiting;
    const payload = JSON.parse(readFileSync(await item.path(), "utf8"));
    assert(
      payload.physical === false &&
        payload.approved === false &&
        payload.training === false,
    );
    assert.equal(payload.link, await el("#share").getAttribute("href"));
    assert.equal(payload.evidence, "ngspice");
    return payload;
  }
  try {
    if (live)
      for (const file of [
        "data.js",
        "index.html",
        "view.css",
        "compute.js",
        "display.js",
      ]) {
        const response = await context.request.get(site + file + rev);
        assert.equal(response.status(), 200, file);
        assert(
          (await response.body()).equals(readFileSync("docs/probes/" + file)),
          file,
        );
      }
    await open();
    assert.equal(await content("verdict"), "Correct bit, wrong byte");
    assert.equal(await el(".line.data").count(), 8);
    assert.match(await content("details"), /Stored17/);
    await inspect(1440);
    await shot("bytes");
    await el('[data-lane="13"]').focus();
    await page.keyboard.press("Enter");
    assert.equal(await content("verdict"), "Byte withheld");
    assert.equal(await el(".digit.unknown").count(), 1);
    assert.equal(await el(":focus").getAttribute("data-lane"), "13");
    await select("rule", "fitted");
    const saved = await download();
    assert.equal(saved.case.selected.bits, "0?011001");
    assert.equal(saved.case.selected.byte, null);
    assert.equal(saved.case.selected.bit, false);
    assert.equal(saved.case.rule, "fitted");
    await el("#sources summary").click();
    await inspect(390);
    await shot("phone");
    for (const width of sizes) await inspect(width);
    await select("layout", "four");
    await select("trial", "guard");
    assert.equal(await content("verdict"), "Correct byte");
    await select("probe", "w50816-7");
    assert.match(await content("tag"), /BIT 7/);
    await select("trial", "sham");
    assert.match(await content("guide"), /198/);
    await inspect(768);
    await shot("control");
    await el("#sources summary").click();
    await el("#pathLink").click();
    await el("#pathFilters").waitFor({ state: "visible" });
    assert.match(await content("loss"), /220\.354–229\.105 ps/);
    await inspect(1320);
    await shot("paths");
    await select("policy", "setup_period_fs");
    assert.match(await content("verdict"), /Too close/);
    await select("card", "global");
    await select("draw", "23");
    assert.equal(await el("#draw option").count(), 24);
    await select("arm", "c");
    await select("policy", "propagation_fs");
    assert.equal(await content("verdict"), "No excess delay");
    await select("card", "local");
    await select("policy", "pair_only");
    assert.equal(await el("#draw").inputValue(), "23");
    const data = await download();
    assert.equal(data.case.index, 23);
    assert.equal(data.case.both[1].pick, "binary");
    await inspect(768);
    await shot("intervals");
    await inspect(375);
    await shot("narrow");
    for (const width of sizes) await inspect(width);
    await open(saved.link);
    await el("#inputs").waitFor({ state: "visible" });
    assert.equal(await content("verdict"), "Byte withheld");
    await open(data.link);
    await el("#pathFilters").waitFor({ state: "visible" });
    assert.deepEqual((await download()).case, data.case);
    await open("#path?arm=Z&card=__proto__&draw=-8&policy=constructor");
    assert.deepEqual((await download()).case, data.case);
    assert.deepEqual(trouble, []);
    console.log(
      "::notice title=Two simulation studies::" +
        label +
        sizes.length +
        " widths, 3 downloads, keyboard, uncertainty, two deep links and invalid selections",
    );
  } catch (error) {
    await shot("failure").catch(() => {});
    throw error;
  } finally {
    await browser.close();
  }
}
check().catch((error) => {
  console.error(
    "::error title=Probe viewer::" +
      String(error.stack || error)
        .slice(0, 700)
        .replaceAll("%", "%25")
        .replaceAll("\n", "%0A")
        .replaceAll("\r", "%0D"),
  );
  process.exitCode = 1;
});
