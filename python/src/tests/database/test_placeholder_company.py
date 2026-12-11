from datetime import date
from unittest.mock import MagicMock, patch

from database import ensure_placeholder_company
from database.models import Company


def test_ensure_placeholder_company_creates_missing_company() -> None:
    session = MagicMock()
    session.query.return_value.filter.return_value.first.return_value = None

    with patch("database.db.db.session", session):
        ensure_placeholder_company()

    session.query.assert_called_once_with(Company)
    query_filter = session.query.return_value.filter
    query_filter.assert_called_once()
    filter_expression = query_filter.call_args.args[0]
    assert filter_expression.left.name == "ticker"
    assert filter_expression.right.value == "UNKNOWN"
    query_filter.return_value.first.assert_called_once_with()
    session.add.assert_called_once()
    placeholder = session.add.call_args.args[0]
    assert isinstance(placeholder, Company)
    assert placeholder.ticker == "UNKNOWN"
    assert placeholder.name == "Closed/Unknown Position"
    assert placeholder.quantity == 0.0
    assert placeholder.initial_buy_date == date(2000, 1, 1)
    assert placeholder.average_buy_price == 0.0
    assert placeholder.total_payments == 0.0
    session.commit.assert_called_once_with()


def test_ensure_placeholder_company_does_not_duplicate_existing_company() -> None:
    existing_company = Company(
        ticker="UNKNOWN",
        name="Closed/Unknown Position",
        quantity=0.0,
        initial_buy_date=date(2000, 1, 1),
        average_buy_price=0.0,
        total_payments=0.0,
    )
    session = MagicMock()
    session.query.return_value.filter.return_value.first.return_value = existing_company

    with patch("database.db.db.session", session):
        ensure_placeholder_company()

    session.query.assert_called_once_with(Company)
    query_filter = session.query.return_value.filter
    query_filter.assert_called_once()
    filter_expression = query_filter.call_args.args[0]
    assert filter_expression.left.name == "ticker"
    assert filter_expression.right.value == "UNKNOWN"
    query_filter.return_value.first.assert_called_once_with()
    session.add.assert_not_called()
    session.commit.assert_not_called()
