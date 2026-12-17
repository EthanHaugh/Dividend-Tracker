import { LineChart } from "@mui/x-charts/LineChart";
import { useGetYearlyDividends } from "../../hooks/api.hooks";
import { CircularProgress } from "@mui/material";
import { Empty } from "antd";
import { formatCurrency, getCurrencySymbol } from "../../utils/currency";

const AXIS_COLOUR = "rgba(255,255,255,0.5)"


const DividendsLineChart = () => {
  const { data, isLoading } = useGetYearlyDividends();

  const years = data?.map((item) => item.year.toString()) ?? [];
  const dataPoints = data?.map((item) => item.total_dividends) ?? [];
  const currency = data?.[0]?.currency;

  if (isLoading) {
    return <CircularProgress size={48} />;
  }

  if (data?.length && !currency) {
    return <Empty description="Account currency is unavailable for yearly dividends" />;
  }

  return (
    !isLoading && data?.length === 0 ? <Empty /> :
      <LineChart
        key={years.join(",")}
        xAxis={[{
          data: years,
          label: "Year",
          scaleType: "point",
          disableLine: true,
          disableTicks: true,
          tickLabelStyle: { fill: AXIS_COLOUR },
          labelStyle: { fill: AXIS_COLOUR },
        }]}
        yAxis={[{
          label: currency ? `Dividends (${getCurrencySymbol(currency)})` : "Dividends",
          tickLabelStyle: { fill: AXIS_COLOUR },
          labelStyle: { fill: AXIS_COLOUR },
        }]}
        series={[{
          data: dataPoints,
          label: "Total Dividends",
          valueFormatter: (value) =>
            currency ? formatCurrency(Number(value), currency) : "—",
        }]}
        width={600}
        height={450}
        hideLegend
      />
  )
};

export default DividendsLineChart;