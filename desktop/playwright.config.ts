import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./tests",
  use: {
    channel: "chrome",
    baseURL: "http://127.0.0.1:1420",
    viewport: { width: 1040, height: 710 },
  },
  webServer: [
    {
      command: `python -c "import runpy;runpy.run_path('desktop/tests/paired_robot.py')"`,
      cwd: "..",
      url: "http://127.0.0.1:18081/api/v1/info",
    },
    {
      command: "npm run dev",
      url: "http://127.0.0.1:1420",
      reuseExistingServer: true,
    },
    {
      command: "python ../studio_demo.py --port 18082",
      url: "http://127.0.0.1:18082/api/v1/info",
    },
  ],
});
