# Equity Analysis App

## About this project

I'm a Business Administration student. I built this project to practise financial statement analysis and to learn how to automate it with Python.

## What the app does

A small web app for looking at a company's share price and key financial ratios. Type a stock ticker, such as `AAPL` or `SAP.DE`, and the app downloads the data from Yahoo Finance.

Built with Python, Streamlit, yfinance, pandas and Plotly.

![The app showing Apple's share price, 5-year chart and financial ratios](images/apple-example.png)

*Example: Apple (AAPL), December 2026*

## What it shows

- Company name and current share price
- Share price chart for the last 5 years
- Seven financial ratios, each with its formula
- The numbers used to calculate the ratios

| Ratio | Formula |
|---|---|
| Revenue growth | (Revenue this year − Revenue last year) ÷ Revenue last year |
| Gross margin | Gross profit ÷ Revenue |
| Net profit margin | Net income ÷ Revenue |
| ROE (return on equity) | Net income ÷ Shareholders' equity |
| ROA (return on assets) | Net income ÷ Total assets |
| Debt-to-equity | Total debt ÷ Shareholders' equity |
| Current ratio | Current assets ÷ Current liabilities |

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

## Good to know

- Ratios use the latest annual statements. Equity and assets are year-end amounts, not averages.
- If a number is missing, the ratio shows "Not available". Banks, for example, don't report gross profit or current assets. Funds (ETFs) have no annual statements, so they show no ratios.
- ROE and debt-to-equity are also "Not available" when equity is negative, because the result would be misleading.
- Data is saved for one hour, so prices can be out of date.

This project is for learning and is not financial advice.
