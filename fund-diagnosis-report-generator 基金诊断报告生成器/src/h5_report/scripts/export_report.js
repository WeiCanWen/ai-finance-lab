const path = require("node:path");

async function main() {
  const url = process.argv[2];
  const output = process.argv[3];
  if (!url || !output) {
    console.error("Usage: node export_report.js <url> <output.png>");
    process.exit(2);
  }

  const { chromium } = loadPlaywright();
  let browser;
  try {
    browser = await chromium.launch({ headless: true });
  } catch (error) {
    browser = await chromium.launch({ headless: true, channel: "msedge" });
  }
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  await page.goto(url, { waitUntil: "networkidle" });
  await page.waitForFunction(() => window.__REPORT_READY === true, null, { timeout: 30000 });
  await page.locator("#poster").screenshot({ path: path.resolve(output) });
  await browser.close();
  console.log(output);
}

function loadPlaywright() {
  try {
    return require("playwright");
  } catch (error) {
    return require("C:/Users/aaa/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright");
  }
}

main().catch((error) => {
  console.error(error && error.stack ? error.stack : String(error));
  process.exit(1);
});
