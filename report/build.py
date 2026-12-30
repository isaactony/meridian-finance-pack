"""Writes the pack as Power BI's own file format (PBIR). Pages have the shape of A4 paper on its side, so that the PDF prints well."""
import json
from pathlib import Path

from model.build import parts
from model.measures import M
from report import specs

BASE = "https://developer.microsoft.com/json-schemas/fabric/item/report"
DENEB = "deneb7E15AEF80B9E4D4F8E12924291ECE89A"
INK, MUTED = "#1b2733", "#5d6b78"
HERE = Path(__file__).parent


def lit(v):
    if isinstance(v, bool):
        v = str(v).lower()
    elif isinstance(v, (int, float)):
        v = f"{v}D"
    else:
        v = "'" + v.replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": v}}}


def colour(v):
    return {"solid": {"color": lit(v) if isinstance(v, str) else v}}


NOTHING = {"fill": [{"properties": {"show": lit(False)}}], "outline": [{"properties": {"show": lit(False)}}]}         # a shape that only carries its title


def field(ref):
    """'Store.region' is a column, 'Net sales' is a measure."""
    if ref in M:
        return {"Measure": {"Expression": {"SourceRef": {"Entity": "Ledger"}}, "Property": ref}}
    t, c = ref.split(".")
    return {"Column": {"Expression": {"SourceRef": {"Entity": t}}, "Property": c}}


def bound(measure):
    return {"expr": field(measure)}


def projection(ref, name=None):
    p = {"field": field(ref), "queryRef": f"Ledger.{ref}" if ref in M else ref, "nativeQueryRef": ref if ref in M else ref.split(".")[1]}
    if name:
        p["displayName"] = name
    return p


def one_of(ref, values, number=False):
    """A filter: this column is one of these values."""
    t, c = ref.split(".")
    return {"Version": 2, "From": [{"Name": "t", "Entity": t, "Type": 0}], "Where": [{"Condition": {"In": {
        "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": c}}],
        "Values": [[{"Literal": {"Value": f"{v}L" if number else f"'{v}'"}}] for v in values]}}}]}


def keep(name, ref, values, number=False):
    return {"name": name, "field": field(ref), "type": "Categorical", "filter": one_of(ref, values, number), "howCreated": "User"}


def frame(title=None, sub=None, alt="", size=11, pad=0, bold=True):
    """Title, subtitle and alt text of a visual. A title can be fixed text or the name of a measure."""
    text = bound(title) if title in M else lit(title or "")
    out = {"title": [{"properties": {"show": lit(bool(title)), "text": text, "fontSize": lit(size), "bold": lit(bold), "fontColor": colour(INK), "titleWrap": lit(True)}}],
           "background": [{"properties": {"show": lit(False)}}], "border": [{"properties": {"show": lit(False)}}], "visualHeader": [{"properties": {"show": lit(False)}}],
           "padding": [{"properties": {k: lit(pad) for k in ("top", "bottom", "left", "right")}}], "general": [{"properties": {"altText": bound(alt) if alt in M else lit(alt)}}]}
    if sub:
        out["subTitle"] = [{"properties": {"show": lit(True), "text": bound(sub) if sub in M else lit(sub), "fontSize": lit(9), "fontColor": colour(MUTED), "titleWrap": lit(True)}}]
    return out


class Page:
    def __init__(self, name, title, width=1280, height=905, **more):
        self.name, self.visuals, self.mobile = name, {}, {}
        self.page = {"$schema": f"{BASE}/definition/page/2.1.0/schema.json", "name": name, "displayName": title, "displayOption": "FitToPage", "height": height, "width": width,
                     "objects": {"background": [{"properties": {"color": colour("#ffffff"), "transparency": lit(0)}}], "outspace": [{"properties": {"color": colour("#f4f6f7"), "transparency": lit(0)}}]}, **more}

    def add(self, name, kind, box, query=None, objects=None, container=None, filters=None, phone=None, sync=None, sort=None):
        x, y, w, h = box
        n = len(self.visuals)
        v = {"visualType": kind, "drillFilterOtherVisuals": True, "objects": objects or {}, "visualContainerObjects": container or frame()}
        if query:
            v["query"] = {"queryState": {role: {"projections": ps} for role, ps in query.items()}}
            if sort:
                v["query"]["sortDefinition"] = {"sort": [{"field": field(sort[0]), "direction": sort[1]}]}
        if sync:
            v["syncGroup"] = {"groupName": sync, "fieldChanges": True, "filterChanges": True}
        full = f"{self.name}_{name}"
        out = {"$schema": f"{BASE}/definition/visualContainer/2.15.0/schema.json", "name": full,
               "position": {"x": x, "y": y, "z": n, "width": w, "height": h, "tabOrder": n}, "visual": v}
        if filters:
            out["filterConfig"] = {"filters": filters}
        self.visuals[full] = out
        if phone:
            px, py, pw, ph = phone
            self.mobile[full] = {"$schema": f"{BASE}/definition/visualContainerMobileState/2.8.0/schema.json", "position": {"x": px, "y": py, "z": n, "width": pw, "height": ph, "tabOrder": n}}
        return full

    def deneb(self, name, box, fields, spec, title, sub, alt, **k):
        objects = {"vega": [{"properties": {"provider": lit("vegaLite"), "jsonSpec": lit(json.dumps(spec, ensure_ascii=False)), "jsonConfig": lit(json.dumps(specs.CONFIG)), "version": lit("6.4.1"),
                                            "enableTooltips": lit(True), "enableContextMenu": lit(True), "enableSelection": lit(False), "enableHighlight": lit(False)}}]}
        return self.add(name, DENEB, box, {"dataset": [projection(f) for f in fields]}, objects, frame(title, sub, alt), **k)

    def slicer(self, name, box, ref, values=None, label="", mode="Dropdown", sync=None, single=True, filters=None, phone=None, number=False):
        general = [{"properties": {"filter": {"filter": one_of(ref, values, number)}}}] if values else []
        objects = {"data": [{"properties": {"mode": lit(mode)}}], "selection": [{"properties": {"singleSelect": lit(single), "strictSingleSelect": lit(single and bool(values))}}],
                   "header": [{"properties": {"show": lit(False)}}], "items": [{"properties": {"textSize": lit(10), "fontColor": colour(INK)}}]}
        if general:
            objects["general"] = general
        return self.add(name, "slicer", box, {"Values": [{**projection(ref), "active": True}]}, objects, frame(alt=label), sync=sync, filters=filters, phone=phone)

    def top(self, headline, sub):
        """What every page starts with: page tabs, the month and a sentence written by a measure."""
        on, off = {"id": "selected"}, {"id": "default"}
        self.add("tabs", "pageNavigator", (22, 8, 900, 34), objects={
            "pages": [{"properties": {"showHiddenPages": lit(False), "showTooltipPages": lit(False)}}],
            "layout": [{"properties": {"cellPadding": lit(4)}}],
            "text": [{"properties": {"fontColor": colour(MUTED), "fontSize": lit(10)}, "selector": off}, {"properties": {"fontColor": colour(INK), "bold": lit(True), "fontSize": lit(10)}, "selector": on}],
            "fill": [{"properties": {"show": lit(False)}}], "outline": [{"properties": {"show": lit(False)}}],
            "accentBar": [{"properties": {"show": lit(False)}}, {"properties": {"show": lit(True), "color": colour(INK), "position": lit("Bottom"), "width": lit(3)}, "selector": on}]},
            container=frame(alt="Page tabs"))
        self.add("headline", "shape", (28, 48, 1224, 68), objects=NOTHING, container=frame(headline, sub, headline, size=16))
        self.slicer("month", (1090, 6, 162, 38), "Month.month", ["December 2025"], "Month of the pack", sync="month", filters=[keep("closed", "Month.pack", [1], True)])

    def label(self, name, box, text, size=10, bold=True):
        self.add(name, "shape", box, objects=NOTHING, container=frame(text, alt=text, size=size, bold=bold))

    def table(self, name, box, columns, title=None, sub=None, alt="", sort=None, row=3, image=(20, 140), text=10, colours=(), backs=None, wrap=False, filters=None):
        """columns is [(field, heading, width)]. colours maps a column to the measure that gives its text colour."""
        ref = {c: (f"Ledger.{c}" if c in M else c) for c, _, _ in columns}
        rows = {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}
        values = [{"properties": {"backColorPrimary": colour("#ffffff"), "backColorSecondary": colour("#ffffff"), "fontColorPrimary": colour(INK), "fontColorSecondary": colour(INK), "wordWrap": lit(wrap)}}]
        for c in ref:
            more = {}
            if c in dict(colours):
                more["fontColor"] = colour(bound(dict(colours)[c]))
            if backs:
                more["backColor"] = colour(bound(backs))
            if more:
                values.append({"properties": more, "selector": {**rows, "metadata": ref[c]}})
        objects = {"grid": [{"properties": {"imageHeight": lit(image[0]), "imageWidth": lit(image[1]), "rowPadding": lit(row), "gridVertical": lit(False), "gridHorizontal": lit(True), "gridHorizontalColor": colour("#e9edf0"),
                                            "outlineColor": colour("#dfe4e8"), "textSize": lit(text)}}],
                   "columnHeaders": [{"properties": {"fontColor": colour(MUTED), "backColor": colour("#ffffff"), "fontSize": lit(9), "autoSizeColumnWidth": lit(False), "wordWrap": lit(True)}}],
                   "values": values, "total": [{"properties": {"totals": lit(False)}}],
                   "columnWidth": [{"properties": {"value": lit(w)}, "selector": {"metadata": ref[c]}} for c, _, w in columns]}
        return self.add(name, "tableEx", box, {"Values": [projection(c, n) for c, n, _ in columns]}, objects, frame(title, sub, alt or title), sort=sort, filters=filters)

    def files(self):
        out = {f"definition/pages/{self.name}/page.json": self.page}
        out.update({f"definition/pages/{self.name}/visuals/{n}/visual.json": v for n, v in self.visuals.items()})
        return out


STEPS = ["Step.step_sort", "Step name", "Step value"]
YEAR = ["Year month.month_start", "Year month profit", "Year month budget", "Year month closed"]


def summary():
    p = Page("summary", "Summary")
    p.top("Headline 1", "Headline 1 note")
    for x, text in ((160, "This month"), (528, "Year to date"), (896, "Full year, closed months plus forecast")):
        p.label(f"span{x}", (x, 124, 356, 22), text)
    for i, (short, words) in enumerate((("Net sales", "Net sales"), ("Margin", "Gross margin"), ("Profit", "Profit before tax"))):
        y = 150 + i * 60
        p.label(f"row{i}", (28, y + 3, 128, 40), words, bold=False)
        for x, tag in ((160, ""), (528, " YTD"), (896, " year")):
            name = f"Card {short}{tag}"
            p.add(f"card{i}{x}", "shape", (x, y, 356, 56), objects=NOTHING, container=frame(name, f"{name} note", name, size=16))
    p.deneb("bridge", (28, 336, 700, 262), STEPS, specs.waterfall(), "From budget to actual profit", "Profit before tax of the month", "Headline 1")
    p.deneb("year", (752, 336, 500, 262), YEAR, specs.year(small=True), "Profit by month", "Orange is a loss, light is forecast, and the line is the budget", "Profit before tax for each month of the year with the budget")
    p.table("why", (28, 604, 1224, 292), [("Line.line", "Line", 170), ("Difference bar", "Difference, £k", 150), ("Comment", "What the budget owner says", 720), ("Written by", "Written by", 170)], "What explains it", None,
            "The lines that are far from budget, with the comment of the person responsible", colours=[("Comment", "Colour of comment")], row=3, wrap=True, filters=[only_needed()])
    return p


def only_needed():
    """Keeps the rows where the measure [Needs a comment] is 1."""
    return {"name": "needed", "field": field("Needs a comment"), "type": "Advanced", "howCreated": "User", "filter": {"Version": 2, "From": [{"Name": "l", "Entity": "Ledger", "Type": 0}], "Where": [{"Condition": {"Comparison": {
        "ComparisonKind": 0, "Left": {"Measure": {"Expression": {"SourceRef": {"Source": "l"}}, "Property": "Needs a comment"}}, "Right": {"Literal": {"Value": "1L"}}}}}]}}


def profit_and_loss():
    p = Page("profitandloss", "Profit and loss")
    p.top("Headline 2", "Thousands of pounds. Costs are in brackets, and a bar to the left is bad for profit. Right-click a line and choose Drill through for the entries behind it.")
    n = [("Actual", 70), ("Last year", 70), ("Budget", 70), ("Difference bar", 140)]
    columns = [("Line.line", "Line", 232)] + [(f"{c}{tag}", h, w) for tag in ("", " YTD") for (c, w), h in zip(n, ("Actual", "Last year", "Budget", "Difference"))] + [
        ("Outlook", "Outlook", 72), ("Budget year", "Budget", 72), ("Difference bar year", "Difference", 140)]
    for x, w, text in ((262, 340, "This month"), (612, 340, "Year to date"), (962, 280, "Full year")):
        p.label(f"span{x}", (x, 120, w, 22), text)
    p.table("lines", (28, 144, 1224, 748), columns, None, None, "Profit and loss account with actual, budget, difference and last year for the month and the year to date, and the outlook for the full year", sort=("Line.line", "Ascending"),
            row=4, image=(20, 126), backs="Back of line")
    return p


def comments():
    p = Page("comments", "Comments")
    p.top("Headline 3", "A line needs a comment when it is at least £5k and 5 percent away from budget.")
    p.table("comments", (28, 124, 1224, 370), [("Line.line", "Line", 170), ("Actual", "Actual", 70), ("Budget", "Budget", 70), ("Difference bar", "Difference, £k", 150), ("Difference %", "In percent", 72), ("Comment", "What the budget owner says", 510), ("Written by", "Written by", 160)],
            None, None, "Every line that is far from budget, with its comment", colours=[("Comment", "Colour of comment")], row=7, wrap=True, filters=[only_needed()])
    p.deneb("where", (28, 506, 1224, 386), ["Line.line", "Line.line_sort", "Centre.centre", "Centre.cost_centre", "Difference of a large line"], specs.grid(), "Where the differences come from",
            "Thousands of pounds against budget for each large line and cost centre. Orange is bad for profit", "Difference against budget for each large line and cost centre")
    return p


def shops():
    p = Page("shops", "Shops and days")
    p.top("Headline 4", "Profit of a shop is after its own costs. Right-click a shop and choose Drill through for its entries.")
    p.deneb("days", (28, 122, 1224, 250), ["Tills.day_of_month", "Gross profit of the day", "Gross profit a year before", "Discount of the day", "Discount a year before"], specs.days(), "Gross profit of each day, from the tills",
            "The line is the same day a year before. Orange days were sold below cost", "Gross profit for each day of the month and the same day a year before")
    p.table("shops", (28, 380, 1224, 516), [("Centre.centre", "Cost centre", 130), ("Shop sales", "Net sales, £k", 90), ("Sales on budget", "Sales on budget", 96), ("Result: Actual", "Profit, £k", 76), ("Result: Budget", "Budget", 72), ("Result: difference", "Difference", 76), ("Result bar", " ", 110),
                                            ("Largest reason", "Largest shortfall", 190), ("Result: Actual YTD", "Profit, year to date", 100), ("Result: Budget YTD", "Budget", 72), ("Result: difference YTD", "Difference", 76), ("Result bar YTD", "  ", 110)],
            None, None, "Net sales and profit of each cost centre against budget, for the month and the year to date", sort=("Result: difference", "Ascending"), row=1, text=9, image=(18, 100),
            colours=[("Result: Actual", "Colour of result"), ("Result: Actual YTD", "Colour of result YTD"), ("Result: difference", "Colour of difference"), ("Result: difference YTD", "Colour of difference YTD")])
    return p


def outlook():
    p = Page("outlook", "Outlook")
    p.top("Headline 5", "Closed months are actual. The forecast is made again after June, September and December, from what is known at that time.")
    p.deneb("year", (28, 124, 1224, 470), YEAR, specs.year(), "Profit before tax by month", "Orange is a loss, light is forecast, and the line is the budget", "Profit before tax for each month of the year with the budget")
    p.table("versions", (28, 620, 1224, 220), [("Version.version", "Version", 260), ("Version.known_to", "Last closed month", 150), ("Version net sales", "Net sales, £k", 120), ("Version gross profit", "Gross profit, £k", 120), ("Version profit", "Profit before tax, £k", 150), ("Version change", "Change from the one before", 180)],
            "How the expected year has moved", "Every version covers April 2025 to March 2026", "Full year net sales, gross profit and profit in the budget and in each forecast", row=6)
    return p


def checks():
    p = Page("checks", "Checks")
    p.top("Headline 6", "Eight checks run before the pack goes out. The effect is what putting it right would add to the month's profit.")
    p.table("checks", (28, 124, 1224, 372), [("Check.check", "Check", 260), ("Check result", "Result", 110), ("Check note", "What it found", 700), ("Check effect", "Effect on profit", 130)], None, None, "Eight checks with their result, what they found and the effect on profit",
            sort=("Check.check", "Ascending"), row=8, wrap=True, colours=[("Check result", "Colour of check")])
    p.deneb("corrected", (28, 512, 1224, 380), ["Check.check", "Check.check_sort", "Check effect", "Reported profit"], specs.corrected(), "From reported to corrected profit",
            "Only the checks that change profit are shown", "Reported profit, the effect of each mistake, and the profit with all of them put right")
    return p


def entries():
    names = [("drillline", "Line.line", "Marketing"), ("drillcentre", "Centre.centre", "Exeter")]
    filters = [{"name": n, "field": field(f), "type": "Categorical", "howCreated": "Drillthrough"} for n, f, _ in names]
    p = Page("entries", "Entries", type="Drillthrough", filterConfig={"filters": filters}, visibility="HiddenInViewMode",
             pageBinding={"name": "entriesbinding", "type": "Drillthrough", "parameters": [{"name": f"Param_{n}", "boundFilter": n, "fieldExpr": field(f)} for n, f, _ in names]})
    p.add("back", "actionButton", (28, 8, 90, 32), objects={"icon": [{"properties": {"shapeType": lit("back"), "lineColor": colour(INK)}, "selector": {"id": "default"}}], "fill": [{"properties": {"show": lit(False)}}], "outline": [{"properties": {"show": lit(False)}}]},
          container={**frame(alt="Back to the page you came from"), "visualLink": [{"properties": {"show": lit(True), "type": lit("Back")}}]})
    p.add("headline", "shape", (28, 48, 1224, 60), objects=NOTHING, container=frame("Headline 7", "Belongs to is the month that a cost is for. It differs from the month of the pack when an invoice came late.", "Headline 7", size=16))
    p.table("entries", (28, 118, 1224, 770), [("Ledger.posted_on", "Posted on", 90), ("Ledger.created_on", "Typed in on", 90), ("Ledger.service_month", "Belongs to", 90), ("Centre.centre", "Cost centre", 110), ("Account.account_name", "Account", 170), ("Ledger.description", "Description", 280),
                                              ("Ledger.supplier", "Supplier", 140), ("Ledger.invoice_no", "Invoice", 100), ("Entry amount", "Amount, £", 110)], None, None, "Ledger entries behind the chosen figure", sort=("Ledger.posted_on", "Ascending"))
    return p


def files(model_id):
    pages = [summary(), profit_and_loss(), comments(), shops(), outlook(), checks(), entries()]
    at = {"visual": "2.15.0", "report": "3.4.0", "page": "2.3.1"}
    out = {
        "definition.pbir": {"$schema": f"{BASE}/definitionProperties/2.0.0/schema.json", "version": "4.0", "datasetReference": {"byConnection": {"connectionString": f"semanticmodelid={model_id}"}}},
        "definition/version.json": {"$schema": f"{BASE}/definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"},
        "definition/report.json": {
            "$schema": f"{BASE}/definition/report/3.4.0/schema.json", "publicCustomVisuals": [DENEB],
            "themeCollection": {"baseTheme": {"name": "Fluent2-CY26SU11", "reportVersionAtImport": at, "type": "SharedResources"}, "customTheme": {"name": "Meridian.json", "reportVersionAtImport": at, "type": "RegisteredResources"}},
            "resourcePackages": [{"name": "SharedResources", "type": "SharedResources", "items": [{"name": "Fluent2-CY26SU11", "path": "BaseThemes/Fluent2-CY26SU11.json", "type": "BaseTheme"}]},
                                 {"name": "RegisteredResources", "type": "RegisteredResources", "items": [{"name": "Meridian.json", "path": "Meridian.json", "type": "CustomTheme"}]}],
            "objects": {"outspacePane": [{"properties": {"expanded": lit(False), "visible": lit(False)}}]},
            "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized", "defaultDrillFilterOtherVisuals": True, "allowChangeFilterTypes": True, "useEnhancedTooltips": True}},
        "definition/pages/pages.json": {"$schema": f"{BASE}/definition/pagesMetadata/1.1.0/schema.json", "pageOrder": [p.name for p in pages], "activePageName": pages[0].name},
        "StaticResources/SharedResources/BaseThemes/Fluent2-CY26SU11.json": (HERE / "Fluent2-CY26SU11.json").read_bytes(),
        "StaticResources/RegisteredResources/Meridian.json": (HERE / "theme.json").read_bytes()}
    for p in pages:
        out.update(p.files())
    return out


def definition(model_id):
    return {"format": "PBIR", "parts": parts(files(model_id))}
