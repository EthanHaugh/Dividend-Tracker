import { useState } from "react";
import { useListCompanyDividends } from "../../hooks/api.hooks";
import { Table } from "antd";
import { ColumnsType } from "antd/es/table";
import { Dividend } from "../../models/models";
import { formatCurrency } from "../../utils/currency";

interface DividendsTableRowExpandProps {
  ticker: string;
}

export function DividendsTableRowExpand({
  ticker,
}: DividendsTableRowExpandProps) {
  const [page, setPage] = useState<number>(1);
  const [pageSize, setPageSize] = useState<number>(5);
  const { data, isLoading } = useListCompanyDividends(page, pageSize, ticker);

  const columns: ColumnsType<Dividend> = [
    {
      title: "Ticker",
      dataIndex: "ticker",
      key: "ticker",
      width: 75,
    },
    {
      title: "Payment Date",
      dataIndex: "payment_date",
      key: "payment_date",
    },
    {
      title: "No. of Shares",
      dataIndex: "number_of_shares",
      key: "number_of_shares",
    },
    {
      title: "Total Payment",
      dataIndex: "total_payment",
      render: (payment: string, record) => (
        <span>
          {record.total_payment_currency
            ? formatCurrency(Number(payment), record.total_payment_currency)
            : "—"}
        </span>
      ),
      key: "total_payment",
    },
    {
      title: "Withholding Tax",
      dataIndex: "withholding_tax",
      render: (_, record) => {
        if (!record?.withholding_tax || Number(record?.withholding_tax) === 0) {
          return "—";
        }

        if (!record?.withholding_tax_currency) {
          return `UNKNOWN ${record.withholding_tax}`
        }
        return formatCurrency(
          Number(record.withholding_tax),
          record.withholding_tax_currency,
        );
      },
      key: "withholding_tax",
    },
  ];

  return (
    <Table
      dataSource={data?.data}
      loading={isLoading}
      rowKey={(row) => row.dividend_id}
      data-testid={`${ticker}-table`}
      pagination={{
        current: page,
        pageSize,
        total: data?.total_count,
        onChange: (page, pageSize) => {
          setPage(page);
          setPageSize(pageSize);
        },
      }}
      columns={columns}
    />
  );
}
