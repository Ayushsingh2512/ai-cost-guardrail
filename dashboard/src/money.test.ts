import { expect, it } from "vitest";
import Decimal from "decimal.js";
import { money, forecast } from "./data";
it("preserves microdollars", () =>
  expect(money(new Decimal("0.000001").plus("0.000002"), 6)).toBe("$0.000003"));
it("includes reservations in exhaustion estimates", () =>
  expect(
    forecast(
      new Decimal(100),
      new Decimal(40),
      new Decimal(20),
      10,
    )?.toString(),
  ).toBe("20"));
it("needs spend to estimate exhaustion", () =>
  expect(
    forecast(new Decimal(10), new Decimal(0), new Decimal(1), 2),
  ).toBeNull());
