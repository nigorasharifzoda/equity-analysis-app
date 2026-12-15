# This file does all the calculations. It shows nothing on the page and
# downloads nothing, so it is easy to test (see tests/test_app.py).
import math

import pandas as pd


# ---------- SMALL HELPER FUNCTIONS ----------
def get_value(table, row, date):
    """Read one number from a statement. Return None if it is missing."""
    if date is None or row not in table.index or date not in table.columns:
        return None
    value = table.loc[row, date]
    # isfinite is False for empty and for endless numbers.
    return float(value) if math.isfinite(value) else None


def divide(top, bottom):
    """Divide two numbers. Return None if that is not possible.

    We also return None when the bottom number is zero or negative.
    For example, ROE makes no sense if a company has negative equity.
    """
    if top is None or bottom is None or bottom <= 0:
        return None
    return top / bottom


def as_percent(value):
    """Turn 0.253 into the text '25.3%'."""
    return "Not available" if value is None else f"{value * 100:.1f}%"


def as_number(value):
    """Turn 1.2345 into the text '1.23'."""
    return "Not available" if value is None else f"{value:.2f}"


def millions(value):
    """Turn 1234567890 into the text '1,235'."""
    return "Missing" if value is None else f"{value / 1_000_000:,.0f}"


def find_years(income):
    """Find the newest year that has data, and the year before it."""
    # Yahoo sometimes adds an almost empty year, so we only keep
    # the years where net income is filled in.
    if "Net Income" not in income.index:
        return None, None
    dates = sorted(income.loc["Net Income"].dropna().index, reverse=True)
    if not dates:
        return None, None

    latest = dates[0]
    previous = None
    # Check that the second date really is about one year earlier.
    if len(dates) > 1 and 350 <= (latest - dates[1]).days <= 380:
        previous = dates[1]
    return latest, previous


# ---------- RATIOS ----------
def get_revenue(income, date):
    """Find the revenue of one year, and say where it came from."""
    # Way 1: the "Total Revenue" row. Yahoo does not always fill it in.
    total = get_value(income, "Total Revenue", date)
    if total is not None:
        return total, "Total Revenue"

    # Way 2: gross profit + cost of revenue. This adds up to total revenue.
    profit = get_value(income, "Gross Profit", date)
    cost = get_value(income, "Cost Of Revenue", date)
    if profit is not None and cost is not None:
        return profit + cost, "Gross Profit + Cost Of Revenue"

    # Way 3: "Operating Revenue". For some companies it is very different from
    # total revenue, so we only use it when nothing else works (e.g. banks).
    return get_value(income, "Operating Revenue", date), "Operating Revenue"


def get_debt(balance, date):
    """Find the total debt, and say where it came from."""
    total = get_value(balance, "Total Debt", date)
    if total is not None:
        return total, "Total Debt"

    # Sometimes the total is missing but the two parts are there (Exxon 2025).
    parts = []
    for part in ("Long Term Debt", "Current Debt"):
        # The row with leases is more complete, so we try it first.
        value = get_value(balance, f"{part} And Capital Lease Obligation", date)
        if value is None:
            value = get_value(balance, part, date)
        parts.append(value)
    if None in parts:
        return None, "missing"
    return sum(parts), "Long Term Debt + Current Debt"


# An extra number that we only need when last year's revenue has to come from
# another row than this year's revenue.
GROWTH_FIGURE = "Operating revenue (only for growth)"


def get_figures(income, balance, latest, previous):
    """Pick the numbers we need out of the two statements.

    Returns the numbers and a text that says where revenue and debt came from.
    """
    revenue, revenue_source = get_revenue(income, latest)
    old_revenue, old_source = get_revenue(income, previous)
    debt, debt_source = get_debt(balance, latest)

    figures = {
        "Revenue": revenue,
        "Revenue (previous year)": old_revenue,
        "Gross profit": get_value(income, "Gross Profit", latest),
        "Net income": get_value(income, "Net Income", latest),
        "Total assets": get_value(balance, "Total Assets", latest),
        "Shareholders' equity": get_value(balance, "Stockholders Equity", latest),
        "Total debt": debt,
        "Current assets": get_value(balance, "Current Assets", latest),
        "Current liabilities": get_value(balance, "Current Liabilities", latest),
    }

    # Total revenue and gross profit + cost mean the same, so they can be
    # compared. Operating revenue is different: then it must be used for both years.
    uses_operating = [s == "Operating Revenue" for s in (revenue_source, old_source)]
    if previous is not None and uses_operating[0] != uses_operating[1]:
        figures[GROWTH_FIGURE] = get_value(income, "Operating Revenue", latest)
        figures["Revenue (previous year)"] = get_value(income, "Operating Revenue", previous)

    return figures, f"Revenue: {revenue_source}. Debt: {debt_source}."


def get_yearly_figures(income, balance):
    """Collect the numbers for all available years, oldest year first."""
    if "Net Income" not in income.index:
        return {}
    yearly = {}
    for date in sorted(income.loc["Net Income"].dropna().index):
        figures, _ = get_figures(income, balance, date, None)
        del figures["Revenue (previous year)"]  # every year has its own column
        # The sources can be different for each year, so we show them too.
        figures["Source of revenue"] = get_revenue(income, date)[1]
        figures["Source of debt"] = get_debt(balance, date)[1]
        yearly[date] = figures
    return yearly


# The seven ratios. For each one we write down:
#   formula      - the text shown to the user
#   format       - the function that turns the number into text
#   lower_better - True if a LOWER number is better (only debt-to-equity)
RATIOS = {
    "Revenue growth": {
        "formula": "(Revenue this year − Revenue last year) ÷ Revenue last year",
        "format": as_percent,
        "lower_better": False,
    },
    "Gross margin": {
        "formula": "Gross profit ÷ Revenue",
        "format": as_percent,
        "lower_better": False,
    },
    "Net profit margin": {
        "formula": "Net income ÷ Revenue",
        "format": as_percent,
        "lower_better": False,
    },
    "ROE (return on equity)": {
        "formula": "Net income ÷ Shareholders' equity",
        "format": as_percent,
        "lower_better": False,
    },
    "ROA (return on assets)": {
        "formula": "Net income ÷ Total assets",
        "format": as_percent,
        "lower_better": False,
    },
    "Debt-to-equity": {
        "formula": "Total debt ÷ Shareholders' equity",
        "format": as_number,
        "lower_better": True,
    },
    "Current ratio": {
        "formula": "Current assets ÷ Current liabilities",
        "format": as_number,
        "lower_better": False,
    },
}


def calculate_ratios(f):
    """Calculate the seven ratios. Both sections of the app use this.

    The results are plain numbers (0.253, not "25.3%"), so that we can
    compare companies. A ratio that can't be calculated is None.
    """
    # Growth = (new - old) / old, so we first need the difference.
    # get() uses the extra growth number if there is one, otherwise "Revenue".
    change = None
    newest = f.get(GROWTH_FIGURE, f["Revenue"])
    if newest is not None and f["Revenue (previous year)"] is not None:
        change = newest - f["Revenue (previous year)"]

    equity = f["Shareholders' equity"]

    return {
        "Revenue growth": divide(change, f["Revenue (previous year)"]),
        "Gross margin": divide(f["Gross profit"], f["Revenue"]),
        "Net profit margin": divide(f["Net income"], f["Revenue"]),
        "ROE (return on equity)": divide(f["Net income"], equity),
        "ROA (return on assets)": divide(f["Net income"], f["Total assets"]),
        "Debt-to-equity": divide(f["Total debt"], equity),
        "Current ratio": divide(f["Current assets"], f["Current liabilities"]),
    }


def make_ratio_table(values):
    """Build the table for one company: ratio, result and formula."""
    rows = [
        (name, ratio["format"](values[name]), ratio["formula"])
        for name, ratio in RATIOS.items()
    ]
    return pd.DataFrame(rows, columns=["Ratio", "Result", "Formula"])


def find_best_and_worst(values, lower_better):
    """Find the best and worst company for one ratio.

    values looks like {"AAPL": 0.25, "MSFT": 0.36}.
    Returns two lists of tickers, because companies can share a place.
    """
    # With fewer than two different numbers there is no best or worst.
    if len(set(values.values())) < 2:
        return [], []

    highest = [t for t, v in values.items() if v == max(values.values())]
    lowest = [t for t, v in values.items() if v == min(values.values())]
    # For debt-to-equity the lowest number is the best one.
    return (lowest, highest) if lower_better else (highest, lowest)


def compare_ratio(name, companies):
    """Compare all companies on one ratio.

    The table, the charts and the summary all use this function.
    "values" only has the companies for which the ratio is available.
    """
    values = {t: c["ratios"][name] for t, c in companies.items()}
    values = {t: v for t, v in values.items() if v is not None}
    best, worst = find_best_and_worst(values, RATIOS[name]["lower_better"])
    return {"values": values, "best": best, "worst": worst}


# ---------- DCF VALUATION ----------
# If Yahoo has no usable tax rate, we use 25%.
DEFAULT_TAX_RATE = 0.25


def get_interest_after_tax(income, cash_flow, date):
    """Calculate the net interest that is hidden inside operating cash flow.

    Why do we need this? WACC already contains the cost of debt, and we subtract
    the debt itself at the end. If interest also lowers the cash flow, debt is
    counted twice. In the same way, interest earned on cash would be counted
    twice, because we add the cash at the end. So we take both out.

    Some companies (many European ones) report interest in another part of the
    cash flow statement. Then there is nothing to correct.

    Returns None if Yahoo has no interest numbers at all.
    """
    paid = get_value(income, "Interest Expense", date)
    if get_value(cash_flow, "Interest Paid Cff", date):      # Cff = financing part
        paid = 0
    received = get_value(income, "Interest Income", date)
    if get_value(cash_flow, "Interest Received Cfi", date):  # Cfi = investing part
        received = 0
    if paid is None and received is None:
        return None
    paid, received = paid or 0, received or 0

    tax = get_value(income, "Tax Rate For Calcs", date)
    if tax is None or not 0 <= tax <= 0.5:
        tax = DEFAULT_TAX_RATE
    # Interest lowers the tax bill, so only the part after tax counts.
    return (abs(paid) - received) * (1 - tax)


def get_cash_flow_history(cash_flow, income, is_financial):
    """Build a table with the free cash flow of the last 4 years."""
    if "Operating Cash Flow" not in cash_flow.index:
        return pd.DataFrame()
    dates = sorted(cash_flow.loc["Operating Cash Flow"].dropna().index)[-4:]

    rows = []
    for date in dates:
        operating = get_value(cash_flow, "Operating Cash Flow", date)
        spending = get_value(cash_flow, "Capital Expenditure", date)
        # Yahoo shows spending as a negative number. abs() removes the minus,
        # so that we can subtract it, as in the formula.
        spending = None if spending is None else abs(spending)
        fcf = None if spending is None else operating - spending
        # For a bank, interest is the normal business, so we don't touch it.
        interest = 0 if is_financial else get_interest_after_tax(income, cash_flow, date)
        rows.append({
            "date": date,
            "operating": operating,
            "spending": spending,
            "fcf": fcf,
            "interest": interest,
            "adjusted": None if fcf is None else fcf + (interest or 0),
        })
    return pd.DataFrame(rows, dtype=object)


def calculate_dcf(start, years, growth, wacc, terminal_growth,
                  debt, cash, minority, shares, years_passed=0):
    """Do the whole DCF calculation and return every step.

    start is the cash flow the forecast begins with. growth, wacc and
    terminal_growth are numbers like 0.09 (= 9%). years_passed is the time since
    the latest statement, for example 0.5 for half a year.
    The result is in the currency of the statements.
    """
    # The Gordon growth formula only works if WACC is higher than growth.
    if terminal_growth >= wacc:
        return None

    forecast = []
    for year in range(1, years + 1):
        cash_flow = start * (1 + growth) ** year
        # If the statement is half a year old, year 1 is only half a year away.
        distance = year - years_passed
        factor = 1 / (1 + wacc) ** distance
        forecast.append({
            "year": year,
            "fcf": cash_flow,
            "distance": distance,
            "factor": factor,
            "present_value": cash_flow * factor,
        })

    last = forecast[-1]
    sum_present_values = sum(row["present_value"] for row in forecast)
    terminal_value = last["fcf"] * (1 + terminal_growth) / (wacc - terminal_growth)
    terminal_present_value = terminal_value * last["factor"]
    enterprise_value = sum_present_values + terminal_present_value
    equity_value = enterprise_value - debt + cash - minority

    return {
        "forecast": forecast,
        "sum_present_values": sum_present_values,
        "terminal_value": terminal_value,
        "terminal_present_value": terminal_present_value,
        "enterprise_value": enterprise_value,
        "equity_value": equity_value,
        "value_per_share": equity_value / shares,
    }


def run_dcf(inputs, wacc, terminal):
    """Calculate the DCF with the user's inputs, but any WACC and terminal growth."""
    return calculate_dcf(
        inputs["start"], inputs["years"], inputs["growth"], wacc, terminal,
        inputs["debt"], inputs["cash"], inputs["minority"], inputs["shares"],
        inputs["years_passed"],
    )


def calculate_sensitivity(inputs, rate):
    """Value per share for other WACC and terminal growth rates.

    Returns the WACCs, the growth rates and one row of values per WACC.
    A value is None if terminal growth is not lower than WACC.
    """
    # The user's own numbers are in the middle. round() removes tiny
    # calculation errors such as 0.07000000000000001.
    waccs = [round(inputs["wacc"] + step, 4) for step in (-0.02, -0.01, 0, 0.01, 0.02)]
    growths = [round(inputs["terminal"] + step, 4) for step in (-0.01, -0.005, 0, 0.005, 0.01)]

    values = []
    for wacc in waccs:
        results = [run_dcf(inputs, wacc, terminal) for terminal in growths]
        values.append([None if r is None else r["value_per_share"] * rate for r in results])
    return waccs, growths, values
