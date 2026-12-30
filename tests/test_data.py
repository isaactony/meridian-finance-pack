"""The ledger balances, agrees with the tills, and holds exactly the mistakes the README names."""
import json
import re
from pathlib import Path

import pandas as pd
import pytest

from model.build import TABLES

DATA = Path(__file__).parent.parent / "data"
T = {f.stem: pd.read_parquet(f) for f in DATA.glob("*.parquet")}
EXPECTED = json.loads((DATA / "expected.json").read_text())
LEDGER, PLAN = T["ledger"], T["plan"]
PROFIT = LEDGER[LEDGER.account >= 4000]


def test_every_model_column_is_in_its_file():
    for source, columns in TABLES.values():
        assert set(columns) <= set(T[source].columns), source


def test_every_journal_balances():
    assert LEDGER.groupby("journal_id").amount.sum().abs().max() < 0.005


def test_only_one_day_of_sales_is_missing():
    sold = T["tills"][T["tills"].gross_sales > 0]
    posted = set(map(tuple, LEDGER[LEDGER.account == 4000][["posted_on", "cost_centre"]].values))
    assert [k for k in map(tuple, sold[["date", "cost_centre"]].values) if k not in posted] == [(pd.Timestamp("2025-12-23").date(), "ST014")]


def test_the_locked_months_differ_by_one_late_entry():
    now = PROFIT.groupby("period").amount.sum() - T["locked"].groupby("period").amount.sum()
    assert {str(k): round(v) for k, v in now.items() if abs(v) > 0.5} == {"2025-10-01": -4180}


def test_the_last_forecast_holds_the_actual_months():
    f = PLAN[(PLAN.version == "Forecast after December") & (PLAN.period <= pd.Timestamp("2025-12-01").date())]
    a = PROFIT[PROFIT.period >= pd.Timestamp("2025-04-01").date()]
    assert abs(f.amount.sum() - a.amount.sum()) < 1


def test_income_is_positive_and_cost_is_negative():
    by = PLAN.groupby("account").amount.sum()
    assert (by[[4000, 5010]] > 0).all() and (by.drop([4000, 5010]) < 0).all()


@pytest.mark.parametrize("month", EXPECTED)
def test_the_bridge_adds_up(month):
    v = list(EXPECTED[month]["steps"].values())
    assert abs(sum(v[:-1]) - v[-1]) < 0.01


# ---- the comments quote figures, and the figures have to be right
COMMENTS = T["comments"]


def gap(line, month, centre=None):
    lines = T["line_account"]
    accounts = lines[lines.line == line].account
    df = lambda x: x[x.account.isin(accounts) & (x.period == month) & (True if centre is None else x.cost_centre == T["centre"].set_index("centre").cost_centre[centre])].amount.sum()          # noqa: E731
    return df(PROFIT) - df(PLAN[PLAN.version == "Budget"])


@pytest.mark.parametrize("month,line,centre,thousands", [
    ("2025-10-01", "Gross sales", "Online", -27), ("2025-10-01", "Gross sales", "Bristol", -17), ("2025-10-01", "Discounts", "Brighton", -5), ("2025-11-01", "Gross sales", "Online", 136),
    ("2025-12-01", "Gross sales", "Online", -35), ("2025-12-01", "Gross sales", "Bristol", -23), ("2025-12-01", "Gross sales", "York", -16), ("2025-12-01", "Discounts", "Brighton", -10),
    ("2025-12-01", "Refunds", "Online", 13), ("2025-12-01", "Refunds", "Norwich", -6)])
def test_amounts_in_the_comments(month, line, centre, thousands):
    month = pd.Timestamp(month).date()
    said = COMMENTS[(COMMENTS.month_start == month) & (COMMENTS.line == line)].comment.iloc[0]
    assert round(gap(line, month, centre) / 1000) == thousands
    assert centre in said and re.search(rf"£{abs(thousands)}k", said)


def test_black_friday_was_sold_below_cost():
    t = T["tills"].groupby("date")[["gross_sales", "discount", "cost"]].sum()
    t.index = pd.to_datetime(t.index)
    week, before = t.loc["2025-11-22":"2025-11-29"], t.loc["2024-11-22":"2024-11-29"]
    assert len(week) == 8 and (week.gross_sales - week.discount < week.cost).all()
    assert round(100 * week.discount.sum() / week.gross_sales.sum()) == 43 and round(100 * before.discount.sum() / before.gross_sales.sum()) == 28


def test_other_dash_rest_of_december_discounts():
    month = pd.Timestamp("2025-12-01").date()
    assert gap("Discounts", month) - gap("Discounts", month, "Brighton") > 0
