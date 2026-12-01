const path = require('node:path');

module.exports = {
  testDir: __dirname,
  testMatch: 'portal.spec.cjs',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: 0,
  reporter: 'list',
  outputDir: path.resolve(__dirname, '../../test-results/portal'),
  use: {
    baseURL: 'http://127.0.0.1:8765',
    channel: 'chrome',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  webServer: {
    command: 'uv run uvicorn testexplain.api:app --host 127.0.0.1 --port 8765',
    cwd: path.resolve(__dirname, '../..'),
    url: 'http://127.0.0.1:8765',
    reuseExistingServer: false,
    timeout: 30000,
  },
};
