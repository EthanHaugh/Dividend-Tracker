import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import { DividendProjectionsChart } from "../../../components/projection-chart/projection-chart";
import { useGetDividendProjections } from "../../../hooks/api.hooks";
import { DividendProjectionsResponse } from "../../../models/models";
import { formatCurrency } from "../../../utils/currency";

const lineChartSpy = vi.fn();

vi.mock("@mui/x-charts/LineChart", () => ({
  LineChart: (props: unknown) => {
    lineChartSpy(props);
    return <div data-testid="line-chart" />;
  },
}));

vi.mock("../../../hooks/api.hooks", () => ({
  useGetDividendProjections: vi.fn(),
}));

const mockedUseGetDividendProjections = vi.mocked(useGetDividendProjections);

const projectionData = {
  annual_contribution: 1200,
  cagr: 0,
  cagr_pct: "0",
  capital_growth_rate: 0,
  capital_growth_rate_pct: "0",
  cumulative_dividends_recieived: 123,
  final_year: {
    annual_dividend: 123,
    portfolio_value: 1000,
    real_annual_dividend: 100,
    real_portfolio_value: 800,
    year: 2030,
  },
  growth_rate: 0,
  growth_rate_companies_used: 0,
  growth_rate_pct: "0",
  inflation_rate: 0,
  inflation_rate_pct: "0",
  investment_only_growth: 0,
  reinvest: false,
  starting_portfolio_value: 1000,
  starting_yield_pct: "1",
  total_contributions: 1000,
  total_dividend_growth_pct: "0",
  years: [
    {
      annual_dividend: 123,
      cumulative_contributions: 1000,
      portfolio_value: 1000,
      real_annual_dividend: 100,
      real_portfolio_value: 800,
      year: 2030,
      yield_on_cost: "1",
    },
  ],
} satisfies DividendProjectionsResponse;

describe("DividendProjectionsChart currency", () => {
  beforeEach(() => {
    lineChartSpy.mockClear();
    mockedUseGetDividendProjections.mockReturnValue({
      data: projectionData,
      currency: "USD",
      isLoading: false,
      error: null,
      statusCode: 200,
    });
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  test("formats projection chart values in the account currency", () => {
    render(<DividendProjectionsChart />);

    const chartProps = lineChartSpy.mock.calls.at(-1)?.[0] as {
      series: Array<{
        valueFormatter: (value: number | null) => string;
      }>;
    };

    expect(chartProps.series[0].valueFormatter(123)).toBe(
      formatCurrency(123, "USD"),
    );
    expect(screen.getByText("$")).toBeDefined();
  });

  test("shows an explicit state when the account currency is missing", () => {
    mockedUseGetDividendProjections.mockReturnValue({
      data: projectionData,
      currency: null,
      isLoading: false,
      error: null,
      statusCode: 200,
    });

    render(<DividendProjectionsChart />);

    expect(
      screen.getByText("Account currency is unavailable for projections"),
    ).toBeDefined();
    expect(screen.queryByTestId("line-chart")).toBeNull();
  });
});
