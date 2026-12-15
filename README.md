# Equity Analysis App

## About this project

I'm a Business Administration student. I built this project to practise financial statement analysis and to learn how to automate it with Python.

## What the app does

A small web app for analysing listed companies. Type a stock ticker, such as `AAPL` or `SAP.DE`, and the app downloads the data from Yahoo Finance. It has three tabs:

1. **Company Analysis:** share price, 5-year chart, seven financial ratios and a short summary
2. **Peer Comparison:** the same ratios for 3 to 6 companies side by side
3. **DCF Valuation:** an estimate of what a share is worth, with every step explained

The results of each tab can be downloaded as an Excel file. The DCF file uses real Excel formulas, so you can change the assumptions in Excel and the valuation updates.

Built with Python, Streamlit, yfinance, pandas, Plotly and openpyxl.

## 1. Company Analysis

![Apple's share price, 5-year chart, financial ratios and summary](images/apple-example.png)

*Example: Apple (AAPL), December 2026*

| Ratio | Formula |
|---|---|
| Revenue growth | (Revenue this year − Revenue last year) ÷ Revenue last year |
| Gross margin | Gross profit ÷ Revenue |
| Net profit margin | Net income ÷ Revenue |
| ROE (return on equity) | Net income ÷ Shareholders' equity |
| ROA (return on assets) | Net income ÷ Total assets |
| Debt-to-equity | Total debt ÷ Shareholders' equity |
| Current ratio | Current assets ÷ Current liabilities |

The **Analyst Summary** is written by simple rules with fixed thresholds (for example, a net margin above 20% is "high"). It does not use AI. The thresholds are explained in `summaries.py`.

## 2. Peer Comparison

![Ratios of Apple, Microsoft and SAP side by side](images/peer-comparison.png)

The best and worst company is highlighted for each ratio. For debt-to-equity, a lower number is better. If one ticker fails, the others are still shown.

## 3. DCF Valuation

![DCF valuation of Apple with sliders and result](images/dcf-valuation.png)

You choose the starting cash flow, the number of years, the growth rate, WACC and terminal growth. The app then shows each step:

1. Free cash flow = Operating cash flow − Capital expenditure, adjusted for interest after tax
2. Forecast the cash flows and discount them to today
3. Terminal value with the Gordon growth formula
4. Equity value = Enterprise value − Debt + Cash − Minority interest
5. Value per share, compared with the current price
6. Sensitivity table for different WACC and terminal growth rates

The starting values of the sliders are only examples. They are not chosen for a specific company.

## How to run it

You need Python 3.11 or newer, and git. The app was tested with Python 3.15 on macOS.

```bash
git clone https://github.com/nigorasharifzoda/equity-analysis-app.git
cd equity-analysis-app
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

On Windows, use `venv\Scripts\activate` instead of `source venv/bin/activate`.

The app opens in your browser. Press `Ctrl + C` in the terminal to stop it.

## Files

| File | What it does |
|---|---|
| `app.py` | Builds the page |
| `yahoo.py` | Downloads the data |
| `calculations.py` | Calculates the ratios and the DCF |
| `summaries.py` | Writes the Analyst Summaries |
| `excel_export.py` | Builds the Excel files |
| `tests/test_app.py` | Automatic tests with a made-up company |

Run the tests with:

```bash
python -m unittest tests/test_app.py
```

## Limits

- Ratios use the latest annual statements. Equity and assets are year-end amounts, not averages.
- "Not available" or "n/a" means that a number is missing, or that equity is not positive, which would make the ratio misleading. Banks, for example, don't report gross profit or current assets.
- The DCF is a simplified model. It does not work for companies with negative free cash flow, and it is often misleading for banks, insurers and companies that lend money to customers, such as carmakers.
- The data comes from Yahoo Finance and can contain gaps or mistakes. It is saved for one hour, so prices can be out of date.

This project is for learning and is not investment advice.
