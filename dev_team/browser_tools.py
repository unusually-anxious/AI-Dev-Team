"""Read-only browser smoke checks using the project's Node Playwright install."""

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .security import bounded_text, workspace_path

ROOT = Path(__file__).resolve().parent.parent


def _validate_url(url: str) -> str | None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        return None
    return url


def browser_smoke_test(url: str, screenshot: str | None = None) -> dict[str, Any]:
    """Navigate, collect console errors, and optionally capture a workspace screenshot.

    This intentionally does not click, submit, authenticate, or mutate the target.
    """
    if _validate_url(url) is None:
        return {"status": "error", "summary": "Only credential-free http(s) URLs are allowed", "next_actions": [], "artifacts": []}
    if shutil.which("node") is None or not (ROOT / "node_modules" / "playwright").is_dir():
        return {"status": "warning", "summary": "Node Playwright is not installed", "next_actions": ["Run npm install and npx playwright install chromium"], "artifacts": []}

    screenshot_path = None
    if screenshot:
        screenshot_path = workspace_path(ROOT / "workspace", screenshot)
        screenshot_path.parent.mkdir(parents=True, exist_ok=True)

    script = r'''
const { chromium } = require('playwright');
(async () => {
  const url = process.argv[1];
  const screenshot = process.argv[2] || '';
  const errors = [];
  const browser = await chromium.launch({headless: true});
  try {
    const page = await browser.newPage();
    page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
    const response = await page.goto(url, {waitUntil: 'domcontentloaded', timeout: 30000});
    if (screenshot) await page.screenshot({path: screenshot, fullPage: true});
    console.log(JSON.stringify({statusCode: response ? response.status() : null, title: await page.title(), consoleErrors: errors}));
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error.name + ': ' + error.message); process.exit(2); });
'''
    environment = os.environ.copy()
    browsers = ROOT / ".playwright-browsers"
    if browsers.is_dir():
        environment["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers)
    try:
        result = subprocess.run(
            ["node", "-e", script, url, str(screenshot_path or "")],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=45,
            check=False,
            env=environment,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"status": "error", "summary": f"Browser smoke check failed: {type(exc).__name__}", "next_actions": [bounded_text(exc, limit=500)], "artifacts": []}
    if result.returncode != 0:
        return {"status": "error", "summary": "Browser smoke check failed", "next_actions": [bounded_text(result.stderr, limit=1000)], "artifacts": []}
    try:
        details = json.loads(result.stdout)
    except json.JSONDecodeError:
        return {"status": "error", "summary": "Browser returned invalid structured output", "next_actions": [], "artifacts": []}
    status = "success" if details.get("statusCode", 599) < 400 and not details.get("consoleErrors") else "warning"
    return {"status": status, "summary": f"Browser smoke check completed for {url}", "next_actions": [], "artifacts": [{"url": url, **details, "screenshot": str(screenshot_path) if screenshot_path else None}]}
