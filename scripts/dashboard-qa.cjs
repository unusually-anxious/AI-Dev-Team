const fs = require('fs');
const path = require('path');

process.env.PLAYWRIGHT_BROWSERS_PATH = process.env.PLAYWRIGHT_BROWSERS_PATH || path.resolve('.playwright-browsers');
const { chromium } = require('playwright');

const target = process.env.BASE_URL || 'http://127.0.0.1:8765/';
const artifactDir = path.resolve('workspace/browser-artifacts/dashboard');

async function main() {
  const errors = [];
  const browser = await chromium.launch({ headless: true });
  try {
    fs.mkdirSync(artifactDir, { recursive: true });
    for (const viewport of [{ width: 1440, height: 900, name: 'desktop-1440' }, { width: 390, height: 844, name: 'mobile-390' }]) {
      const page = await browser.newPage({ viewport: { width: viewport.width, height: viewport.height } });
      page.on('console', message => { if (message.type() === 'error') errors.push(`${viewport.name}: ${message.text()}`); });
      const response = await page.goto(target, { waitUntil: 'networkidle', timeout: 30000 });
      if (!response || response.status() >= 400) throw new Error(`Dashboard returned ${response ? response.status() : 'no response'}`);
      if ((await page.title()) !== 'AI Dev Team · Command Center') throw new Error('Unexpected dashboard title');
      await page.getByRole('heading', { name: 'Command center' }).waitFor();
      await page.getByRole('heading', { name: 'Agent mesh' }).waitFor();
      await page.getByText('Queue is clear').waitFor();
      await page.getByRole('heading', { name: 'Agent console' }).waitFor();
      await page.getByText('Model runtime', { exact: true }).waitFor();
      await page.screenshot({ path: path.join(artifactDir, `${viewport.name}.png`), fullPage: true });
      await page.close();
    }
    const apiBase = target.replace(/\/$/, '');
    const state = await fetch(`${apiBase}/api/state`);
    if (!state.ok) throw new Error(`State API returned ${state.status}`);
    const chat = await fetch(`${apiBase}/api/chat?session_id=chat-dashboard`);
    if (!chat.ok) throw new Error(`Chat API returned ${chat.status}`);
    const unauthorized = await fetch(`${apiBase}/api/tasks/TASK-0001/start`, { method: 'POST', body: '{}' });
    if (unauthorized.status !== 403) throw new Error(`Mutation guard returned ${unauthorized.status}`);
    const unauthorizedChat = await fetch(`${apiBase}/api/chat`, { method: 'POST', body: '{}' });
    if (unauthorizedChat.status !== 403) throw new Error(`Chat mutation guard returned ${unauthorizedChat.status}`);
    const unauthorizedModel = await fetch(`${apiBase}/api/model`, { method: 'POST', body: '{}' });
    if (unauthorizedModel.status !== 403) throw new Error(`Model mutation guard returned ${unauthorizedModel.status}`);
    if (errors.length) throw new Error(errors.join('; '));
    console.log(JSON.stringify({ target, status: 'passed', consoleErrors: errors, artifacts: ['desktop-1440.png', 'mobile-390.png'] }, null, 2));
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(`${error.name}: ${error.message}`);
  process.exitCode = 1;
});
