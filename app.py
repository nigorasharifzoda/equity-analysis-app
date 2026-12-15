# A small finance app with two sections:
#   1. Type one stock ticker and see the price and key ratios.
#   2. Type 3 to 6 tickers and compare their ratios side by side.
# To start it, type this in the terminal:  streamlit run app.py

# ---------- 1. IMPORTS ----------
# These lines load the packages we need.
import pandas as pd              # works with tables of data
import plotly.express as px      # draws charts
import plotly.graph_objects as go  # draws charts with more control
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
    change = None
    if f["Revenue"] is not None and f["Revenue (previous year)"] is not None:
        change = f["Revenue"] - f["Revenue (previous year)"]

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


# ---------- 5. SECTION 1: ONE COMPANY ----------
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
    ratios = make_ratio_table(calculate_ratios(figures))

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


def show_single_company():
    """Section 1: the text box and everything about one company."""
    # The text box. strip() removes spaces and upper() makes capital letters.
    ticker = st.text_input(
        "Stock ticker", placeholder="For example AAPL or SAP.DE"
    ).strip().upper()

    # If the box is empty, show a hint. "return" ends only this section,
    # so the Peer Comparison below is still shown.
    if not ticker:
        st.info("Type a ticker above and press Enter.")
        return

    # "try" means: if something goes wrong, run the "except" part, don't crash.
    try:
        data = load_data(ticker)
    except Exception:
        st.error(
            "Sorry, the data could not be downloaded. Check the ticker and your "
            "internet connection, then try again in a few minutes."
        )
        return

    # If there is no name and no price history, the ticker probably doesn't exist.
    if data["name"] is None and data["prices"].empty:
        st.warning(
            f"No data found for '{ticker}'. Check the spelling. Companies outside "
            "the US often need an ending, such as SAP.DE for Germany."
        )
        return

    # Show the company name and the current price.
    st.header(data["name"] or ticker)
    if data["price"] is None:
        st.info("The current share price is not available.")
    else:
        st.metric("Current share price", f"{data['price']:,.2f} {data['currency']}")
        st.caption("Prices can be delayed, and this app updates them once an hour.")

    show_price_chart(data["prices"], data["currency"])
    show_ratios(data)


# ---------- 6. SECTION 2: PEER COMPARISON ----------
MIN_PEERS = 3
MAX_PEERS = 6


def read_tickers(text):
    """Turn 'aapl, msft, aapl' into ['AAPL', 'MSFT'] (no doubles)."""
    tickers = []
    for part in text.split(","):
        ticker = part.strip().upper()
        if ticker and ticker not in tickers:
            tickers.append(ticker)
    return tickers


def get_peer(ticker):
    """Load one company and calculate its ratios.

    Returns two things: the company and an error message.
    One of them is always None.
    """
    try:
        data = load_data(ticker)
    except Exception:
        return None, "the data could not be downloaded. Check the ticker or try again later."

    if data["name"] is None and data["prices"].empty:
        return None, "no data found. Check the spelling."

    # These are the same functions that section 1 uses.
    latest, previous = find_years(data["income"])
    if latest is None:
        return None, "there are no annual statements, so it can't be compared."
    figures, _ = get_figures(data["income"], data["balance"], latest, previous)

    return {
        "name": data["name"] or ticker,
        "year_end": latest,
        "currency": data["statement_currency"],
        "ratios": calculate_ratios(figures),
    }, None


def find_best_and_worst(values, lower_better):
    """Find the best and worst company for one ratio.

    values looks like {"AAPL": 0.25, "MSFT": 0.36, "JPM": None}.
    Returns two lists of tickers, because companies can share a place.
    """
    known = {t: v for t, v in values.items() if v is not None}
    # With fewer than two different numbers there is no best or worst.
    if len(set(known.values())) < 2:
        return [], []

    highest = [t for t, v in known.items() if v == max(known.values())]
    lowest = [t for t, v in known.items() if v == min(known.values())]
    # For debt-to-equity the lowest number is the best one.
    return (lowest, highest) if lower_better else (highest, lowest)


def color_cell(text):
    """Give the best cell a green background and the worst a red one."""
    if "▲" in text:
        return "background-color: rgba(12, 163, 12, 0.25)"
    if "▼" in text:
        return "background-color: rgba(208, 59, 59, 0.25)"
    return ""


def show_peer_table(peers):
    """Show the ratios of all companies side by side."""
    table = pd.DataFrame(index=list(RATIOS), columns=list(peers), dtype=object)

    for name, ratio in RATIOS.items():
        values = {t: peer["ratios"][name] for t, peer in peers.items()}
        best, worst = find_best_and_worst(values, ratio["lower_better"])
        for ticker, value in values.items():
            # The arrows make best and worst clear without seeing the colors.
            mark = " ▲" if ticker in best else " ▼" if ticker in worst else ""
            text = "n/a" if value is None else ratio["format"](value)
            table.loc[name, ticker] = text + mark

    st.table(table.style.map(color_cell))
    st.caption(
        "▲ green = best, ▼ red = worst. For debt-to-equity a lower number is "
        "better. For all other ratios we count a higher number as better. "
        "n/a = not available, because a number is missing or equity is negative."
    )


def show_peer_chart(name, peers):
    """Draw one bar chart that compares all companies on one ratio."""
    ratio = RATIOS[name]
    values = {t: peer["ratios"][name] for t, peer in peers.items()}
    best, worst = find_best_and_worst(values, ratio["lower_better"])

    st.markdown(f"**{name}**")
    st.caption(ratio["formula"] + (" (lower is better)" if ratio["lower_better"] else ""))

    known = {t: v for t, v in values.items() if v is not None}
    if not known:
        st.info("Not available for any of these companies.")
        return

    # Choose a color and a label for each bar.
    colors, labels = [], []
    for ticker, value in known.items():
        label = ratio["format"](value)
        if ticker in best:
            colors.append("#0ca30c")   # green
            label += "<br>▲ best"
        elif ticker in worst:
            colors.append("#d03b3b")   # red
            label += "<br>▼ worst"
        else:
            colors.append("#2a78d6")   # blue
        labels.append(label)

    chart = go.Figure(
        go.Bar(
            x=list(known),
            y=list(known.values()),
            marker_color=colors,
            text=labels,
            textposition="outside",
            cliponaxis=False,
            # The text you see when you move the mouse over a bar.
            customdata=[
                [peers[t]["name"], ratio["format"](v)] for t, v in known.items()
            ],
            hovertemplate="%{customdata[0]}<br>%{customdata[1]}<extra></extra>",
        )
    )

    # Leave some empty space so the labels fit above (or below) the bars.
    top, bottom = max(0, *known.values()), min(0, *known.values())
    space = (top - bottom) * 0.25 or 1
    chart.update_yaxes(
        range=[bottom - (space if bottom < 0 else 0), top + space],
        visible=False,
        zeroline=False,
    )
    chart.add_hline(y=0, line_width=1, line_color="gray")
    chart.update_xaxes(type="category", title=None)
    chart.update_layout(height=280, margin=dict(l=0, r=0, t=10, b=0), bargap=0.35)
    st.plotly_chart(chart, key=f"peer_{name}", config={"displayModeBar": False})

    missing = [t for t in values if t not in known]
    if missing:
        st.caption("Not available: " + ", ".join(missing))


def show_peer_comparison():
    """Section 2: the text box, the table and the charts for all companies."""
    st.header("Peer Comparison")
    text = st.text_input(
        f"{MIN_PEERS} to {MAX_PEERS} tickers, separated by commas",
        placeholder="For example AAPL, MSFT, SAP.DE",
    )
    tickers = read_tickers(text)

    if not tickers:
        st.info("Type the tickers above and press Enter.")
        return
    if not MIN_PEERS <= len(tickers) <= MAX_PEERS:
        st.warning(
            f"Please enter {MIN_PEERS} to {MAX_PEERS} different tickers, "
            f"separated by commas. You entered {len(tickers)}."
        )
        return

    # Load the companies one by one. If one fails, show a message and go on.
    peers = {}
    for ticker in tickers:
        peer, problem = get_peer(ticker)
        if problem:
            st.warning(f"{ticker}: {problem}")
        else:
            peers[ticker] = peer

    if not peers:
        st.error("None of these tickers could be loaded, so there is nothing to compare.")
        return
    if len(peers) == 1:
        st.info("Only one company could be loaded, so there is no best or worst.")

    # Show which companies we compare.
    st.table(
        pd.DataFrame(
            {
                "Company": [p["name"] for p in peers.values()],
                "Financial year ends": [f"{p['year_end']:%d %b %Y}" for p in peers.values()],
                "Currency": [p["currency"] or "Unknown" for p in peers.values()],
            },
            index=list(peers),
        )
    )

    # A set keeps each currency only once.
    currencies = {p["currency"] for p in peers.values() if p["currency"]}
    if len(currencies) > 1:
        st.info(
            f"These companies report in different currencies ({', '.join(sorted(currencies))}). "
            "The ratios can still be compared, because they are percentages or "
            "multiples: both numbers in a ratio are in the same currency, so "
            "the currency cancels out."
        )

    st.subheader("Ratios side by side")
    show_peer_table(peers)

    # Put the charts in two columns: left, right, left, right...
    st.subheader("Charts")
    for start in range(0, len(RATIOS), 2):
        columns = st.columns(2)
        for column, name in zip(columns, list(RATIOS)[start:start + 2]):
            with column:
                show_peer_chart(name, peers)


# ---------- 7. THE PAGE ITSELF ----------
# Streamlit runs this file from top to bottom every time the user does something.
st.set_page_config(page_title="Stock analysis", page_icon="📈")
st.title("📈 Stock analysis")

show_single_company()
st.divider()
show_peer_comparison()
