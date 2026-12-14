import { expect, test } from "@playwright/test";

import config from "../src-tauri/tauri.conf.json" with { type: "json" };

test("desktop version remains visible at minimum window size", async ({ page }) => {
  await page.goto("/");
  for (const width of [1040, 740, 390]) {
    await page.setViewportSize({ width, height: 710 });
    await expect(page.locator("header small")).toHaveText("v" + config.version);
    await expect(page.locator("header small")).toBeInViewport({ ratio: 1 });
    await expect(page.getByLabel("ปิด", { exact: true })).toBeInViewport();
  }
});

test("fullscreen toggle preserves an unfinished score and exit confirmation", async ({ page }) => {
  await page.addInitScript(() => {
    let fullscreen = true;
    Object.assign(window, {
      __TAURI_INTERNALS__: {
        metadata: { currentWindow: { label: "main" } },
        invoke: async (name: string, args: { label: string; value: boolean }) => {
          if (args?.label !== "main") return;
          if (name === "plugin:window|is_fullscreen") return fullscreen;
          if (name === "plugin:window|set_fullscreen") {
            fullscreen = args.value;
            document.documentElement.dataset.fullscreen = String(fullscreen);
          }
        },
      },
    });
  });
  await page.goto("/");
  await page.getByText("บันทึกคะแนน 8 ทีม").click();
  const time = page.getByLabel(/เวลาบน OLED/);
  await time.fill("37.5");
  const toggle = page.getByLabel("สลับโหมดเต็มจอ");
  for (const value of ["false", "true"]) {
    await toggle.click();
    await expect(page.locator("html")).toHaveAttribute("data-fullscreen", value);
    await expect(time).toHaveValue("37.5");
  }
  await page.getByLabel("ปิด", { exact: true }).click();
  await page.getByRole("button", { name: "ยกเลิก" }).click();
  await expect(time).toHaveValue("37.5");
});
