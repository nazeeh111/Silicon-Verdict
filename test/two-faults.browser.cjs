"use strict";
// Test from a file with all network requests disabled, then against the public page.
const assert = require("node:assert/strict");
const { readFileSync, mkdirSync } = require("node:fs");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");
const widths = [
  320, 360, 390, 480, 580, 581, 740, 780, 781, 820, 985, 986, 1024, 1440,
];
const file = resolve("docs/two-faults/index.html");
const live = process.argv.includes("--live");
const repo = "fpga/stopped/sites/pairs/";
const facts = JSON.parse(readFileSync(repo + "transfer/outcomes.json")).results;
const db = JSON.parse(
  readFileSync(file, "utf8")
    .split('<script id="payload" type="application/json">')[1]
    .split("</script>")[0],
);
const api = require("../fpga/stopped/sites/pairs/view/core.js");

async function main() {
  const engine = await chromium.launch({
    executablePath: process.env.SV_CHROMIUM,
    headless: true,
  });
  try {
    const context = await engine.newContext({
      viewport: { width: 1440, height: 1024 },
      offline: !live,
      acceptDownloads: true,
    });
    const page = await context.newPage();
    const problems = [];
    const url = live
      ? "https://nazeeh111.github.io/Silicon-Verdict/two-faults/?build=" +
        process.env.GITHUB_SHA
      : pathToFileURL(file).href;
    page.on("pageerror", (e) => problems.push(e.message));
    page.on("request", (r) => {
      if (r.url() !== url && !r.url().startsWith("blob:"))
        problems.push(r.url().slice(0, 96));
    });
    page.on("requestfailed", (r) => problems.push(r.url().slice(0, 96)));
    const res = await page.goto(url);
    if (live) {
      assert.equal(res.status(), 200);
      assert.ok(
        (await res.body()).equals(readFileSync(file)),
        "public page disagrees with checkout",
      );
    }
    await page.waitForSelector("#app", { state: "visible", timeout: 20000 });
    const txt = (sel) => page.locator(sel).innerText();
    const click = (attr, value) =>
      page.click("[data-" + attr + '="' + value + '"]');
    const eq = async (sel, value) =>
      assert.equal(await txt(sel), String(value), sel);
    const download = async (sel) => {
      const [dl] = await Promise.all([
        page.waitForEvent("download"),
        page.click(sel),
      ]);
      return readFileSync(await dl.path(), "utf8");
    };
    const root = resolve("build/ui");
    mkdirSync(root, { recursive: true });
    async function fits(name, range = widths) {
      for (const width of range) {
        await page.setViewportSize({ width, height: width < 580 ? 890 : 1024 });
        const check = await page.evaluate(() => ({
          width: document.documentElement.scrollWidth,
          clipped: [
            ...document.querySelectorAll(
              "h1,h2,p,button,.meter,.bitline,.echo>div,.scopeTitle,#order,#symbols,.budgetResult div,#outcome,.lead,#arms,.compare>div,.switch,.tools,.actions,.ruler,.analysis,.scope,.receiver",
            ),
          ]
            .filter(
              (x) => x.clientWidth > 0 && x.scrollWidth > x.clientWidth + 2,
            )
            .map((x) => [
              x.id || x.className,
              x.textContent.slice(0, 45),
              x.clientWidth,
              x.scrollWidth,
            ]),
          selected: ["#images", ".tools", "#arms"].map(
            (id) =>
              document.querySelectorAll(id + ' button[aria-pressed="true"]')
                .length,
          ),
          one: [...document.querySelectorAll("#app > section")]
            .filter((s) => !s.hidden)
            .map((s) => s.id),
        }));
        assert.equal(check.width, width, name + " scroll at " + width);
        assert.equal(
          check.clipped.length,
          0,
          name + " overflow " + width + " " + JSON.stringify(check.clipped),
        );
        assert.deepEqual(check.selected, [1, 1, 1]);
        assert.deepEqual(check.one, [name]);
        assert.doesNotMatch(
          await txt("main"),
          /NaN|undefined|\[object Object\]/,
        );
        if (!live && [390, 1440].includes(width) && range === widths)
          await page.screenshot({
            path: resolve(root, "shared-pairs-" + name + "-" + width + ".png"),
            fullPage: true,
          });
      }
    }
    assert.equal(await page.locator("#bits [role=row]").count(), 10);
    assert.equal(await page.locator("#bits [role=cell]").count(), 81);
    assert.equal(await page.locator("#left option").count(), 40);
    assert.equal(await page.locator("#order button").count(), 12);
    assert.equal(await page.locator("#symbols button").count(), 12);
    for (const mode of ["four", "exchange4"]) {
      await click("panel", "trace");
      await click("id", mode);
      await page.selectOption("#example", "both_miss");
      const original = mode === "four";
      const record = facts[mode].witnesses.both_miss;
      const [left, right] = record.sites;
      assert.equal(await page.inputValue("#left"), String(left));
      assert.equal(await page.inputValue("#right"), String(right));
      await eq("#full", "8 wrong");
      await eq("#echoA", record.a + " · Pass");
      await eq("#echoB", 255 - record.a + " · Pass");
      await eq("#gold span:last-child", record.correct);
      assert.deepEqual(
        await page
          .locator("#bits .bitline:nth-child(n+3) span:last-child")
          .allTextContents(),
        record.observed.slice(0, 8).map(String),
      );
      assert.match(await txt("#status"), /Both echoes pass/);
      await fits("trace", original ? widths : [320, 390, 986, 1440]);
      const r = JSON.parse(await download("#save"));
      assert.deepEqual(r.bytes, record.observed);
      assert.equal(r.mode, mode);
      assert.equal(r.address, record.input);
      assert.equal(r.missed, true);
      assert.equal(r.physical, false);
      assert.equal(r.decision, "HOLD");
      assert.equal(r.stream_sha256, facts[mode].samples);
      await page.click("#usePair");
      assert.equal(await page.inputValue("#start"), "1");
      await eq(
        "#sent",
        "Class " + api.readClass(db.designs[mode], r.active)[0],
      );
      await eq("#received", await txt("#sent"));
      await click("panel", "trace");
      await page.selectOption("#example", "direct_miss");
      assert.match(await txt("#echoB"), /Expected 254/);
      await page.selectOption("#example", "at_probe");
      assert.match(await txt("#status"), /cancel/);
      await eq("#full", "8 correct");
      for (const arm of ["first", "second"]) {
        await click("arm", arm);
        assert.match(await txt("#full"), /wrong/);
      }
      await click("arm", "healthy");
      await eq("#caseId", "Case 0");
      await eq("#full", "8 correct");
      await click("arm", "both");
      await eq("#full", "8 correct");
      const savedPair = await txt("#caseId");
      await page.selectOption("#example", "missed");
      await eq("#caseId", savedPair);
      assert.match(await txt("#full"), /wrong/);
      await page.selectOption("#left", "40");
      assert.equal(await page.inputValue("#right"), "41");
      await eq("#caseId", "Case 862");
      await page.fill("#a", "255");
      await page.fill("#q", "233");
      await eq("#gold span:last-child", (21 * 255 + 25 * 233) % 256);
      await page.fill("#a", "256");
      await page.locator("#a").press("Tab");
      assert.equal(await page.inputValue("#a"), "255");
      await page.locator("#aSlide").press("Home");
      await page.locator("#qSlide").press("End");
      await eq("#gold span:last-child", (25 * 255) % 256);
      await page.selectOption("#left", "1");
      await page.selectOption("#right", "2");
      await eq("#caseId", "Case 43");
      await click("panel", "budget");
      const key = original ? "detect" : "diagnose";
      await click("order", key);
      await click("n", 3);
      assert.match(
        await txt("#stopState"),
        original ? /is caught/ : /look healthy/,
      );
      await click("n", 5);
      await eq("#minimum", original ? 0 : 1);
      await page.click("#plus");
      await eq("#minimum", 1);
      await page.locator("#order button").nth(7).press("Space");
      await eq("#losses", 1);
      await click("n", 12);
      await eq("#minimum", 3);
      await eq("#bad", 1);
      await fits("budget", original ? widths : [320, 390, 781, 1440]);
      await page.fill("#steps", "68");
      await eq("#minimum", "17");
      await click("n", 32768);
      await eq("#minimum", "8,192");
      await eq("#losses", "8,191");
      await eq("#bad", "4,095");
      assert.equal(await page.locator("#plus").isDisabled(), true);
      assert.equal(
        await download("#schedule"),
        api.download(db.plans, key, 32768),
      );
      await page.fill("#steps", "32769");
      await page.locator("#steps").press("Tab");
      assert.equal(await page.inputValue("#steps"), "32768");
      await page.click("#twelve");
      await eq("#sent", "Class 0");
      await eq("#received", "Class 0");
      const rival = "Class " + (original ? 1 : 53);
      await eq("#rival", rival);
      await click("preset", 2);
      await eq("#received", rival);
      assert.match(await txt("#correction"), /wrong class/);
      await fits("recover", original ? widths : [320, 390, 781, 1440]);
      await click("preset", 3);
      await eq("#received", "Class 0");
      await click("preset", 4);
      await eq("#received", "Abstain");
      await click("preset", 0);
      const index = await page
        .locator("#symbols button")
        .evaluateAll((all) => all.findIndex((x) => x.classList.contains("ok")));
      const cell = page.locator("#symbols button").nth(index);
      for (const word of ["Rival", "Lost", "Original"]) {
        await cell.press("Space");
        assert.match(await cell.innerText(), new RegExp(word));
        assert.match(await txt("#symbolInfo"), /received/);
      }
      await click("preset", 1);
      await eq("#received", "Class 0");
    }
    await page.locator("summary").click();
    assert.match(await txt("#source"), /426 distinct/);
    assert.deepEqual(problems, []);
    console.log(
      "::notice title=Two-fault explorer::" +
        JSON.stringify({
          live,
          widths,
          images: 2,
          downloads: 4,
          unrequested: problems.length,
        }),
    );
  } finally {
    await engine.close();
  }
}
main().catch((e) => {
  console.error(e);
  console.log("::error::" + String(e).replaceAll("\n", " ").slice(0, 560));
  process.exitCode = 1;
});
