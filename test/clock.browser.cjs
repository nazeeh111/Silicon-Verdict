"use strict";
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const { mkdirSync, readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
async function main() {
  const live = process.argv.includes("--live");
  const home = live
    ? "https://nazeeh111.github.io/Silicon-Verdict/"
    : pathToFileURL(resolve("docs") + "/").href;
  const suffix = live ? "?rev=" + process.env.GITHUB_SHA : "";
  const url = home + "clock/index.html" + suffix;
  const shots = resolve("build/ui");
  mkdirSync(shots, { recursive: true });
  const b = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
  });
  const context = await b.newContext({ acceptDownloads: true });
  const page = await context.newPage();
  page.setDefaultTimeout(12000);
  const faults = [];
  page.on("pageerror", (err) => faults.push(String(err)));
  page.on("response", (r) => {
    if (r.status() >= 400) faults.push(r.url());
  });
  try {
    if (live)
      for (const rel of [
        "clock/index.html",
        "clock/reader.js",
        "clock/measure.js",
        "clock/clock.css",
        "clock/clock.js",
        "mark.svg",
        "research.css",
      ]) {
        const response = await context.request.get(home + rel + suffix);
        assert.equal(response.status(), 200, rel);
        assert(
          (await response.body()).equals(readFileSync("docs/" + rel)),
          rel,
        );
      }
    const screen = async (name, width, save = true) => {
      await page.setViewportSize({ width, height: 965 });
      await page.waitForFunction(
        () =>
          Math.abs(
            document.querySelector("#wave svg").viewBox.baseVal.width -
              document.querySelector("#wave").clientWidth,
          ) < 1,
      );
      const bad = await page.evaluate(() => {
        const list = [];
        if (document.documentElement.scrollWidth > innerWidth)
          list.push("root");
        for (const el of document.querySelectorAll(
          "h1,h2,.measure,.policy,.lane,.edge,#period,.filters,footer,#rates button,.acquisition,.range-row,.separation",
        )) {
          if (el.scrollWidth > el.clientWidth + 1)
            list.push(el.tagName + ":" + el.innerText.slice(0, 30));
        }
        for (const el of document.querySelectorAll("svg text")) {
          const box = el.getBoundingClientRect(),
            area = el.closest("svg").getBoundingClientRect();
          if (
            box.x < area.x - 6 ||
            box.right > area.right + 6 ||
            box.top < area.top - 4 ||
            box.bottom > area.bottom + 3
          )
            list.push(el.textContent);
        }
        return list;
      });
      assert.deepEqual(bad, [], name);
      if (save)
        await page.screenshot({
          path: resolve(shots, "clock-" + name + ".png"),
          fullPage: true,
        });
    };
    await page.goto(url);
    await page.locator("#wave svg").waitFor();
    assert.equal(await page.locator("#spacing").innerText(), "1,532.077");
    assert.equal(await page.locator(".lane.good").count(), 3);
    assert.equal(await page.locator(".lane.partial").count(), 1);
    assert.match(await page.locator("#verdict").innerText(), /Outside/);
    assert.equal(await page.locator(".range-row").count(), 3);
    assert.match(
      await page.locator("#range-result").innerText(),
      /overlaps both/,
    );
    for (const n of [1376, 1024, 823, 768, 620, 412, 390, 375, 320])
      await screen("start-" + n, n, [1376, 390].includes(n));
    await page.setViewportSize({ width: 1170, height: 940 });
    await page.locator("#policy-a").click();
    assert.equal(await page.locator(".lane.good").count(), 2);
    await page.selectOption("#layout", "exchange4");
    assert.equal(await page.locator(".lane.good").count(), 3);
    await page.locator("#policy-c").click();
    assert.equal(await page.locator(".lane.good").count(), 2);
    assert.equal(await page.locator("#spacing").innerText(), "1,532.070");
    await page.selectOption("#channel", "pad");
    await page.locator("#rate-160").click();
    await page.locator("#phase").focus();
    await page.keyboard.press("End");
    assert.equal(await page.locator("#phase").inputValue(), "999");
    assert.match(await page.locator("#verdict").innerText(), /1,574/);
    assert.match(
      await page.locator("#range-result").innerText(),
      /closer than direct/,
    );
    assert.match(await page.locator("#range-condition").innerText(), /160 GSa/);
    const permalink = page.url();
    await screen("samples", 1150);
    await page.reload();
    await page.locator(".lane").first().waitFor();
    assert.equal(await page.locator("#rate").inputValue(), "160");
    assert.equal(await page.locator("#phase").inputValue(), "999");
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.locator("#download").click(),
    ]);
    const report = JSON.parse(readFileSync(await download.path(), "utf8"));
    assert.equal(report.scored_target_ps, 1574);
    assert.equal(report.selection.layout, "exchange4");
    assert.equal(report.selection.channel, "pad");
    assert.equal(report.selection.phase, 999);
    assert.equal(report.approved, false);
    assert.equal(report.device, false);
    assert.equal(report.lanes.length, 8);
    assert.equal(report.policy_comparison.channel, "modeled_terminal");
    assert.equal(report.policy_comparison.decisions.a.status, "better");
    assert.equal(report.policy_comparison.decisions.b.status, "overlap");
    await page.selectOption("#level", "d");
    await page.selectOption("#trial", "draw0");
    await page.selectOption("#setting", "base");
    assert.equal(await page.locator(".lane.good").count(), 8);
    assert.equal(await page.locator("#goal").innerText(), "Target byte 131");
    await screen("guard", 360);
    await page.goto(permalink);
    await page.waitForFunction(
      () => document.querySelector("#setting").value === "fine",
    );
    await page.locator("#clear").click();
    assert.equal(await page.locator("#spacing").innerText(), "1,532.077");
    await page.goto(
      url + "#layout=%3Csvg%20onload%3Dalert(1)%3E&phase=-5&rate=bad",
    );
    await page.waitForFunction(
      () => document.querySelector("#layout").value === "four",
    );
    assert.equal(await page.locator("#phase").inputValue(), "0");
    assert.equal(await page.locator("#rate").inputValue(), "16");
    assert.deepEqual(faults, []);
    console.log(
      "Clock viewer checked",
      live ? "on Pages" : "offline",
      "9 widths, lane changes, time markers, policy, guard, slider, reload, malformed state and export",
    );
  } catch (e) {
    await page
      .screenshot({ path: resolve(shots, "clock-failure.png"), fullPage: true })
      .catch(() => {});
    throw e;
  } finally {
    await b.close();
  }
}
main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
