from datetime import UTC, datetime

from utils.dividend_projection import project_portfolio_dividends


def test_projection_years_use_upcoming_calendar_years():
    projection = project_portfolio_dividends(
        current_portfolio_value=1000,
        current_yield=0.1,
        annual_contribution=50,
        years=3,
        dividend_growth_rate=0.02,
        capital_growth_rate=0.03,
    )

    assert [year.year for year in projection.years] == [
        datetime.now(tz=UTC).year + 1,
        datetime.now(tz=UTC).year + 2,
        datetime.now(tz=UTC).year + 3,
    ]


def test_years_until_contribution_milestone_remains_a_duration():
    projection = project_portfolio_dividends(
        current_portfolio_value=1000,
        current_yield=0.1,
        annual_contribution=50,
        years=3,
        dividend_growth_rate=0.02,
        capital_growth_rate=0.03,
    )

    assert projection.years_until_dividends_cover_contribution == 1


def test_year_one_dividends_include_monthly_contributions_and_reinvestment():
    projection = project_portfolio_dividends(
        current_portfolio_value=10_000,
        current_yield=0.065,
        annual_contribution=12_000,
        years=1,
        dividend_growth_rate=0,
        capital_growth_rate=0,
        reinvest=True,
    )

    assert projection.years[0].annual_dividend > 1_000
    assert projection.years[0].cumulative_contributions == 12_000


def test_reinvested_dividends_increase_later_months_income():
    common_arguments = {
        "current_portfolio_value": 10_000,
        "current_yield": 0.065,
        "annual_contribution": 12_000,
        "years": 1,
        "dividend_growth_rate": 0,
        "capital_growth_rate": 0,
    }

    reinvested = project_portfolio_dividends(**common_arguments, reinvest=True)
    not_reinvested = project_portfolio_dividends(**common_arguments, reinvest=False)

    assert reinvested.years[0].annual_dividend > not_reinvested.years[0].annual_dividend
