import { expect, test, describe, vi, afterEach, beforeEach } from 'vitest'
import { DividendsTableRowExpand } from '../../../components/dividends-table-row-expand/dividends-table-row-expand'
import { cleanup, render, screen } from '@testing-library/react'
import { useListCompanyDividends } from '../../../hooks/api.hooks'
import { mockData } from './mocks'
import userEvent from '@testing-library/user-event'
import { formatCurrency } from '../../../utils/currency'

vi.mock('../../../hooks/api.hooks.ts', () => ({
    useListCompanyDividends: vi.fn(),
}))

const mockedUseListCompanyDividends = vi.mocked(useListCompanyDividends)

describe('Test Dividends Table Row Expansion', () => {
    afterEach(() => {
        cleanup();
    });

    beforeEach(() => {
        mockedUseListCompanyDividends.mockReturnValue({
            data: {
                data: [],
                page: 1,
                page_size: 10,
                total_count: 0,
            },
            isLoading: false,
            error: null,
            statusCode: undefined,
        });
    });

    test('Table Render', () => {
        render(<DividendsTableRowExpand ticker="MSFT_US_EQ" />)

        expect(screen.getByTestId('MSFT_US_EQ-table')).not.toBeNull()
    })

    test('Table Empty Date', () => {
        render(<DividendsTableRowExpand ticker="MSFT_US_EQ" />)

        expect(screen.getAllByText('No data')).toBeDefined()
    })

    test('Table Columns', () => {
        render(<DividendsTableRowExpand ticker="MSFT_US_EQ" />)

        expect(screen.getByText('Ticker')).toBeDefined()
        expect(screen.getByText('Payment Date')).toBeDefined()
        expect(screen.getByText('No. of Shares')).toBeDefined()
        expect(screen.getByText('Total Payment')).toBeDefined()
        expect(screen.getByText('Withholding Tax')).toBeDefined()
        expect(screen.queryByText('Withholding Tax Currency')).toBeNull()
    })

    test('Table Data', () => {
        mockedUseListCompanyDividends.mockReturnValue(mockData)

        render(<DividendsTableRowExpand ticker="MSFT_US_EQ" />)

        // Can't use `getByText` here, multiple rows, each displays the ticker
        expect(screen.getAllByText('MSFT_US_EQ')).toBeDefined()
        expect(screen.getAllByText(formatCurrency(0.43, "USD"))).toHaveLength(5)
    })

    test('Withholding Tax Rendering', () => {
        mockedUseListCompanyDividends.mockReturnValue(mockData)

        render(<DividendsTableRowExpand ticker="MSFT_US_EQ" />)

        expect(screen.getAllByText("—")).toHaveLength(5)
    })

    test('Missing withholding tax currency is marked as UNKNOWN', () => {
        mockedUseListCompanyDividends.mockReturnValue({
            ...mockData,
            data: {
                ...mockData.data,
                data: [{
                    ...mockData.data.data[8],
                    withholding_tax_currency: null,
                }],
            },
        })

        render(<DividendsTableRowExpand ticker="MSFT_US_EQ" />)

        expect(screen.getByText("UNKNOWN 1.0000")).toBeDefined()
    })

    test('Table Pagination', async () => {
        mockedUseListCompanyDividends.mockReturnValue(mockData)

        render(<DividendsTableRowExpand ticker="MSFT_US_EQ" />)

        const page2Button = screen.getByText('2')
        await userEvent.click(page2Button)

        expect(mockedUseListCompanyDividends).toHaveBeenLastCalledWith(
            2,
            5,
            'MSFT_US_EQ'
        )

        expect(screen.getAllByText("—")).toHaveLength(4)

        expect(screen.getByText(formatCurrency(1, "USD"))).toBeDefined()
    })
})