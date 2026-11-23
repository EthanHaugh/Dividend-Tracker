import { LineChartOutlined } from "@ant-design/icons";
import {
  theme,
  Layout,
  ConfigProvider,
  Typography,
  Row,
  Divider,
  Col,
  Spin,
  Result,
  Tag,
} from "antd";
import { Content, Footer, Header } from "antd/es/layout/layout";
import styles from "./App.module.css";
import "./styles/styles.css";
import "bootstrap/dist/css/bootstrap.min.css";
import HeaderCards from "./components/header-cards/header-cards";
import DonutChart from "./components/pie-chart/pie-chart";
import { DividendsTable } from "./components/dividends-table/dividends-table";
import LineChart from "./components/line-chart/line-chart";
import { useHealthCheck } from "./hooks/api.hooks";
import { DividendProjectionsChart } from "./components/projection-chart/projection-chart";
import { MonthlyIncomeComparisonChart } from "./components/monthly-income-comparison/monthly-income-comparison";
import { DEMO_MODE } from "./hooks/consts";
import RefreshControls from "./components/refresh-controls/refresh-controls";

function App() {
  const { statusCode: healthStatusCode, isLoading: healthStatusLoading } = useHealthCheck()

  return (
    <ConfigProvider
      theme={{
        algorithm: theme.darkAlgorithm,
        components: {
          Statistic: {
            padding: 0,
          },
          Card: {
            bodyPadding: 16,
          },
        },
      }}
    >
      {healthStatusLoading ? (
        <div className={styles.spinnerContainer}>
          <Spin size="large" />
        </div>
      ) : healthStatusCode === 200 ? (
        <Layout className={styles.appShell}>
          <Header className={styles.header}>
            <Row
              className={styles.headerTitle}
              justify="space-between"
              align="middle"
            >
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <LineChartOutlined className={styles.icon} />
                <Typography.Title level={3} style={{ margin: 0 }}>
                  Dividend Tracker
                </Typography.Title>
                {DEMO_MODE && <Tag color="blue">Synthetic demo</Tag>}
              </div>
              <span>
                {!DEMO_MODE && <RefreshControls />}
              </span>
            </Row>
            <Divider className={styles.divider} />
          </Header>
          <Content className={styles.content}>
            <HeaderCards />
            <Row className={styles.chartRow}>
              <Col span={12} className={styles.chartCol}>
                <DonutChart />
              </Col>
              <Col span={12} className={styles.chartCol}>
                <LineChart />
              </Col>
            </Row>
            <Divider className="my-4" />
            <DividendProjectionsChart />
            <Divider className="my-4" />
            <MonthlyIncomeComparisonChart />
            <Divider className="my-4" />
            <Row>
              <DividendsTable />
            </Row>
          </Content>
        </Layout>
      ) : (
        <div className={styles.serverErrorParent}>
          <Result
            status="500"
            title="500"
            subTitle="The server is unreachable! This is likely an issue on our end, check back sortly"
          />
        </div>
      )}
    </ConfigProvider>
  );
}

export default App;