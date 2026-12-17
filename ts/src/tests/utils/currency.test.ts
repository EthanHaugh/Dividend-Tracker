import { describe, expect, test } from "vitest";
import { formatCurrency, getCurrencySymbol } from "../../utils/currency";

describe("formatCurrency", () => {
  test.each([
    ["GBP", "£"],
    ["USD", "$"],
    ["EUR", "€"],
  ])("formats values with the %s symbol", (currency, symbol) => {
    const formatted = formatCurrency(12.345, currency);

    expect(formatted).toContain(symbol);
    expect(formatted).not.toContain(currency);
    expect(formatted).toContain("12.35");
  });

  test("returns the locale currency symbol", () => {
    expect(getCurrencySymbol("USD")).toBe("$");
  });
});
