const fs = require('fs');
const path = require('path');

process.env.PLAYWRIGHT_BROWSERS_PATH = process.env.PLAYWRIGHT_BROWSERS_PATH || path.resolve('.playwright-browsers');
const { chromium } = require('playwright');

const target = process.env.BASE_URL || 'https://example.com';
const screenshot = path.resolve(process.env.BROWSER_SCREENSHOT || 'workspace/browser-artifacts/smoke.png');

async function main() {
  const errors = [];
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage();
    page.on('console', message => {
      if (message.type() === 'error') errors.push(message.text());
    });
    const response = await page.goto(target, { waitUntil: 'domcontentloaded', timeout: 30000 });
    fs.mkdirSync(path.dirname(screenshot), { recursive: true });
    await page.screenshot({ path: screenshot, fullPage: true });
    const report = {
      url: target,
      status: response ? response.status() : null,
      title: await page.title(),
      consoleErrors: errors,
      screenshot,
    };
    console.log(JSON.stringify(report, null, 2));
    if ((response && response.status() >= 400) || errors.length) process.exitCode = 1;
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(`${error.name}: ${error.message}`);
  process.exitCode = 1;
});
