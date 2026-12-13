import csv
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal

from database.db import db
from database.models import (
    Company,
    Dividend,
    MonthlyDividends,
    YearlyDividends,
)


def _validate_dividend_csv_headers(fieldnames: Sequence[str] | None) -> None:
    required_fields = {
        "Name",
        "No. of shares",
        "Total",
        "Currency (Total)",
        "Currency (Price / share)",
    }
    missing_fields = required_fields - set(fieldnames or [])
    if missing_fields:
        raise ValueError(
            f"Dividend CSV is missing required columns: {', '.join(missing_fields)}"
        )


def _read_dividend_rows(file_path: str) -> list[dict[str, str]]:
    with open(file_path, "r") as file:
        reader = csv.DictReader(file)
        _validate_dividend_csv_headers(reader.fieldnames)
        return list(reader)


def get_dividend_csv_currency(
    file_path: str, expected_currency: str | None = None
) -> str | None:
    """Validate and return the single payout currency used by a dividend report."""
    rows = _read_dividend_rows(file_path)
    return _validate_dividend_rows_currency(rows, expected_currency)


def _validate_dividend_rows_currency(
    rows: list[dict[str, str]], expected_currency: str | None = None
) -> str | None:
    currencies = set()
    for row in rows:
        if not any(row.values()):
            continue

        currency = (row.get("Currency (Total)") or "").strip().upper()
        if len(currency) != 3 or not currency.isalpha():
            raise ValueError("Dividend CSV row is missing a valid Currency (Total)")

        price_currency = (row.get("Currency (Price / share)") or "").strip().upper()
        if len(price_currency) != 3 or not price_currency.isalpha():
            raise ValueError(
                "Dividend CSV row is missing a valid Currency (Price / share)"
            )

        withholding_tax = (row.get("Withholding tax") or "").strip()
        withholding_currency = (
            (row.get("Currency (Withholding tax)") or "").strip().upper()
        )
        if withholding_tax and (
            len(withholding_currency) != 3 or not withholding_currency.isalpha()
        ):
            raise ValueError(
                "Dividend CSV row is missing a valid Currency (Withholding tax)"
            )
        currencies.add(currency)

    if not currencies:
        return expected_currency.upper() if expected_currency else None

    if len(currencies) != 1:
        raise ValueError(
            "Dividend CSV contains multiple payout currencies: "
            + ", ".join(sorted(currencies))
        )

    currency = currencies.pop()
    if expected_currency and currency != expected_currency.upper():
        raise ValueError(
            f"Dividend CSV payout currency {currency} does not match "
            f"account currency {expected_currency.upper()}"
        )
    return currency


def process_dividend_csv(
    file_path: str,
    report_id: int,
    year: int,
    expected_currency: str | None = None,
) -> None:
    with open(file_path, "r") as file:
        reader = csv.DictReader(file)
        _validate_dividend_csv_headers(reader.fieldnames)
        rows = [row for row in reader if any(row.values())]

        report_currency = _validate_dividend_rows_currency(rows, expected_currency)
        if rows and report_currency is None:
            raise ValueError("Dividend CSV contains no payout currency")

        placeholder_company = (
            db.session.query(Company).filter(Company.ticker == "UNKNOWN").one()
        )
        total_count: float = 0.0
        monthly_totals: dict[tuple[int, int], Decimal] = {}
        for row in rows:
            company = (
                db.session.query(Company)
                .filter(Company.name == row["Name"])
                .one_or_none()
            )

            payment_timestamp = row.get("Time (UTC)") or row.get("Time")
            if not payment_timestamp or payment_timestamp == "None":
                # Without a timestamp we cant determine the date to create a db record
                continue

            payment_datetime = datetime.fromisoformat(payment_timestamp)
            if payment_datetime.tzinfo is None:
                payment_datetime = payment_datetime.replace(tzinfo=UTC)
            else:
                payment_datetime = payment_datetime.astimezone(UTC)

            payment_year = payment_datetime.year
            payment_month = payment_datetime.month

            total_amount = Decimal(row["Total"])

            total_count += float(total_amount)
            month_key = (payment_year, payment_month)
            monthly_totals[month_key] = (
                monthly_totals.get(month_key, Decimal(0)) + total_amount
            )

            dividend = Dividend(
                report_id=report_id,
                company_id=company.id if company else placeholder_company.id,
                payment_date=payment_datetime,
                year=payment_year,
                total_payment=total_amount,
                total_payment_currency=report_currency,
                number_of_shares=row["No. of shares"],
                price_share_currency=row["Currency (Price / share)"].strip().upper(),
                exchange_rate=(
                    Decimal(row["Exchange rate"]) if row.get("Exchange rate") else None
                ),
                withholding_tax=(
                    Decimal(row["Withholding tax"])
                    if row.get("Withholding tax")
                    else None
                ),
                withholding_tax_currency=(
                    (row.get("Currency (Withholding tax)") or "").strip().upper()
                    or None
                ),
            )

            db.session.add(dividend)
            if company:
                company.total_payments += dividend.total_payment
            else:
                placeholder_company.total_payments += dividend.total_payment

        previous_year_count = (
            db.session.query(YearlyDividends.total_dividends)
            .filter(YearlyDividends.year == year - 1)
            .one_or_none()
        )
        percentage_increase: float = 0.0

        if previous_year_count and float(previous_year_count.total_dividends) > 0:
            previous_total = float(previous_year_count.total_dividends)
            percentage_increase = (
                (total_count - previous_total) / previous_total
            ) * 100

        db.session.add(
            YearlyDividends(
                year=year,
                total_dividends=total_count,
                yoy_increase=percentage_increase,
            )
        )

        for (month_year, month), month_total in monthly_totals.items():
            monthly_dividend = (
                db.session.query(MonthlyDividends)
                .filter(
                    MonthlyDividends.year == month_year,
                    MonthlyDividends.month == month,
                )
                .one_or_none()
            )

            if monthly_dividend:
                monthly_dividend.total_dividends = month_total
            else:
                db.session.add(
                    MonthlyDividends(
                        year=month_year,
                        month=month,
                        total_dividends=month_total,
                    )
                )

        db.session.commit()
