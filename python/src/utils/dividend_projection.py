"""
Dividend growth rate calculation and forward projection.

OVERVIEW OF THE MODEL
---------------------
The projection is built from four inputs, each estimated from the database
unless you pass it in explicitly:

  1. Starting yield         - forward run-rate income / current value
  2. Dividend growth rate   - median per-share growth across companies
  3. Capital growth rate    - money-weighted TOTAL return minus current yield
  4. Annual contribution    - recent average pace of deposits/transfers

Income is projected as a RUN-RATE (annual dividends the portfolio would pay
today at current payout levels) rather than as `value * yield`. That keeps
the two growth assumptions separate:
  - dividends per share grow at the dividend growth rate, and
  - the yield that NEW money buys at drifts by (1+g_div)/(1+g_cap),
    because prices rise at g_cap while payouts rise at g_div.
Multiplying a price-driven portfolio value by a payout-driven yield (the
earlier approach) compounds BOTH growth rates into income and double-counts.

GROWTH RATE METHODOLOGY
------------------------
Dividend growth is calculated on a per-share, per-company basis rather than
from total portfolio dividends. This matters because total dividends mix
two unrelated effects:
  1. Companies raising their per-share payout (real dividend growth)
  2. Buying more shares via contributions (portfolio growth, not
     dividend growth)

Per-share growth isolates effect (1), which is what should drive the
forward-looking growth assumption in the projection. Effect (2) is instead
captured naturally by the projection's own reinvestment/contribution logic
- see project_portfolio_dividends() below.

The first year of each CONSECUTIVE RUN of data for a company is excluded
from its growth calculation, since it is likely a partial year (position
opened mid-year, or re-opened after a gap), which would otherwise make the
following year's year-over-year figure look like an inflated dividend
"increase" that's really just ramp-up. Year-over-year transitions are only
measured between consecutive calendar years.

The final rate is the median across companies, taken per year and then
across years. Median (not mean) is used so that a small number of
structurally low-growth or dividend-cutting holdings don't dominate the
result - this answers "how is a typical holding doing" rather than
"how is my total income changing", which is a meaningfully different
question (total income growth is also affected by position sizing and
contributions). Inspect GrowthRateResult.yearly_medians: if many holdings
pay flat distributions (ETFs, REITs, funds) the median will sit near 0%.

KNOWN LIMITATIONS
-----------------
- Share counts for the forward-income estimate come from each company's most
  recent dividend row, so shares bought (or sold) since the last payment are
  not reflected. There is no holdings table in this module's data.
- If the account value includes cash or non-dividend assets, the yield (and
  therefore projected income) is diluted accordingly. Pass `current_yield`
  explicitly if you know the invested-only yield.
- Franking credits, FX and withholding tax are not modelled. Make sure
  `total_payment` is consistently gross or net.
"""

import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise

from database import db
from database.models import (
    AccountMetadata,
    AccountTransactions,
    Dividend,
    TransactionType,
)

# --------------------------------------------------------------------------
# Assumptions (tune here)
# --------------------------------------------------------------------------
DEFAULT_INFLATION_RATE = 0.03  # used for the "real" (today's money) figures only
DEFAULT_CAPITAL_GROWTH_RATE = 0.05  # fallback when history is too short for XIRR
MIN_HISTORY_DAYS_FOR_XIRR = 365  # annualising < 1 year of cash flows is very noisy
ACTIVE_HOLDING_WINDOW_DAYS = (
    400  # a company with no payment in this window is treated as exited
)
MIN_CONTRIBUTION_SPAN_YEARS = 1.0  # never annualise contributions over < 1 year
CONTRIBUTION_LOOKBACK_YEARS = 3.0
MIN_YEARS_FOR_GROWTH = 3  # per company

# Sanity bounds applied to AUTO-CALCULATED growth rates only (explicit
# arguments are never clamped). Keeps one noisy estimate from producing a
# nonsensical 10-year projection.
GROWTH_RATE_BOUNDS = (-0.05, 0.15)

_MIN_RATE = -0.99
_MAX_RATE = 10.0
_DAYS_PER_MONTH = 365.0 / 12


# --------------------------------------------------------------------------
# Result containers
# --------------------------------------------------------------------------
@dataclass
class GrowthRateResult:
    """Diagnostics behind the calculated dividend growth rate."""

    rate: float  # decimal fraction, e.g. 0.029 for 2.9%
    companies_used: int
    years_used: list[int]
    yearly_medians: dict[int, float] = field(default_factory=dict)
    observations: int = 0  # number of company-year growth figures used


@dataclass
class CapitalGrowthResult:
    """Diagnostics behind the calculated capital growth rate."""

    rate: float  # capital growth = total return - yield
    total_return: float | None  # money-weighted (XIRR) total return, if solvable
    yield_used: float
    history_days: int
    used_fallback: bool


@dataclass
class ProjectionYear:
    year: int  # calendar year in which this 12-month period ends
    period_end: date  # projection years are rolling 12-month windows from today
    portfolio_value: float
    annual_dividend: float
    yield_on_cost: (
        float  # annual_dividend / (starting value + cumulative contributions)
    )
    cumulative_contributions: float  # total contributed up to and including this year
    real_portfolio_value: float  # inflation-adjusted to today's money
    real_annual_dividend: float  # inflation-adjusted to today's money


@dataclass
class DividendProjection:
    """Everything a dashboard needs to render a dividend growth projection."""

    growth_rate: float
    growth_rate_companies_used: int
    capital_growth_rate: float
    inflation_rate: float
    starting_portfolio_value: float
    starting_yield: float
    annual_contribution: float
    reinvest: bool
    years: list[ProjectionYear]
    annualized_return: float = 0.0  # money-weighted (XIRR) return of the projection
    warnings: list[str] = field(default_factory=list)

    @property
    def final_year(self) -> ProjectionYear:
        return self.years[-1]

    @property
    def total_dividend_growth_pct(self) -> float:
        """Total % increase in annual dividend from year 1 to the final year."""
        first, last = self.years[0].annual_dividend, self.years[-1].annual_dividend
        if first <= 0:
            return 0.0
        return (last - first) / first

    @property
    def total_contributions(self) -> float:
        """Total amount contributed over the whole projection period."""
        return self.final_year.cumulative_contributions

    @property
    def investment_only_growth(self) -> float:
        """
        How much wealth grew from investment performance alone (capital
        growth + dividends), excluding money you simply added via
        contributions. Answers "did investing actually work", separate from
        "I also just put more money in".

        If dividends are NOT reinvested they leave the portfolio, so they
        are added back here - otherwise the no-reinvest case would look
        artificially worse.
        """
        growth = (
            self.final_year.portfolio_value
            - self.starting_portfolio_value
            - self.total_contributions
        )
        if not self.reinvest:
            growth += self.cumulative_dividends_received
        return growth

    @property
    def cumulative_dividends_received(self) -> float:
        """Total dividend income received across the entire projection period."""
        return sum(y.annual_dividend for y in self.years)

    @property
    def years_until_dividends_cover_contribution(self) -> int | None:
        """
        The first year in which annual_dividend >= annual_contribution -
        i.e. when your dividend income alone could fund your next year's
        contribution. Returns None if this never happens within the
        projected period, or if annual_contribution is 0 (the milestone
        isn't meaningful without a contribution to compare against).
        """
        if self.annual_contribution <= 0:
            return None
        for years_elapsed, y in enumerate(self.years, start=1):
            if y.annual_dividend >= self.annual_contribution:
                return years_elapsed
        return None

    def as_dict(self) -> dict:
        return {
            "growth_rate": round(self.growth_rate, 4),
            "growth_rate_pct": f"{self.growth_rate:.2%}",
            "growth_rate_companies_used": self.growth_rate_companies_used,
            "capital_growth_rate": round(self.capital_growth_rate, 4),
            "capital_growth_rate_pct": f"{self.capital_growth_rate:.2%}",
            "inflation_rate": round(self.inflation_rate, 4),
            "inflation_rate_pct": f"{self.inflation_rate:.2%}",
            "starting_portfolio_value": round(self.starting_portfolio_value, 2),
            "starting_yield_pct": f"{self.starting_yield:.2%}",
            "annual_contribution": round(self.annual_contribution, 2),
            "reinvest": self.reinvest,
            "total_dividend_growth_pct": f"{self.total_dividend_growth_pct:.1%}",
            "total_contributions": round(self.total_contributions, 2),
            "investment_only_growth": round(self.investment_only_growth, 2),
            "annualized_return": round(self.annualized_return, 4),
            "annualized_return_pct": f"{self.annualized_return:.2%}",
            "cumulative_dividends_received": round(
                self.cumulative_dividends_received, 2
            ),
            "years_until_dividends_cover_contribution": self.years_until_dividends_cover_contribution,
            "warnings": list(self.warnings),
            "final_year": {
                "year": self.final_year.year,
                "period_end": self.final_year.period_end.isoformat(),
                "portfolio_value": round(self.final_year.portfolio_value, 2),
                "annual_dividend": round(self.final_year.annual_dividend, 2),
                "real_portfolio_value": round(self.final_year.real_portfolio_value, 2),
                "real_annual_dividend": round(self.final_year.real_annual_dividend, 2),
            },
            "years": [
                {
                    "year": y.year,
                    "period_end": y.period_end.isoformat(),
                    "portfolio_value": round(y.portfolio_value, 2),
                    "annual_dividend": round(y.annual_dividend, 2),
                    "yield_on_cost_pct": f"{y.yield_on_cost:.2%}",
                    "cumulative_contributions": round(y.cumulative_contributions, 2),
                    "real_portfolio_value": round(y.real_portfolio_value, 2),
                    "real_annual_dividend": round(y.real_annual_dividend, 2),
                }
                for y in self.years
            ],
        }


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
def _today() -> date:
    return datetime.now(tz=UTC).date()


def _as_date(value) -> date:
    """Normalises a date or datetime column value to a plain date."""
    if isinstance(value, datetime):
        return value.date()
    return value


def _add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 Feb -> 28 Feb in a non-leap year
        return d.replace(year=d.year + years, day=28)


def _clamp(value: float, bounds: tuple[float, float]) -> float:
    return max(bounds[0], min(bounds[1], value))


# --------------------------------------------------------------------------
# XIRR
# --------------------------------------------------------------------------
def _xnpv(rate: float, cash_flows: list[tuple[date, float]], as_of: date) -> float:
    """
    Net value of dated cash flows, each compounded FORWARD to `as_of` at
    the given annual rate. The root of this function (as a function of
    rate) is the annualized rate that reconciles the cash flows with the
    final value - i.e. the money-weighted return (XIRR).
    """
    return sum(
        amount * (1 + rate) ** ((as_of - d).days / 365.0) for d, amount in cash_flows
    )


def _xnpv_derivative(
    rate: float, cash_flows: list[tuple[date, float]], as_of: date
) -> float:
    """Analytic derivative of _xnpv with respect to rate."""
    total = 0.0
    for d, amount in cash_flows:
        t = (as_of - d).days / 365.0
        total += amount * t * (1 + rate) ** (t - 1)
    return total


def _solve_xirr(
    cash_flows: list[tuple[date, float]], as_of: date, guess: float = 0.08
) -> float | None:
    """
    Solves for the rate where _xnpv(rate, cash_flows, as_of) == 0, using
    Newton's method (rate kept inside [-99%, 1000%] so the power never
    leaves the reals) with a bisection fallback for robustness.

    Returns None if no root can be found (too little data, or all cash
    flows on the same side of zero) so callers can choose a fallback
    instead of silently using a made-up number.
    """
    if not cash_flows:
        return None
    if not (any(a > 0 for _, a in cash_flows) and any(a < 0 for _, a in cash_flows)):
        return None

    rate = guess
    try:
        for _ in range(100):
            npv = _xnpv(rate, cash_flows, as_of)
            derivative = _xnpv_derivative(rate, cash_flows, as_of)
            if abs(derivative) < 1e-12:
                break
            new_rate = min(max(rate - npv / derivative, _MIN_RATE), _MAX_RATE)
            if abs(new_rate - rate) < 1e-9:
                return new_rate
            rate = new_rate
    except (OverflowError, ZeroDivisionError):
        pass

    # Newton's method didn't converge cleanly - fall back to bisection
    # over a wide, sane range for an investment return.
    try:
        lo, hi = _MIN_RATE, _MAX_RATE
        f_lo, f_hi = _xnpv(lo, cash_flows, as_of), _xnpv(hi, cash_flows, as_of)
        if f_lo * f_hi > 0:
            return None  # can't bracket a root
        for _ in range(200):
            mid = (lo + hi) / 2
            f_mid = _xnpv(mid, cash_flows, as_of)
            if abs(f_mid) < 1e-6:
                return mid
            if f_lo * f_mid < 0:
                hi = mid
            else:
                lo, f_lo = mid, f_mid
        return (lo + hi) / 2
    except OverflowError:
        return None


# --------------------------------------------------------------------------
# Account data
# --------------------------------------------------------------------------
def get_current_portfolio_value() -> float:
    """
    Reads the current account value from AccountMetadata.

    Returns 0.0 if no account metadata row exists, or if the stored value
    is not positive.
    """
    account = db.session.query(AccountMetadata).first()
    if account is None or account.account_value <= 0:
        return 0.0
    return float(account.account_value)


def _collect_account_cash_flows() -> list[tuple[date, float]]:
    """
    All external money movements as investor-perspective cash flows:
    money INTO the account is negative, money OUT is positive.

    DEPOSIT and TRANSFER rows are both included (the contribution
    calculation counts both, so holdings that arrived by in-kind transfer
    must appear here too or they'd look like free growth). A negative
    amount on those rows is treated as money leaving the account, and a
    WITHDRAWAL transaction type is used if the enum defines one.
    """
    types = [TransactionType.DEPOSIT, TransactionType.TRANSFER]
    withdrawal = getattr(TransactionType, "WITHDRAWAL", None)
    if withdrawal is not None:
        types.append(withdrawal)

    rows = (
        db.session.query(AccountTransactions)
        .filter(AccountTransactions.transaction_type.in_(types))
        .all()
    )

    flows: list[tuple[date, float]] = []
    for row in rows:
        amount = float(row.transaction_amount)
        if amount == 0:
            continue
        if withdrawal is not None and row.transaction_type == withdrawal:
            amount = -abs(amount)
        flows.append((_as_date(row.transaction_date), -amount))
    return flows


# --------------------------------------------------------------------------
# Yield
# --------------------------------------------------------------------------
def _estimate_payments_per_year(dates: list[date]) -> int | None:
    """Estimates payment frequency (1-12 per year) from the median gap."""
    if len(dates) < 2:
        return None
    gaps = [(b - a).days for a, b in pairwise(dates) if (b - a).days > 0]
    if not gaps:
        return None
    median_gap = statistics.median(gaps)
    return max(1, min(12, round(365 / median_gap)))


def calculate_forward_annual_income() -> float:
    """
    Estimates annual dividend income at CURRENT payout levels (a forward
    run-rate), per company:

      forward dividend/share = latest regular payment * payments per year
      forward income         = forward dividend/share * shares at latest payment

    This avoids two biases in a plain trailing-12-month figure:
      - positions opened part-way through the year have only paid for part
        of it, and
      - payouts that have since been raised are still shown at old levels.

    A one-off outlier (latest payment more than 2x the median of recent
    payments) is treated as a special dividend and replaced with the
    median. Companies with no payment in the last ACTIVE_HOLDING_WINDOW_DAYS
    are treated as no longer held / no longer paying. A company with a
    single payment in the window is assumed to pay once per year.
    """
    today = _today()
    window_start = today - timedelta(days=ACTIVE_HOLDING_WINDOW_DAYS)

    rows = (
        db.session.query(Dividend).filter(Dividend.payment_date >= window_start).all()
    )

    # Merge rows for the same company on the same day (e.g. multiple lots)
    merged: dict[int, dict[date, list[float]]] = defaultdict(dict)
    for d in rows:
        if d.number_of_shares is None or d.number_of_shares <= 0:
            continue
        pay_date = _as_date(d.payment_date)
        entry = merged[d.company_id].setdefault(pay_date, [0.0, 0.0])
        entry[0] += float(d.total_payment)
        entry[1] += float(d.number_of_shares)

    total_income = 0.0
    for by_date in merged.values():
        dates = sorted(by_date)
        dps = [by_date[d][0] / by_date[d][1] for d in dates]
        shares = by_date[dates[-1]][1]

        freq = _estimate_payments_per_year(dates)
        latest_dps = dps[-1]
        if freq is None:
            forward_dps = latest_dps
        else:
            typical = statistics.median(dps)
            if len(dps) >= 3 and latest_dps > 2 * typical:
                latest_dps = typical  # likely a special dividend
            forward_dps = latest_dps * freq

        total_income += forward_dps * shares

    return total_income


def calculate_current_yield(
    portfolio_value: float | None = None, method: str = "forward"
) -> float:
    """
    Calculates current portfolio yield as annual dividend income divided by
    current portfolio value.

    method="forward" (default): income is the forward run-rate from
        calculate_forward_annual_income() - the right starting point for a
        forward projection, because it reflects current share counts and
        current payout levels.
    method="ttm": trailing-12-month dividends received. This UNDERSTATES
        forward yield for a growing, contributing portfolio, because
        recently purchased shares are in the denominator at full value but
        have only paid part of the trailing year.

    If portfolio_value is not provided, it's read via get_current_portfolio_value().
    Returns 0.0 if there's no dividend history or no portfolio value
    available.
    """
    if method not in ("forward", "ttm"):
        raise ValueError(f"unknown yield method: {method!r}")

    if portfolio_value is None:
        portfolio_value = get_current_portfolio_value()

    if portfolio_value <= 0:
        return 0.0

    if method == "forward":
        return calculate_forward_annual_income() / portfolio_value

    cutoff_date = _today() - timedelta(days=365)
    ttm_dividends = (
        db.session.query(Dividend).filter(Dividend.payment_date >= cutoff_date).all()
    )
    total_ttm = sum(float(d.total_payment) for d in ttm_dividends)
    return total_ttm / portfolio_value


# --------------------------------------------------------------------------
# Capital growth
# --------------------------------------------------------------------------
def calculate_capital_growth_details(
    current_portfolio_value: float | None = None,
    current_yield: float | None = None,
) -> CapitalGrowthResult:
    """
    Estimates the portfolio's annualized capital growth rate (price
    appreciation only) as total return minus current yield.

    Method (money-weighted return / XIRR):
      1. Every external money movement (deposits, transfers in, and any
         withdrawals / transfers out) is a dated cash flow.
      2. The CURRENT FULL account value is the final cash flow. Dividends
         are NOT subtracted: they are either still in the account (cash or
         reinvested, so already inside the value) or were withdrawn (and so
         appear as a withdrawal). Subtracting their nominal sum would
         double-count in both cases.
      3. Solving for the single annual rate that reconciles the flows gives
         the TOTAL return. Capital growth is that minus the current yield,
         since the projection adds dividends separately.

    If there is less than MIN_HISTORY_DAYS_FOR_XIRR of history (annualising
    a few months is extremely noisy) or no root exists, the result falls
    back to DEFAULT_CAPITAL_GROWTH_RATE and `used_fallback` is True.
    """
    if current_portfolio_value is None:
        current_portfolio_value = get_current_portfolio_value()
    if current_yield is None:
        current_yield = calculate_current_yield(current_portfolio_value)

    def fallback(history_days: int = 0) -> CapitalGrowthResult:
        return CapitalGrowthResult(
            rate=DEFAULT_CAPITAL_GROWTH_RATE,
            total_return=None,
            yield_used=current_yield,
            history_days=history_days,
            used_fallback=True,
        )

    if current_portfolio_value <= 0:
        return fallback()

    cash_flows = _collect_account_cash_flows()
    if not cash_flows:
        return fallback()

    today = _today()
    history_days = (today - min(d for d, _ in cash_flows)).days
    if history_days < MIN_HISTORY_DAYS_FOR_XIRR:
        return fallback(history_days)

    cash_flows.append((today, current_portfolio_value))
    total_return = _solve_xirr(cash_flows, today)
    if total_return is None:
        return fallback(history_days)

    return CapitalGrowthResult(
        rate=total_return - current_yield,
        total_return=total_return,
        yield_used=current_yield,
        history_days=history_days,
        used_fallback=False,
    )


def calculate_capital_growth_rate(
    current_portfolio_value: float | None = None,
    current_yield: float | None = None,
) -> float:
    """Convenience wrapper returning just the rate (decimal fraction)."""
    return calculate_capital_growth_details(
        current_portfolio_value=current_portfolio_value,
        current_yield=current_yield,
    ).rate


# --------------------------------------------------------------------------
# Dividend growth
# --------------------------------------------------------------------------
def calculate_dividend_growth_rate(
    exclude_current_year: bool = True,
) -> GrowthRateResult:
    """
    Calculates the median per-share dividend growth rate across all
    companies with enough history to measure (3+ years of data, with at
    least one pair of consecutive years after the first, partial year).

    Returns a GrowthRateResult with the rate as a decimal fraction
    (e.g. 0.029 for 2.9%), plus diagnostics for display/debugging.
    """
    dividends = db.session.query(Dividend).all()
    if not dividends:
        return GrowthRateResult(rate=0.0, companies_used=0, years_used=[])

    current_year = _today().year

    dps_by_company_year: dict[int, dict[int, float]] = defaultdict(
        lambda: defaultdict(float)
    )
    for d in dividends:
        if exclude_current_year and d.year >= current_year:
            # Current year is likely incomplete - comparing a partial
            # year against a prior full year would be misleading.
            continue
        if d.number_of_shares is None or d.number_of_shares <= 0:
            continue
        dps = float(d.total_payment) / d.number_of_shares
        dps_by_company_year[d.company_id][d.year] += dps

    growth_by_year: dict[int, list[float]] = defaultdict(list)
    companies_used = 0
    observations = 0

    for year_dps in dps_by_company_year.values():
        years = sorted(year_dps.keys())
        if len(years) < MIN_YEARS_FOR_GROWTH:
            continue

        used = False
        run_start = years[0]
        for prev_year, curr_year in pairwise(years):
            if curr_year != prev_year + 1:
                # Gap in history (sold and re-bought, or stopped paying):
                # the first year after a gap is likely partial again.
                run_start = curr_year
                continue
            if prev_year == run_start:
                # First year of a run is likely partial - don't use it as
                # the base of a year-over-year comparison.
                continue
            prev_dps, curr_dps = year_dps[prev_year], year_dps[curr_year]
            if prev_dps <= 0:
                continue
            growth_by_year[curr_year].append((curr_dps - prev_dps) / prev_dps)
            observations += 1
            used = True

        if used:
            companies_used += 1

    if not growth_by_year:
        return GrowthRateResult(rate=0.0, companies_used=0, years_used=[])

    yearly_medians = {
        year: statistics.median(rates) for year, rates in growth_by_year.items()
    }
    overall_rate = statistics.median(yearly_medians.values())

    return GrowthRateResult(
        rate=overall_rate,
        companies_used=companies_used,
        years_used=sorted(yearly_medians.keys()),
        yearly_medians=yearly_medians,
        observations=observations,
    )


# --------------------------------------------------------------------------
# Contributions
# --------------------------------------------------------------------------
def calculate_average_annual_contributions(
    lookback_years: float | None = CONTRIBUTION_LOOKBACK_YEARS,
    exclude_initial_deposit: bool = True,
) -> float:
    """
    Calculates the average annual contribution amount from DEPOSIT and
    TRANSFER transactions.

    Design choices:
      - Divides by calendar span, not "number of years with a contribution"
        - a year with no contributions should pull the average down, since
        the goal is "what's my actual pace of contributing".
      - Only the last `lookback_years` are considered (None = all history),
        so the figure reflects the CURRENT pace rather than the whole
        lifetime.
      - The initial deposit (all contributions on the first contribution
        date) is excluded by default: an opening lump sum isn't a
        recurring contribution and would badly inflate the average. If the
        account has only ever had that one contribution date, there is no
        recurring pace and 0.0 is returned.
      - The span is never shorter than MIN_CONTRIBUTION_SPAN_YEARS, so a few
        recent deposits aren't multiplied up into an annual figure.

    Returns 0.0 if there are no contributions on record.
    """
    rows = (
        db.session.query(AccountTransactions)
        .filter(
            AccountTransactions.transaction_type.in_(
                [TransactionType.DEPOSIT, TransactionType.TRANSFER]
            )
        )
        .filter(AccountTransactions.transaction_amount >= 0)
        .all()
    )
    if not rows:
        return 0.0

    items = sorted(
        (_as_date(r.transaction_date), float(r.transaction_amount)) for r in rows
    )
    today = _today()
    first_date = items[0][0]

    if exclude_initial_deposit:
        if len({d for d, _ in items}) == 1:
            return 0.0
        items = [(d, a) for d, a in items if d != first_date]

    span_start = first_date
    if lookback_years:
        window_start = today - timedelta(days=lookback_years * 365)
        items = [(d, a) for d, a in items if d >= window_start]
        span_start = max(first_date, window_start)

    total = sum(a for _, a in items)
    years_span = max((today - span_start).days / 365.0, MIN_CONTRIBUTION_SPAN_YEARS)
    return total / years_span


# --------------------------------------------------------------------------
# Projection
# --------------------------------------------------------------------------
def project_portfolio_dividends(
    current_portfolio_value: float | None = None,
    current_yield: float | None = None,
    annual_contribution: float | None = None,
    years: int = 10,
    dividend_growth_rate: float | None = None,
    capital_growth_rate: float | None = None,
    inflation_rate: float = DEFAULT_INFLATION_RATE,
    reinvest: bool = True,
) -> DividendProjection:
    """
    Projects portfolio value and annual dividend income.

    Projection years are rolling 12-month windows starting today; each
    ProjectionYear carries its `period_end` date, and `year` is the calendar
    year in which that window ends.

    Annual contributions are invested in equal monthly amounts. Each
    projected year's annual_dividend sums monthly income across that year;
    reinvested dividends and capital/dividend growth compound monthly.

    Income is tracked as a run-rate (see module docstring):
      - existing holdings' income grows at dividend_growth_rate,
      - new money (contributions, reinvested dividends) buys income at the
        prevailing market yield, which drifts by (1+g_div)/(1+g_cap).

    Without capital_growth_rate the projection would only reflect dividends
    and contributions, understating real-world growth, since share price
    appreciation is usually the dominant driver of portfolio value.

    Inputs left as None are derived automatically:
      current_portfolio_value -> get_current_portfolio_value()
      current_yield           -> calculate_current_yield() (forward run-rate)
      annual_contribution     -> calculate_average_annual_contributions()
                                 (pass 0 explicitly for "no contributions")
      dividend_growth_rate    -> calculate_dividend_growth_rate()
      capital_growth_rate     -> calculate_capital_growth_details()
    Auto-derived growth rates are clamped to GROWTH_RATE_BOUNDS; explicit
    arguments are used as given. Anything estimated, clamped or defaulted is
    reported in DividendProjection.warnings.

    inflation_rate is used only to compute real_portfolio_value and
    real_annual_dividend on each ProjectionYear. It does not affect the
    nominal projection math at all.
    """
    if years < 1:
        raise ValueError("years must be at least 1")

    warnings: list[str] = []

    if current_portfolio_value is None:
        current_portfolio_value = get_current_portfolio_value()
    if current_portfolio_value <= 0:
        warnings.append("Current portfolio value is zero or missing.")

    if current_yield is None:
        current_yield = calculate_current_yield(portfolio_value=current_portfolio_value)

    if annual_contribution is None:
        annual_contribution = calculate_average_annual_contributions()

    growth_result = None
    if dividend_growth_rate is None:
        growth_result = calculate_dividend_growth_rate()
        dividend_growth_rate = growth_result.rate
        if growth_result.companies_used == 0:
            warnings.append(
                "Not enough dividend history to estimate dividend growth; using 0%."
            )
        clamped = _clamp(dividend_growth_rate, GROWTH_RATE_BOUNDS)
        if clamped != dividend_growth_rate:
            warnings.append(
                f"Dividend growth {dividend_growth_rate:.2%} clamped to {clamped:.2%}."
            )
            dividend_growth_rate = clamped

    if capital_growth_rate is None:
        details = calculate_capital_growth_details(
            current_portfolio_value=current_portfolio_value,
            current_yield=current_yield,
        )
        capital_growth_rate = details.rate
        if details.used_fallback:
            warnings.append(
                f"Not enough deposit history ({details.history_days} days) to "
                f"estimate capital growth; using default "
                f"{DEFAULT_CAPITAL_GROWTH_RATE:.1%}."
            )
        clamped = _clamp(capital_growth_rate, GROWTH_RATE_BOUNDS)
        if clamped != capital_growth_rate:
            warnings.append(
                f"Capital growth {capital_growth_rate:.2%} clamped to {clamped:.2%}."
            )
            capital_growth_rate = clamped

    if capital_growth_rate <= -1:
        raise ValueError("capital_growth_rate must be greater than -100%")

    today = _today()
    portfolio_value = float(current_portfolio_value)
    income_run_rate = portfolio_value * current_yield  # annual $ at today's payouts
    market_yield = current_yield  # yield that new money buys at
    cumulative_contributions = 0.0
    monthly_contribution = annual_contribution / 12

    monthly_capital_factor = (1 + capital_growth_rate) ** (1 / 12)
    monthly_dividend_factor = (1 + dividend_growth_rate) ** (1 / 12)
    monthly_yield_drift = ((1 + dividend_growth_rate) / (1 + capital_growth_rate)) ** (
        1 / 12
    )

    def offset(month: int) -> date:
        return today + timedelta(days=round(month * _DAYS_PER_MONTH))

    cash_flows: list[tuple[date, float]] = []
    if portfolio_value > 0:
        cash_flows.append((today, -portfolio_value))

    projection_years: list[ProjectionYear] = []

    for years_elapsed in range(1, years + 1):
        annual_dividend = 0.0

        for month in range(12):
            month_index = (years_elapsed - 1) * 12 + month

            if monthly_contribution:
                portfolio_value += monthly_contribution
                income_run_rate += monthly_contribution * market_yield
                cash_flows.append((offset(month_index), -monthly_contribution))

            monthly_dividend = income_run_rate / 12
            annual_dividend += monthly_dividend

            if reinvest:
                portfolio_value += monthly_dividend
                income_run_rate += monthly_dividend * market_yield
            else:
                cash_flows.append((offset(month_index + 1), monthly_dividend))

            portfolio_value *= monthly_capital_factor
            income_run_rate *= monthly_dividend_factor
            market_yield *= monthly_yield_drift

        cumulative_contributions += annual_contribution
        inflation_factor = (1 + inflation_rate) ** years_elapsed
        period_end = _add_years(today, years_elapsed)
        invested_capital = current_portfolio_value + cumulative_contributions

        projection_years.append(
            ProjectionYear(
                year=period_end.year,
                period_end=period_end,
                portfolio_value=portfolio_value,
                annual_dividend=annual_dividend,
                yield_on_cost=(
                    annual_dividend / invested_capital if invested_capital > 0 else 0.0
                ),
                cumulative_contributions=cumulative_contributions,
                real_portfolio_value=portfolio_value / inflation_factor,
                real_annual_dividend=annual_dividend / inflation_factor,
            )
        )

    end_date = offset(years * 12)
    cash_flows.append((end_date, portfolio_value))
    annualized_return = _solve_xirr(cash_flows, end_date) or 0.0

    return DividendProjection(
        growth_rate=dividend_growth_rate,
        growth_rate_companies_used=growth_result.companies_used if growth_result else 0,
        capital_growth_rate=capital_growth_rate,
        inflation_rate=inflation_rate,
        starting_portfolio_value=current_portfolio_value,
        starting_yield=current_yield,
        annual_contribution=annual_contribution,
        reinvest=reinvest,
        years=projection_years,
        annualized_return=annualized_return,
        warnings=warnings,
    )


if __name__ == "__main__":
    import json

    from app.config import config
    from flask import Flask

    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config["DEVELOPMENT"])
    db.init_app(app)

    with app.app_context():
        # Print the inputs first - if the projection looks off, these four
        # numbers (plus the contribution) are where to look.
        print("yield (forward):", f"{calculate_current_yield():.2%}")
        print("yield (ttm):    ", f"{calculate_current_yield(method='ttm'):.2%}")
        print("capital growth: ", calculate_capital_growth_details())
        print("dividend growth:", calculate_dividend_growth_rate())
        print(
            "avg annual contribution:",
            round(calculate_average_annual_contributions(), 2),
        )

        projection = project_portfolio_dividends(
            annual_contribution=10000,
            years=10,
        )
        print(json.dumps(projection.as_dict(), indent=2))
