import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import userEvent from "@testing-library/user-event";

import { MonthlyIncomeComparisonChart } from "../../../components/monthly-income-comparison/monthly-income-comparison";
import { useGetMonthlyDividendsComparison } from "../../../hooks/api.hooks";
import { mockFutureUseGetMonthlyDividendsCompariosn, mockNormalUseGetMonthlyDividendsComparison } from "./mocks";

const lineChartSpy = vi.fn();

vi.mock("@mui/x-charts/LineChart", () => ({
    LineChart: (props: unknown) => {
        lineChartSpy(props);
        return <div data-testid="line-chart" />;
    },
}));

vi.mock("../../../hooks/api.hooks", () => ({
    useGetMonthlyDividendsComparison: vi.fn(),
}));

const mockedUseGetMonthlyDividendsComparison = vi.mocked(
    useGetMonthlyDividendsComparison,
);

const mockComparisonData = {
    currency: "USD",
    available_years: [2023, 2024],
    selected_years: [2023, 2024],
    data: [
        {
            month: 1,
            month_label: "Jan",
            values: { "2023": 10, "2024": 20 },
        },
        {
            month: 2,
            month_label: "Feb",
            values: { "2023": 5, "2024": 7 },
        },
    ],
};

describe("MonthlyIncomeComparisonChart", () => {
    beforeEach(() => {
        lineChartSpy.mockClear();
        mockedUseGetMonthlyDividendsComparison.mockReturnValue({
            data: mockComparisonData,
            isLoading: false,
            error: null,
            statusCode: undefined,
        });
    });

    afterEach(() => {
        cleanup();
        vi.clearAllMocks();
    });

    test("renders chart with all years selected by default", async () => {
        render(<MonthlyIncomeComparisonChart />);

        await waitFor(() => {
            expect(screen.getByTestId("line-chart")).toBeDefined();
        });

        const lastCall = lineChartSpy.mock.calls.at(-1)?.[0] as {
            series: Array<{ label: string }>;
        };
        expect(lastCall.series).toHaveLength(2);
        expect(lastCall.series.map((series) => series.label)).toEqual(["2023", "2024"]);
    });

    test("hides future months for the current year but keeps prior-year values", async () => {
        vi.spyOn(Date.prototype, "getFullYear").mockReturnValue(2026);
        vi.spyOn(Date.prototype, "getMonth").mockReturnValue(5);
        mockedUseGetMonthlyDividendsComparison.mockReturnValue(mockFutureUseGetMonthlyDividendsCompariosn);

        render(<MonthlyIncomeComparisonChart />);

        const lastCall = lineChartSpy.mock.calls.at(-1)?.[0] as {
            series: Array<{ data: (number | null)[]; label: string }>;
        };
        expect(lastCall.series.find((series) => series.label === "2025")?.data).toEqual([
            10, 30, 50,
        ]);
        expect(lastCall.series.find((series) => series.label === "2026")?.data).toEqual([
            20, 40, null,
        ]);

        const selects = screen.getAllByRole("combobox");
        await userEvent.click(selects[1]);
        await userEvent.click(await screen.findByTitle("Cumulative YTD"))

        await waitFor(() => {
            const lastCall = lineChartSpy.mock.calls.at(-1)?.[0] as {
                series: Array<{ data: (number | null)[]; label: string }>;
            };
            expect(lastCall.series.find((series) => series.label === "2026")?.data).toEqual([
                20, 60, null,
            ]);
        });
    });

    test("keeps still-available years when the available year list changes", async () => {
        const { rerender } = render(<MonthlyIncomeComparisonChart />);

        mockedUseGetMonthlyDividendsComparison.mockReturnValue({
            data: {
                ...mockComparisonData,
                available_years: [2024, 2025],
                selected_years: [2024, 2025],
            },
            isLoading: false,
            error: null,
            statusCode: undefined,
        });
        rerender(<MonthlyIncomeComparisonChart />);

        await waitFor(() => {
            const lastCall = lineChartSpy.mock.calls.at(-1)?.[0] as {
                series: Array<{ label: string }>;
            };
            expect(lastCall.series.map((series) => series.label)).toEqual(["2024"]);
        });
    });

    test("selects available years when none of the previously selected years remain", async () => {
        const { rerender } = render(<MonthlyIncomeComparisonChart />);

        mockedUseGetMonthlyDividendsComparison.mockReturnValue({
            data: {
                ...mockComparisonData,
                available_years: [2025, 2026],
                selected_years: [2025, 2026],
            },
            isLoading: false,
            error: null,
            statusCode: undefined,
        });
        rerender(<MonthlyIncomeComparisonChart />);

        await waitFor(() => {
            const lastCall = lineChartSpy.mock.calls.at(-1)?.[0] as {
                series: Array<{ label: string }>;
            };
            expect(lastCall.series.map((series) => series.label)).toEqual(["2025", "2026"]);
        });
    });

    test("formats chart values including missing values as currency", async () => {
        render(<MonthlyIncomeComparisonChart />);

        await waitFor(() => {
            expect(screen.getByTestId("line-chart")).toBeDefined();
        });

        const lastCall = lineChartSpy.mock.calls.at(-1)?.[0] as {
            series: Array<{ valueFormatter: (value: number | null) => string }>;
            yAxis: Array<{ label: string }>;
        };
        expect(lastCall.series[0].valueFormatter(12.345)).toBe("$12.35");
        expect(lastCall.series[0].valueFormatter(null)).toBe("$0.00");
        expect(lastCall.yAxis[0].label).toBe("Income ($)");
    });

    test("shows a spinner while monthly comparison data is loading", () => {
        mockedUseGetMonthlyDividendsComparison.mockReturnValue({
            data: null,
            isLoading: true,
            error: null,
            statusCode: undefined,
        });

        render(<MonthlyIncomeComparisonChart />);

        expect(screen.getByRole("progressbar")).toBeDefined();
    });

    test("year toggle hides selected year series", async () => {
        render(<MonthlyIncomeComparisonChart />);

        const selects = screen.getAllByRole("combobox");
        await userEvent.click(selects[0]);

        const yearOptions = await screen.findAllByTitle("2024");
        const yearOption = yearOptions.find((option) =>
            option.className.includes("ant-select-item-option"),
        );
        if (!yearOption) {
            throw new Error("Year option 2024 not found");
        }
        await userEvent.click(yearOption);

        await waitFor(() => {
            const lastCall = lineChartSpy.mock.calls.at(-1)?.[0] as {
                series: Array<{ label: string }>;
            };
            expect(lastCall.series).toContainEqual(
                expect.objectContaining({ label: "2023" })
            )
        });
    });

    test("metric mode switch applies cumulative values", async () => {
        render(<MonthlyIncomeComparisonChart />);

        const selects = screen.getAllByRole("combobox");
        await userEvent.click(selects[1]);

        const cumulativeOptions = await screen.findAllByTitle("Cumulative YTD");
        const cumulativeOption = cumulativeOptions.find((option) =>
            option.className.includes("ant-select-item-option"),
        );
        if (!cumulativeOption) {
            throw new Error("Cumulative YTD option not found");
        }
        await userEvent.click(cumulativeOption);

        await waitFor(() => {
            const lastCall = lineChartSpy.mock.calls.at(-1)?.[0] as {
                series: Array<{ data: number[]; label: string }>;
            };

            const series2023 = lastCall.series.find((series) => series.label === "2023");
            expect(series2023?.data).toEqual([10, 15]);
        });
    });

    test("monthly outliers are omitted while preserving month positions", async () => {
        mockedUseGetMonthlyDividendsComparison.mockReturnValue(mockNormalUseGetMonthlyDividendsComparison);

        render(<MonthlyIncomeComparisonChart />);

        await waitFor(() => {
            const lastCall = lineChartSpy.mock.calls.at(-1)?.[0] as {
                series: Array<{ data: (number | null)[]; label: string }>;
            };
            const series2024 = lastCall.series.find((series) => series.label === "2024");
            expect(series2024?.data).toEqual([null, 7]);
        });
    });

    test("cumulative total carries across a removed monthly outlier", async () => {
        mockedUseGetMonthlyDividendsComparison.mockReturnValue({
            ...mockNormalUseGetMonthlyDividendsComparison,
            data: {
                ...mockNormalUseGetMonthlyDividendsComparison.data,
                data: [
                    { month: 1, month_label: "Jan", values: { "2022": 10, "2023": 11, "2024": 12 } },
                    { month: 2, month_label: "Feb", values: { "2022": 5, "2023": 6, "2024": 1000 } },
                ],
            },
        });

        render(<MonthlyIncomeComparisonChart />);

        const selects = screen.getAllByRole("combobox");
        await userEvent.click(selects[1]);
        const cumulativeOption = (await screen.findAllByTitle("Cumulative YTD")).find(
            (option) => option.className.includes("ant-select-item-option"),
        );
        if (!cumulativeOption) {
            throw new Error("Cumulative YTD option not found");
        }
        await userEvent.click(cumulativeOption);

        await waitFor(() => {
            const lastCall = lineChartSpy.mock.calls.at(-1)?.[0] as {
                series: Array<{ data: (number | null)[]; label: string }>;
            };
            const series2024 = lastCall.series.find((series) => series.label === "2024");
            expect(series2024?.data).toEqual([12, 12]);
        });
    });

    test("monthly outliers are shown when toggle is clicked", async () => {
        mockedUseGetMonthlyDividendsComparison.mockReturnValue(mockNormalUseGetMonthlyDividendsComparison);

        render(<MonthlyIncomeComparisonChart />);
        await userEvent.click(screen.getByRole("switch"));

        await waitFor(() => {
            const lastCall = lineChartSpy.mock.calls.at(-1)?.[0] as {
                series: Array<{ data: (number | null)[]; label: string }>;
            };
            const series2024 = lastCall.series.find((series) => series.label === "2024");
            expect(series2024?.data).toEqual([1000, 7]);
        });
    });

    test("shows empty state when there is no monthly data", () => {
        mockedUseGetMonthlyDividendsComparison.mockReturnValue({
            data: {
                currency: null,
                available_years: [],
                selected_years: [],
                data: [],
            },
            isLoading: false,
            error: null,
            statusCode: undefined,
        });

        render(<MonthlyIncomeComparisonChart />);

        expect(
            screen.getByText("No monthly dividend history available yet"),
        ).toBeDefined();
    });

    test("shows an explicit state when account currency is missing", () => {
        mockedUseGetMonthlyDividendsComparison.mockReturnValue({
            data: { ...mockComparisonData, currency: null },
            isLoading: false,
            error: null,
            statusCode: undefined,
        });

        render(<MonthlyIncomeComparisonChart />);

        expect(
            screen.getByText("Account currency is unavailable for monthly dividends"),
        ).toBeDefined();
        expect(screen.queryByTestId("line-chart")).toBeNull();
    });
});
