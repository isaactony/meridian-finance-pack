"""Writes every table of the model as parquet, and expected.json with figures worked out here in pandas."""
import json
from pathlib import Path

import pandas as pd

from ledger import ACCOUNTS, CENTRES, close_date, daily, ledger, refunds, stores
from lines import LINES
from plan import FORECASTS, plan

OUT = Path(__file__).parent
PACK = pd.date_range("2025-10-01", "2025-12-01", freq="MS")


def save(name, df):
    df = df.reset_index(drop=True)
    for c in df.columns:
        if str(df[c].dtype).startswith("datetime"):
            df[c] = df[c].dt.date
    df.to_parquet(OUT / f"{name}.parquet", index=False)
    print(f"{name:<14}{len(df):>8,}")


months = pd.DataFrame({"month_start": pd.date_range("2024-04-01", "2026-03-01", freq="MS")})
m = months.month_start
months["month"] = m.dt.strftime("%B %Y")
months["month_short"] = m.dt.strftime("%b")
months["month_sort"] = m.dt.year * 100 + m.dt.month
months["fiscal_year"] = m.dt.year + (m.dt.month > 3)
months["fiscal_month"] = (m.dt.month - 4) % 12 + 1
months["close_date"] = m.map(close_date)
months["pack"] = m.isin(PACK).astype("int64")
save("month", months)
save("account", pd.DataFrame(ACCOUNTS, columns=["account", "account_name", "section"]))
centre = pd.concat([pd.DataFrame({"cost_centre": stores.store_id, "centre": stores.store.str.replace("Meridian ", ""), "kind": stores.channel.map({"Store": "Shop", "Online": "Online"}), "region": stores.region}),
                    pd.DataFrame({"cost_centre": list(CENTRES), "centre": list(CENTRES.values()), "kind": "Head office", "region": "Head office"})])
save("centre", centre)
save("line", pd.DataFrame([(n, i, k) for i, (n, k, _) in enumerate(LINES, 1)], columns=["line", "line_sort", "kind"]))
save("line_account", pd.DataFrame([(n, a) for n, _, accounts in LINES for a in accounts], columns=["line", "account"]))
save("ledger", ledger)
save("plan", plan)
save("version", pd.DataFrame([("Budget", 1, pd.Timestamp("2025-03-01"))] + [(n, i, k) for i, (n, k) in enumerate(FORECASTS.items(), 2)], columns=["version", "version_sort", "known_to"]))

# What each month looked like on the day it was closed. Entries typed in later are not in it.
pl = ledger[ledger.account >= 4000]
in_time = pl[pl.created_on <= pl.period.map(close_date)]
locked = in_time.groupby(["period", "account", "cost_centre"], as_index=False).amount.sum()
save("locked", locked.assign(amount=locked.amount.round(2)))

# The tills' own daily totals, which the ledger has to agree with.
tills = daily.join(refunds.rename_axis(daily.index.names), how="outer").fillna(0).reset_index(names=["date", "cost_centre"])
tills["period"] = tills.date.dt.to_period("M").dt.start_time
tills["day_of_month"] = tills.date.dt.day
save("tills", tills[["date", "period", "day_of_month", "cost_centre", "gross_sales", "discount", "refund", "cost", "restocked"]])
comments = pd.read_csv(OUT / "comments.csv", parse_dates=["month"]).rename(columns={"month": "month_start"})
save("comments", comments)
CHECKS = ["Sales agree with the tills", "Every journal balances", "Closed months are unchanged", "Regular costs are all there", "No invoice is entered twice", "Head office costs are not on a shop",
          "Costs are in the right month", "Large differences are explained"]
save("check", pd.DataFrame(enumerate(CHECKS, 1), columns=["check_sort", "check"]))
STEPS = ["Budget", "Sales volume", "Discounts", "Refunds", "Product cost", "Store costs", "Head office", "Actual"]
save("step", pd.DataFrame(enumerate(STEPS, 1), columns=["step_sort", "step"]))

# ---- the figures the published model has to agree with
budget = plan[plan.version == "Budget"]
acc = dict((n, a) for n, _, a in LINES)
kind = dict((n, k) for n, k, _ in LINES)


def value(df, line, at, centre=None):
    df = df[df.period.isin(at) & ((df.cost_centre == centre) if centre else True)]
    v = df[df.account.isin(acc[line])].amount.sum()
    return v / df[df.account.isin(acc["Net sales"])].amount.sum() if kind[line] == "percent" else v


expected = {}
for x in PACK:
    ytd, before, year = pd.date_range("2025-04-01", x, freq="MS"), x - pd.DateOffset(years=1), pd.date_range("2025-04-01", "2026-03-01", freq="MS")
    known = [n for n, k in FORECASTS.items() if k <= x][-1]
    outlook = pd.concat([pl[pl.period.isin(ytd)][["period", "account", "cost_centre", "amount"]], plan[(plan.version == known) & (plan.period > x)]])
    out = {"lines": {}, "centres": {}}
    for n, _, _ in LINES:
        out["lines"][n] = {"Actual": value(pl, n, [x]), "Budget": value(budget, n, [x]), "Last year": value(pl, n, [before]), "Actual YTD": value(pl, n, ytd), "Budget YTD": value(budget, n, ytd),
                           "Last year YTD": value(pl, n, ytd - pd.DateOffset(years=1)), "Outlook": value(outlook, n, year), "Budget year": value(budget, n, year), "Last full year": value(pl, n, year - pd.DateOffset(years=1))}
    for c, name in zip(centre.cost_centre, centre.centre):
        out["centres"][name] = {"Actual": value(pl, "Profit before tax", [x], c), "Budget": value(budget, "Profit before tax", [x], c), "Actual YTD": value(pl, "Profit before tax", ytd, c)}
    # What the open mistakes do to the month
    now, late = pl[pl.period == x], pl[(pl.period < x) & (pl.created_on > pl.period.map(close_date)) & (pl.created_on <= close_date(x))]
    t = tills[tills.period == x]
    twice = now[now.invoice_no.notna()].groupby(["supplier", "invoice_no"]).agg(n=("journal_id", "nunique"), v=("amount", "sum"))
    regular = [6000, 6010, 6020, 6030]
    a, b = now[now.account.isin(regular)].groupby(["account", "cost_centre"]).amount.sum(), budget[(budget.period == x) & budget.account.isin(regular)].groupby(["account", "cost_centre"]).amount.sum()
    a = a.reindex(b.index).fillna(0)
    gone = a.abs() < 0.4 * b.abs()
    sales_gap = (t.gross_sales - t.discount - t.refund - t.cost + t.restocked).sum() - now[now.account < 6000].amount.sum()
    var = {n: out["lines"][n]["Actual"] - out["lines"][n]["Budget"] for n in acc if kind[n] == "detail"}
    big = [n for n, v in var.items() if abs(v) >= 5000 and abs(v) >= 0.05 * abs(out["lines"][n]["Budget"])]
    said = set(comments[comments.month_start == x].line)
    out["checks"] = {"1": sales_gap, "2": 0, "3": late.amount.sum(), "4": (b - a)[gone].sum(), "5": -(twice.v * (twice.n - 1) / twice.n)[twice.n > 1].sum(), "6": 0,
                     "7": -now[now.service_month < x].amount.sum(), "8": 0}
    out["found"] = {"large": big, "unexplained": [n for n in big if n not in said], "on shops": now[now.account.between(7000, 7999) & now.cost_centre.str.startswith("ST")].amount.sum()}
    ab, bb = ({n: v[k] for n, v in out["lines"].items()} for k in ("Actual", "Budget"))
    rate = bb["Cost of goods sold"] / bb["Gross sales"]
    steps = [bb["Profit before tax"], var["Gross sales"] * (1 + rate), var["Discounts"], var["Refunds"] + var["Returned goods restocked"], ab["Cost of goods sold"] - rate * ab["Gross sales"],
             sum(var[n] for n in ("Store wages", "Rent and business rates", "Energy", "Card fees", "Delivery")), 0, ab["Profit before tax"]]
    steps[6] = steps[7] - sum(steps[:6])
    out["steps"] = dict(zip(STEPS, steps))
    out["corrected"] = ab["Profit before tax"] + sum(out["checks"].values())
    out["closing"] = round(float(locked[locked.period == x].amount.sum()), 2)
    expected[x.strftime("%B %Y")] = out
(OUT / "expected.json").write_text(json.dumps(expected, indent=1, default=float, ensure_ascii=False))
for k, v in expected.items():
    print(k, {n: round(x) for n, x in v["checks"].items()}, v["found"], round(v["corrected"]), {n: round(x) for n, x in v["steps"].items()})
