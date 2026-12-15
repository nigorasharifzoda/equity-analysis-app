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


# ---------- 5. ANALYST SUMMARY (SIMPLE RULES, NO AI) ----------
# The summaries are written by "if" rules that compare a ratio with a threshold.
# The thresholds are common rules of thumb, not laws. What is normal depends on
# the industry: supermarkets have low margins and software companies high ones.
# You can change the numbers here, and both summaries will use the new ones.

# Revenue growth: above 10% = strong, 3% to 10% = moderate, 0% to 3% = slow.
# Below 0% means that revenue fell.
GROWTH_STRONG = 0.10
GROWTH_MODERATE = 0.03
# A change smaller than 0.5% (up or down) is called "almost unchanged".
GROWTH_FLAT = 0.005

# Gross margin: above 50% = high, 25% to 50% = medium, below 25% = low.
GROSS_MARGIN_HIGH = 0.50
GROSS_MARGIN_MEDIUM = 0.25

# Net profit margin: above 20% = high, 8% to 20% = solid, 0% to 8% = low.
# Below 0% means that the company made a loss.
NET_MARGIN_HIGH = 0.20
NET_MARGIN_SOLID = 0.08

# ROE: above 15% = high, 8% to 15% = moderate, below 8% = low.
ROE_HIGH = 0.15
ROE_MODERATE = 0.08
# ROE ÷ ROA tells us how many times bigger assets are than equity.
# Above 3, equity is less than a third of assets. Most of the company is then
# paid for with other people's money, and that makes ROE look much better.
ROE_TO_ROA_LARGE = 3

# ROA: above 10% = high, 4% to 10% = moderate, below 4% = low.
ROA_HIGH = 0.10
ROA_MODERATE = 0.04

# Debt-to-equity: above 1.5 = high, 0.5 to 1.5 = moderate, below 0.5 = low.
# 1.5 means: 1.50 of debt for every 1.00 that belongs to the shareholders.
DEBT_HIGH = 1.5
DEBT_MODERATE = 0.5

# Current ratio: below 1 = tight, because the bills due within a year are bigger
# than the assets that can become cash within a year. 1 to 1.5 = adequate,
# 1.5 to 3 = comfortable, above 3 = very high (maybe too much unused cash).
LIQUIDITY_TIGHT = 1.0
LIQUIDITY_COMFORTABLE = 1.5
LIQUIDITY_VERY_HIGH = 3.0

# We need at least this many topics, otherwise a summary would say very little.
MIN_TOPICS = 3


def level(value, high, medium, words):
    """Choose a word. words = (above high, between the two, below medium)."""
    if value > high:
        return words[0]
    if value >= medium:
        return words[1]
    return words[2]


def join_words(words):
    """Turn ['A', 'B', 'C'] into 'A, B and C'."""
    if len(words) < 2:
        return "".join(words)
    return ", ".join(words[:-1]) + " and " + words[-1]


def finish_summary(topics):
    """Keep the topics that have a sentence and name the missing ones.

    topics looks like {"revenue growth": "Revenue grew...", "debt": None}.
    Returns a list of 4 to 6 sentences, or an empty list if too much is missing.
    """
    sentences = [text for text in topics.values() if text]
    missing = [topic for topic, text in topics.items() if not text]
    if len(sentences) < MIN_TOPICS:
        return []
    if missing:
        sentences.append(
            f"There is not enough data to judge {join_words(missing)}."
        )
    return sentences


def describe_growth(growth):
    if growth is None:
        return None
    if abs(growth) < GROWTH_FLAT:
        return "Revenue was almost unchanged compared with the year before."
    if growth < 0:
        return f"Revenue fell by {as_percent(-growth)} compared with the year before."
    word = level(growth, GROWTH_STRONG, GROWTH_MODERATE, ("strong", "moderate", "slow"))
    return f"Revenue grew by {as_percent(growth)} in the latest year, which is {word} growth."


def describe_gross_margin(margin):
    if margin is None:
        return None
    if margin < 0:
        return (
            f"The gross margin is negative ({as_percent(margin)}), so making the "
            "products or services cost more than their sales brought in."
        )
    word = level(margin, GROSS_MARGIN_HIGH, GROSS_MARGIN_MEDIUM, ("high", "medium", "low"))
    return (
        f"The gross margin is {word} at {as_percent(margin)}, which is the share of "
        "revenue left after the direct costs of what was sold."
    )


def describe_net_margin(margin, currency):
    if margin is None:
        return None
    if margin < 0:
        return f"The company made a loss, with a net profit margin of {as_percent(margin)}."
    word = level(margin, NET_MARGIN_HIGH, NET_MARGIN_SOLID, ("high", "solid", "low"))
    return (
        f"The net profit margin is {word} at {as_percent(margin)}, so about "
        f"{margin * 100:.1f} of every 100 {currency or 'units'} of revenue became profit."
    )


def describe_returns(roe, roa):
    if roe is None and roa is None:
        return None
    if roe is None:
        word = level(roa, ROA_HIGH, ROA_MODERATE, ("high", "moderate", "low"))
        if roa < 0:
            word = "negative"
        return f"Return on assets is {word} at {as_percent(roa)}."
    if roe < 0:
        return f"Return on equity is negative at {as_percent(roe)} because of the loss."

    word = level(roe, ROE_HIGH, ROE_MODERATE, ("high", "moderate", "low"))
    text = f"Return on equity is {word} at {as_percent(roe)}"
    if roa is None:
        return text + "."
    if roa > 0 and roe / roa > ROE_TO_ROA_LARGE:
        return (
            f"{text}, but this is lifted by equity that is small compared with "
            f"total assets, and return on assets is {as_percent(roa)}."
        )
    return f"{text}, and return on assets is {as_percent(roa)}."


def describe_debt(debt, equity):
    # Negative equity is an important warning, so it gets its own sentence.
    if equity is not None and equity < 0:
        return (
            "Shareholders' equity is negative, meaning the company owes more than "
            "its assets are worth in the books, so its debt needs a closer look."
        )
    if debt is None:
        return None
    word = level(debt, DEBT_HIGH, DEBT_MODERATE, ("high", "moderate", "low"))
    return f"Debt looks {word} compared with equity, with a debt-to-equity ratio of {as_number(debt)}."


def describe_liquidity(current):
    if current is None:
        return None
    text = f"Liquidity looks {{}}, with a current ratio of {as_number(current)}"
    if current < LIQUIDITY_TIGHT:
        return text.format("tight") + (
            ", because the bills due within a year are bigger than the current assets."
        )
    if current < LIQUIDITY_COMFORTABLE:
        return text.format("adequate") + (
            ", so current assets cover the bills due within a year without a big buffer."
        )
    if current <= LIQUIDITY_VERY_HIGH:
        return text.format("comfortable") + "."
    return text.format("very comfortable") + (
        ", although such a high number can also mean that cash is not being used."
    )


def summarize_company(ratios, figures, currency):
    """Write the summary for one company."""
    return finish_summary({
        "revenue growth": describe_growth(ratios["Revenue growth"]),
        "gross margin": describe_gross_margin(ratios["Gross margin"]),
        "net profit margin": describe_net_margin(ratios["Net profit margin"], currency),
        "returns": describe_returns(
            ratios["ROE (return on equity)"], ratios["ROA (return on assets)"]
        ),
        "debt": describe_debt(ratios["Debt-to-equity"], figures["Shareholders' equity"]),
        "liquidity": describe_liquidity(ratios["Current ratio"]),
    })


def rank_peers(name, peers):
    """Find the best and worst company for one ratio, ready to use in a text.

    Returns None if fewer than two companies have a number, or all are equal.
    """
    values = {t: peer["ratios"][name] for t, peer in peers.items()}
    best, worst = find_best_and_worst(values, RATIOS[name]["lower_better"])
    if not best:
        return None
    show = RATIOS[name]["format"]
    return {
        "values": {t: v for t, v in values.items() if v is not None},
        "best": join_words(best),
        "best_value": values[best[0]],
        "best_text": f"{join_words(best)} ({show(values[best[0]])})",
        "worst_text": f"{join_words(worst)} ({show(values[worst[0]])})",
    }


def compare_growth(peers):
    rank = rank_peers("Revenue growth", peers)
    if not rank:
        return None
    if rank["best_value"] < 0:
        return (
            f"Revenue fell at every company with data, the least at "
            f"{rank['best_text']} and the most at {rank['worst_text']}."
        )
    word = level(
        rank["best_value"], GROWTH_STRONG, GROWTH_MODERATE, ("strong", "moderate", "slow")
    )
    return (
        f"{rank['best_text']} had the fastest revenue growth, which is {word}, "
        f"while {rank['worst_text']} was at the bottom."
    )


def compare_net_margin(peers):
    rank = rank_peers("Net profit margin", peers)
    if not rank:
        return None
    if rank["best_value"] < 0:
        return (
            f"Every company with data made a loss, and {rank['best_text']} had "
            "the smallest loss compared with its revenue."
        )
    word = level(
        rank["best_value"], NET_MARGIN_HIGH, NET_MARGIN_SOLID, ("high", "solid", "low")
    )
    text = (
        f"Measured by net profit margin, {rank['best_text']} was the most "
        f"profitable, which is a {word} margin, and {rank['worst_text']} the least"
    )
    losses = [t for t, v in rank["values"].items() if v < 0]
    if losses:
        text += f", with a loss at {join_words(losses)}"
    return text + "."


def compare_returns(peers):
    # We start with ROA, because a small equity can't make it look better.
    roa = rank_peers("ROA (return on assets)", peers)
    if not roa:
        return None
    text = f"{roa['best_text']} earned the highest return on its assets"
    roe = rank_peers("ROE (return on equity)", peers)
    if not roe:
        return text + "."
    if roe["best"] == roa["best"]:
        return text + f" and also had the highest return on equity, {as_percent(roe['best_value'])}."
    return text + f", but {roe['best_text']} had the highest return on equity."


def compare_debt(peers):
    # Companies with negative equity have no debt-to-equity ratio,
    # so we name them separately. Otherwise they would look harmless.
    negative = [
        t for t, peer in peers.items()
        if (peer["figures"]["Shareholders' equity"] or 0) < 0
    ]
    rank = rank_peers("Debt-to-equity", peers)
    if not rank:
        if negative:
            return f"Debt can't be ranked, but equity is negative at {join_words(negative)}, which is a warning sign."
        return None
    text = (
        f"{rank['worst_text']} had the most debt compared with equity and "
        f"{rank['best_text']} the least"
    )
    high = [t for t, v in rank["values"].items() if v > DEBT_HIGH]
    if high:
        text += f", with a high level (above {DEBT_HIGH}) at {join_words(high)}"
    else:
        text += f", and no ratio was high (above {DEBT_HIGH})"
    if negative:
        text += f", but {join_words(negative)} could not be ranked because of negative equity"
    return text + "."


def compare_liquidity(peers):
    rank = rank_peers("Current ratio", peers)
    if not rank:
        return None
    text = f"{rank['best_text']} had the highest current ratio"
    tight = [t for t, v in rank["values"].items() if v < LIQUIDITY_TIGHT]
    if tight:
        return text + f", while liquidity looked tight (below 1) at {join_words(tight)}."
    return text + ", and no company with data was below 1, where liquidity starts to look tight."


def compare_overall(peers):
    """Count how often each company is the best."""
    wins = dict.fromkeys(peers, 0)
    for name, ratio in RATIOS.items():
        values = {t: peer["ratios"][name] for t, peer in peers.items()}
        best, _ = find_best_and_worst(values, ratio["lower_better"])
        for ticker in best:
            wins[ticker] += 1
    most = max(wins.values())
    if most == 0:
        return None
    leaders = [t for t, count in wins.items() if count == most]
    text = (
        f"Overall, {join_words(leaders)} came first most often, "
        f"in {most} of the {len(RATIOS)} ratios"
    )
    if len(leaders) > 1:
        return text + " each, so there is no single leader."
    return text + ", but that alone does not make it the best investment."


def summarize_peers(peers):
    """Write the summary that compares the companies."""
    return finish_summary({
        "revenue growth": compare_growth(peers),
        "profitability": compare_net_margin(peers),
        "returns": compare_returns(peers),
        "debt": compare_debt(peers),
        "liquidity": compare_liquidity(peers),
        "the overall ranking": compare_overall(peers),
    })


def show_summary(sentences):
    """Show a summary on the page, with a note about how it was made."""
    st.subheader("Analyst Summary")
    if not sentences:
        st.info("There is not enough data to write a summary.")
        return
    st.write(" ".join(sentences))
    st.caption(
        "This summary is automatic. It is written by simple rules and based only "
        "on the ratios shown here, not on the industry, news or future plans. "
        "It is not financial advice."
    )


# ---------- 6. SECTION 1: ONE COMPANY ----------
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
    values = calculate_ratios(figures)
    ratios = make_ratio_table(values)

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

    show_summary(summarize_company(values, figures, data["statement_currency"]))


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


# ---------- 7. SECTION 2: PEER COMPARISON ----------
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
        "figures": figures,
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

    # Comparing only makes sense with at least two companies.
    if len(peers) > 1:
        show_summary(summarize_peers(peers))

    # Put the charts in two columns: left, right, left, right...
    st.subheader("Charts")
    for start in range(0, len(RATIOS), 2):
        columns = st.columns(2)
        for column, name in zip(columns, list(RATIOS)[start:start + 2]):
            with column:
                show_peer_chart(name, peers)


# ---------- 8. THE PAGE ITSELF ----------
# Streamlit runs this file from top to bottom every time the user does something.
st.set_page_config(page_title="Stock analysis", page_icon="📈")
st.title("📈 Stock analysis")

show_single_company()
st.divider()
show_peer_comparison()
