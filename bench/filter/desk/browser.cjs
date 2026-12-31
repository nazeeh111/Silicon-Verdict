"use strict";
// Exercise the distributable page and native file downloads in the existing release suite.
const assert = require("node:assert/strict");
const { readFileSync, mkdirSync, writeFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const { execFileSync } = require("node:child_process");
const { chromium } = require("playwright");

async function check() {
  const live = process.argv.includes("--live");
  const file = resolve("docs/race/index.html");
  const uri = live
    ? "https://nazeeh111.github.io/Silicon-Verdict/race/index.html?rev=" +
      process.env.GITHUB_SHA
    : pathToFileURL(file).href;
  const output = resolve("build/ui/race-" + (live ? "live" : "local"));
  mkdirSync(output, { recursive: true });
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.SV_CHROMIUM,
  });
  try {
    const context = await browser.newContext({
      offline: !live,
      viewport: { width: 1390, height: 966 },
      acceptDownloads: true,
    });
    const page = await context.newPage();
    page.setDefaultTimeout(8000);
    const errors = [],
      requests = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("request", (r) => {
      if (r.url() !== uri && !r.url().startsWith("blob:"))
        requests.push(r.url());
    });
    async function open() {
      const response = await page.goto(uri);
      if (live) {
        assert.equal(response.status(), 200);
        assert(
          readFileSync(file).equals(await response.body()),
          "published bytes differ",
        );
      }
      assert.deepEqual(errors, []);
    }
    const click = (q) => page.locator(q).click();
    const get = (q) => page.locator(q).innerText();
    async function snap(name) {
      await page.screenshot({
        path: resolve(output, name + ".png"),
        fullPage: true,
      });
      // Small review copies of public fixtures only. No imported table or proof.
      if (
        live &&
        process.env.GITHUB_ACTIONS === "true" &&
        ["selection", "phone", "paired"].includes(name)
      ) {
        const raw = await page.screenshot({
          type: "jpeg",
          quality: 74,
          fullPage: true,
        });
        const text = raw.toString("base64");
        console.log("::group::Timing preview " + name);
        for (let i = 0; i < text.length; i += 6000)
          console.log("PUBLIC_TIMING_PAGE", name, i, text.slice(i, i + 6000));
        console.log("::endgroup::");
      }
    }
    const visible = async (q) =>
      assert.equal(await page.locator(q).isVisible(), true, q);
    const title = async (name) => assert.equal(await get("h1"), name);
    async function fit(width) {
      await page.setViewportSize({ width, height: 938 });
      const failed = await page.evaluate(() => {
        const tasks = [
          "body",
          "#main",
          ".focus",
          ".picker",
          ".plot",
          "#chart",
          "#controls",
          "#audit",
          ".measure",
          ".tools",
          ".unit",
          "#source",
          "#status",
        ];
        const issues = [];
        for (const name of tasks) {
          const el = document.querySelector(name);
          const r = el.getBoundingClientRect();
          if (
            r.left < -1 ||
            r.right > window.innerWidth + 1 ||
            el.scrollWidth > el.clientWidth + 1
          )
            issues.push([
              name,
              r.left,
              r.right,
              el.clientWidth,
              el.scrollWidth,
            ]);
        }
        return issues;
      });
      if (failed.length) await snap("width-" + width);
      assert.deepEqual(
        failed,
        [],
        "Width " + width + " " + JSON.stringify(failed),
      );
    }
    async function download(btn, name) {
      const [d] = await Promise.all([
        page.waitForEvent("download"),
        click(btn),
      ]);
      const path = resolve(output, name);
      await d.saveAs(path);
      return path;
    }
    async function receipt(name, outcome) {
      await click("#export");
      const packet = await download("#packet", name + ".zip");
      const loc = resolve(output, name);
      execFileSync("python3", ["-IB", "-m", "zipfile", "-e", packet, loc]);
      const msg = execFileSync("python3", ["-IB", "check.py"], {
        cwd: loc,
        encoding: "utf8",
      });
      assert.match(msg, /VERIFIED/);
      assert.match(msg, outcome);
      console.log(name, msg.split("\n")[1]);
      return packet;
    }
    const sizes = [
      320, 343, 375, 390, 412, 546, 639, 660, 661, 721, 768, 820, 840, 841, 900,
      1024, 1080, 1280, 1440,
    ];
    await open();
    await title("Choose Butterfly");
    assert.match(await get("#seen"), /6 of 12/);
    assert.match(await get("#story"), /356 ps/);
    await snap("selection");
    await page.setViewportSize({ width: 390, height: 844 });
    await snap("phone");
    for (const size of sizes) await fit(size);
    await receipt("select", /Choose Butterfly/);
    await click("#undo");
    await title("Keep testing");
    assert.match(await get("#seen"), /5 of 12/);
    await click("#step");
    await title("Choose Butterfly");
    await click("#matrix button[data-key='s17'][data-name='Fold']");
    await title("Keep testing");
    await click("#undo");
    await title("Choose Butterfly");
    await click("#stress");
    await title("Keep testing");
    await snap("stress");
    await receipt("weak", /ABSTAIN/);
    for (let j = 0; j < 6 && (await get("h1")) === "Keep testing"; j++)
      await click("#step");
    await title("Choose Butterfly");
    await click("#reset");
    await click("#step");
    assert.match(await get("#seen"), /12 of 12/);
    await click("#undo");
    assert.match(await get("#seen"), /6 of 12/);
    await click("#rewind");
    for (let j = 0; j < 6; j++) {
      await title("Keep testing");
      await click("#step");
    }
    await title("Choose Butterfly");
    for (const id of ["03-27", "05-15", "05-23", "07-09", "11-25", "23-25"]) {
      await page.selectOption("#example", id);
      assert.match(await get("h1"), /^Choose /);
    }
    await click("[data-mode=device]");
    await title("Choose D8");
    assert.equal(await page.isVisible("#feedback"), false);
    await snap("paired");
    await click("#dependency");
    await visible("#calibration");
    for (const size of [320, 390, 768, 841, 1280]) await fit(size);
    await receipt("linked", /Choose D8/);
    await click("[data-split=yes]");
    await title("Abstain");
    await snap("independent");
    await receipt("unlinked", /ABSTAIN/);
    await page.fill("#common", "100");
    await visible("#bad");
    assert(await page.isDisabled("#export"));
    await page.fill("#common", "0");
    await title("Choose D8");
    await page.selectOption("#example", "77");
    await title("Choose D8");
    await click("#import");
    await page.fill(
      "#paste",
      "design,job,effort,period\nD,A,1,1\nD,a,2,100\nE,z,1,5\n",
    );
    await click("#tableForm [type=submit]");
    await visible("#parseError");
    await click("#exampleJob");
    await click("#tableForm [type=submit]");
    await title("Keep testing");
    assert.match(await get("#numbers"), /3 units/);
    await page.fill("#limit", "2.0099");
    assert.match(await get("#numbers"), /12 units/);
    await page.fill("#limit", "2.01");
    await click("#step");
    await page.fill("#reading", "0");
    await click("#jobForm [type=submit]");
    await visible("#jobError");
    await page.fill("#reading", "10202");
    await click("#jobForm [type=submit]");
    await title("Choose Direct");
    await receipt("custom", /Choose Direct/);
    await click("#undo");
    await title("Keep testing");
    await click("#import");
    await page.setInputFiles(
      "#file",
      resolve("bench/filter/guard/matched.csv"),
    );
    await page.waitForFunction(() =>
      document.getElementById("paste").value.includes("B,z,3,101"),
    );
    await click("#tableForm [type=submit]");
    await page.fill("#limit", "0");
    await page.fill("#common", "5");
    await title("Abstain");
    await click("[data-split=no]");
    await title("Choose A");
    await click("#help");
    await visible("#learn");
    await page.keyboard.press("Escape");
    await click("#import");
    await page.fill(
      "#paste",
      "design,job,effort,period\nWorst,A,1," +
        "9".repeat(120) +
        "\nBest,A,1,1/" +
        "9".repeat(80) +
        "\n",
    );
    await click("#tableForm [type=submit]");
    await title("Choose Best");
    await click("#import");
    const secret = "SyntheticExampleT86";
    const code =
      "design,job,effort,period\n" + secret + ",one,1,1/3\nOther,case,1,1/2\n";
    await page.fill("#paste", code);
    await click("#tableForm [type=submit]");
    await title("Choose " + secret);
    await fit(320);
    const fresh = await download("#offline", "portable.html");
    assert(
      !readFileSync(fresh, "utf8").includes(secret),
      "local data leaked into exported application",
    );
    const tab = await context.newPage();
    await tab.goto(pathToFileURL(fresh).href);
    assert.equal(await tab.locator("h1").innerText(), "Choose Butterfly");
    await tab.close();
    await click("#export");
    await page.keyboard.press("Escape");
    assert.deepEqual(errors, []);
    assert.deepEqual(requests, []);
    writeFileSync(
      resolve(output, "status.json"),
      JSON.stringify(
        {
          live,
          widths: sizes,
          packets: 5,
          unexpectedRequests: requests,
          errors,
        },
        null,
        2,
      ) + "\n",
    );
    console.log(
      "All route decisions, scale changes, five independent packet checks, file round trips and responsive bounds passed.",
      live ? "published route" : "offline",
    );
  } finally {
    await browser.close();
  }
}
check().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
