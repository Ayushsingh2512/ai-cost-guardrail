import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

test.use({
  baseURL: process.env.AUTH_TEST_URL ?? "http://127.0.0.1:5276",
  launchOptions: { channel: process.env.EDGE ? "msedge" : undefined },
  viewport: { width: 1440, height: 900 },
});

test("validation waits for blur and password visibility is keyboard accessible", async ({
  page,
}) => {
  await page.goto("/app/login");
  const email = page.getByLabel("Email", { exact: true });
  await email.fill("invalid");
  await expect(page.getByRole("alert")).toHaveCount(0);
  await email.press("Tab");
  await expect(page.getByText("Enter a valid email address.")).toBeVisible();
  const password = page.getByLabel("Password", { exact: true });
  await password.fill("short");
  await password.press("Tab");
  await page.getByRole("button", { name: "Show password" }).press("Space");
  await expect(password).toHaveAttribute("type", "text");
  await page.getByRole("button", { name: "Hide password" }).press("Enter");
  await expect(password).toHaveAttribute("type", "password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Use at least 12 characters.")).toBeVisible();
  await expect(email).toBeFocused();
});
test("signup checks only the minimum length", async ({ page }) => {
  await page.goto("/app/signup");
  const pw = page.getByLabel("Password", { exact: true });
  await pw.fill("a".repeat(11));
  await expect(page.locator("#password-hint")).toHaveAttribute(
    "data-met",
    "false",
  );
  await pw.press("a");
  await expect(page.locator("#password-hint")).toHaveAttribute(
    "data-met",
    "true",
  );
});
for (const reason of [
  "no WebGL",
  "failed import",
  "reduced motion",
  "software WebGL",
]) {
  test("submission survives " + reason, async ({ page }) => {
    let requested = false;
    if (reason === "no WebGL")
      await page.addInitScript(() => {
        HTMLCanvasElement.prototype.getContext = () => null;
      });
    if (reason === "reduced motion")
      await page.emulateMedia({ reducedMotion: "reduce" });
    if (reason === "failed import" || reason === "software WebGL") {
      await page.addInitScript((software) => {
        Object.defineProperty(navigator, "hardwareConcurrency", { value: 8 });
        Object.defineProperty(navigator, "deviceMemory", { value: 8 });
        Object.defineProperty(HTMLCanvasElement.prototype, "getContext", {
          value: () => ({
            getExtension: () => null,
            getParameter: () => (software ? "ANGLE (SwiftShader)" : "GPU"),
          }),
        });
      }, reason === "software WebGL");
    }
    await page.route("**/auth-scene*", (route) => {
      requested = true;
      return route.abort();
    });
    await page.route("**/api/auth/login", (route) =>
      route.fulfill({
        status: 429,
        json: { detail: "Try again in 15 minutes" },
      }),
    );
    await page.goto("/app/login");
    await page.getByLabel("Email", { exact: true }).focus();
    await page.waitForTimeout(1200);
    expect(requested).toBe(reason === "failed import");
    await expect(page.locator(".still")).toBeVisible();
    await page.getByLabel("Email", { exact: true }).fill("tester@example.com");
    await page
      .getByLabel("Password", { exact: true })
      .fill(crypto.randomUUID());
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page.getByRole("alert")).toContainText("15 minutes");
  });
}
test("offline retry uses the same form and successful redirect", async ({
  page,
}) => {
  let attempts = 0;
  await page.route("**/api/auth/login", (route) =>
    ++attempts === 1
      ? route.abort()
      : route.fulfill({ json: { tenant_id: 1 } }),
  );
  await page.route(/\/app\/$/, (route) => route.fulfill({ body: "Signed in" }));
  await page.goto("/app/login");
  await page.getByLabel("Email", { exact: true }).fill("test@example.com");
  await page.getByLabel("Password", { exact: true }).fill(crypto.randomUUID());
  await page.keyboard.press("Enter");
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page).toHaveURL(/\/app\/$/);
  expect(attempts).toBe(2);
});
for (const mode of ["login", "signup", "forgot", "reset", "verify"]) {
  test(mode + " passes axe in both themes", async ({ page }) => {
    for (const theme of ["dark", "light"]) {
      await page.goto("/app/" + mode);
      if (theme === "light")
        await page.getByRole("button", { name: "Light theme" }).click();
      const result = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
        .analyze();
      expect(
        result.violations.map((v) => [v.id, v.nodes.map((n) => n.target)]),
      ).toEqual([]);
    }
  });
}

test("verification code supports paste, error feedback, cooldown and resend", async ({
  page,
}) => {
  let attempts = 0;
  await page.route("**/api/auth/config", (route) =>
    route.fulfill({
      json: {
        providers: [],
        captcha: "",
        cooldown: 60,
        signup: true,
        pending: "verify",
      },
    }),
  );
  await page.route("**/api/auth/verify", (route) => {
    attempts++;
    return route.fulfill({
      status: 400,
      json: { detail: "Incorrect code. Try again." },
    });
  });
  await page.route("**/api/auth/resend", (route) =>
    route.fulfill({ json: { message: "Check your email." } }),
  );
  await page.goto("/app/verify");
  const field = page.getByLabel("Verification code", { exact: true });
  await field.focus();
  await page.keyboard.insertText(
    String(Math.floor(Math.random() * 900000) + 100000),
  );
  await expect(page.getByRole("alert")).toContainText("Incorrect code");
  expect(attempts).toBe(1);
  await expect(field).toHaveValue("");
  await page.getByRole("button", { name: "Resend code", exact: true }).click();
  await expect(
    page.getByRole("button", { name: /Resend code in/ }),
  ).toBeDisabled();
  await page.reload();
  await expect(
    page.getByRole("button", { name: /Resend code in/ }),
  ).toBeDisabled();
});
