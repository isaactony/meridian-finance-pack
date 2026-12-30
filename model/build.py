"""The semantic model as one definition: Direct Lake tables, relationships and measures."""
import base64
import json

from model.measures import M

S, D, I, N = "string", "dateTime", "int64", "double"
MONTH = {"month_start": D, "month": S, "month_short": S, "month_sort": I, "fiscal_year": I, "fiscal_month": I, "close_date": D, "pack": I}
TABLES = {  # model table: (delta table, {column: type})
    "Month": ("month", MONTH),
    "Year month": ("month", MONTH),                                          # the same months, not related to anything, for the chart of the whole year
    "Account": ("account", {"account": I, "account_name": S, "section": S}),
    "Centre": ("centre", {"cost_centre": S, "centre": S, "kind": S, "region": S}),
    "Line": ("line", {"line": S, "line_sort": I, "kind": S}),
    "Line account": ("line_account", {"line": S, "account": I}),
    "Ledger": ("ledger", {"journal_id": S, "line_no": I, "posted_on": D, "created_on": D, "period": D, "service_month": D, "account": I, "cost_centre": S, "source": S, "supplier": S, "invoice_no": S, "description": S, "amount": N}),
    "Plan": ("plan", {"version": S, "period": D, "account": I, "cost_centre": S, "amount": N}),
    "Version": ("version", {"version": S, "version_sort": I, "known_to": D}),
    "Locked": ("locked", {"period": D, "account": I, "cost_centre": S, "amount": N}),
    "Tills": ("tills", {"date": D, "period": D, "day_of_month": I, "cost_centre": S, "gross_sales": N, "discount": N, "refund": N, "cost": N, "restocked": N}),
    "Comments": ("comments", {"month_start": D, "line": S, "owner": S, "comment": S}),
    "Check": ("check", {"check_sort": I, "check": S}),
    "Step": ("step", {"step_sort": I, "step": S}),
}
SORT = {("Month", "month"): "month_sort", ("Month", "month_short"): "fiscal_month", ("Line", "line"): "line_sort", ("Version", "version"): "version_sort", ("Check", "check"): "check_sort", ("Step", "step"): "step_sort"}
HIDDEN = {"month_sort", "fiscal_month", "line_sort", "version_sort", "check_sort", "step_sort", "pack"}
OUT_OF_SIGHT = {"Year month", "Line account", "Plan", "Locked"}
LINKS = [("Ledger", "period", "Month", "month_start"), ("Ledger", "account", "Account", "account"), ("Ledger", "cost_centre", "Centre", "cost_centre"),
         ("Plan", "period", "Month", "month_start"), ("Plan", "account", "Account", "account"), ("Plan", "cost_centre", "Centre", "cost_centre"), ("Plan", "version", "Version", "version"),
         ("Locked", "period", "Month", "month_start"), ("Locked", "account", "Account", "account"), ("Locked", "cost_centre", "Centre", "cost_centre"),
         ("Tills", "period", "Month", "month_start"), ("Tills", "cost_centre", "Centre", "cost_centre"),
         ("Comments", "month_start", "Month", "month_start"), ("Comments", "line", "Line", "line"), ("Line account", "line", "Line", "line")]


def measure(name, m):
    out = {"name": name, "expression": m["dax"].splitlines(), "displayFolder": m["folder"]}
    if m["dynamic"]:
        out["formatStringDefinition"] = {"expression": m["dynamic"]}
    elif m["format"]:
        out["formatString"] = m["format"]
    if m["image"]:
        out["dataCategory"] = "ImageUrl"
    return out


def table(name):
    source, columns = TABLES[name]
    out = {"name": name, "columns": [], "partitions": [{"name": name, "mode": "directLake", "source": {"type": "entity", "entityName": source, "expressionSource": "Lake"}}]}
    if name in OUT_OF_SIGHT:
        out["isHidden"] = True
    for c, kind in columns.items():
        col = {"name": c, "dataType": kind, "sourceColumn": c, "summarizeBy": "none"}
        if kind == D:
            col["formatString"] = "mmm yyyy" if c in ("known_to", "service_month") else "dd mmm yyyy"
        if (name, c) in SORT:
            col["sortByColumn"] = SORT[name, c]
        if c in HIDDEN or (name in ("Ledger", "Tills") and kind == N):
            col["isHidden"] = True
        out["columns"].append(col)
    if name == "Ledger":
        out["measures"] = [measure(n, m) for n, m in M.items()]
    return out


def model(lake):
    """lake is the OneLake address of the lakehouse, https://onelake.dfs.fabric.microsoft.com/<workspace>/<lakehouse>."""
    return {"compatibilityLevel": 1604, "model": {
        "culture": "en-GB", "defaultPowerBIDataSourceVersion": "powerBI_V3", "discourageImplicitMeasures": True,
        "expressions": [{"name": "Lake", "kind": "m", "expression": f'let Source = AzureStorage.DataLake("{lake}", [HierarchicalNavigation=true]) in Source'}],
        "tables": [table(t) for t in TABLES],
        "relationships": [{"name": f"{a}_{b}_{c}".replace(" ", ""), "fromTable": a, "fromColumn": b, "toTable": c, "toColumn": d} for a, b, c, d in LINKS]}}


def parts(files):
    return [{"path": p, "payloadType": "InlineBase64", "payload": base64.b64encode(v if isinstance(v, bytes) else json.dumps(v).encode()).decode()} for p, v in files.items()]


def definition(lake):
    return {"format": "TMSL", "parts": parts({"model.bim": model(lake), "definition.pbism": {"version": "4.0", "settings": {}}})}
