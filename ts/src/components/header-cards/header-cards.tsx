import { Col, Row, Tooltip } from "antd";
import InfoCard from "../info-card/info-card";
import {
  useGetAccountCash,
  useGetTrailingTwelveMonths,
  useGetTotalDividends,
} from "../../hooks/api.hooks";
import {
  AreaChartOutlined,
  ArrowDownOutlined,
  ArrowUpOutlined,
  BankOutlined,
  CalendarOutlined,
  InfoCircleOutlined,
  PercentageOutlined,
} from "@ant-design/icons";

export function HeaderCards() {
  const { data: totalDividends, isLoading: totalDividendsLoading } =
    useGetTotalDividends();
  const { data: ttmData, isLoading: isLoadingPreviousYear } =
    useGetTrailingTwelveMonths();
  const { data: accountCash, isLoading: accountCashLoading } =
    useGetAccountCash();

  const yoyIncrease = Number(ttmData?.year_over_year_increase?.amount);
  const yoyIncreasePert = ttmData?.year_over_year_increase.percentage;
  const hasYoyIncrease = yoyIncrease != null && Number.isFinite(yoyIncrease);
  const yoyIncreaseType =
    hasYoyIncrease && yoyIncrease > 0 ? "success" : "danger";

  return (
    <Row justify={"space-between"}>
      <Col span={5}>
        <InfoCard
          title="All Time Dividends"
          value={`£ ${totalDividends?.total_dividends.toLocaleString(
            undefined,
            {
              minimumFractionDigits: 2,
              maximumFractionDigits: 2,
            },
          )}`}
          loading={totalDividendsLoading}
          suffix={<BankOutlined />}
        />
      </Col>
      <Col span={5}>
        <InfoCard
          title="Trailing Twelve Months Avg."
          value={
            ttmData?.total_dividends != null
              ? `£ ${ttmData?.average_monthly_income}`
              : "—"
          }
          footerTitle="YoY Increase"
          footerValue={yoyIncreasePert ? `${yoyIncreasePert}%` : "—"}
          footerValueType={yoyIncreaseType}
          footerIcon={
            hasYoyIncrease && yoyIncrease > 0 ? (
              <ArrowUpOutlined />
            ) : (
              <ArrowDownOutlined />
            )
          }
          loading={isLoadingPreviousYear}
          suffix={<CalendarOutlined />}
        />
      </Col>
      <Col span={5}>
        <InfoCard
          title="Portfolio Value"
          value={`£ ${accountCash?.account_value.toLocaleString(undefined, {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
          })}`}
          loading={accountCashLoading}
          footerTitle="Est. Deposits"
          footerValue={`£${accountCash?.estimated_deposits.toLocaleString(
            undefined,
            {
              minimumFractionDigits: 2,
              maximumFractionDigits: 2,
            },
          )}`}
          footerIcon={
            <Tooltip title="We don't have access to your deposit value, so we calculate this from total cost of shares minus your total dividends along with profit and loss">
              <InfoCircleOutlined />
            </Tooltip>
          }
          suffix={<AreaChartOutlined />}
        />
      </Col>
      <Col span={5}>
        <InfoCard
          title="Yield on Cost"
          value={`~${
            accountCash && ttmData
              ? (
                  (Number(ttmData.total_dividends) /
                    accountCash.estimated_deposits) *
                  100
                ).toFixed(2)
              : 0
          }
                    %`}
          loading={accountCashLoading || totalDividendsLoading}
          suffix={<PercentageOutlined />}
        />
      </Col>
    </Row>
  );
}

export default HeaderCards;
