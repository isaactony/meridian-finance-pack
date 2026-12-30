"""Every measure of the model: name -> (folder, format, DAX).

A line of the profit and loss account is a list of accounts, so subtotals need no DAX of their own.
Income is positive and cost is negative: a positive difference is always good for profit.
"""
THOUSANDS, POUNDS, PCT, INT = "#,0,;(#,0,);0", "£#,0;-£#,0;£0", "0.0%", "#,0"
HOT, INK, BAR = "%23c2410c", "%231b2733", "%238fa1b0"
M = {}


def add(folder, name, dax, fmt=None, image=False, dynamic=None):
    M[name] = {"folder": folder, "format": fmt, "dax": dax.strip("\n"), "image": image, "dynamic": dynamic}


MIXED = f"""IF ( SELECTEDVALUE ( 'Line'[kind] ) = "percent", "0.0%;-0.0%;0.0%", "{THOUSANDS}" )"""

# ---- which months a figure covers. The reader picks one month.
SPANS = {
    "": "",
    " YTD": "'Month'[fiscal_year] = thisYear && 'Month'[month_start] <= thisMonth",
}
PICKED = "VAR thisMonth = MAX ( 'Month'[month_start] )\nVAR thisYear = MAX ( 'Month'[fiscal_year] )\n"


def span(expression, condition):
    return f"CALCULATE ( {expression}, REMOVEFILTERS ( 'Month' ), {condition} )" if condition else expression


# ---- amounts of the accounts behind the current line
def of_line(table, extra=""):
    return f"CALCULATE ( SUM ( '{table}'[amount] ), TREATAS ( VALUES ( 'Line account'[account] ), 'Account'[account] ){extra} )"


add("Amounts", "Ledger amount", of_line("Ledger"), POUNDS)
add("Amounts", "Budget amount", of_line("Plan", ", 'Version'[version] = \"Budget\""), POUNDS)
add("Amounts", "Forecast to come", """
VAR latest = MAXX ( FILTER ( ALL ( 'Version' ), 'Version'[version] <> "Budget" && 'Version'[known_to] <= MAX ( 'Month'[month_start] ) ), 'Version'[version_sort] )
"""[1:] + PICKED + """RETURN
    CALCULATE (
        SUM ( 'Plan'[amount] ),
        TREATAS ( VALUES ( 'Line account'[account] ), 'Account'[account] ),
        REMOVEFILTERS ( 'Version' ), 'Version'[version_sort] = latest,
        REMOVEFILTERS ( 'Month' ), 'Month'[fiscal_year] = thisYear && 'Month'[month_start] > thisMonth
    )""", POUNDS)

AMOUNT = {}
for tag, condition in SPANS.items():
    AMOUNT[f"Actual{tag}"] = PICKED + "RETURN " + span("[Ledger amount]", condition)
    AMOUNT[f"Budget{tag}"] = PICKED + "RETURN " + span("[Budget amount]", condition)
AMOUNT["Last year"] = PICKED + "RETURN " + span("[Ledger amount]", "'Month'[month_start] = EDATE ( thisMonth, -12 )")
AMOUNT["Last year YTD"] = PICKED + "RETURN " + span("[Ledger amount]", "'Month'[fiscal_year] = thisYear - 1 && 'Month'[month_start] <= EDATE ( thisMonth, -12 )")
AMOUNT["Budget year"] = PICKED + "RETURN " + span("[Budget amount]", "'Month'[fiscal_year] = thisYear")
AMOUNT["Last full year"] = PICKED + "RETURN " + span("[Ledger amount]", "'Month'[fiscal_year] = thisYear - 1")
AMOUNT["Outlook"] = PICKED + "RETURN " + span("[Ledger amount]", SPANS[" YTD"]) + " + [Forecast to come]"
for n, dax in AMOUNT.items():
    add("Amounts", f"{n} amount in £" if n != "Outlook" else "Outlook in £", dax, POUNDS)
    source = f"{n} amount in £" if n != "Outlook" else "Outlook in £"
    add("Profit and loss", n, f"""
IF (
    SELECTEDVALUE ( 'Line'[kind] ) = "percent",
    DIVIDE ( [{source}], CALCULATE ( [{source}], REMOVEFILTERS ( 'Line' ), 'Line'[line] = "Net sales" ) ),
    [{source}]
)""", dynamic=MIXED)
for n, a, b in (("Difference", "Actual", "Budget"), ("Difference YTD", "Actual YTD", "Budget YTD"), ("Difference year", "Outlook", "Budget year"), ("On last year", "Actual", "Last year")):
    add("Profit and loss", n, f"[{a}] - [{b}]", dynamic=MIXED)
add("Profit and loss", "Difference %", """IF ( SELECTEDVALUE ( 'Line'[kind] ) <> "percent", DIVIDE ( [Difference], ABS ( [Budget] ) ) )""", "+0%;-0%;0%")

# ---- the figures the pages open with
for short, line in (("Profit", "Profit before tax"), ("Net sales", "Net sales"), ("Margin", "Gross margin"), ("Gross profit", "Gross profit")):
    for n in ("Actual", "Budget", "Last year", "Actual YTD", "Budget YTD", "Last year YTD", "Outlook", "Budget year", "Last full year"):
        add("Key figures", f"{short}: {n}", f"""CALCULATE ( [{n}], REMOVEFILTERS ( 'Line' ), 'Line'[line] = "{line}" )""", PCT if short == "Margin" else POUNDS)

# ---- from budget to actual
L = lambda measure, line: f"""CALCULATE ( [{measure}], REMOVEFILTERS ( 'Line' ), 'Line'[line] = "{line}" )"""          # noqa: E731
STORE = ("Store wages", "Rent and business rates", "Energy", "Card fees", "Delivery")
add("Bridge", "Step value", f"""
VAR costRate = DIVIDE ( {L("Budget", "Cost of goods sold")}, {L("Budget", "Gross sales")} )
VAR volumeEffect = {L("Difference", "Gross sales")} * ( 1 + costRate )
VAR productCost = {L("Actual", "Cost of goods sold")} - costRate * {L("Actual", "Gross sales")}
VAR discounts = {L("Difference", "Discounts")}
VAR refunds = {L("Difference", "Refunds")} + {L("Difference", "Returned goods restocked")}
VAR storeCosts = {" + ".join(L("Difference", n) for n in STORE)}
RETURN
    SWITCH (
        SELECTEDVALUE ( 'Step'[step_sort] ),
        1, [Profit: Budget],
        2, volumeEffect,
        3, discounts,
        4, refunds,
        5, productCost,
        6, storeCosts,
        7, [Profit: Actual] - [Profit: Budget] - volumeEffect - discounts - refunds - productCost - storeCosts,
        8, [Profit: Actual]
    )""", POUNDS)
add("Bridge", "Step name", "SELECTEDVALUE ( 'Step'[step] )")

# ---- comments: which differences need one, and which have none
add("Comments", "Needs a comment", """
INT (
    SELECTEDVALUE ( 'Line'[kind] ) = "detail"
        && ABS ( [Difference] ) >= 5000
        && ABS ( [Difference] ) >= 0.05 * ABS ( [Budget] )
)""", "0")
add("Comments", "Comments needed", "SUMX ( VALUES ( 'Line'[line] ), [Needs a comment] )", "0")
add("Comments", "Comment", """
VAR said = CALCULATE ( MAX ( 'Comments'[comment] ) )
RETURN IF ( HASONEVALUE ( 'Line'[line] ) && [Needs a comment] = 1, COALESCE ( said, "No comment yet" ) )""")
add("Comments", "Written by", "IF ( HASONEVALUE ( 'Line'[line] ) && [Needs a comment] = 1, CALCULATE ( MAX ( 'Comments'[owner] ) ) )")
add("Comments", "Comments missing", """COUNTROWS ( FILTER ( VALUES ( 'Line'[line] ), [Comment] = "No comment yet" ) ) + 0""", "0")
add("Comments", "Colour of comment", """IF ( [Comment] = "No comment yet", "#c2410c", "#1b2733" )""")

add("Comments", "Difference of a large line", "IF ( CALCULATE ( [Needs a comment], REMOVEFILTERS ( 'Centre' ) ) = 1, [Difference] )", POUNDS)

# ---- checks before the pack goes out. An effect is what putting it right would add to the month's profit.
ALL_PROFIT = "'Account'[account] >= 4000"
add("Checks", "Sales not in the ledger", """
VAR tills = SUM ( 'Tills'[gross_sales] ) - SUM ( 'Tills'[discount] ) - SUM ( 'Tills'[refund] ) - SUM ( 'Tills'[cost] ) + SUM ( 'Tills'[restocked] )
RETURN ROUND ( tills - CALCULATE ( SUM ( 'Ledger'[amount] ), 'Account'[account] >= 4000 && 'Account'[account] < 6000 ), 2 )""", POUNDS)
add("Checks", "Days missing", """
COUNTROWS (
    FILTER (
        SUMMARIZE ( 'Tills', 'Tills'[date], 'Tills'[cost_centre] ),
        VAR d = 'Tills'[date]
        VAR c = 'Tills'[cost_centre]
        VAR sold = CALCULATE ( SUM ( 'Tills'[gross_sales] ) )
        RETURN sold > 0 && ISEMPTY ( CALCULATETABLE ( 'Ledger', REMOVEFILTERS ( 'Tills' ), 'Ledger'[posted_on] = d, 'Ledger'[cost_centre] = c, 'Ledger'[account] = 4000 ) )
    )
) + 0""", "0")
add("Checks", "Journals out of balance", "COUNTROWS ( FILTER ( VALUES ( 'Ledger'[journal_id] ), ABS ( CALCULATE ( SUM ( 'Ledger'[amount] ) ) ) > 0.005 ) ) + 0", "0")
add("Checks", "Changed after closing", PICKED + f"""VAR closed = MAX ( 'Month'[close_date] )
VAR asItIs =
    CALCULATE ( SUM ( 'Ledger'[amount] ), {ALL_PROFIT}, 'Ledger'[created_on] <= closed, REMOVEFILTERS ( 'Month' ), 'Month'[month_start] < thisMonth )
VAR atClose = CALCULATE ( SUM ( 'Locked'[amount] ), REMOVEFILTERS ( 'Month' ), 'Month'[month_start] < thisMonth )
RETURN ROUND ( asItIs - atClose, 2 )""", POUNDS)
add("Checks", "Regular costs missing", """
SUMX (
    FILTER (
        CROSSJOIN ( VALUES ( 'Centre'[cost_centre] ), FILTER ( ALL ( 'Account'[account] ), 'Account'[account] IN { 6000, 6010, 6020, 6030 } ) ),
        VAR planned = CALCULATE ( SUM ( 'Plan'[amount] ), 'Version'[version] = "Budget" )
        RETURN planned <> 0 && ABS ( CALCULATE ( SUM ( 'Ledger'[amount] ) ) ) < 0.4 * ABS ( planned )
    ),
    CALCULATE ( SUM ( 'Plan'[amount] ), 'Version'[version] = "Budget" ) - CALCULATE ( SUM ( 'Ledger'[amount] ) )
) + 0""", POUNDS)
add("Checks", "Entered twice", f"""
VAR invoices =
    ADDCOLUMNS (
        CALCULATETABLE ( SUMMARIZE ( 'Ledger', 'Ledger'[supplier], 'Ledger'[invoice_no] ), {ALL_PROFIT}, NOT ISBLANK ( 'Ledger'[invoice_no] ) ),
        "@journals", CALCULATE ( DISTINCTCOUNT ( 'Ledger'[journal_id] ), {ALL_PROFIT} ),
        "@amount", CALCULATE ( SUM ( 'Ledger'[amount] ), {ALL_PROFIT} )
    )
RETURN - SUMX ( FILTER ( invoices, [@journals] > 1 ), [@amount] * DIVIDE ( [@journals] - 1, [@journals] ) ) + 0""", POUNDS)
add("Checks", "Head office costs on a shop", """
CALCULATE ( SUM ( 'Ledger'[amount] ), 'Account'[section] = "Central costs", 'Centre'[kind] <> "Head office" ) + 0""", POUNDS)
add("Checks", "Costs of earlier months", f"CALCULATE ( SUM ( 'Ledger'[amount] ), {ALL_PROFIT}, FILTER ( ALL ( 'Ledger'[service_month], 'Ledger'[period] ), 'Ledger'[service_month] < 'Ledger'[period] ) ) + 0", POUNDS)
add("Checks", "Check effect", """
SWITCH (
    SELECTEDVALUE ( 'Check'[check_sort] ),
    1, [Sales not in the ledger],
    3, [Changed after closing],
    4, [Regular costs missing],
    5, [Entered twice],
    7, - [Costs of earlier months],
    0
)""", POUNDS)
add("Checks", "Corrected profit", "[Profit: Actual] + SUMX ( ALL ( 'Check'[check_sort] ), [Check effect] )", POUNDS)
add("Checks", "Reported profit", "[Profit: Actual] + 0", POUNDS)
add("Checks", "Check failed", """
SWITCH (
    SELECTEDVALUE ( 'Check'[check_sort] ),
    1, INT ( [Days missing] > 0 || ABS ( [Sales not in the ledger] ) > 1 ),
    2, INT ( [Journals out of balance] > 0 ),
    3, INT ( ABS ( [Changed after closing] ) > 1 ),
    4, INT ( ABS ( [Regular costs missing] ) > 1 ),
    5, INT ( ABS ( [Entered twice] ) > 1 ),
    6, INT ( ABS ( [Head office costs on a shop] ) > 1 ),
    7, INT ( ABS ( [Costs of earlier months] ) > 1000 ),
    8, INT ( [Comments missing] > 0 )
)""", "0")
add("Checks", "Checks failed", "SUMX ( ALL ( 'Check'[check_sort] ), [Check failed] )", "0")
add("Checks", "Check result", """IF ( [Check failed] = 1, "Look at this", "Fine" )""")
add("Checks", "Colour of check", """IF ( [Check failed] = 1, "#c2410c", "#1b2733" )""")
W = lambda m: f"""FORMAT ( ABS ( {m} ), "£#,0" )"""                                                                     # noqa: E731  an amount in words
add("Checks", "Check note", f"""
VAR shop =
    CONCATENATEX (
        FILTER ( VALUES ( 'Centre'[centre] ), CALCULATE ( SUM ( 'Ledger'[amount] ), 'Account'[section] = "Central costs", 'Centre'[kind] <> "Head office" ) < 0 ), 'Centre'[centre], ", " )
VAR noDay = CONCATENATEX ( FILTER ( VALUES ( 'Centre'[centre] ), [Days missing] > 0 ), 'Centre'[centre], ", " )
VAR noCost = CONCATENATEX ( FILTER ( VALUES ( 'Centre'[centre] ), ABS ( [Regular costs missing] ) > 1 ), 'Centre'[centre], ", " )
VAR twice =
    CONCATENATEX (
        FILTER (
            CALCULATETABLE ( SUMMARIZE ( 'Ledger', 'Ledger'[supplier], 'Ledger'[invoice_no] ), {ALL_PROFIT}, NOT ISBLANK ( 'Ledger'[invoice_no] ) ),
            CALCULATE ( DISTINCTCOUNT ( 'Ledger'[journal_id] ), {ALL_PROFIT} ) > 1 ),
        'Ledger'[supplier] & " " & 'Ledger'[invoice_no], ", " )
VAR silent = CONCATENATEX ( FILTER ( VALUES ( 'Line'[line] ), [Comment] = "No comment yet" ), 'Line'[line], ", " )
VAR failed = [Check failed]
RETURN
    SWITCH (
        SELECTEDVALUE ( 'Check'[check_sort] ),
        1, IF ( failed = 1, "The sales of " & [Days missing] & IF ( [Days missing] = 1, " day are", " days are" ) & " missing for " & noDay, "Every shop and day of the tills is in the ledger" ),
        2, IF ( failed = 1, [Journals out of balance] & " journals do not add up to zero", "All " & FORMAT ( DISTINCTCOUNT ( 'Ledger'[journal_id] ), "#,0" ) & " journals add up to zero" ),
        3, IF ( failed = 1, {W("[Changed after closing]")} & " was entered into a closed month, and belongs in this one", "Earlier months still show what was reported" ),
        4, IF ( failed = 1, noCost & " has no cost for something it pays every month", "Wages, rent, business rates and energy are there for every shop" ),
        5, IF ( failed = 1, twice & " was entered twice", "Every supplier invoice appears once" ),
        6, IF ( failed = 1, {W("[Head office costs on a shop]")} & " of head office costs were charged to " & shop & ". The total does not change", "No shop carries head office costs" ),
        7, IF ( failed = 1, {W("[Costs of earlier months]")} & " belongs to earlier months, but arrived after they were closed", "Nothing large belongs to an earlier month" ),
        8, IF ( failed = 1, "No comment yet for " & silent, "All " & [Comments needed] & " large differences have a comment" )
    )""")

# ---- one row for each cost centre
for n in ("Actual", "Budget", "Actual YTD", "Budget YTD", "Last year"):
    add("Cost centres", f"Result: {n}", f"IF ( NOT ISBLANK ( [Profit: {n}] ), [Profit: {n}] )", THOUSANDS)
add("Cost centres", "Result: difference", "[Profit: Actual] - [Profit: Budget]", "#,0,;-#,0,;0")
add("Cost centres", "Result: difference YTD", "[Profit: Actual YTD] - [Profit: Budget YTD]", "#,0,;-#,0,;0")
add("Cost centres", "Shop sales", "[Net sales: Actual]", THOUSANDS)
add("Cost centres", "Sales on budget", "DIVIDE ( [Net sales: Actual] - [Net sales: Budget], [Net sales: Budget] )", "+0.0%;-0.0%;0.0%")
add("Cost centres", "Largest reason", f"""
VAR reasons =
    ADDCOLUMNS ( FILTER ( ALL ( 'Line' ), 'Line'[kind] = "detail" && NOT 'Line'[line] IN {{ "Cost of goods sold" }} ),
        "@gap", [Difference] * IF ( 'Line'[line] = "Gross sales", 1 + DIVIDE ( {L("Budget", "Cost of goods sold")}, {L("Budget", "Gross sales")} ), 1 ) )
VAR worst = TOPN ( 1, reasons, [@gap], ASC )
RETURN IF ( [Result: difference] < 0, MAXX ( worst, 'Line'[line] ) )""")

# ---- profit by day, from the tills
DAY = "SUM ( 'Tills'[gross_sales] ) - SUM ( 'Tills'[discount] ) - SUM ( 'Tills'[cost] )"
add("Days", "Gross profit of the day", DAY, POUNDS)
add("Days", "Gross profit a year before", PICKED + f"RETURN CALCULATE ( {DAY}, REMOVEFILTERS ( 'Month' ), 'Month'[month_start] = EDATE ( thisMonth, -12 ) )", POUNDS)
add("Days", "Discount of the day", "DIVIDE ( SUM ( 'Tills'[discount] ), SUM ( 'Tills'[gross_sales] ) )", PCT)
add("Days", "Discount a year before", PICKED + "RETURN CALCULATE ( [Discount of the day], REMOVEFILTERS ( 'Month' ), 'Month'[month_start] = EDATE ( thisMonth, -12 ) )", PCT)
add("Days", "Days sold below cost", "COUNTROWS ( FILTER ( VALUES ( 'Tills'[day_of_month] ), [Gross profit of the day] < 0 ) ) + 0", "0")

# ---- the year: months that are closed, and months to come
add("Outlook", "Year month profit", """
VAR m = SELECTEDVALUE ( 'Year month'[month_start] )
VAR packMonth = MAX ( 'Month'[month_start] )
VAR latest = MAXX ( FILTER ( ALL ( 'Version' ), 'Version'[version] <> "Budget" && 'Version'[known_to] <= packMonth ), 'Version'[version_sort] )
RETURN
    IF (
        m <= packMonth,
        CALCULATE ( SUM ( 'Ledger'[amount] ), 'Account'[account] >= 4000, REMOVEFILTERS ( 'Month' ), 'Month'[month_start] = m ),
        CALCULATE ( SUM ( 'Plan'[amount] ), REMOVEFILTERS ( 'Version' ), 'Version'[version_sort] = latest, REMOVEFILTERS ( 'Month' ), 'Month'[month_start] = m )
    )""", POUNDS)
add("Outlook", "Year month budget", """
VAR m = SELECTEDVALUE ( 'Year month'[month_start] )
RETURN CALCULATE ( SUM ( 'Plan'[amount] ), 'Version'[version] = "Budget", REMOVEFILTERS ( 'Month' ), 'Month'[month_start] = m )""", POUNDS)
add("Outlook", "Year month closed", "INT ( SELECTEDVALUE ( 'Year month'[month_start] ) <= MAX ( 'Month'[month_start] ) )", "0")
KNOWN = """
VAR packMonth = MAX ( 'Month'[month_start] )
VAR y = MAX ( 'Month'[fiscal_year] )
VAR isKnown = SELECTEDVALUE ( 'Version'[known_to] ) <= packMonth
"""
for n, line in (("net sales", "Net sales"), ("gross profit", "Gross profit"), ("profit", "Profit before tax")):
    add("Outlook", f"Version {n}", KNOWN[1:] + f"""RETURN
    IF (
        isKnown,
        CALCULATE ( SUM ( 'Plan'[amount] ), CALCULATETABLE ( TREATAS ( VALUES ( 'Line account'[account] ), 'Account'[account] ), REMOVEFILTERS ( 'Line' ), 'Line'[line] = "{line}" ), REMOVEFILTERS ( 'Month' ), 'Month'[fiscal_year] = y )
    )""", THOUSANDS)
add("Outlook", "Version change", """
VAR n = SELECTEDVALUE ( 'Version'[version_sort] )
VAR lastVersion = CALCULATE ( [Version profit], REMOVEFILTERS ( 'Version' ), 'Version'[version_sort] = n - 1 )
RETURN IF ( NOT ISBLANK ( [Version profit] ) && NOT ISBLANK ( lastVersion ), [Version profit] - lastVersion )""", "#,0,;-#,0,;0")

# ---- entries behind a figure
add("Entries", "Entry amount", "CALCULATE ( [Ledger amount], 'Account'[account] >= 4000 )", "#,0.00;(#,0.00)")

# ---- sentences
K = lambda m: f"""FORMAT ( ABS ( {m} ) / 1000, "£#,0" ) & "k" """.strip()                                               # noqa: E731
RESULT = lambda m: f"""IF ( {m} < 0, "a loss of ", "a profit of " ) & {K(m)}"""                                         # noqa: E731
add("Sentences", "Headline 1", f"""
VAR steps = ADDCOLUMNS ( FILTER ( ALL ( 'Step' ), 'Step'[step_sort] > 1 && 'Step'[step_sort] < 8 ), "@v", [Step value] )
VAR worst = TOPN ( 1, steps, [@v], ASC )
VAR reason = LOWER ( MAXX ( worst, 'Step'[step] ) )
RETURN
    MAX ( 'Month'[month] ) & " made " & {RESULT("[Profit: Actual]")} & " before tax, " & {K("[Profit: Actual] - [Profit: Budget]")}
        & IF ( [Profit: Actual] < [Profit: Budget], " below budget. The largest reason was ", " above budget. The weakest point was " ) & reason""")
add("Checks", "Profit at closing", "SUM ( 'Locked'[amount] )", POUNDS)
add("Sentences", "Headline 1 note", f"""
VAR closing = [Profit at closing]
VAR changed = NOT ISBLANK ( closing ) && ABS ( closing - [Profit: Actual] ) > 1
RETURN
    IF ( [Checks failed] > 0, "With the open mistakes put right the month would show " & {RESULT("[Corrected profit]")} & ". " )
        & IF ( changed, "When the month was closed the pack showed " & IF ( closing < 0, "a loss of ", "a profit of " ) & {W("closing")} & ", and it has been changed since. " )
        & "The full year is heading for " & {RESULT("[Profit: Outlook]")} & " against a budget of " & {K("[Profit: Budget year]")} & "." """)
add("Sentences", "Headline 2", f"""
"Net sales were " & {K("[Net sales: Actual]")} & " and " & FORMAT ( [Margin: Actual], "0.0%" ) & " of that was left after the cost of goods, against " & FORMAT ( [Margin: Budget], "0.0%" ) & " in the budget" """)
add("Sentences", "Headline 3", """
VAR n = [Comments needed]
VAR gone = [Comments missing]
RETURN n & " lines are far from budget, and " & IF ( gone = 0, "all of them are explained", gone & IF ( gone = 1, " has", " have" ) & " no explanation yet" )""")
add("Sentences", "Headline 4", """
VAR belowCost = [Days sold below cost]
VAR shops = FILTER ( ALLNOBLANKROW ( 'Centre' ), 'Centre'[kind] <> "Head office" )
VAR losing = COUNTROWS ( FILTER ( shops, [Profit: Actual] < 0 ) ) + 0
RETURN
    IF ( belowCost > 0, "Goods were sold below cost on " & belowCost & " days, and ", "No day was sold below cost, and " )
        & losing & " of " & COUNTROWS ( shops ) & " shops made a loss" """)
add("Sentences", "Headline 5", f"""
VAR toCome = [Profit: Outlook] - [Profit: Actual YTD]
RETURN
    "The year is heading for " & {RESULT("[Profit: Outlook]")} & " against a budget of " & {K("[Profit: Budget year]")} & ". The months to come should bring " & {RESULT("toCome")}""")
add("Sentences", "Headline 6", f"""
VAR n = [Checks failed]
VAR result = IF ( [Profit: Actual] < 0, "a loss of ", "a profit of " ) & {W("[Profit: Actual]")}
RETURN
    IF (
        n = 0,
        "All checks are fine, and the month stands at " & result,
        n & " of " & COUNTROWS ( ALL ( 'Check' ) ) & " checks need attention. Putting them right would turn " & result
            & " into " & IF ( [Corrected profit] < 0, "a loss of ", "a profit of " ) & {W("[Corrected profit]")}
    )""")
add("Sentences", "Headline 7", """
VAR what = SELECTEDVALUE ( 'Line'[line], "All lines" )
VAR where_ = SELECTEDVALUE ( 'Centre'[centre], "all cost centres" )
RETURN "Entries behind " & what & ", " & where_ & ", " & MAX ( 'Month'[month] )""")

# ---- a card for each key figure: the amount, and how it compares
for short in ("Net sales", "Margin", "Profit"):
    say = (lambda m: f'FORMAT ( {m}, "0.0%" )') if short == "Margin" else (lambda m: f"IF ( {m} < 0, \"-\" ) & " + K(m))
    for tag, a, b, c in (("", "Actual", "Budget", "Last year"), (" YTD", "Actual YTD", "Budget YTD", "Last year YTD"), (" year", "Outlook", "Budget year", "Last full year")):
        add("Cards", f"Card {short}{tag}", say(f"[{short}: {a}]"))
        add("Cards", f"Card {short}{tag} note", f'"Budget " & {say(f"[{short}: {b}]")} & "  |  Last year " & {say(f"[{short}: {c}]")}')

# ---- small bars inside table cells, and text colours
URI = "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='{w}' height='20' viewBox='0 0 {w} 20'>"
N = 'FORMAT ( {0}, "0.0", "en-US" )'.format


def gap_bar(value, scale, test, words=True):
    if not words:                                                            # the number has a column of its own
        return f"""
VAR gap = {value}
VAR size = DIVIDE ( ABS ( gap ), {scale} ) * 46
RETURN
    IF (
        {test},
        "{URI.format(w=100)}<line x1='50' x2='50' y1='0' y2='20' stroke='%239aa7b1'/><rect y='4' height='12' x='" & {N("IF ( gap < 0, 50 - size, 50 )")} & "' width='" & {N("size")} & "' fill='" & IF ( gap < 0, "{HOT}", "{BAR}" ) & "'/></svg>"
    )"""
    return f"""
VAR gap = {value}
VAR biggest = {scale}
VAR size = DIVIDE ( ABS ( gap ), biggest ) * 42
VAR ink = IF ( gap <= -500, "{HOT}", "{INK}" )
VAR words = IF ( gap >= 500, "+", IF ( gap <= -500, "-" ) ) & FORMAT ( ABS ( gap ) / 1000, "#,0" )
RETURN
    IF (
        {test},
        "{URI.format(w=150)}<line x1='75' x2='75' y1='0' y2='20' stroke='%239aa7b1'/><rect y='5' height='10' x='" & {N("IF ( gap < 0, 75 - size, 75 )")} & "' width='" & {N("size")}
            & "' fill='" & IF ( gap < 0, "{HOT}", "{BAR}" ) & "'/><text font-family='Segoe UI,sans-serif' font-size='11' y='14' fill='" & ink & "' text-anchor='" & IF ( gap < 0, "end", "start" )
            & "' x='" & {N("IF ( gap < 0, 71 - size, 79 + size )")} & "'>" & words & "</text></svg>"
    )"""


MONEY_LINE = """HASONEVALUE ( 'Line'[line] ) && SELECTEDVALUE ( 'Line'[kind] ) <> "percent" && NOT ISBLANK ( gap )"""
for tag in ("", " YTD", " year"):
    add("Cell charts", f"Difference bar{tag}", gap_bar(f"[Difference{tag}]", f"MAXX ( FILTER ( ALL ( 'Line' ), 'Line'[kind] <> \"percent\" ), ABS ( [Difference{tag}] ) )", MONEY_LINE), image=True)
for tag in ("", " YTD"):
    add("Cell charts", f"Result bar{tag}", gap_bar(f"[Result: difference{tag}]", f"MAXX ( ALLSELECTED ( 'Centre' ), ABS ( [Result: difference{tag}] ) )", "HASONEVALUE ( 'Centre'[centre] ) && NOT ISBLANK ( gap )", words=False), image=True)
for tag in ("", " YTD"):
    add("Colours", f"Colour of difference{tag}", f"""IF ( [Result: difference{tag}] <= -500, "#c2410c", "#1b2733" )""")
add("Colours", "Back of line", """IF ( SELECTEDVALUE ( 'Line'[kind] ) = "total", "#e9edf0", "#ffffff" )""")
add("Colours", "Colour of result", """IF ( [Result: Actual] < 0, "#c2410c", "#1b2733" )""")
add("Colours", "Colour of result YTD", """IF ( [Result: Actual YTD] < 0, "#c2410c", "#1b2733" )""")
