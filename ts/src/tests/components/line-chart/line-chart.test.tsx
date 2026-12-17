import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import DividendsLineChart from "../../../components/line-chart/line-chart";
import { useGetYearlyDividends } from "../../../hooks/api.hooks";
import { formatCurrency } from "../../../utils/currency";

const lineChartSpy = vi.fn();

vi.mock("@mui/x-charts/LineChart", () => ({
  LineChart: (props: unknown) => {
    lineChartSpy(props);
    return <div data-testid="line-chart" />;
  },
}));

vi.mock("../../../hooks/api.hooks", () => ({
  useGetYearlyDividends: vi.fn(),
}));

const mockedUseGetYearlyDividends = vi.mocked(useGetYearlyDividends);
const yearlyDividends = [
  {
    year: 2025,
    created_at: "2025-01-01",
    id: 1,
    total_dividends: 123.45,
    yoy_increase: 0,
    currency: "USD",
  },
];

describe("DividendsLineChart currency", () => {
  beforeEach(() => {
    lineChartSpy.mockClear();
    mockedUseGetYearlyDividends.mockReturnValue({
      data: yearlyDividends,
      isLoading: false,
      error: null,
      statusCode: 200,
    });
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  test("formats yearly values and axis labels in the reported currency", () => {
    render(<DividendsLineChart />);

    const chartProps = lineChartSpy.mock.calls.at(-1)?.[0] as {
      yAxis: Array<{ label: string }>;
      series: Array<{ valueFormatter: (value: number | null) => string }>;
    };

    expect(chartProps.yAxis[0].label).toBe("Dividends ($)");
    expect(chartProps.series[0].valueFormatter(123.45)).toBe(
      formatCurrency(123.45, "USD"),
    );
  });

  test("shows an explicit state when account currency is missing", () => {
    mockedUseGetYearlyDividends.mockReturnValue({
      data: [{ ...yearlyDividends[0], currency: null }],
      isLoading: false,
      error: null,
      statusCode: 200,
    });

    render(<DividendsLineChart />);

    expect(
      screen.getByText("Account currency is unavailable for yearly dividends"),
    ).toBeDefined();
    expect(screen.queryByTestId("line-chart")).toBeNull();
  });
});
