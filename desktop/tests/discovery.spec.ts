import { test, expect } from "@playwright/test";
test("select, inspect and launch the matching robot", async ({ page }) => {
  await page.addInitScript(() => {
    Object.assign(window, {
      __TAURI_INTERNALS__: {
        invoke: async (cmd: string, args: Record<string, unknown>) => {
          if (cmd === "scan") return ["JETBOT-01", "JETBOT-02"];
          if (cmd === "inspect" && args.expected === "JETBOT-02")
            return { deviceId: "robot-id", ssid: "JETBOT-02" };
          if (
            cmd === "launch" &&
            args.id === "robot-id" &&
            args.expected === "JETBOT-02"
          ) {
            document.title = "launched";
            return;
          }
          throw Error("Unexpected selection");
        },
      },
    });
  });
  await page.goto("/");
  await page.getByText("ค้นหา JetBot").click();
  await page.getByText("JETBOT-02", { exact: true }).click();
  await page.getByText("ตรวจการเชื่อมต่อ", { exact: true }).click();
  await page.getByText("เปิดจอผู้ชม").click();
  await expect(page).toHaveTitle("launched");
});
test("do not connect a remembered team to another device", async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem(
      "studio.team",
      JSON.stringify({
        ssid: "JETBOT-03",
        deviceId: "saved",
        nickname: "Sky",
        auto: true,
      }),
    );
    Object.assign(window, {
      __TAURI_INTERNALS__: {
        invoke: async () => ({ deviceId: "foreign", ssid: "JETBOT-03" }),
      },
    });
  });
  await page.goto("/");
  await expect(page.getByRole("status")).toContainText("รถไม่ตรง");
  await expect(page.getByText("เปิดหน้าควบคุม")).toHaveCount(0);
});
