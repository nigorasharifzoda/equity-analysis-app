# Equity Analysis App

A web app that analyses listed companies with financial ratios, a peer comparison and a DCF valuation, built with Python and Streamlit.

## About this project

I'm a Business Administration student, and I want to work in finance in the future. I built this app to practise vibe coding (building software by giving instructions to an AI coding assistant) and to show some of my finance skills, such as financial statement analysis and company valuation. Instead of calculating ratios by hand in Excel, the app downloads real company data and does the work in seconds. You can look at one company, compare it with its competitors, and estimate what its share is worth. Every result shows its formula, so you can see how it was calculated.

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
- A choice of starting free cash flow (FCF): the latest year, or a normalised value (the average of up to 4 years)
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

### Company Analysis

Share price, seven ratios with their formulas, and an automatic summary for Apple:

![Company Analysis tab for Apple](images/company-analysis.png)

### Peer Comparison

Apple, Microsoft and SAP side by side, with the best and worst company highlighted for each ratio:

![Peer Comparison tab for Apple, Microsoft and SAP](images/peer-comparison.png)

### DCF Valuation

Free cash flow, the assumptions as sliders, and the value per share compared with the current price:

![DCF Valuation tab for Apple](images/dcf-valuation.png)

*Screenshots from December 2026.*

## What I learned

- **Real data is messy.** In my studies, financial statements come clean and complete. Here, numbers were often missing, labelled differently from company to company, or reported in another currency than the share price. Before calculating anything, I had to check where each number comes from.
- **Ratios need context.** A very high ROE can come from a lot of debt or very little equity, not only from a great business. Apple is a good example. A ratio means more when you compare it with peers and look at the numbers behind it.
- **A DCF is only as good as its assumptions.** Small changes in WACC or growth change the value per share a lot, which the sensitivity table shows clearly. It also does not work for every company, for example banks or companies with negative free cash flow.
- **How to build software with an AI assistant.** I described what I wanted, tested the results, asked for reviews and fixes, and learned to check every number instead of trusting it. I also learned the basics of Streamlit, Git and GitHub along the way.

## Disclaimer

This project is for learning purposes and is not investment advice.
