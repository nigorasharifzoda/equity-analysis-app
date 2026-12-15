# A small finance app with three sections. Each section has its own tab:
#   1. Type one stock ticker and see the price and key ratios.
#   2. Type 3 to 6 tickers and compare their ratios side by side.
#   3. Type one ticker and estimate what a share is worth (DCF valuation).
# To start it, type this in the terminal:  streamlit run app.py
#
# This file builds the page. The rest of the code is in four other files:
#   yahoo.py         downloads the data
#   calculations.py  calculates the ratios and the DCF
#   summaries.py     writes the Analyst Summaries
#   excel_export.py  builds the Excel files for the download buttons

# ---------- 1. IMPORTS ----------
# These lines load the packages we need.
import logging                     # writes error details in the terminal

import pandas as pd                # works with tables of data
import plotly.express as px        # draws charts
import plotly.graph_objects as go  # draws charts with more control
import streamlit as st             # builds the web page

# These lines load functions from our own files.
from calculations import (
    RATIOS, as_percent, calculate_ratios, calculate_sensitivity, compare_ratio, find_years,
    get_cash_flow_history, get_debt, get_figures, get_value, get_yearly_figures,
    make_ratio_table, millions, run_dcf,
)
from excel_export import export_company, export_dcf, export_peers, make_file_name
from summaries import summarize_company, summarize_peers
from yahoo import load_company, load_exchange_rate, load_prices


# ---------- 2. SECTION 1: ONE COMPANY ----------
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


def show_download(content, file_name, key):
    """Show the button that downloads an Excel file."""
    st.download_button(
        "Download as Excel",
        data=content,
        file_name=file_name,
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key=key,
        on_click="ignore",  # don't run the whole page again after a click
    )


def show_price_chart(ticker, currency):
    """Draw the 5-year price chart."""
    st.subheader("Share price, last 5 years")
    try:
        prices = load_prices(ticker)
    except Exception:
        st.info("There is no price history right now. Please try again in a few minutes.")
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

    if data["statement_problem"]:
        st.info(data["statement_problem"])
        return
    latest, previous = find_years(data["income"])
    if latest is None:
        st.info("The annual statements have no net income, so the ratios can't be calculated.")
        return

    figures, sources = get_figures(data["income"], data["balance"], latest, previous)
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
                    millions(value) for value in figures.values()
                ]
            },
            index=list(figures.keys()),
        )
        st.table(table)
        st.caption(
            f"Rows used in Yahoo Finance: {sources} "
            "Equity and assets are the amounts at the end of the year."
        )

    show_summary(summarize_company(values, figures, data["statement_currency"]))

    yearly = get_yearly_figures(data["income"], data["balance"])
    show_download(
        export_company(data, values, yearly, latest),
        make_file_name([data["ticker"]], "analysis"),
        key="download_company",
    )


def show_single_company():
    """Section 1: the text box and everything about one company."""
    st.write("See the share price, seven key ratios and a short summary for one company.")
    # The text box. strip() removes spaces and upper() makes capital letters.
    ticker = st.text_input(
        "Stock ticker", placeholder="For example AAPL or SAP.DE"
    ).strip().upper()

    # If the box is empty, show a hint. "return" ends only this section,
    # so the other sections are still shown.
    if not ticker:
        st.info("Type a ticker above and press Enter.")
        return

    data, problem = load_company(ticker)
    if problem:
        st.warning(problem)
        return

    # Show the company name and the current price.
    st.header(data["name"])
    if data["price"] is None:
        st.info("The current share price is not available.")
    else:
        st.metric("Current share price", f"{data['price']:,.2f} {data['currency']}")
        st.caption("Prices can be delayed, and this app updates them once an hour.")

    show_price_chart(ticker, data["currency"])
    show_ratios(data)


# ---------- 3. SECTION 2: PEER COMPARISON ----------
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
    data, problem = load_company(ticker)
    problem = problem or data["statement_problem"]
    if problem:
        return None, problem

    # If one company has strange data, the others must still be shown.
    try:
        # These are the same functions that section 1 uses.
        latest, previous = find_years(data["income"])
        if latest is None:
            return None, f"The statements of {ticker} have no net income, so it can't be compared."
        figures, _ = get_figures(data["income"], data["balance"], latest, previous)
        ratios = calculate_ratios(figures)
    except Exception:
        logging.exception("Could not calculate the ratios of %s", ticker)
        return None, f"The data for {ticker} could not be read, so it can't be compared."

    return {
        "name": data["name"],
        "year_end": latest,
        "currency": data["statement_currency"],
        "figures": figures,
        "ratios": ratios,
    }, None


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
        result = compare_ratio(name, peers)
        for ticker in peers:
            value = result["values"].get(ticker)
            text = "n/a" if value is None else ratio["format"](value)
            # The arrows make best and worst clear without seeing the colors.
            if ticker in result["best"]:
                text += " ▲"
            elif ticker in result["worst"]:
                text += " ▼"
            table.loc[name, ticker] = text

    st.table(table.style.map(color_cell))
    st.caption(
        "▲ green = best, ▼ red = worst. For debt-to-equity a lower number is "
        "better. For all other ratios we count a higher number as better. "
        "n/a = not available, because a number is missing or equity is not positive."
    )


def show_peer_chart(name, peers):
    """Draw one bar chart that compares all companies on one ratio."""
    ratio = RATIOS[name]
    result = compare_ratio(name, peers)
    known, best, worst = result["values"], result["best"], result["worst"]

    st.markdown(f"**{name}**")
    st.caption(ratio["formula"] + (" (lower is better)" if ratio["lower_better"] else ""))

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

    missing = [t for t in peers if t not in known]
    if missing:
        st.caption("Not available: " + ", ".join(missing))


def show_peer_comparison():
    """Section 2: the text box, the table and the charts for all companies."""
    st.write("Compare the same seven ratios for several companies, side by side.")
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
            st.warning(problem)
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
    sentences = summarize_peers(peers) if len(peers) > 1 else []
    if len(peers) > 1:
        show_summary(sentences)

    # Put the charts in two columns: left, right, left, right...
    st.subheader("Charts")
    for start in range(0, len(RATIOS), 2):
        columns = st.columns(2)
        for column, name in zip(columns, list(RATIOS)[start:start + 2]):
            with column:
                show_peer_chart(name, peers)

    show_download(
        export_peers(peers, sentences), make_file_name(peers, "peers"), key="download_peers"
    )


# ---------- 4. SECTION 3: DCF VALUATION ----------
# DCF = discounted cash flow. The idea: a company is worth all the cash it will
# earn in the future. Cash in the future is worth less than cash today, so we
# make future amounts smaller ("discount" them).

# Companies in these industries often own a bank that lends money to customers.
LENDING_INDUSTRIES = ["Auto Manufacturers", "Farm & Heavy Construction Machinery"]
# Warn if the latest year is more than 30% away from the average.
UNUSUAL_YEAR = 0.30
# Warn if the latest annual statement is older than this (in years).
OLD_STATEMENT = 1.3


def show_cash_flow_history(history, currency):
    """Step 1: show the free cash flow of the last years."""
    st.subheader("Step 1: Free cash flow in the past")
    st.write(
        "Free cash flow (FCF) is the cash left after the company has paid for its "
        "daily business and its investments, such as buildings and machines."
    )
    st.markdown(
        "**Formulas:**\n"
        "- Free cash flow = Operating cash flow − Capital expenditure\n"
        "- Interest after tax = (Interest paid − Interest received) × (1 − tax rate)\n"
        "- Adjusted FCF = Free cash flow + Interest after tax"
    )
    st.write(
        "Why the adjustment? Later we subtract all debt and add all cash. If interest "
        "also stayed in the cash flow, debt and cash would be counted twice."
    )
    st.table(
        pd.DataFrame(
            {
                "Operating cash flow": [millions(v) for v in history["operating"]],
                "Capital expenditure": [millions(v) for v in history["spending"]],
                "Free cash flow": [millions(v) for v in history["fcf"]],
                "Interest after tax": [millions(v) for v in history["interest"]],
                "Adjusted FCF": [millions(v) for v in history["adjusted"]],
            },
            index=[f"{date:%d %b %Y}" for date in history["date"]],
        )
    )
    st.caption(f"In millions of {currency}, for the financial year ending on each date.")
    if any(value is None for value in history["interest"]):
        st.caption(
            "Interest is missing in Yahoo Finance for at least one year. Those years "
            "could not be adjusted, so the result may be a little too low or too high."
        )
    elif not any(history["interest"]):
        st.caption(
            "Interest is 0 here because it is already outside operating cash flow, or "
            "because this is a financial company, where interest is the normal business."
        )
    if len(history) < 4:
        st.info(f"Yahoo Finance only has {len(history)} year(s) of data for this company.")

    # Show the past growth, so the user can choose a sensible growth rate.
    first, last = history["fcf"].iloc[0], history["fcf"].iloc[-1]
    if len(history) > 1 and first is not None and last is not None and min(first, last) > 0:
        average = (last / first) ** (1 / (len(history) - 1)) - 1
        st.caption(
            f"From the first to the last year shown, free cash flow changed by "
            f"{as_percent(average)} per year on average."
        )


def choose_assumptions(history):
    """Step 2: the starting cash flow and the four sliders."""
    st.subheader("Step 2: Your assumptions")
    st.write(
        "Nobody knows the future, so you decide. The starting values are only "
        "examples and are not chosen for this company."
    )

    # One unusual year can change everything, so the user can take the average.
    amounts = list(history["adjusted"])
    start, start_label = amounts[-1], "Latest year"
    if len(amounts) > 1 and None not in amounts:
        average = sum(amounts) / len(amounts)
        choice = st.radio(
            "Starting cash flow (adjusted FCF)",
            ["Latest year", f"Average of the last {len(amounts)} years"],
            horizontal=True,
            help="The forecast grows from this number.",
        )
        if average > 0 and abs(start / average - 1) > UNUSUAL_YEAR:
            st.warning(
                f"The latest year ({millions(start)}) is very different from the average "
                f"({millions(average)}). Try both and compare the results."
            )
        if choice != "Latest year":
            start, start_label = average, choice

    left, right = st.columns(2)
    with left:
        years = st.slider(
            "Years to forecast", 5, 10, 5,
            help="For how many years we predict each cash flow.",
        )
        growth = st.slider(
            "FCF growth per year", -10.0, 30.0, 5.0, 0.5, format="%.1f%%",
            help="How fast free cash flow grows in the forecast years.",
        )
    with right:
        wacc = st.slider(
            "WACC (discount rate)", 4.0, 20.0, 9.0, 0.5, format="%.1f%%",
            help="The return that investors and lenders expect. More risk means a higher WACC.",
        )
        terminal = st.slider(
            "Terminal growth rate", 0.0, 6.0, 2.5, 0.25, format="%.2f%%",
            help="Growth per year after the forecast, forever. Usually 2% to 3%, "
                 "because no company can outgrow the economy forever.",
        )
    # The sliders give 9.0 for 9%, but we calculate with 0.09.
    return {
        "start": start,
        "start_label": start_label,
        "years": years,
        "growth": growth / 100,
        "wacc": wacc / 100,
        "terminal": terminal / 100,
    }


def show_dcf_steps(result, inputs, currency, price_currency, rate):
    """Steps 4 to 8: show each formula with the real numbers."""
    years, growth = inputs["years"], inputs["growth"]
    wacc, terminal = inputs["wacc"], inputs["terminal"]
    last = result["forecast"][-1]

    st.subheader("Step 4: Forecast and discount the cash flows")
    st.write(
        "We let the starting cash flow grow each year. Then we calculate what "
        "each amount is worth today. This is called the present value."
    )
    st.markdown(
        "**Formulas:**\n"
        "- FCF in year n = Starting cash flow × (1 + growth)ⁿ\n"
        "- Years from today = n − Time since the latest statement\n"
        "- Discount factor = 1 ÷ (1 + WACC) to the power of Years from today\n"
        "- Present value = FCF in year n × Discount factor"
    )
    st.table(
        pd.DataFrame(
            {
                "Forecast FCF": [millions(row["fcf"]) for row in result["forecast"]],
                "Years from today": [f"{row['distance']:.2f}" for row in result["forecast"]],
                "Discount factor": [f"{row['factor']:.4f}" for row in result["forecast"]],
                "Present value": [millions(row["present_value"]) for row in result["forecast"]],
            },
            index=[f"Year {row['year']}" for row in result["forecast"]],
        )
    )
    st.caption(
        f"In millions of {currency}. Starting cash flow: {millions(inputs['start'])}, "
        f"growth: {as_percent(growth)}, WACC: {as_percent(wacc)}. The latest "
        f"statement is {inputs['years_passed']:.2f} years old, so each cash flow is that much closer."
    )
    st.write(f"Sum of the present values: **{millions(result['sum_present_values'])}**")

    st.subheader("Step 5: Terminal value")
    st.write(
        f"The company doesn't stop after year {years}. The terminal value is the value "
        "of all cash flows after that, if they grow slowly forever."
    )
    st.markdown(
        "**Formulas (Gordon growth):**\n"
        "- Terminal value = Last forecast FCF × (1 + terminal growth) ÷ (WACC − terminal growth)\n"
        "- Present value = Terminal value × Discount factor of the last year"
    )
    st.write(
        f"Terminal value: {millions(last['fcf'])} × (1 + {terminal:.2%}) ÷ "
        f"({wacc:.2%} − {terminal:.2%}) = **{millions(result['terminal_value'])}**"
    )
    st.write(
        f"Present value: {millions(result['terminal_value'])} × {last['factor']:.4f} "
        f"= **{millions(result['terminal_present_value'])}**"
    )

    st.subheader("Step 6: Value of the whole company")
    st.write("This is called enterprise value. It belongs to lenders and shareholders together.")
    st.markdown("**Formula:** Enterprise value = Sum of present values + Present value of terminal value")
    st.write(
        f"{millions(result['sum_present_values'])} + {millions(result['terminal_present_value'])} "
        f"= **{millions(result['enterprise_value'])}**"
    )
    share = result["terminal_present_value"] / result["enterprise_value"]
    st.caption(
        f"{share * 100:.0f}% of this comes from the terminal value, so the result "
        "depends a lot on WACC and terminal growth."
    )

    st.subheader("Step 7: Value for the shareholders")
    st.write("Lenders are paid first, so we subtract debt. The company's cash belongs to the shareholders, so we add it. Minority interest is the part of subsidiaries that belongs to other owners, so we subtract it.")
    st.markdown("**Formula:** Equity value = Enterprise value − Total debt + Cash − Minority interest")
    st.write(
        f"{millions(result['enterprise_value'])} − {millions(inputs['debt'])} + "
        f"{millions(inputs['cash'])} − {millions(inputs['minority'])} = **{millions(result['equity_value'])}**"
    )
    st.caption(
        f"In millions of {currency}. Debt comes from: {inputs['debt_source']}. Cash "
        "includes short-term investments if Yahoo reports them."
    )

    st.subheader("Step 8: Value per share")
    st.markdown("**Formula:** Intrinsic value per share = Equity value ÷ Shares outstanding")
    st.write(
        f"{millions(result['equity_value'])} million ÷ {millions(inputs['shares'])} million shares "
        f"= **{result['value_per_share']:,.2f} {currency}**"
    )
    if currency != price_currency:
        st.write(
            f"The share is traded in {price_currency}, so we convert: "
            f"{result['value_per_share']:,.2f} {currency} × {rate:,.4f} = "
            f"**{result['value_per_share'] * rate:,.2f} {price_currency}**"
        )


def show_sensitivity(sensitivity, price_currency):
    """Step 9: value per share for other WACC and terminal growth rates."""
    st.subheader("Step 9: What if the assumptions are wrong?")
    st.write(
        "Small changes can move the result a lot. The table shows the value per "
        "share for other combinations."
    )

    waccs, growths, values = sensitivity
    rows = [
        ["n/a" if v is None else "below 0" if v <= 0 else f"{v:,.2f}" for v in line]
        for line in values
    ]
    table = pd.DataFrame(
        rows,
        index=[f"WACC {wacc:.1%}" for wacc in waccs],
        columns=[f"Growth {terminal:.2%}" for terminal in growths],
    )

    # Give the middle cell a blue background.
    styles = pd.DataFrame("", index=table.index, columns=table.columns)
    styles.iloc[2, 2] = "background-color: rgba(42, 120, 214, 0.35); font-weight: bold"
    st.table(table.style.apply(lambda _: styles, axis=None))
    st.caption(
        f"In {price_currency} per share. Rows: WACC. Columns: terminal growth. The blue "
        "cell in the middle is your choice. n/a = terminal growth is not lower than WACC."
    )


def explain_missing_fcf(data):
    """Say why free cash flow is missing. The reason depends on the industry."""
    text = (
        "The latest free cash flow is missing, because Yahoo Finance has no capital "
        "expenditure for this company. Without it, a DCF is not possible."
    )
    if data["sector"] == "Financial Services":
        text += " This is common for banks, where free cash flow is not a useful number anyway."
    elif data["sector"] == "Real Estate":
        text += (
            " This is common for property companies, because buying buildings is their "
            "normal business. They are usually valued in other ways."
        )
    return text


def warn_about_company(data, history):
    """Show warnings for companies where a simple DCF is often wrong."""
    if any(value is not None and value <= 0 for value in history["fcf"]):
        st.warning(
            "Free cash flow was negative in at least one earlier year, so be careful "
            "with the result."
        )
    if data["sector"] == "Financial Services":
        st.warning(
            "This is a financial company. For banks and insurers, free cash flow and "
            "debt mean something different, so a DCF like this one is often misleading."
        )
    if data["industry"] in LENDING_INDUSTRIES:
        st.warning(
            "Many companies in this industry lend money to their customers, for example "
            "with car loans. That makes their debt look very high, so the value per "
            "share is often much too low or even negative."
        )


def get_net_debt_parts(data, date):
    """Read debt, cash and minority interest. Returns None if debt is unknown."""
    balance = data["balance"]
    debt, debt_source = get_debt(balance, date)
    if debt is None:
        st.warning(
            "Yahoo Finance has no debt number for this company. If we simply used 0, the "
            "value could be much too high. Please check the company's annual report."
        )
        # The key has the ticker in it, so the box is empty again for the next company.
        if not st.checkbox("I checked: this company has no debt", key=f"no_debt_{data['ticker']}"):
            return None
        debt, debt_source = 0, "your own check"

    cash = get_value(balance, "Cash Cash Equivalents And Short Term Investments", date)
    if cash is None:
        cash = get_value(balance, "Cash And Cash Equivalents", date)
    if cash is None:
        st.warning("Cash is missing in Yahoo Finance. We use 0, so the value may be too low.")

    return {
        "debt": debt,
        "debt_source": debt_source,
        "cash": cash or 0,
        # Most companies have no minority interest, so missing means 0 here.
        "minority": get_value(balance, "Minority Interest", date) or 0,
    }


def show_dcf_result(value, price, currency):
    """Step 3: the value per share, compared with the price."""
    # The result comes before the steps, so you see it change with the sliders.
    st.subheader("Step 3: The result")
    if value <= 0:
        st.warning(
            "With these assumptions, the debt is bigger than the value of the company, "
            "so there is no positive value per share. The steps below show why."
        )
        return

    columns = st.columns(3)
    columns[0].metric("Intrinsic value per share", f"{value:,.2f} {currency}")
    if not price:
        st.info("The current share price is not available, so we can't compare.")
        return
    difference = value / price - 1
    columns[1].metric("Current share price", f"{price:,.2f} {currency}")
    columns[2].metric("Upside" if difference >= 0 else "Downside", f"{difference * 100:+.1f}%")
    st.markdown("**Formula:** Upside or downside = Intrinsic value per share ÷ Current price − 1")
    st.write(
        f"With your assumptions, the share is worth {abs(difference) * 100:.1f}% "
        f"{'more' if difference >= 0 else 'less'} than it costs today. "
        "Steps 4 to 8 show how we got there."
    )


def show_dcf():
    """Section 3: the text box, the sliders and the whole calculation."""
    st.write(
        "A discounted cash flow (DCF) model estimates what a share is worth, based "
        "on the cash the company may earn in the future."
    )
    st.caption("This is a simplified model for learning, not investment advice.")
    ticker = st.text_input(
        "Ticker to value", placeholder="For example MSFT or SAP.DE"
    ).strip().upper()
    if not ticker:
        st.info("Type a ticker above and press Enter.")
        return

    # --- Load the data and check that nothing important is missing ---
    data, problem = load_company(ticker, with_cash_flow=True)
    problem = problem or data["statement_problem"]
    if problem:
        st.warning(problem)
        return
    is_financial = data["sector"] == "Financial Services"
    history = get_cash_flow_history(data["cash_flow"], data["income"], is_financial)
    if history.empty:
        st.warning(f"There is no operating cash flow for {ticker}, so a DCF is not possible.")
        return

    currency, price_currency = data["statement_currency"], data["currency"]
    st.markdown(f"**{data['name']}**")
    show_cash_flow_history(history, currency or "an unknown currency")

    fcf = history["fcf"].iloc[-1]
    if fcf is None:
        st.warning(explain_missing_fcf(data))
        return
    if fcf <= 0:
        st.warning(
            "The latest free cash flow is not positive: the company spent at least as much "
            "cash as it earned. This simple model can't value it, because growing a "
            "negative number only makes it more negative."
        )
        return
    if not data["shares"]:
        st.warning("The number of shares is missing, so the value per share can't be calculated.")
        return
    if not currency or not price_currency:
        # Guessing is dangerous: pounds and pence differ by a factor of 100.
        st.warning(
            "Yahoo Finance doesn't say which currency the statements or the share price "
            "use, so the value can't be compared with the price."
        )
        return
    warn_about_company(data, history)

    date = history["date"].iloc[-1]
    net_debt_parts = get_net_debt_parts(data, date)
    if net_debt_parts is None:
        return

    # max() makes sure that the time is never negative.
    years_passed = max(0, (pd.Timestamp.now().normalize() - date).days / 365)
    if years_passed > OLD_STATEMENT:
        st.warning(
            f"The latest annual statement is {years_passed:.1f} years old, so the result "
            "may be out of date."
        )

    # --- The user's assumptions ---
    inputs = choose_assumptions(history)
    inputs.update(net_debt_parts, shares=data["shares"], years_passed=years_passed)
    wacc, terminal = inputs["wacc"], inputs["terminal"]
    if inputs["start"] <= 0:
        st.warning("The starting cash flow is not positive, so this simple model can't be used.")
        return
    if terminal >= wacc:
        st.error(
            f"Terminal growth ({terminal:.2%}) must be lower than WACC ({wacc:.2%}). "
            "Otherwise the formula would give an endless or negative value. Please "
            "lower the terminal growth rate or raise WACC."
        )
        return

    # We divide by (WACC - terminal growth). If that number is tiny, the result
    # becomes huge. round() removes tiny calculation errors.
    if round(wacc - terminal, 4) < 0.02:
        st.warning(
            "WACC and terminal growth are less than 2 percentage points apart. The "
            "terminal value becomes extremely large, so the result is not realistic."
        )

    # The statements and the share price can be in different currencies.
    rate = 1
    if currency != price_currency:
        try:
            rate = load_exchange_rate(currency, price_currency)
        except Exception:
            st.error(
                f"The statements are in {currency} and the share price is in "
                f"{price_currency}, but the exchange rate could not be downloaded. "
                "Please try again in a few minutes."
            )
            return

    # --- Calculate and show everything ---
    result = run_dcf(inputs, wacc, terminal)
    show_dcf_result(result["value_per_share"] * rate, data["price"], price_currency)
    show_dcf_steps(result, inputs, currency, price_currency, rate)
    sensitivity = calculate_sensitivity(inputs, rate)
    show_sensitivity(sensitivity, price_currency)

    if result["value_per_share"] <= 0:
        st.info("There is no Excel download, because there is no positive value per share.")
        return
    show_download(
        export_dcf(data, history, inputs, rate, sensitivity),
        make_file_name([ticker], "dcf"),
        key="download_dcf",
    )


# ---------- 5. THE PAGE ITSELF ----------
def show_safely(show_section):
    """Run one section. If it has an unexpected error, the others still work."""
    try:
        show_section()
    except Exception:
        # The details are written in the terminal, to help the programmer.
        logging.exception("A section of the page crashed")
        st.error(
            "Sorry, something unexpected went wrong in this section, probably because of "
            "unusual data. Try another ticker. The other tabs still work."
        )


def show_introduction():
    """The top of the page: what the app does and who built it."""
    st.title("Equity Analysis App")
    st.write(
        "This app helps you analyse listed companies. Look at the key ratios of one "
        "company, compare it with its peers, or estimate what a share is worth. "
        "Choose a tab and type a stock ticker, such as AAPL or SAP.DE."
    )
    st.caption("Built by Nigora Sharifzoda")


def show_footer():
    """The bottom of the page. It is below the tabs, so it is always shown."""
    st.divider()
    st.caption(
        "Data: Yahoo Finance. It can be delayed or contain mistakes. "
        "This app is for learning and is not investment advice."
    )


# Streamlit runs this file from top to bottom every time the user does something.
# The colors of the page are in the file .streamlit/config.toml.
st.set_page_config(page_title="Equity Analysis App", page_icon="📈")
show_introduction()

# Everything inside "with company_tab:" appears in that tab.
company_tab, peer_tab, dcf_tab = st.tabs(
    ["Company Analysis", "Peer Comparison", "DCF Valuation"]
)
with company_tab:
    show_safely(show_single_company)
with peer_tab:
    show_safely(show_peer_comparison)
with dcf_tab:
    show_safely(show_dcf)

show_footer()
