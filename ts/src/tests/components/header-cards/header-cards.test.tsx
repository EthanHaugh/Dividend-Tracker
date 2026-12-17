import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import HeaderCards from "../../../components/header-cards/header-cards";
import {
  useGetAccountCash,
  useGetTotalDividends,
  useGetTrailingTwelveMonths,
} from "../../../hooks/api.hooks";
import { formatCurrency } from "../../../utils/currency";

vi.mock("../../../hooks/api.hooks", () => ({
  useGetAccountCash: vi.fn(),
  useGetTotalDividends: vi.fn(),
  useGetTrailingTwelveMonths: vi.fn(),
}));

vi.mock("../../../components/info-card/info-card", () => ({
  default: ({
    title,
    value,
    footerTitle,
    footerValue,
  }: {
    title: string;
    value?: string | number;
    footerTitle?: string;
    footerValue?: string | number;
  }) => (
    <div data-testid={title}>
      <span data-testid={`${title}-value`}>{value}</span>
      {footerTitle && <span data-testid={`${title}-footer`}>{footerValue}</span>}
    </div>
  ),
}));

const mockedUseGetAccountCash = vi.mocked(useGetAccountCash);
const mockedUseGetTotalDividends = vi.mocked(useGetTotalDividends);
const mockedUseGetTrailingTwelveMonths = vi.mocked(useGetTrailingTwelveMonths);

describe("HeaderCards currency formatting", () => {
  beforeEach(() => {
    mockedUseGetTotalDividends.mockReturnValue({
      data: { total_dividends: 1234.5, currency: "USD" },
      isLoading: false,
      error: null,
      statusCode: 200,
    });
    mockedUseGetTrailingTwelveMonths.mockReturnValue({
      data: {
        average_monthly_income: "20.5",
        total_dividends: "246",
        currency: "EUR",
        year_over_year_increase: { amount: "5", percentage: "2" },
      },
      isLoading: false,
      error: null,
      statusCode: 200,
    });
    mockedUseGetAccountCash.mockReturnValue({
      data: {
        id: 1,
        account_value: 1000,
        estimated_deposits: 800,
        account_currency: "JPY",
      },
      isLoading: false,
      error: null,
      statusCode: 200,
    });
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  test("formats summary amounts using each response currency", () => {
    render(<HeaderCards />);

    expect(screen.getByTestId("All Time Dividends-value").textContent).toBe(
      formatCurrency(1234.5, "USD"),
    );
    expect(
      screen.getByTestId("Trailing Twelve Months Avg.-value").textContent,
    ).toBe(
      formatCurrency(20.5, "EUR"),
    );
    expect(screen.getByTestId("Portfolio Value-value").textContent).toBe(
      formatCurrency(1000, "JPY"),
    );
    expect(screen.getByTestId("Portfolio Value-footer").textContent).toBe(
      formatCurrency(800, "JPY"),
    );
  });

  test("does not assume GBP when a response has no currency", () => {
    mockedUseGetTotalDividends.mockReturnValue({
      data: { total_dividends: 1234.5, currency: null },
      isLoading: false,
      error: null,
      statusCode: 200,
    });
    mockedUseGetTrailingTwelveMonths.mockReturnValue({
      data: {
        average_monthly_income: "20.5",
        total_dividends: "246",
        currency: null,
        year_over_year_increase: { amount: "5", percentage: "2" },
      },
      isLoading: false,
      error: null,
      statusCode: 200,
    });
    mockedUseGetAccountCash.mockReturnValue({
      data: {
        id: 1,
        account_value: 1000,
        estimated_deposits: 800,
        account_currency: null,
      },
      isLoading: false,
      error: null,
      statusCode: 200,
    });

    render(<HeaderCards />);

    expect(screen.getByTestId("All Time Dividends-value").textContent).toBe(
      "—",
    );
    expect(
      screen.getByTestId("Trailing Twelve Months Avg.-value").textContent,
    ).toBe("—");
    expect(screen.getByTestId("Portfolio Value-value").textContent).toBe("—");
    expect(screen.getByTestId("Portfolio Value-footer").textContent).toBe("—");
  });
});
