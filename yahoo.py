# This file downloads the data from Yahoo Finance.
# The other files never talk to Yahoo themselves.
import pandas as pd
import streamlit as st
import yfinance as yf


class NotFound(Exception):
    """Yahoo doesn't know this ticker."""


class NoData(Exception):
    """Yahoo sent an empty table."""


# ---------- HOW THE CACHE WORKS ----------
# @st.cache_data makes Streamlit remember the result of a function.
# ttl=3600 means: keep it for 3600 seconds (1 hour), then download again.
# Errors are NOT remembered. That is why the functions below "raise" an error
# when Yahoo sends nothing: an empty answer is often only a short problem, and
# we don't want to remember it for an hour.


@st.cache_data(ttl=3600, show_spinner="Downloading company data...")
def load_profile(ticker):
    """Download the name, price and other facts about a company."""
    info = yf.Ticker(ticker).info or {}
    name = info.get("longName") or info.get("shortName")
    price = info.get("currentPrice") or info.get("regularMarketPrice")
    if name is None and price is None:
        raise NotFound(ticker)

    return {
        "ticker": ticker,
        "name": name or ticker,
        "price": price,
        "currency": info.get("currency") or "",
        "statement_currency": info.get("financialCurrency") or "",
        # Some companies have several types of shares (Google has three).
        # "impliedSharesOutstanding" counts all of them, so we try it first.
        "shares": info.get("impliedSharesOutstanding") or info.get("sharesOutstanding"),
        "sector": info.get("sector") or "",
        "industry": info.get("industry") or "",
        # Funds, indexes and currencies have no financial statements.
        "is_company": info.get("quoteType", "EQUITY") == "EQUITY",
    }


@st.cache_data(ttl=3600, show_spinner="Downloading prices...")
def load_prices(ticker):
    """Download 5 years of share prices."""
    # auto_adjust=False gives the real closing prices.
    # (Otherwise old prices are lowered to account for dividends.)
    prices = yf.Ticker(ticker).history(period="5y", auto_adjust=False)
    if "Close" in prices.columns:
        prices = prices.dropna(subset=["Close"])
    if prices.empty:
        raise NoData(ticker)
    return prices


@st.cache_data(ttl=3600, show_spinner="Downloading statements...")
def load_statement(ticker, kind):
    """Download one annual statement.

    kind is "income_stmt", "balance_sheet" or "cashflow".
    """
    table = getattr(yf.Ticker(ticker), kind)
    if table is None or table.empty:
        raise NoData(ticker)
    # If Yahoo sends the same row or year twice, keep only the first one.
    table = table.loc[~table.index.duplicated(), ~table.columns.duplicated()]
    return table


def load_company(ticker, with_cash_flow=False):
    """Load everything about one company. All sections use this function.

    Returns two things: the company and an error message.
    One of them is always None.
    """
    try:
        company = dict(load_profile(ticker))
    except NotFound:
        return None, (
            f"No data found for '{ticker}'. Check the spelling. Companies outside "
            "the US often need an ending, such as SAP.DE for Germany."
        )
    except Exception:
        return None, (
            f"Sorry, the data for '{ticker}' could not be downloaded. Check the ticker "
            "and your internet connection, then try again in a few minutes."
        )

    company["income"] = company["balance"] = company["cash_flow"] = pd.DataFrame()
    company["statement_problem"] = None
    if not company["is_company"]:
        company["statement_problem"] = (
            f"There are no annual statements for {ticker}. This is normal for funds "
            "(ETFs), indexes and currencies."
        )
        return company, None

    try:
        company["income"] = load_statement(ticker, "income_stmt")
        company["balance"] = load_statement(ticker, "balance_sheet")
        if with_cash_flow:
            company["cash_flow"] = load_statement(ticker, "cashflow")
    except Exception:
        # We still return the company, because the price may be available.
        company["statement_problem"] = (
            f"Yahoo Finance sent no annual statements for {ticker}. This is often a "
            "short problem, so please try again in a few minutes. Some small "
            "companies have no statements on Yahoo at all."
        )
    return company, None


@st.cache_data(ttl=3600, show_spinner="Downloading exchange rate...")
def load_exchange_rate(from_currency, to_currency):
    """How much is 1 unit of from_currency worth in to_currency?"""
    # Some shares are priced in "cents", for example British pence (GBp).
    # 100 pence = 1 pound, so we look up the pound and multiply by 100.
    cents = {"GBp": "GBP", "GBX": "GBP", "ZAc": "ZAR", "ILA": "ILS"}
    multiply = 100 if to_currency in cents else 1
    to_currency = cents.get(to_currency, to_currency)
    if from_currency == to_currency:
        return multiply

    rate = yf.Ticker(f"{from_currency}{to_currency}=X").info.get("regularMarketPrice")
    if not rate:
        # An error is not remembered by the cache, so the user can try again.
        raise NoData("No exchange rate found")
    return rate * multiply
