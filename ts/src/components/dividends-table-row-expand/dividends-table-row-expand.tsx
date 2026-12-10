import { useState } from "react";
import { useListCompanyDividends } from "../../hooks/api.hooks";
import { Table } from "antd";
import { ColumnsType } from "antd/es/table";
import { Dividend } from "../../models/models";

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
      render: (payment: string) => <span>£ {Number(payment).toFixed(2)}</span>,
      key: "total_payment",
    },
    {
      title: "Withholding Tax",
      dataIndex: "withholding_tax",
      render: (withholding_tax: string) =>
        Number(withholding_tax) === 0 ? "-" : <span>£ {Number(withholding_tax).toFixed(2)}</span>,
      key: "withholding_tax",
    },
    {
      title: "Withholding Tax Currency",
      dataIndex: "withholding_tax_currency",
      render: (_, record: Dividend) =>
        Number(record.withholding_tax) === 0 ? "-" : record.withholding_tax_currency,
      key: "withholding_tax_currency",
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
