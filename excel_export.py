# This file builds the Excel files for the three download buttons.
# It uses openpyxl, a package that writes Excel files.
import io
import re
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from calculations import RATIOS, as_percent, compare_ratio

NOTE = "Source: Yahoo Finance via yfinance. For learning purposes, not investment advice."

# ---------- COLORS AND NUMBER FORMATS ----------
DARK = PatternFill("solid", fgColor="1F3864")
LIGHT_GRAY = PatternFill("solid", fgColor="E7E9EE")
LIGHT_GREEN = PatternFill("solid", fgColor="C6EFCE")
LIGHT_RED = PatternFill("solid", fgColor="FFC7CE")
LIGHT_BLUE = PatternFill("solid", fgColor="CFE0F7")
BLUE_TEXT = Font(color="0000FF")  # common in finance: blue = a number you may change

PERCENT = "0.0%"
PERCENT_2 = "0.00%"
NUMBER = "0.00"
MONEY = "#,##0.0"        # for millions, with a comma for thousands
PRICE = "#,##0.00"

# On every sheet, rows 1 to 4 have general information and row 6 has the headers.
HEADER_ROW = 6
MAX_YEARS = 10


# ---------- SMALL HELPERS ----------
def write(sheet, row, column, value, number_format=None, formula=False):
    """Write one cell. Missing values become "n/a"."""
    cell = sheet.cell(row, column)
    cell.value = "n/a" if value is None else value
    if isinstance(value, str) and not formula:
        # Text that starts with "=" must not be read as a formula.
        cell.data_type = "s"
    if value is None:
        cell.alignment = Alignment(horizontal="right")
    if number_format:
        cell.number_format = number_format
    return cell


def in_millions(value):
    return None if value is None else value / 1_000_000


def write_top(sheet, title, currency):
    """Write the information at the top of a sheet."""
    write(sheet, 1, 1, title).font = Font(bold=True, size=14)
    write(sheet, 2, 1, f"Currency: {currency}")
    write(sheet, 3, 1, f"Date of export: {date.today():%Y-%m-%d}")
    write(sheet, 4, 1, NOTE).font = Font(italic=True, color="666666")


def write_headers(sheet, headers, freeze="B"):
    """Write the dark header row and keep it visible when scrolling."""
    for column, text in enumerate(headers, start=1):
        cell = write(sheet, HEADER_ROW, column, text)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = DARK
        cell.alignment = Alignment(
            horizontal="left" if column == 1 else "center", vertical="center", wrap_text=True
        )
    sheet.freeze_panes = f"{freeze}{HEADER_ROW + 1}"


def set_widths(sheet, widths):
    for column, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(column)].width = width


def write_long_text(sheet, row, text, columns, characters):
    """Write a long text over several columns. characters = how many fit in a line."""
    sheet.merge_cells(start_row=row, start_column=1, end_row=row, end_column=columns)
    write(sheet, row, 1, text).alignment = Alignment(wrap_text=True, vertical="top")
    # Excel doesn't adjust the height of merged cells, so we estimate it.
    sheet.row_dimensions[row].height = 16 * (len(text) // characters + 1)


def to_bytes(workbook):
    """Turn the workbook into data that the download button can use."""
    file = io.BytesIO()
    workbook.save(file)
    return file.getvalue()


def make_file_name(tickers, kind):
    """For example AAPL_analysis_2026-12-16.xlsx."""
    # Some tickers have signs that are not allowed in file names, such as ^ or =.
    names = [re.sub(r"[^A-Za-z0-9.-]", "-", ticker) for ticker in tickers]
    return f"{'_'.join(names)}_{kind}_{date.today():%Y-%m-%d}.xlsx"


def ratio_format(name):
    """Percentages like 25.3%, multiples like 1.23."""
    return PERCENT if RATIOS[name]["format"] is as_percent else NUMBER


# ---------- 1. COMPANY ANALYSIS ----------
def export_company(data, ratios, yearly, year_end):
    """Sheet "Ratios" and sheet "Data"."""
    workbook = Workbook()
    title = f"{data['name']} ({data['ticker']})"
    currency = data["statement_currency"] or "unknown"

    sheet = workbook.active
    sheet.title = "Ratios"
    write_top(sheet, title, currency)
    write(sheet, 5, 1, f"Financial year ending {year_end:%d %B %Y}")
    write_headers(sheet, ["Ratio", "Result", "Formula"])
    for row, (name, value) in enumerate(ratios.items(), start=HEADER_ROW + 1):
        write(sheet, row, 1, name)
        write(sheet, row, 2, value, ratio_format(name))
        write(sheet, row, 3, RATIOS[name]["formula"])
    set_widths(sheet, [28, 14, 62])

    sheet = workbook.create_sheet("Data")
    write_top(sheet, title, f"{currency}, in millions")
    write_headers(sheet, ["Financial year ending", *[f"{day:%d %b %Y}" for day in yearly]])
    # All years have the same rows, so we take the names from the first one.
    for row, name in enumerate(next(iter(yearly.values())), start=HEADER_ROW + 1):
        write(sheet, row, 1, name)
        for column, figures in enumerate(yearly.values(), start=2):
            value = figures[name]
            if isinstance(value, str):
                # The two rows that say where revenue and debt come from.
                write(sheet, row, column, value).alignment = Alignment(
                    horizontal="right", vertical="top", wrap_text=True
                )
            else:
                write(sheet, row, column, in_millions(value), MONEY)
    set_widths(sheet, [36, *[20] * len(yearly)])
    return to_bytes(workbook)


# ---------- 2. PEER COMPARISON ----------
def export_peers(peers, sentences):
    """One sheet with all ratios, the summary and the list of companies."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Peer Comparison"
    currencies = ", ".join(f"{t} {p['currency'] or 'unknown'}" for t, p in peers.items())
    write_top(sheet, ", ".join(peers), f"{currencies} (the ratios have no currency)")
    write_headers(sheet, ["Ratio", *peers])

    row = HEADER_ROW
    for name in RATIOS:
        row += 1
        write(sheet, row, 1, name)
        result = compare_ratio(name, peers)
        for column, ticker in enumerate(peers, start=2):
            cell = write(sheet, row, column, result["values"].get(ticker), ratio_format(name))
            if ticker in result["best"]:
                cell.fill = LIGHT_GREEN
            elif ticker in result["worst"]:
                cell.fill = LIGHT_RED

    # Texts go over at least 5 columns, so that they are easy to read.
    columns = max(5, len(peers) + 1)
    characters = 30 + 16 * (columns - 1)
    row += 1
    write_long_text(
        sheet, row,
        "Green = best, red = worst. For debt-to-equity a lower number is better. n/a = not "
        "available, because a number is missing or equity is not positive.",
        columns, characters,
    )

    row += 2
    write(sheet, row, 1, "Analyst Summary").font = Font(bold=True, size=12)
    text = " ".join(sentences) or "There is not enough data to write a summary."
    write_long_text(sheet, row + 1, text, columns, characters)
    write_long_text(
        sheet, row + 2, "This summary is automatic and based only on these ratios.",
        columns, characters,
    )

    row += 4
    write(sheet, row, 1, "Companies").font = Font(bold=True, size=12)
    for ticker, peer in peers.items():
        row += 1
        write(sheet, row, 1, ticker)
        write(sheet, row, 2, f"{peer['name']}, financial year ending {peer['year_end']:%d %b %Y}")
    set_widths(sheet, [30, *[16] * (columns - 1)])
    return to_bytes(workbook)


# ---------- 3. DCF VALUATION ----------
def write_inputs_sheet(sheet, data, inputs, rate):
    """Write all assumptions. Returns a dictionary with the address of each one.

    Example: cells["wacc"] is "Inputs!$B$9". The formulas on the DCF sheet use
    these addresses, so a change on this sheet changes the whole valuation.
    """
    currency, price_currency = data["statement_currency"], data["currency"]
    money = f"Millions {currency}"
    rows = [
        # key, name, value, number format, explanation
        ("start", "Starting free cash flow", in_millions(inputs["start"]), MONEY,
         f"{money}. {inputs['start_label']}, adjusted for interest after tax"),
        ("growth", "FCF growth per year", inputs["growth"], PERCENT_2, "During the forecast years"),
        ("wacc", "WACC (discount rate)", inputs["wacc"], PERCENT_2, "Must be higher than terminal growth"),
        ("terminal", "Terminal growth rate", inputs["terminal"], PERCENT_2, "Per year, after the forecast"),
        ("years", "Years to forecast", inputs["years"], "0", f"A whole number from 1 to {MAX_YEARS}"),
        ("passed", "Time since the latest statement", inputs["years_passed"], NUMBER,
         "In years, on the date of export"),
        ("debt", "Total debt", in_millions(inputs["debt"]), MONEY,
         f"{money}. Source: {inputs['debt_source']}"),
        ("cash", "Cash and short-term investments", in_millions(inputs["cash"]), MONEY, money),
        ("net_debt", "Net debt", None, MONEY, f"{money}. Formula: Total debt − Cash"),
        ("minority", "Minority interest", in_millions(inputs["minority"]), MONEY,
         f"{money}. The part of subsidiaries that belongs to other owners"),
        ("shares", "Shares outstanding", in_millions(inputs["shares"]), MONEY, "Millions of shares"),
        ("rate", "Exchange rate", rate, "#,##0.0000", f"1 {currency} in {price_currency}"),
        ("price", "Current share price", data["price"], PRICE, price_currency),
    ]
    write_headers(sheet, ["Input", "Value", "Explanation"])
    cells = {}
    for row, (key, name, value, number_format, text) in enumerate(rows, start=HEADER_ROW + 1):
        cells[key] = f"Inputs!$B${row}"
        write(sheet, row, 1, name)
        write(sheet, row, 2, value, number_format).font = BLUE_TEXT
        write(sheet, row, 3, text)
        if key == "years":
            rule = DataValidation(type="whole", operator="between", formula1="1", formula2=str(MAX_YEARS))
            rule.showErrorMessage = True
            rule.error = f"Please enter a whole number from 1 to {MAX_YEARS}."
            sheet.add_data_validation(rule)
            rule.add(f"B{row}")

    # Net debt is calculated, so it is black and not blue.
    net_debt = sheet[cells["net_debt"].split("!")[1].replace("$", "")]
    net_debt.value = f"={cells['debt']}-{cells['cash']}".replace("Inputs!", "")
    net_debt.font = Font()
    net_debt.alignment = Alignment()

    row = HEADER_ROW + len(rows) + 2
    write(sheet, row, 1, "Check")
    check = f'=IF({cells["wacc"]}>{cells["terminal"]},"OK","WACC must be higher than terminal growth")'
    write(sheet, row, 2, check.replace("Inputs!", ""), formula=True)
    write(sheet, row + 1, 1, "Change the blue numbers, and the sheet DCF is calculated again.")
    set_widths(sheet, [34, 16, 72])
    return cells


def write_dcf_sheet(sheet, data, history, cells):
    """Write the valuation with real Excel formulas."""
    currency, price_currency = data["statement_currency"], data["currency"]
    first_past = 4                              # column D
    first_year = first_past + len(history)      # the first forecast column
    last_year = first_year + MAX_YEARS - 1
    write_headers(sheet, [
        "Item", "Value", "How it is calculated",
        *[f"{day:%d %b %Y}" for day in history["date"]],
        *[f"Year {n}" for n in range(1, MAX_YEARS + 1)],
    ])
    rows = {}             # remembers the row number of each item
    row = HEADER_ROW

    def add_title(text):
        nonlocal row
        row += 1
        for column in range(1, last_year + 1):
            sheet.cell(row, column).fill = LIGHT_GRAY
        write(sheet, row, 1, text).font = Font(bold=True)

    def add_item(key, name, how):
        nonlocal row
        row += 1
        rows[key] = row
        write(sheet, row, 1, name)
        write(sheet, row, 3, how)

    def add_value(key, name, how, formula, number_format=MONEY, bold=False):
        # IFERROR: if an earlier step has no result, show n/a and not an Excel error.
        add_item(key, name, how)
        cell = write(sheet, row, 2, f'=IFERROR({formula},"n/a")', number_format, formula=True)
        cell.alignment = Alignment(horizontal="right")
        cell.font = Font(bold=bold)
        sheet.cell(row, 1).font = Font(bold=bold)

    def value(key):
        """The address of a result in column B."""
        return f"$B${rows[key]}"

    # --- The past: downloaded numbers, and formulas for free cash flow ---
    add_title("1. Free cash flow in the past")
    add_item("operating", "Operating cash flow", "From the cash flow statement")
    add_item("spending", "Capital expenditure", "From the cash flow statement")
    add_item("fcf", "Free cash flow", "Operating cash flow − Capital expenditure")
    add_item("interest", "Interest after tax", "(Interest paid − Interest received) × (1 − tax rate)")
    add_item("adjusted", "Adjusted free cash flow", "Free cash flow + Interest after tax")
    for column, year in enumerate(history.to_dict("records"), start=first_past):
        c = get_column_letter(column)
        for key in ("operating", "spending", "interest"):
            write(sheet, rows[key], column, in_millions(year[key]), MONEY)
        formulas = {
            "fcf": f'=IFERROR({c}{rows["operating"]}-{c}{rows["spending"]},"n/a")',
            # N() turns the text n/a into 0, as in the app.
            "adjusted": f'=IFERROR({c}{rows["fcf"]}+N({c}{rows["interest"]}),"n/a")',
        }
        for key, formula in formulas.items():
            cell = write(sheet, rows[key], column, formula, MONEY, formula=True)
            cell.alignment = Alignment(horizontal="right")

    # --- The forecast: always 10 columns. Years that are not used show "–". ---
    add_title("2. Forecast, discounted to today")
    add_item("year", "Year", "Years after the latest statement")
    add_item("forecast", "Forecast free cash flow", "Starting FCF × (1 + growth) ^ year")
    add_item("distance", "Years from today", "Year − Time since the latest statement")
    add_item("factor", "Discount factor", "1 ÷ (1 + WACC) ^ years from today")
    add_item("present", "Present value", "Forecast free cash flow × Discount factor")
    for number in range(1, MAX_YEARS + 1):
        column = first_year + number - 1
        c = get_column_letter(column)
        year = f"{c}${rows['year']}"
        write(sheet, rows["year"], column, number, "0")
        formulas = {
            "forecast": (f"{cells['start']}*(1+{cells['growth']})^{year}", MONEY),
            "distance": (f"{year}-{cells['passed']}", NUMBER),
            "factor": (f"1/(1+{cells['wacc']})^{c}{rows['distance']}", "0.0000"),
            "present": (f"{c}{rows['forecast']}*{c}{rows['factor']}", MONEY),
        }
        for key, (formula, number_format) in formulas.items():
            text = f'=IF({year}<={cells["years"]},{formula},"–")'
            cell = write(sheet, rows[key], column, text, number_format, formula=True)
            cell.alignment = Alignment(horizontal="right")

    def all_years(key):
        """The addresses of one row for all forecast years, for example H15:Q15."""
        return (f"${get_column_letter(first_year)}${rows[key]}:"
                f"${get_column_letter(last_year)}${rows[key]}")

    # --- Terminal value ---
    wacc, terminal = cells["wacc"], cells["terminal"]
    add_title("3. Terminal value (Gordon growth)")
    add_value("last", "Free cash flow in the last forecast year", "From the forecast above",
              f"INDEX({all_years('forecast')},{cells['years']})")
    add_value("terminal", "Terminal value",
              "Last FCF × (1 + terminal growth) ÷ (WACC − terminal growth)",
              f'IF({wacc}>{terminal},{value("last")}*(1+{terminal})/({wacc}-{terminal}),"n/a")')
    add_value("terminal_present", "Present value of the terminal value",
              "Terminal value × Discount factor of the last year",
              f"{value('terminal')}*INDEX({all_years('factor')},{cells['years']})")

    # --- From the company to one share ---
    add_title("4. Value per share")
    add_value("sum", "Sum of the present values", "All forecast years together",
              f"SUM({all_years('present')})")
    add_value("enterprise", "Enterprise value", "Sum of present values + Present value of terminal value",
              f"{value('sum')}+{value('terminal_present')}")
    add_value("net_debt", "Net debt", "Total debt − Cash, from the sheet Inputs", cells["net_debt"])
    add_value("minority", "Minority interest", "From the sheet Inputs", cells["minority"])
    add_value("equity", "Equity value", "Enterprise value − Net debt − Minority interest",
              f"{value('enterprise')}-{value('net_debt')}-{value('minority')}")
    add_value("shares", "Shares outstanding (millions)", "From the sheet Inputs", cells["shares"])
    add_value("per_share", f"Value per share ({currency})", "Equity value ÷ Shares outstanding",
              f"{value('equity')}/{value('shares')}", PRICE, bold=True)
    if currency != price_currency:
        add_value("per_share", f"Value per share ({price_currency})",
                  "Value per share × Exchange rate", f"{value('per_share')}*{cells['rate']}",
                  PRICE, bold=True)
    add_value("price", f"Current share price ({price_currency})", "From the sheet Inputs",
              cells["price"], PRICE)
    add_value("upside", "Upside or downside", "Value per share ÷ Current share price − 1",
              f"{value('per_share')}/{value('price')}-1", PERCENT, bold=True)

    set_widths(sheet, [40, 16, 58, *[13] * (last_year - 3)])


def write_sensitivity_sheet(sheet, sensitivity):
    """Write the value per share for other rates. These are fixed numbers."""
    waccs, growths, values = sensitivity
    write_headers(sheet, ["WACC ↓   Terminal growth →", *growths])
    for column in range(2, len(growths) + 2):
        sheet.cell(HEADER_ROW, column).number_format = PERCENT_2
    for row, (wacc, line) in enumerate(zip(waccs, values), start=HEADER_ROW + 1):
        write(sheet, row, 1, wacc, PERCENT_2).alignment = Alignment(horizontal="left")
        for column, number in enumerate(line, start=2):
            if number is not None and number <= 0:
                number = "below 0"
            write(sheet, row, column, number, PRICE).alignment = Alignment(horizontal="right")
    # The user's own choice is in the middle.
    sheet.cell(HEADER_ROW + 1 + len(waccs) // 2, 2 + len(growths) // 2).fill = LIGHT_BLUE

    row = HEADER_ROW + len(waccs) + 2
    write(sheet, row, 1, "Value per share. The blue cell is the choice made in the app.")
    write(sheet, row + 1, 1, "n/a = terminal growth is not lower than WACC.")
    write(sheet, row + 2, 1, "These are fixed numbers. They do not change if you edit the sheet Inputs.")
    set_widths(sheet, [30, *[14] * len(growths)])


def export_dcf(data, history, inputs, rate, sensitivity):
    """Sheets "Inputs", "DCF" and "Sensitivity"."""
    workbook = Workbook()
    title = f"{data['name']} ({data['ticker']})"
    currency, price_currency = data["statement_currency"], data["currency"]
    both = f"{currency}, in millions. Share price: {price_currency}"

    inputs_sheet = workbook.active
    inputs_sheet.title = "Inputs"
    write_top(inputs_sheet, title, both)
    cells = write_inputs_sheet(inputs_sheet, data, inputs, rate)

    dcf_sheet = workbook.create_sheet("DCF")
    write_top(dcf_sheet, title, both)
    write_dcf_sheet(dcf_sheet, data, history, cells)

    sensitivity_sheet = workbook.create_sheet("Sensitivity")
    write_top(sensitivity_sheet, title, f"{price_currency} per share")
    write_sensitivity_sheet(sensitivity_sheet, sensitivity)

    # openpyxl writes formulas but can't calculate them. This tells Excel to
    # calculate everything when the file is opened.
    workbook.calculation.fullCalcOnLoad = True
    return to_bytes(workbook)
