# A small finance app: type a stock ticker and see the price and key ratios.
# To start it, type this in the terminal:  streamlit run app.py

# ---------- 1. IMPORTS ----------
# These lines load the packages we need.
import pandas as pd              # works with tables of data
import plotly.express as px      # draws charts
import streamlit as st           # builds the web page
import yfinance as yf            # downloads data from Yahoo Finance


# ---------- 2. DOWNLOAD THE DATA ----------
# @st.cache_data makes Streamlit remember the result of this function.
# ttl=3600 means: keep it for 3600 seconds (1 hour), then download again.
# If the download fails with an error, the error is NOT remembered,
# so the user can simply try again.
@st.cache_data(ttl=3600, show_spinner="Downloading data...")
def load_data(ticker):
    stock = yf.Ticker(ticker)
    info = stock.info or {}

    # auto_adjust=False gives the real closing prices.
    # (Otherwise old prices are lowered to account for dividends.)
    prices = stock.history(period="5y", auto_adjust=False)

    return {
        "name": info.get("longName") or info.get("shortName"),
        "price": info.get("currentPrice") or info.get("regularMarketPrice"),
        "currency": info.get("currency") or "",
        "statement_currency": info.get("financialCurrency") or "",
        "prices": prices,
        "income": stock.income_stmt,      # annual income statement
        "balance": stock.balance_sheet,   # annual balance sheet
    }


# ---------- 3. SMALL HELPER FUNCTIONS ----------
def get_value(table, row, date):
    """Read one number from a statement. Return None if it is missing."""
    if date is None or row not in table.index or date not in table.columns:
        return None
    value = table.loc[row, date]
    return None if pd.isna(value) else float(value)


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


# ---------- 4. COLLECT THE NUMBERS AND CALCULATE THE RATIOS ----------
def get_revenue(income, latest, previous):
    """Find revenue for both years, and say where it came from.

    Yahoo does not always fill in "Total Revenue", so we try three ways.
    We always use the same way for both years, so the growth is a fair
    comparison.
    """
    # Way 1: the "Total Revenue" row.
    if get_value(income, "Total Revenue", latest) is not None:
        return (
            get_value(income, "Total Revenue", latest),
            get_value(income, "Total Revenue", previous),
            "Total Revenue",
        )

    # Way 2: gross profit + cost of revenue. This adds up to total revenue.
    sums = []
    for date in (latest, previous):
        profit = get_value(income, "Gross Profit", date)
        cost = get_value(income, "Cost Of Revenue", date)
        missing = profit is None or cost is None
        sums.append(None if missing else profit + cost)
    if sums[0] is not None:
        return sums[0], sums[1], "Gross Profit + Cost Of Revenue"

    # Way 3: "Operating Revenue". For some companies it is a bit lower than
    # total revenue, so we only use it when nothing else works (e.g. banks).
    return (
        get_value(income, "Operating Revenue", latest),
        get_value(income, "Operating Revenue", previous),
        "Operating Revenue",
    )


def get_figures(income, balance, latest, previous):
    """Pick the numbers we need out of the two statements."""
    revenue, previous_revenue, revenue_source = get_revenue(
        income, latest, previous
    )

    figures = {
        "Revenue": revenue,
        "Revenue (previous year)": previous_revenue,
        "Gross profit": get_value(income, "Gross Profit", latest),
        "Net income": get_value(income, "Net Income", latest),
        "Total assets": get_value(balance, "Total Assets", latest),
        "Shareholders' equity": get_value(balance, "Stockholders Equity", latest),
        "Total debt": get_value(balance, "Total Debt", latest),
        "Current assets": get_value(balance, "Current Assets", latest),
        "Current liabilities": get_value(balance, "Current Liabilities", latest),
    }
    return figures, revenue_source


def calculate_ratios(f):
    """Build a table with the name, result and formula of each ratio."""
    # Growth = (new - old) / old, so we first need the difference.
    change = None
    if f["Revenue"] is not None and f["Revenue (previous year)"] is not None:
        change = f["Revenue"] - f["Revenue (previous year)"]

    equity = f["Shareholders' equity"]

    rows = [
        ("Revenue growth",
         as_percent(divide(change, f["Revenue (previous year)"])),
         "(Revenue this year − Revenue last year) ÷ Revenue last year"),
        ("Gross margin",
         as_percent(divide(f["Gross profit"], f["Revenue"])),
         "Gross profit ÷ Revenue"),
        ("Net profit margin",
         as_percent(divide(f["Net income"], f["Revenue"])),
         "Net income ÷ Revenue"),
        ("ROE (return on equity)",
         as_percent(divide(f["Net income"], equity)),
         "Net income ÷ Shareholders' equity"),
        ("ROA (return on assets)",
         as_percent(divide(f["Net income"], f["Total assets"])),
         "Net income ÷ Total assets"),
        ("Debt-to-equity",
         as_number(divide(f["Total debt"], equity)),
         "Total debt ÷ Shareholders' equity"),
        ("Current ratio",
         as_number(divide(f["Current assets"], f["Current liabilities"])),
         "Current assets ÷ Current liabilities"),
    ]
    return pd.DataFrame(rows, columns=["Ratio", "Result", "Formula"])


# ---------- 5. PARTS OF THE PAGE ----------
def show_price_chart(prices, currency):
    """Draw the 5-year price chart."""
    st.subheader("Share price, last 5 years")

    # Remove days without a closing price.
    if "Close" in prices.columns:
        prices = prices.dropna(subset=["Close"])
    if prices.empty:
        st.info("There is no price history for this ticker.")
        return

    chart = px.line(x=prices.index, y=prices["Close"])
    chart.update_traces(
        line=dict(color="#2a78d6", width=2),
        # This is the text you see when you move the mouse over the line.
        hovertemplate="%{x|%d %b %Y}<br>%{y:,.2f} " + currency + "<extra></extra>",
    )
    chart.update_layout(
        xaxis_title=None,
        yaxis_title=f"Closing price ({currency})",
        hovermode="x",
    )
    st.plotly_chart(chart)


def show_ratios(data):
    """Show the table of ratios and the numbers behind it."""
    st.subheader("Financial ratios")

    latest, previous = find_years(data["income"])
    if latest is None:
        st.info(
            "There are no annual statements for this ticker, so the ratios "
            "can't be calculated. This is normal for funds (ETFs), indexes "
            "and currencies."
        )
        return

    figures, revenue_source = get_figures(
        data["income"], data["balance"], latest, previous
    )
    ratios = calculate_ratios(figures)

    st.caption(f"Based on the financial year ending {latest:%d %B %Y}.")
    st.table(ratios.set_index("Ratio"))

    # Explain why a ratio may be empty.
    if (ratios["Result"] == "Not available").any():
        st.info(
            "Some ratios are not available because a number is missing, or "
            "because the number we divide by is zero or negative. Banks, for "
            "example, don't report gross profit or current assets."
        )

    # This section stays closed until the user clicks on it.
    with st.expander("Show the numbers used"):
        table = pd.DataFrame(
            {
                # Divide by 1,000,000 to make the numbers easier to read.
                f"Millions {data['statement_currency']}": [
                    "Missing" if value is None else f"{value / 1_000_000:,.0f}"
                    for value in figures.values()
                ]
            },
            index=list(figures.keys()),
        )
        st.table(table)
        st.caption(
            f"Revenue source in Yahoo Finance: {revenue_source}. "
            "Equity and assets are the amounts at the end of the year."
        )


# ---------- 6. THE PAGE ITSELF ----------
# Streamlit runs this file from top to bottom every time the user does something.
st.set_page_config(page_title="Stock analysis", page_icon="📈")
st.title("📈 Stock analysis")

# The text box. strip() removes spaces and upper() makes capital letters.
ticker = st.text_input(
    "Stock ticker", placeholder="For example AAPL or SAP.DE"
).strip().upper()

# If the box is empty, show a hint and stop here.
if not ticker:
    st.info("Type a ticker above and press Enter.")
    st.stop()

# "try" means: if something goes wrong, run the "except" part, don't crash.
try:
    data = load_data(ticker)
except Exception:
    st.error(
        "Sorry, the data could not be downloaded. Check the ticker and your "
        "internet connection, then try again in a few minutes."
    )
    st.stop()

# If there is no name and no price history, the ticker probably doesn't exist.
if data["name"] is None and data["prices"].empty:
    st.warning(
        f"No data found for '{ticker}'. Check the spelling. Companies outside "
        "the US often need an ending, such as SAP.DE for Germany."
    )
    st.stop()

# Show the company name and the current price.
st.header(data["name"] or ticker)
if data["price"] is None:
    st.info("The current share price is not available.")
else:
    st.metric("Current share price", f"{data['price']:,.2f} {data['currency']}")
    st.caption("Prices can be delayed, and this app updates them once an hour.")

show_price_chart(data["prices"], data["currency"])
show_ratios(data)
