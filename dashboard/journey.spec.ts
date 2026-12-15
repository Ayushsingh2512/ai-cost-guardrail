import { test, expect } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { createHmac, randomUUID } from "node:crypto";
import AxeBuilder from "@axe-core/playwright";

const origin = "http://localhost:8080";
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
  await page.getByText(/Check your email/).waitFor();
  let verify = "";
  await expect
    .poll(() => {
      const logs = compose("logs", "--no-color", "--tail", "50", "api");
      verify =
        Array.from(
          logs.matchAll(/http:\/\/localhost:8080\/app\/verify#[\w-]+/g),
        ).at(-1)?.[0] ?? "";
      return Boolean(verify);
    })
    .toBe(true);
  await page.goto(verify);
  await page.getByRole("button", { name: "Verify email" }).click();
  await page.getByLabel("Gemini API key").fill(randomUUID());
  await page.getByRole("button", { name: "Save provider key" }).click();
  await page.getByRole("button", { name: "Create API key" }).click();
  await page.getByRole("button", { name: "Send test request" }).click();
  await page.getByText(/Completed ·/).waitFor();
  await page.getByText("View usage ledger").click();
  await page.locator("tbody").getByText("Completed", { exact: true }).first().waitFor();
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
  await page.getByRole("button", { name: "Log out" }).click();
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
  await page.getByRole("button", { name: "Log out" }).click();
  await page.waitForURL("**/app/login");
  expect((await page.request.get("/api/me")).status()).toBe(401);
});

