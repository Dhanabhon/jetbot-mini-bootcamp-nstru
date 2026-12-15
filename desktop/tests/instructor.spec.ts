import { test, expect } from "@playwright/test";
test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    Object.assign(window, {
      __TAURI_INTERNALS__: {
        invoke: async (cmd: string, args: any) => {
          if (cmd === "ssh_probe") return "SHA256:test";
          if (
            cmd === "ssh_login" &&
            args.team === "JETBOT-05" &&
            args.password === "fixture"
          )
            return 5;
          if (cmd === "ssh_read") {
            await new Promise((r) => setTimeout(r, 150));
            return [];
          }
          if (cmd === "ssh_write") {
            if (args.data) document.title = "input " + args.data;
            return;
          }
          if (cmd === "ssh_run") {
            if (args.cmd.includes("route_code.py")) return ["123456", 0];
            if (args.cmd.includes("torch.cuda")) return ["1.10\n0.11\nTrue", 0];
            if (args.cmd.includes("journalctl"))
              return ["Started\nerror camera\npassword=secret123", 0];
            return ["failed", 1];
          }
          if (cmd === "ssh_export") {
            document.title = args.text;
            return "Downloads/report.txt";
          }
          if (cmd === "ssh_close") {
            document.title = "closed";
            return;
          }
          throw Error(cmd);
        },
      },
    });
  });
});
test("no Studio service required, SSH login, checks, terminal, logs and disconnect", async ({
  page,
}) => {
  await page.goto("/");
  const click = (name: string) =>
    page.getByRole("button", { name, exact: true }).click();
  await click("เครื่องมือวิทยากร");
  await click("JETBOT-05");
  await click("ตรวจสอบกุญแจ SSH");
  await expect(page.getByText("SHA256:test")).toBeVisible();
  await expect(page.locator("input[type=password]")).toHaveCount(0);
  await click("เลขรถและลายนิ้วมือตรงกัน");
  await page.locator("input[type=password]").fill("fixture");
  await click("เข้าสู่ระบบ");
  await click("รหัสเส้นทาง");
  await expect(page.getByText(/123456/)).toBeVisible();
  await click("PyTorch / torchvision / CUDA");
  await expect(page.locator("pre")).toContainText("True");
  await click("บันทึกรายงาน");
  await expect(page).toHaveTitle(/True/);
  await click("ตรวจทั้งหมด");
  await expect(page.getByRole("button", { name: "ตรวจเพิ่ม" })).toHaveCount(14);
  await click("Terminal");
  await page.locator(".xterm-helper-textarea").focus();
  await page.keyboard.press("x");
  await expect(page).toHaveTitle("input x");
  await click("บันทึกบริการ");
  await expect(page.locator("pre")).toContainText("error camera");
  await expect(page.locator("pre")).not.toContainText("secret123");
  await click("พัก");
  await click("คำเตือน / Error");
  await click("บันทึก .txt");
  await expect(page).toHaveTitle(/error camera/);
  await expect(page).not.toHaveTitle(/Started|secret123/);
  await click("ตัดการเชื่อมต่อ");
  await expect(page).toHaveTitle("closed");
  expect(await page.evaluate(() => JSON.stringify(localStorage))).not.toContain(
    "fixture",
  );
});
test("changed key blocks login", async ({ page }) => {
  await page.addInitScript(() =>
    localStorage.setItem("studio.ssh.JETBOT-01", "different"),
  );
  await page.goto("/");
  await page.getByText("เครื่องมือวิทยากร", { exact: true }).click();
  await page.getByText("ตรวจสอบกุญแจ SSH", { exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("กุญแจเปลี่ยน");
  await expect(page.locator("input[type=password]")).toHaveCount(0);
});
