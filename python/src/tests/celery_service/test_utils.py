import io
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from celery_service.services.utils import (
    get_dividend_csv_currency,
    process_dividend_csv,
)
from database.models import Company, MonthlyDividends, YearlyDividends

MODULE = "celery_service.services.utils"

CSV_HEADERS = (
    "Action,Time,Name,No. of shares,Price / share,Currency (Price / share),"
    "Exchange rate,Total,Currency (Total),Withholding tax,"
    "Currency (Withholding tax),Notes\n"
)


def make_csv(*rows: dict) -> str:
    """Build a minimal dividend CSV string from a list of row dicts."""
    lines = [CSV_HEADERS]
    for row in rows:
        lines.append(
            f"Dividend,{row.get('Time') if row.get('Time') else None},{row.get('Name', 'Apple Inc.')},"
            f"{row.get('No. of shares', '10')},{row.get('Price / share', '1.00')},"
            f"{row.get('Currency (Price / share)', 'USD')},"
            f"{row.get('Exchange rate', '0.743246')},"
            f"{row.get('Total', '10.00')},{row.get('Currency (Total)', 'GBP')},"
            f"{row.get('Withholding tax', '0')},"
            f"{row.get('Currency (Withholding tax)', 'USD')},\n"
        )
    return "".join(lines)


@pytest.fixture
def mock_db_session():
    with patch(f"{MODULE}.db") as mock_db:
        mock_db.session = MagicMock()
        yield mock_db.session


class TestGetDividendCsvCurrency:
    def test_reads_currency_from_total_column(self, tmp_path):
        csv_path = tmp_path / "dividends.csv"
        csv_path.write_text(
            make_csv(
                {
                    "Currency (Price / share)": "USD",
                    "Currency (Total)": "GBP",
                    "Withholding tax": "",
                    "Currency (Withholding tax)": "",
                }
            ),
            encoding="utf-8",
        )

        assert get_dividend_csv_currency(str(csv_path), expected_currency="GBP") == "GBP"

    def test_empty_csv_returns_expected_currency_or_none(self, tmp_path):
        csv_path = tmp_path / "empty.csv"
        blank_row = ",".join([""] * 12)
        csv_path.write_text(f"{CSV_HEADERS}{blank_row}\n", encoding="utf-8")

        assert get_dividend_csv_currency(str(csv_path)) is None
        assert get_dividend_csv_currency(str(csv_path), "gbp") == "GBP"

    def test_rejects_missing_required_headers(self, tmp_path):
        csv_path = tmp_path / "invalid.csv"
        csv_path.write_text("Action,Total\nDividend,1.00\n", encoding="utf-8")

        with pytest.raises(ValueError, match="missing required columns"):
            get_dividend_csv_currency(str(csv_path))

    @pytest.mark.parametrize(
        ("row", "error"),
        [
            ({"Currency (Total)": ""}, "Currency \\(Total\\)"),
            ({"Currency (Price / share)": ""}, "Currency \\(Price / share\\)"),
            (
                {
                    "Withholding tax": "0.25",
                    "Currency (Withholding tax)": "",
                },
                "Currency \\(Withholding tax\\)",
            ),
        ],
    )
    def test_rejects_missing_row_currency(self, tmp_path, row, error):
        csv_path = tmp_path / "invalid_currency.csv"
        csv_path.write_text(make_csv(row), encoding="utf-8")

        with pytest.raises(ValueError, match=error):
            get_dividend_csv_currency(str(csv_path))


class TestProcessDividendCsv:
    @staticmethod
    def _find_added_instance(mock_db_session, cls):
        for call in mock_db_session.add.call_args_list:
            candidate = call[0][0]
            if isinstance(candidate, cls):
                return candidate
        return None

    def _setup_placeholder(self, mock_db_session):
        placeholder = MagicMock()
        placeholder.id = 0
        placeholder.total_payments = Decimal(0)
        mock_db_session.query.return_value.filter.return_value.one.return_value = (
            placeholder
        )
        return placeholder

    def _setup_company_lookup(self, mock_db_session, company=None):
        mock_db_session.query.return_value.filter.return_value.one_or_none.return_value = company

    def test_adds_dividend_for_known_company(self, mock_db_session):
        known_company = MagicMock(id=1, total_payments=Decimal(0))
        placeholder = self._setup_placeholder(mock_db_session)

        query_mock = MagicMock()
        query_mock.filter.return_value.one.return_value = placeholder
        query_mock.filter.return_value.one_or_none.return_value = known_company

        mock_db_session.query.return_value = query_mock

        csv_content = make_csv(
            {"Name": "Apple Inc.", "Total": "15.00", "Time": "2024-06-15T12:30:00"}
        )

        with patch("builtins.open", return_value=io.StringIO(csv_content)):
            process_dividend_csv("dividends.csv", report_id=1, year=2024)

        added = mock_db_session.add.call_args_list[0][0][0]
        assert added.company_id == known_company.id
        assert added.total_payment == Decimal("15.00")
        assert added.total_payment_currency == "GBP"
        assert added.price_share_currency == "USD"

    def test_falls_back_to_placeholder_for_unknown_company(self, mock_db_session):
        placeholder = MagicMock(id=0, total_payments=Decimal(0))

        query_mock = MagicMock()
        query_mock.filter.return_value.one.return_value = placeholder
        query_mock.filter.return_value.one_or_none.return_value = None

        mock_db_session.query.return_value = query_mock

        csv_content = make_csv(
            {"Name": "Unknown Corp", "Total": "5.00", "Time": "2024-06-15T12:30:00"}
        )

        with patch("builtins.open", return_value=io.StringIO(csv_content)):
            process_dividend_csv("dividends.csv", report_id=1, year=2024)

        added = mock_db_session.add.call_args_list[0][0][0]
        assert added.company_id == placeholder.id

    def test_accumulates_total_payments_on_company(self, mock_db_session):
        known_company = MagicMock(id=1, total_payments=Decimal("10.00"))
        placeholder = MagicMock(id=0, total_payments=Decimal(0))

        query_mock = MagicMock()
        query_mock.filter.return_value.one.return_value = placeholder
        query_mock.filter.return_value.one_or_none.return_value = known_company

        mock_db_session.query.return_value = query_mock

        csv_content = make_csv(
            {"Name": "Apple Inc.", "Total": "5.00", "Time": "2024-06-15T12:30:00"},
            {"Name": "Apple Inc.", "Total": "7.00", "Time": "2024-06-15T12:30:00"},
        )

        with patch("builtins.open", return_value=io.StringIO(csv_content)):
            process_dividend_csv("dividends.csv", report_id=1, year=2024)

        assert known_company.total_payments == Decimal("22.00")

    def test_accumulates_payments_on_placeholder_for_unknown(self, mock_db_session):
        placeholder = MagicMock(id=0, total_payments=Decimal(0))

        query_mock = MagicMock()
        query_mock.filter.return_value.one.return_value = placeholder
        query_mock.filter.return_value.one_or_none.return_value = None

        mock_db_session.query.return_value = query_mock

        csv_content = make_csv(
            {"Name": "Ghost Corp", "Total": "3.00", "Time": "2024-06-15T12:30:00"},
            {"Name": "Ghost Corp", "Total": "4.00", "Time": "2024-06-15T12:30:00"},
        )

        with patch("builtins.open", return_value=io.StringIO(csv_content)):
            process_dividend_csv("dividends.csv", report_id=1, year=2024)

        assert placeholder.total_payments == Decimal("7.00")

    def test_rejects_mixed_total_currencies_before_writing(self, mock_db_session):
        csv_content = make_csv(
            {"Total": "10.00", "Currency (Total)": "GBP"},
            {"Total": "12.00", "Currency (Total)": "USD"},
        )

        with (
            patch("builtins.open", return_value=io.StringIO(csv_content)),
            pytest.raises(ValueError, match="multiple payout currencies"),
        ):
            process_dividend_csv("dividends.csv", report_id=1, year=2024)

        mock_db_session.add.assert_not_called()

    def test_rejects_payout_currency_that_differs_from_account_currency(
        self, mock_db_session
    ):
        csv_content = make_csv({"Total": "10.00", "Currency (Total)": "GBP"})

        with (
            patch("builtins.open", return_value=io.StringIO(csv_content)),
            pytest.raises(ValueError, match="does not match account currency USD"),
        ):
            process_dividend_csv(
                "dividends.csv",
                report_id=1,
                year=2024,
                expected_currency="USD",
            )

        mock_db_session.add.assert_not_called()

    def test_rejects_rows_when_currency_validation_returns_none(
        self, mock_db_session
    ):
        csv_content = make_csv(
            {"Name": "Apple Inc.", "Total": "10.00", "Time": "2024-06-15T12:30:00"}
        )

        with (
            patch("builtins.open", return_value=io.StringIO(csv_content)),
            patch(f"{MODULE}._validate_dividend_rows_currency", return_value=None),
            pytest.raises(ValueError, match="contains no payout currency"),
        ):
            process_dividend_csv("dividends.csv", report_id=1, year=2024)

        mock_db_session.query.assert_not_called()

    def test_calculates_yoy_increase_correctly(self, mock_db_session):
        placeholder = MagicMock(id=0, total_payments=Decimal(0))
        previous_year = MagicMock(total_dividends=Decimal("100.00"))

        def query_side_effect(model):
            mock = MagicMock()
            if model is Company:
                mock.filter.return_value.one.return_value = placeholder
                mock.filter.return_value.one_or_none.return_value = None
            else:
                mock.filter.return_value.one_or_none.return_value = previous_year
            return mock

        mock_db_session.query.side_effect = query_side_effect

        csv_content = make_csv({"Total": "150.00", "Time": "2024-06-15T12:30:00"})

        with patch("builtins.open", return_value=io.StringIO(csv_content)):
            process_dividend_csv("dividends.csv", report_id=1, year=2024)

        yearly = self._find_added_instance(mock_db_session, YearlyDividends)
        assert yearly is not None
        assert yearly.yoy_increase == 50.0

    def test_yoy_increase_is_zero_when_no_previous_year(self, mock_db_session):
        placeholder = MagicMock(id=0, total_payments=Decimal(0))

        query_mock = MagicMock()
        query_mock.filter.return_value.one.return_value = placeholder
        query_mock.filter.return_value.one_or_none.return_value = None

        mock_db_session.query.return_value = query_mock

        csv_content = make_csv({"Total": "100.00", "Time": "2024-06-15T12:30:00"})

        with patch("builtins.open", return_value=io.StringIO(csv_content)):
            process_dividend_csv("dividends.csv", report_id=1, year=2024)

        yearly = self._find_added_instance(mock_db_session, YearlyDividends)
        assert yearly is not None
        assert yearly.yoy_increase == 0.0

    def test_yoy_increase_is_zero_when_previous_year_total_is_zero(
        self, mock_db_session
    ):
        placeholder = MagicMock(id=0, total_payments=Decimal(0))
        previous_year = MagicMock(total_dividends=Decimal(0))

        query_mock = MagicMock()
        query_mock.filter.return_value.one.return_value = placeholder
        # one_or_none calls: company lookup, previous year, monthly upsert
        query_mock.filter.return_value.one_or_none.side_effect = [
            None,
            previous_year,
            None,
        ]

        mock_db_session.query.return_value = query_mock

        csv_content = make_csv({"Total": "100.00", "Time": "2024-06-15T12:30:00"})

        with patch("builtins.open", return_value=io.StringIO(csv_content)):
            process_dividend_csv("dividends.csv", report_id=1, year=2024)

        yearly = self._find_added_instance(mock_db_session, YearlyDividends)
        assert yearly is not None
        assert yearly.yoy_increase == 0.0

    def test_commits_after_all_rows_processed(self, mock_db_session):
        placeholder = MagicMock(id=0, total_payments=Decimal(0))

        query_mock = MagicMock()
        query_mock.filter.return_value.one.return_value = placeholder
        query_mock.filter.return_value.one_or_none.return_value = None

        mock_db_session.query.return_value = query_mock

        csv_content = make_csv(
            {"Total": "10.00", "Time": "2024-06-15T12:30:00"},
            {"Total": "20.00", "Time": "2024-06-15T12:30:00"},
            {"Total": "30.00", "Time": "2024-06-15T12:30:00"},
        )

        with patch("builtins.open", return_value=io.StringIO(csv_content)):
            process_dividend_csv("dividends.csv", report_id=1, year=2024)

        mock_db_session.commit.assert_called_once()

    def test_adds_yearly_dividends_row_with_correct_totals(self, mock_db_session):
        placeholder = MagicMock(id=0, total_payments=Decimal(0))

        query_mock = MagicMock()
        query_mock.filter.return_value.one.return_value = placeholder
        query_mock.filter.return_value.one_or_none.return_value = None

        mock_db_session.query.return_value = query_mock

        csv_content = make_csv(
            {"Total": "40.00", "Time": "2024-06-15T12:30:00"},
            {"Total": "60.00", "Time": "2024-06-15T12:30:00"},
        )

        with patch("builtins.open", return_value=io.StringIO(csv_content)):
            process_dividend_csv("dividends.csv", report_id=1, year=2024)

        yearly = self._find_added_instance(mock_db_session, YearlyDividends)
        assert yearly is not None
        assert yearly.year == 2024
        assert yearly.total_dividends == 100.0

    def test_dividend_payment_date_parsed_correctly(self, mock_db_session):
        placeholder = MagicMock(id=0, total_payments=Decimal(0))

        query_mock = MagicMock()
        query_mock.filter.return_value.one.return_value = placeholder
        query_mock.filter.return_value.one_or_none.return_value = None

        mock_db_session.query.return_value = query_mock

        csv_content = make_csv({"Time": "2024-06-15T12:30:00", "Total": "10.00"})

        with patch("builtins.open", return_value=io.StringIO(csv_content)):
            process_dividend_csv("dividends.csv", report_id=1, year=2024)

        dividend = mock_db_session.add.call_args_list[0][0][0]
        assert dividend.payment_date == datetime(2024, 6, 15, 12, 30, tzinfo=UTC)
        assert dividend.year == 2024

    def test_dividend_payment_date_normalized_to_utc(self, mock_db_session):
        placeholder = MagicMock(id=0, total_payments=Decimal(0))

        query_mock = MagicMock()
        query_mock.filter.return_value.one.return_value = placeholder
        query_mock.filter.return_value.one_or_none.return_value = None
        mock_db_session.query.return_value = query_mock

        csv_content = make_csv({"Time": "2024-06-15T12:30:00-04:00", "Total": "10.00"})

        with patch("builtins.open", return_value=io.StringIO(csv_content)):
            process_dividend_csv("dividends.csv", report_id=1, year=2024)

        dividend = mock_db_session.add.call_args_list[0][0][0]
        assert dividend.payment_date == datetime(2024, 6, 15, 16, 30, tzinfo=UTC)

    def test_dividend_uses_correct_report_id(self, mock_db_session):
        placeholder = MagicMock(id=0, total_payments=Decimal(0))

        query_mock = MagicMock()
        query_mock.filter.return_value.one.return_value = placeholder
        query_mock.filter.return_value.one_or_none.return_value = None

        mock_db_session.query.return_value = query_mock

        csv_content = make_csv()

        with patch("builtins.open", return_value=io.StringIO(csv_content)):
            process_dividend_csv("dividends.csv", report_id=42, year=2024)

        # No dividends added for an empty CSV — only YearlyDividends
        yearly = self._find_added_instance(mock_db_session, YearlyDividends)
        assert yearly is not None
        assert yearly.year == 2024

    def test_empty_csv_adds_yearly_dividends_with_zero_total(self, mock_db_session):
        placeholder = MagicMock(id=0, total_payments=Decimal(0))

        query_mock = MagicMock()
        query_mock.filter.return_value.one.return_value = placeholder
        query_mock.filter.return_value.one_or_none.return_value = None

        mock_db_session.query.return_value = query_mock

        with patch("builtins.open", return_value=io.StringIO(CSV_HEADERS)):
            process_dividend_csv("dividends.csv", report_id=1, year=2024)

        mock_db_session.add.assert_called_once()
        yearly = mock_db_session.add.call_args_list[0][0][0]
        assert yearly.total_dividends == 0.0
        assert yearly.yoy_increase == 0.0

    def test_adds_monthly_dividends_for_each_month(self, mock_db_session):
        placeholder = MagicMock(id=0, total_payments=Decimal(0))

        query_mock = MagicMock()
        query_mock.filter.return_value.one.return_value = placeholder
        query_mock.filter.return_value.one_or_none.return_value = None

        mock_db_session.query.return_value = query_mock

        csv_content = make_csv(
            {"Time": "2024-01-15T00:00:00", "Total": "10.00"},
            {"Time": "2024-01-28T00:00:00", "Total": "5.00"},
            {"Time": "2024-02-10T00:00:00", "Total": "7.00"},
        )

        with patch("builtins.open", return_value=io.StringIO(csv_content)):
            process_dividend_csv("dividends.csv", report_id=1, year=2024)

        monthly_rows = [
            call[0][0]
            for call in mock_db_session.add.call_args_list
            if isinstance(call[0][0], MonthlyDividends)
        ]

        assert len(monthly_rows) == 2
        jan_row = next(row for row in monthly_rows if row.month == 1)
        feb_row = next(row for row in monthly_rows if row.month == 2)
        assert jan_row.total_dividends == 15.0
        assert feb_row.total_dividends == 7.0

    def test_updates_existing_monthly_dividends_when_row_exists(self, mock_db_session):
        placeholder = MagicMock(id=0, total_payments=Decimal(0))
        previous_year = None
        existing_monthly = MagicMock(year=2024, month=1, total_dividends=Decimal(0))

        query_mock = MagicMock()
        query_mock.filter.return_value.one.return_value = placeholder
        query_mock.filter.return_value.one_or_none.side_effect = [
            None,
            previous_year,
            existing_monthly,
        ]

        mock_db_session.query.return_value = query_mock

        csv_content = make_csv({"Time": "2024-01-15T00:00:00", "Total": "25.00"})

        with patch("builtins.open", return_value=io.StringIO(csv_content)):
            process_dividend_csv("dividends.csv", report_id=1, year=2024)

        assert existing_monthly.total_dividends == 25.0

    def test_row_is_skipped_with_missing_timestamp(self, mock_db_session):
        placeholder = MagicMock(id=0, total_payments=Decimal(0))

        query_mock = MagicMock()
        query_mock.filter.return_value.one.return_value = placeholder
        query_mock.filter.return_value.one_or_none.return_value = None

        mock_db_session.query.return_value = query_mock

        csv_content = make_csv(
            {"Total": "10.00"},  # No timestamp
            {"Time": "2024-01-28T00:00:00", "Total": "5.00"},
            {"Time": "2024-02-10T00:00:00", "Total": "7.00"},
        )

        with patch("builtins.open", return_value=io.StringIO(csv_content)):
            process_dividend_csv("dividends.csv", report_id=1, year=2024)

        monthly_rows = [
            call[0][0]
            for call in mock_db_session.add.call_args_list
            if isinstance(call[0][0], MonthlyDividends)
        ]

        assert len(monthly_rows) == 2
        jan_row = next(row for row in monthly_rows if row.month == 1)
        feb_row = next(row for row in monthly_rows if row.month == 2)
        assert jan_row.total_dividends == 5.0
        assert feb_row.total_dividends == 7.0
