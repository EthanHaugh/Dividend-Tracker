import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import { DonutChart } from "../../../components/pie-chart/pie-chart";
import { useGetPieChartData } from "../../../hooks/api.hooks";
import { formatCurrency } from "../../../utils/currency";

const pieChartSpy = vi.fn();

vi.mock("@mui/x-charts/PieChart", () => ({
  PieChart: (props: unknown) => {
    pieChartSpy(props);
    return <div data-testid="pie-chart" />;
  },
}));

vi.mock("../../../hooks/api.hooks", () => ({
  useGetPieChartData: vi.fn(),
}));

const mockedUseGetPieChartData = vi.mocked(useGetPieChartData);
const pieChartData = {
  data: [
    {
      ticker: "AAPL_US_EQ",
      name: "Apple",
      total_payment: 123.45,
      percentage: 25,
    },
  ],
  total_count: 1,
  currency: "USD",
};

describe("DonutChart currency", () => {
  beforeEach(() => {
    pieChartSpy.mockClear();
    mockedUseGetPieChartData.mockReturnValue({
      data: pieChartData,
      isLoading: false,
      error: null,
      statusCode: 200,
    });
  });

  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  test("formats pie values in the reported currency", () => {
    render(<DonutChart />);

    const chartProps = pieChartSpy.mock.calls.at(-1)?.[0] as {
      series: Array<{
        valueFormatter: (item: { id: string; value: number }) => string;
      }>;
    };

    expect(
      chartProps.series[0].valueFormatter({
        id: "AAPL_US_EQ",
        value: 123.45,
      }),
    ).toBe(`${formatCurrency(123.45, "USD")} (25.00%)`);
  });

  test("shows an explicit state when account currency is missing", () => {
    mockedUseGetPieChartData.mockReturnValue({
      data: { ...pieChartData, currency: null },
      isLoading: false,
      error: null,
      statusCode: 200,
    });

    render(<DonutChart />);

    expect(
      screen.getByText("Account currency is unavailable for pie chart values"),
    ).toBeDefined();
    expect(screen.queryByTestId("pie-chart")).toBeNull();
  });
});
