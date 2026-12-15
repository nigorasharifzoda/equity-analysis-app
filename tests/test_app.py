# Automatic tests. They check that the calculations are still right after a change.
# They use a made-up company, so they need no internet.
# To run them, type this in the terminal:  python -m unittest tests/test_app.py
import io
import logging
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import streamlit as st
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

import calculations as calc
import excel_export
import summaries

APP = str(Path(__file__).parent.parent / "app.py")
NEW = pd.Timestamp.now().normalize() - pd.Timedelta(days=100)
OLD = NEW - pd.Timedelta(days=365)


def table(rows):
    """Build a small statement: {"Row name": [this year, last year]}."""
    return pd.DataFrame.from_dict(rows, orient="index", columns=[NEW, OLD], dtype=float)


INCOME = table({
    "Total Revenue": [1200, 1000], "Gross Profit": [600, 500], "Cost Of Revenue": [600, 500],
    "Operating Revenue": [1100, 1000], "Net Income": [240, 200],
    "Interest Expense": [20, 20], "Interest Income": [10, 10], "Tax Rate For Calcs": [0.2, 0.2],
})
BALANCE = table({
    "Total Assets": [2000, 1900], "Stockholders Equity": [800, 700], "Total Debt": [400, 400],
    "Current Assets": [300, 300], "Current Liabilities": [200, 200],
    "Cash And Cash Equivalents": [100, 100], "Minority Interest": [50, 50],
})
CASH_FLOW = table({"Operating Cash Flow": [300, 250], "Capital Expenditure": [-100, -90]})


class TestRatios(unittest.TestCase):
    def ratios(self, income=INCOME, balance=BALANCE):
        figures, _ = calc.get_figures(income, balance, NEW, OLD)
        return calc.calculate_ratios(figures)

    def test_all_seven_ratios(self):
        expected = {
            "Revenue growth": 0.20, "Gross margin": 0.50, "Net profit margin": 0.20,
            "ROE (return on equity)": 0.30, "ROA (return on assets)": 0.12,
            "Debt-to-equity": 0.50, "Current ratio": 1.50,
        }
        for name, value in self.ratios().items():
            self.assertAlmostEqual(value, expected[name], msg=name)

    def test_negative_equity_gives_no_roe(self):
        balance = BALANCE.copy()
        balance.loc["Stockholders Equity"] = -100.0
        ratios = self.ratios(balance=balance)
        self.assertIsNone(ratios["ROE (return on equity)"])
        self.assertIsNone(ratios["Debt-to-equity"])

    def test_revenue_from_gross_profit_and_cost(self):
        self.assertAlmostEqual(self.ratios(INCOME.drop("Total Revenue"))["Net profit margin"], 0.20)

    def test_growth_uses_the_same_row_for_both_years(self):
        income = INCOME.drop("Total Revenue")
        income.loc["Gross Profit", OLD] = None
        ratios = self.ratios(income)
        self.assertAlmostEqual(ratios["Revenue growth"], 0.10)     # 1100 and 1000
        self.assertAlmostEqual(ratios["Net profit margin"], 0.20)  # still 240 / 1200

    def test_debt_is_added_up_if_the_total_is_missing(self):
        balance = BALANCE.drop("Total Debt")
        self.assertIsNone(calc.get_debt(balance, NEW)[0])
        balance.loc["Long Term Debt"] = 300.0
        balance.loc["Current Debt"] = 50.0
        self.assertEqual(calc.get_debt(balance, NEW)[0], 350)

    def test_endless_numbers_count_as_missing(self):
        self.assertIsNone(calc.get_value(table({"A": [float("inf"), 1]}), "A", NEW))


class TestPeers(unittest.TestCase):
    def peers(self, **values):
        """Companies with the same number for every ratio."""
        return {
            t: {"ratios": dict.fromkeys(calc.RATIOS, v), "figures": {"Shareholders' equity": 1}}
            for t, v in values.items()
        }

    def test_lower_debt_is_better(self):
        peers = self.peers(A=1, B=2, C=None)
        self.assertEqual(calc.compare_ratio("Debt-to-equity", peers)["best"], ["A"])
        self.assertEqual(calc.compare_ratio("Gross margin", peers)["best"], ["B"])

    def test_losses_are_not_called_the_highest_return(self):
        self.assertIn("negative at every company", summaries.compare_returns(self.peers(A=-0.1, B=-0.3)))

    def test_equal_numbers_are_not_called_missing(self):
        self.assertIn("the same", summaries.compare_liquidity(self.peers(A=2, B=2)))


class TestDcf(unittest.TestCase):
    def test_simple_case_by_hand(self):
        # No growth and WACC 10%: 100 per year forever is worth 100 / 0.10 = 1000.
        result = calc.calculate_dcf(100, 5, 0, 0.10, 0, debt=300, cash=100, minority=50, shares=10)
        self.assertAlmostEqual(result["enterprise_value"], 1000)
        self.assertAlmostEqual(result["equity_value"], 750)
        self.assertAlmostEqual(result["value_per_share"], 75)

    def test_old_statement_raises_the_value(self):
        # One year later, the same cash flows are one year closer: 1000 x 1.10.
        result = calc.calculate_dcf(100, 5, 0, 0.10, 0, 0, 0, 0, 10, years_passed=1)
        self.assertAlmostEqual(result["enterprise_value"], 1100)

    def test_terminal_growth_must_be_lower_than_wacc(self):
        self.assertIsNone(calc.calculate_dcf(100, 5, 0, 0.05, 0.05, 0, 0, 0, 10))

    def test_interest_is_taken_out_after_tax(self):
        history = calc.get_cash_flow_history(CASH_FLOW, INCOME, is_financial=False)
        self.assertEqual(list(history["fcf"]), [160, 200])
        self.assertAlmostEqual(history["adjusted"].iloc[-1], 208)  # 200 + (20 - 10) x 0.8

    def test_missing_interest_is_shown_as_missing(self):
        income = INCOME.drop(["Interest Expense", "Interest Income"])
        history = calc.get_cash_flow_history(CASH_FLOW, income, is_financial=False)
        self.assertIsNone(history["interest"].iloc[-1])
        self.assertEqual(history["adjusted"].iloc[-1], 200)

    def test_interest_outside_operating_cash_flow_is_ignored(self):
        cash_flow = pd.concat([CASH_FLOW, table({
            "Interest Paid Cff": [-20, -20], "Interest Received Cfi": [10, 10],
        })])
        history = calc.get_cash_flow_history(cash_flow, INCOME, is_financial=False)
        self.assertAlmostEqual(history["adjusted"].iloc[-1], 200)


class TestExcel(unittest.TestCase):
    DATA = {"name": "Test Company", "ticker": "TEST", "statement_currency": "USD",
            "currency": "USD", "price": 10.0}

    def load(self, content):
        return load_workbook(io.BytesIO(content))

    def test_company_file(self):
        ratios = dict.fromkeys(calc.RATIOS, 0.25)
        ratios["Gross margin"] = None
        yearly = calc.get_yearly_figures(INCOME, BALANCE)
        book = self.load(excel_export.export_company(self.DATA, ratios, yearly, NEW))
        self.assertEqual(book.sheetnames, ["Ratios", "Data"])
        sheet = book["Ratios"]
        self.assertEqual(sheet["A4"].value, excel_export.NOTE)
        self.assertEqual((sheet["B7"].value, sheet["B7"].number_format), (0.25, "0.0%"))
        self.assertEqual(sheet["B8"].value, "n/a")
        self.assertEqual(sheet.freeze_panes, "B7")

    def test_peer_file_marks_best_and_worst(self):
        peers = {
            t: {"name": t, "currency": "USD", "year_end": NEW, "ratios": dict.fromkeys(calc.RATIOS, v)}
            for t, v in {"A": 1, "B": 2}.items()
        }
        sheet = self.load(excel_export.export_peers(peers, ["A sentence."])).active
        green, red = "00C6EFCE", "00FFC7CE"
        self.assertEqual([sheet["B7"].fill.fgColor.rgb, sheet["C7"].fill.fgColor.rgb], [red, green])
        # Row 12 is debt-to-equity, where the lower number is better.
        self.assertEqual([sheet["B12"].fill.fgColor.rgb, sheet["C12"].fill.fgColor.rgb], [green, red])

    def test_dcf_file_uses_formulas(self):
        history = calc.get_cash_flow_history(CASH_FLOW, INCOME, is_financial=False)
        inputs = {
            "start": 208, "start_label": "Latest year", "years": 5, "growth": 0.05, "wacc": 0.09,
            "terminal": 0.025, "debt": 400, "debt_source": "Total Debt", "cash": 100,
            "minority": 50, "shares": 100, "years_passed": 0.3,
        }
        sensitivity = calc.calculate_sensitivity(inputs, 1)
        book = self.load(excel_export.export_dcf(self.DATA, history, inputs, 1, sensitivity))
        formulas = {
            row[0].value: row[1].value for row in book["DCF"].iter_rows(min_row=7) if row[1].value
        }
        # Every result on the sheet must be a formula and not a fixed number.
        self.assertGreater(len(formulas), 10)
        for name, formula in formulas.items():
            self.assertTrue(str(formula).startswith("="), name)
        self.assertIn("Inputs!$B$9", formulas["Terminal value"])  # WACC

    def test_file_name_has_no_forbidden_signs(self):
        self.assertRegex(excel_export.make_file_name(["^A/B", "SAP.DE"], "peers"),
                         r"^-A-B_SAP\.DE_peers_\d{4}-\d\d-\d\d\.xlsx$")


class FakeTicker:
    """Pretends to be Yahoo Finance. The tests can change the class values."""
    info = {}
    income_stmt, balance_sheet, cashflow = INCOME, BALANCE, CASH_FLOW

    def __init__(self, ticker):
        self.info = {
            "longName": "Test Company", "currentPrice": 10.0, "currency": "USD",
            "financialCurrency": "USD", "sharesOutstanding": 100, "quoteType": "EQUITY",
            **type(self).info,
        }

    def history(self, **_):
        return pd.DataFrame({"Close": [9.0, 10.0]}, index=[OLD, NEW])


class TestPage(unittest.TestCase):
    """Open the whole page with the made-up company."""

    def setUp(self):
        st.cache_data.clear()
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)

    def open(self, box, text, clear=True, **changes):
        if clear:
            st.cache_data.clear()
        fake = type("Fake", (FakeTicker,), changes)
        with patch("yfinance.Ticker", fake):
            page = AppTest.from_file(APP, default_timeout=30).run()
            page.text_input[box].set_value(text).run()
        self.assertFalse(page.exception)
        return page

    def texts(self, page):
        return " ".join(e.value for kind in ("info", "warning", "error") for e in getattr(page, kind))

    def test_all_sections_work(self):
        self.assertEqual(self.open(0, "TEST").metric[0].value, "10.00 USD")
        self.assertEqual(len(self.open(1, "A,B,C").get("plotly_chart")), 7)
        self.assertEqual(len(self.open(2, "TEST").metric), 3)

    def test_download_button_only_with_results(self):
        for box, text in ((0, "TEST"), (1, "A,B,C"), (2, "TEST")):
            self.assertEqual(len(self.open(box, text).get("download_button")), 1)
        page = self.open(0, "TEST", income_stmt=pd.DataFrame())
        self.assertEqual(len(page.get("download_button")), 0)

    def test_tabs_introduction_and_footer(self):
        page = self.open(0, "")
        self.assertEqual([t.label for t in page.tabs],
                         ["Company Analysis", "Peer Comparison", "DCF Valuation"])
        captions = " ".join(c.value for c in page.caption)
        self.assertIn("Nigora Sharifzoda", captions)
        self.assertIn("Yahoo Finance", captions)

    def test_duplicate_rows_do_not_crash(self):
        double = pd.concat([INCOME, INCOME])
        page = self.open(0, "TEST", income_stmt=double)
        self.assertEqual(page.table[0].value.loc["Net profit margin", "Result"], "20.0%")

    def test_empty_statements_are_not_remembered(self):
        page = self.open(0, "TEST", income_stmt=pd.DataFrame())
        self.assertIn("try again", self.texts(page))
        page = self.open(0, "TEST", clear=False)  # Yahoo works again
        self.assertNotIn("try again", self.texts(page))

    def test_strange_data_does_not_stop_the_page(self):
        strange = INCOME.astype(object)
        strange.loc["Gross Profit"] = "text"
        page = self.open(0, "TEST", income_stmt=strange)
        self.assertIn("unexpected", self.texts(page))
        self.assertEqual(len(page.text_input), 3)  # the other sections are there

    def test_dcf_needs_debt_and_currency(self):
        page = self.open(2, "TEST", balance_sheet=BALANCE.drop("Total Debt"))
        self.assertIn("no debt number", self.texts(page))
        self.assertEqual(len(page.metric), 0)
        page = self.open(2, "TEST", info={"financialCurrency": None})
        self.assertIn("currency", self.texts(page))
        self.assertEqual(len(page.metric), 0)

    def test_dcf_message_for_negative_cash_flow(self):
        page = self.open(2, "TEST", cashflow=table({
            "Operating Cash Flow": [50, 250], "Capital Expenditure": [-100, -90],
        }))
        self.assertIn("not positive", self.texts(page))
        self.assertEqual(len(page.metric), 0)
        self.assertEqual(len(page.get("download_button")), 0)


if __name__ == "__main__":
    unittest.main()
