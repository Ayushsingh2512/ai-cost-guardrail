import { test, expect } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { createHmac, randomUUID } from "node:crypto";
import AxeBuilder from "@axe-core/playwright";

const origin = process.env.AUTH_TEST_URL ?? "http://localhost:8080";
const compose = (...args: string[]) =>
  execFileSync("docker", ["compose", ...args], {
    cwd: "..",
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
  });
test.use({
  baseURL: origin,
  launchOptions: { channel: process.env.EDGE ? "msedge" : undefined },
});
test("first request, isolation, limits and billing replay", async ({
  page,
}) => {
  test.setTimeout(300000);
  page.setDefaultTimeout(40000);
  // Only report fixed route names and timings, never bodies, cookies or query strings.
  page.on("request", (request) => {
    const path = new URL(request.url()).pathname;
    if (
      request.method() !== "POST" ||
      !["/api/auth/signup", "/api/auth/forgot"].includes(path)
    )
      return;
    const start = Date.now();
    console.log(`POST ${path} started`);
    void request.response().then((response) => {
      console.log(
        `POST ${path} ${response?.status() ?? "failed"} after ${Date.now() - start} ms`,
      );
    });
  });
  const secret = process.env.STRIPE_WEBHOOK;
  if (
    !secret ||
    !process.env.COMPOSE_PROJECT_NAME?.match(/^guardrail-(hosted-qa|qa-ci)$/)
  )
    throw Error("Use an isolated guardrail-qa- Compose project");
  const email = randomUUID() + "@example.com",
    password = randomUUID();
  const audit = async () => {
    const result = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
      .analyze();
    expect
      .soft(result.violations.map((v) => [v.id, v.nodes.map((n) => n.target)]))
      .toEqual([]);
  };
  await page.goto("/");
  await page.getByText("Start free", { exact: true }).first().click();
  await audit();
  await page.getByLabel("Email").focus();
  await page.keyboard.type(email);
  await page.keyboard.press("Tab");
  await page.keyboard.type(password);
  await page.keyboard.press("Enter");
  async function enterCode(action: string) {
    await page
      .getByText(/Check your email/)
      .first()
      .waitFor();
    let code = "";
    await expect
      .poll(
        () => {
          const logs = compose("logs", "--no-color", "--tail", "100", "api");
          const marker = action + ": ";
          const line = logs
            .split("\n")
            .filter((line) => line.includes(marker))
            .at(-1);
          code =
            line
              ?.split(marker)
              .at(-1)
              ?.match(/^\d{6}/)?.[0] ?? "";
          return Boolean(code);
        },
        { timeout: 30000 },
      )
      .toBe(true);
    await page.getByLabel("Verification code", { exact: true }).focus();
    await page.keyboard.insertText(code);
  }
  await page.waitForURL("**/app/verify");
  await page.reload();
  await expect(
    page.getByRole("button", { name: /Resend code in/ }),
  ).toBeDisabled();
  await enterCode("verify your account");
  await page.getByLabel("Gemini API key").fill(randomUUID());
  await page.getByRole("button", { name: "Save provider key" }).click();
  await page.getByRole("button", { name: "Create API key" }).click();
  await page.getByRole("button", { name: "Send test request" }).click();
  await page.getByText(/Completed ·/).waitFor();
  await page.getByText("View usage ledger").click();
  await page
    .locator("tbody")
    .getByText("Completed", { exact: true })
    .first()
    .waitFor();
  await audit();
  const me = await (await page.request.get("/api/me")).json();
  const t = Number(me.tenant_id);
  expect(t).toBeGreaterThan(0);
  const customer = "cus_" + randomUUID();
  compose(
    "exec",
    "-T",
    "postgres",
    "psql",
    "-U",
    "postgres",
    "-d",
    "guardrail",
    "-v",
    "ON_ERROR_STOP=1",
    "-c",
    "UPDATE controls SET requests=100,customer='" +
      customer +
      "' WHERE tenant_id=" +
      t,
  );
  const chat = () =>
    page.request.post("/api/v1/chat", {
      headers: { Origin: origin, "X-Guardrail": "1" },
      data: { message: "Hello" },
    });
  expect((await chat()).status()).toBe(402);
  const stamp = Math.floor(Date.now() / 1000);
  const body = JSON.stringify({
    object: "event",
    id: randomUUID(),
    created: stamp,
    type: "customer.subscription.updated",
    data: {
      object: {
        id: randomUUID(),
        customer,
        status: "active",
        items: { data: [{ price: { id: "price_fixture" } }] },
      },
    },
  });
  const signature = createHmac("sha256", secret)
    .update(stamp + "." + body)
    .digest("hex");
  const send = () =>
    page.request.post("/api/webhook", {
      headers: { "Stripe-Signature": "t=" + stamp + ",v1=" + signature },
      data: body,
    });
  expect((await send()).status()).toBe(200);
  expect((await (await send()).json()).duplicate).toBe(true);
  expect((await chat()).status()).toBe(200);
  await page.goto("/app/billing");
  await page.getByText("Pro · active").waitFor();
  await page.goto("/app/settings");
  await page.getByRole("button", { name: "Log out", exact: true }).click();
  await page.waitForURL("**/app/login");
  await page.getByLabel("Email").focus();
  await page.keyboard.type(email);
  await page.keyboard.press("Tab");
  await page.keyboard.type(password);
  await page.keyboard.press("Enter");
  await page.getByText("Monthly budget", { exact: true }).waitFor();
  await audit();
  await page.goto("/app/rag");
  await page.getByLabel("Question").focus();
  await page.keyboard.type("How does the budget work?");
  await page.keyboard.press("Tab");
  await expect(page.getByText("Use example question")).toBeFocused();
  await audit();
  await page.goto("/app/settings");
  await page.getByRole("button", { name: "Log out", exact: true }).click();
  await page.waitForURL("**/app/login");
  expect((await page.request.get("/api/me")).status()).toBe(401);
  await page.getByRole("link", { name: "Forgot password?", exact: true }).click();
  await page.waitForURL("**/app/forgot");
  await expect(
    page.getByRole("heading", { name: "Forgot password", exact: true }),
  ).toBeVisible();
  const recoveryEmail = page.getByLabel("Email", { exact: true });
  await recoveryEmail.fill(email);
  await expect(recoveryEmail).toHaveValue(email);
  const [recoveryResponse] = await Promise.all([
    page.waitForResponse(
      (response) =>
        new URL(response.url()).pathname === "/api/auth/forgot" &&
        response.request().method() === "POST",
    ),
    recoveryEmail.press("Enter"),
  ]);
  expect(recoveryResponse.status()).toBe(200);
  await page.waitForURL("**/app/reset");
  await enterCode("reset your password");
  const replacement = randomUUID();
  await page.getByLabel("Password", { exact: true }).fill(replacement);
  await page.getByRole("button", { name: "Reset password" }).click();
  await page.getByText("Password updated.", { exact: false }).waitFor();
  await page.getByRole("link", { name: "Sign in" }).click();
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await page.getByLabel("Password", { exact: true }).fill(replacement);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByText("Monthly budget", { exact: true }).waitFor();
});

for (const provider of ["google", "github"]) {
  test(
    provider +
      " mock provider consent, unverified email and successful sign-in",
    async ({ page }) => {
      test.skip(
        process.env.AUTH_FIXTURES !== "true",
        "Requires the isolated oauth_browser service",
      );
      test.setTimeout(120000);
      const label = provider === "google" ? "Google" : "GitHub";
      await page.goto("/app/login");
      const begin = async (choice: string) => {
        await page
          .getByRole("link", { name: "Continue with " + label })
          .click();
        await page.getByRole("link", { name: choice, exact: true }).click();
      };
      await begin("denied");
      await expect(page.getByRole("alert")).toContainText("cancelled");
      await begin("reject");
      await expect(page.getByRole("alert")).toContainText("verified primary");
      await begin("accept");
      await page.waitForURL("**/app/onboarding");
      await page.goto("/app/settings");
      await expect(
        page.getByRole("button", { name: "Unlink " + label }),
      ).toBeVisible();
      await page
        .getByRole("button", { name: "Log out of all devices" })
        .click();
      await page.waitForURL("**/app/login");
      expect((await page.request.get("/api/me")).status()).toBe(401);
    },
  );
}
