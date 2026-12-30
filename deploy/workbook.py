"""Writes the pack of one month as an Excel workbook. Subtotals are formulas, and a column compares each one with the semantic model."""
import io
import re

NUMBER, SHARE = '#,##0;(#,##0);"-"', "0.0%"
AMOUNTS = ["Actual", "Budget", "Last year", "Actual YTD", "Budget YTD", "Last year YTD", "Outlook", "Budget year"]


def workbook(lines, line_accounts, comments, checks, month):
    """lines: rows of (line, kind, eight amounts). line_accounts: {line: set of accounts}. comments and checks: rows of text."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter as letter
    book = Workbook()
    s = book.active
    s.title = "Profit and loss"
    bold, grey = Font(bold=True), PatternFill("solid", fgColor="E9EDF0")
    s["A1"], s["A2"] = f"Meridian Retail Co, {month}", "Pounds. Income is positive and cost is negative. Subtotals are formulas."
    s["A1"].font = Font(bold=True, size=14)
    heads = ["Line", "Actual", "Budget", "Difference", "Last year", "Actual YTD", "Budget YTD", "Difference YTD", "Last year YTD", "Outlook", "Budget year", "Difference year", "Agrees with the model"]
    place = {0: 2, 1: 3, 2: 5, 3: 6, 4: 7, 5: 9, 6: 10, 7: 11}               # amount number -> column
    for c, h in enumerate(heads, 1):
        s.cell(4, c, h).font = bold
        s.cell(4, c).alignment = Alignment(wrap_text=True, vertical="top")
    row = {line: i for i, (line, *_) in enumerate(lines, 5)}
    detail = {line for line, kind, *_ in lines if kind == "detail"}
    for line, kind, *amounts in lines:
        r = row[line]
        s.cell(r, 1, line)
        inside = [row[d] for d in detail if line_accounts[d] <= line_accounts[line]]
        for i, v in enumerate(amounts):
            c = place[i]
            if kind == "detail":
                s.cell(r, c, round(float(v), 2))
            elif kind == "total":
                s.cell(r, c, "=" + "+".join(f"{letter(c)}{x}" for x in sorted(inside)))
            else:
                whole = next(row[t] for t, k, *_ in lines if k == "total" and line_accounts[t] == line_accounts[line])
                s.cell(r, c, f"={letter(c)}{whole}/{letter(c)}{row['Net sales']}")
            s.cell(r, c).number_format = SHARE if kind == "percent" else NUMBER
        for c, a, b in ((4, "B", "C"), (8, "F", "G"), (12, "J", "K")):
            s.cell(r, c, f"={a}{r}-{b}{r}").number_format = SHARE if kind == "percent" else NUMBER
        if kind != "detail":
            limit = 0.0001 if kind == "percent" else 0.5
            tests = ",".join(f"ABS({letter(place[i])}{r}-({float(v)!r}))<{limit}" for i, v in enumerate(amounts))
            s.cell(r, 13, f'=IF(AND({tests}),"Yes","No")')
        if kind == "total":
            for c in range(1, 14):
                s.cell(r, c).font, s.cell(r, c).fill = bold, grey
    s.column_dimensions["A"].width = 36
    for c in range(2, 14):
        s.column_dimensions[letter(c)].width = 14
    s.freeze_panes = "B5"
    s.page_setup.orientation, s.page_setup.paperSize, s.page_setup.fitToWidth, s.page_setup.fitToHeight = "landscape", 9, 1, 0
    s.sheet_properties.pageSetUpPr.fitToPage = True
    for name, heads, rows, widths in (("Comments", ["Line", "Difference", "Comment", "Written by"], comments, (30, 14, 90, 26)), ("Checks", ["Check", "Result", "What it found", "Effect on profit"], checks, (36, 14, 90, 18))):
        t = book.create_sheet(name)
        t.append(heads)
        for x in rows:
            t.append(list(x))
        for c, w in enumerate(widths, 1):
            t.column_dimensions[letter(c)].width = w
            t.cell(1, c).font = bold
            for r in range(2, len(rows) + 2):
                t.cell(r, c).alignment = Alignment(wrap_text=True, vertical="top")
                if isinstance(t.cell(r, c).value, float):
                    t.cell(r, c).number_format = NUMBER
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def plain(row):
    """Empty cells of a query come back as NaN, NaT or NA. A workbook wants None."""
    import pandas as pd
    return tuple(None if pd.isna(v) else v for v in row)


def wrong_totals(data, lines):
    """Works out every formula in the finished file and returns those that differ from the given amounts."""
    from openpyxl import load_workbook
    s, wrong = load_workbook(io.BytesIO(data))["Profit and loss"], []

    def value(ref):
        v = s[ref].value
        return eval(re.sub(r"[A-Z]+\d+", lambda m: f"({value(m[0])!r})", v[1:])) if isinstance(v, str) else v             # noqa: S307  plus, minus and divide only
    for r, (line, _, *amounts) in enumerate(lines, 5):
        wrong += [(line, a) for column, a, v in zip("BCEFGIJK", AMOUNTS, amounts) if abs(value(f"{column}{r}") - float(v)) > 0.1]
    return wrong


def save(model, workspace, lakehouse, month):
    """Writes the pack of one month to Files/packs in the lakehouse. Runs in a Fabric notebook."""
    import notebookutils
    lines, *rest = from_model(model, workspace, month)
    data = workbook(lines, *rest, month)
    wrong = wrong_totals(data, lines)
    if wrong:
        raise ValueError(f"Subtotals differ from the model: {wrong}")
    name = f"Finance pack {month}.xlsx"
    with open(f"/tmp/{name}", "wb") as f:
        f.write(data)
    target = f"abfss://{workspace}@onelake.dfs.fabric.microsoft.com/{lakehouse}/Files/packs/{name}"
    notebookutils.fs.cp(f"file:/tmp/{name}", target)
    return target, len(lines), [len(x) for x in rest[1:]]


def from_model(model, workspace, month):
    """Asks the published model for everything the workbook needs."""
    import sempy.fabric as fabric

    def ask(body):
        return [plain(r) for r in fabric.evaluate_dax(model, body, workspace=workspace).itertuples(index=False)]
    pick = f"TREATAS ( {{ \"{month}\" }}, 'Month'[month] )"
    values = ", ".join(f'"{a}", [{a}]' for a in AMOUNTS)
    lines = [(x[0], x[1], *(v or 0 for v in x[3:])) for x in ask(f"EVALUATE SUMMARIZECOLUMNS ( 'Line'[line], 'Line'[kind], 'Line'[line_sort], {pick}, {values} ) ORDER BY 'Line'[line_sort]")]
    accounts = {}
    for line, account in ask("EVALUATE 'Line account'"):
        accounts.setdefault(line, set()).add(account)
    comments = [(x[0], *x[2:]) for x in ask(f"""EVALUATE FILTER ( SUMMARIZECOLUMNS ( 'Line'[line], 'Line'[line_sort], {pick}, "d", [Difference], "c", [Comment], "w", [Written by] ), NOT ISBLANK ( [c] ) ) ORDER BY 'Line'[line_sort]""")]
    checks = [(x[0], *x[2:]) for x in ask(f"""EVALUATE SUMMARIZECOLUMNS ( 'Check'[check], 'Check'[check_sort], {pick}, "r", [Check result], "n", [Check note], "e", [Check effect] ) ORDER BY 'Check'[check_sort]""")]
    return lines, accounts, comments, checks
