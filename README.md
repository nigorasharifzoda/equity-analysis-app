# Equity Analysis App

A web app that analyses listed companies with financial ratios, a peer comparison and a DCF valuation, built with Python and Streamlit.

## About this project

[I will write this myself]

## Features

**Company Analysis**
- Current share price and a 5-year price chart
- Seven financial ratios, each with its formula
- The numbers behind each ratio, so every result can be checked

**Peer Comparison**
- The same seven ratios for 3 to 6 companies, side by side
- The best and worst company highlighted for each ratio
- A bar chart for each ratio

**Analyst Summary**
- A short text about one company or a group of peers, written automatically
- Based on simple rules with fixed thresholds, not on AI

**DCF Valuation**
- Sliders for the forecast years, growth rate, WACC and terminal growth
- A choice of starting free cash flow (FCF): the latest year, or a normalized value (the average of up to 4 years)
- Every step shown with its formula, from free cash flow to value per share
- A sensitivity table for different WACC and terminal growth rates

**Excel export**
- A download button in each tab
- The DCF file uses live Excel formulas: change WACC or growth in Excel, and the valuation updates

## Ratios and formulas

| Ratio | Formula |
|---|---|
| Revenue growth | (Revenue this year − Revenue last year) ÷ Revenue last year |
| Gross margin | Gross profit ÷ Revenue |
| Net profit margin | Net income ÷ Revenue |
| ROE (return on equity) | Net income ÷ Shareholders' equity |
| ROA (return on assets) | Net income ÷ Total assets |
| Debt-to-equity | Total debt ÷ Shareholders' equity |
| Current ratio | Current assets ÷ Current liabilities |

The main DCF formulas:

| Step | Formula |
|---|---|
| Free cash flow | Operating cash flow − Capital expenditure |
| Adjusted free cash flow | Free cash flow + Net interest after tax |
| Terminal value (Gordon growth) | Last forecast FCF × (1 + Terminal growth) ÷ (WACC − Terminal growth) |
| Equity value | Enterprise value − Debt + Cash − Minority interest |
| Value per share | Equity value ÷ Shares outstanding |

## How to run it

### Requirements

Python 3.11 or newer. You can download it from [python.org](https://www.python.org/downloads/).

### The easy way (Mac)

1. On this page, click **Code**, then **Download ZIP**, and open the ZIP file.
2. Double-click `start.command`.

The first start takes a few minutes, because it installs everything. After that, the app opens in your browser. To stop it, close the Terminal window.

**If macOS blocks the file the first time:** right-click it → **Open** → **Open**. On newer versions of macOS (15 and later), this may not be enough. Then open **System Settings** → **Privacy & Security**, scroll down and click **Open Anyway**.

### With the terminal

**Mac**

```bash
git clone https://github.com/nigorasharifzoda/equity-analysis-app.git
cd equity-analysis-app
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

**Windows (Command Prompt)**

```bat
git clone https://github.com/nigorasharifzoda/equity-analysis-app.git
cd equity-analysis-app
py -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

The app opens in your browser. Press `Ctrl + C` in the terminal to stop it.

## Example tickers to try

- **One company:** `AAPL`, `MSFT`, `PUM.DE`, `SAP.DE`
- **Peer group:** `PUM.DE, ADS.DE, NKE`

Companies outside the US often need an ending, such as `.DE` for Germany. For the DCF, start with `AAPL`, `MSFT` or `SAP.DE`. `PUM.DE` shows what happens when a company has negative free cash flow: the app explains why there is no result (as of December 2026).

## Limitations and good to know

- **Data:** it comes from Yahoo Finance and can be delayed or incomplete. Missing numbers are shown as "Not available" or "n/a".
- **Banks:** they don't report gross profit or current assets, so they have no gross margin or current ratio.
- **Negative equity:** ROE and debt-to-equity are hidden, because the results would be misleading.
- **DCF:** it needs positive free cash flow and is a simplified model. It is often misleading for banks, insurers and carmakers. The starting values of the sliders are only examples.
- **Free cash flow:** companies define it differently, so the numbers here can differ from those in a company's own report.

## Screenshots

[screenshots will be added]

## What I learned

[I will write this myself]

## Disclaimer

This project is for learning purposes and is not investment advice.
