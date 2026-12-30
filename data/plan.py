"""The budget, and three forecasts made after June, September and December. A forecast uses only what was known at its date."""
import numpy as np
import pandas as pd

from ledger import AD, CENTRES, KWH, ONLINE, POWER, RATES, RENT, SEASON, TEAM, WAGES, D, ledger, targets

YEAR = pd.date_range("2025-04-01", "2026-03-01", freq="MS")
FORECASTS = {"Forecast after June": D("2025-06-01"), "Forecast after September": D("2025-09-01"), "Forecast after December": D("2025-12-01")}
NOV = 11
back = pd.DateOffset(years=1)
profit_loss = ledger[ledger.account >= 4000]
A = profit_loss.groupby(["account", "cost_centre", "period"]).amount.sum()                    # what the ledger says
get = lambda a, c, m: float(A.get((a, c, m), 0.0))                                           # noqa: E731
total = lambda a, m: float(sum(get(a, s, m) for s in RENT))                                   # noqa: E731
PLAN = targets.set_index(["store_id", "month_start"]).target


def selling(s, gross, off, refunds, cost, restocked):
    """The five accounts that move with sales, from gross sales and four shares of it."""
    return {(4000, s): gross, (4010, s): -gross * off, (4020, s): -gross * refunds, (5000, s): -gross * cost, (5010, s): gross * restocked, (6040, s): -gross * (1 - off) * 0.0135}


def property_and_people(m):
    out = {(6010, s): -RENT[s] for s in RENT} | {(6020, s): -RATES[s] for s in RENT}
    out |= {(6000, s): -WAGES[s] * 1.04 * SEASON.get(m.month, 1) for s in RENT} | {(6030, s): -POWER[s] * KWH[m.month] * 1.05 for s in RENT}
    out |= {(7000, c): -TEAM[c] * 1.035 for c in CENTRES}
    out |= {(7010, "HO2"): -AD[m.month] * 1080, (7020, "HO3"): -7500, (7030, "HO4"): -8200 if m.month % 3 == 0 else 0, (7040, "HO4"): -2950, (8100, "HO4"): -4350}
    return out | {(8000, s): get(8000, s, m - back) for s in RENT}


def budget(m):
    """Written in March 2025. Sales are the store targets. Shares of sales are those of the same month a year before."""
    ly, out = m - back, {}
    gross_ly = total(4000, ly)
    off, refunds, cost, restocked = (abs(total(a, ly)) / gross_ly for a in (4010, 4020, 5000, 5010))
    for s in RENT:
        # The store targets end in December 2025. January to March grow like April to December did.
        growth = sum(PLAN[s, x] for x in YEAR[:9]) / sum(PLAN[s, x - back] for x in YEAR[:9])
        out |= selling(s, (PLAN[s, m] if (s, m) in PLAN else PLAN[s, ly] * growth) / (1 - off), off, refunds, cost, restocked)
    out[6050, ONLINE] = -(out[4000, ONLINE] + out[4010, ONLINE]) * 0.062
    return out | property_and_people(m)


def forecast(m, known):
    """known is the last closed month. Trends come from the latest closed months, leaving out November, which is not like the others."""
    ly = m - back
    six = [x for x in pd.date_range(known - pd.DateOffset(months=5), known, freq="MS") if x >= YEAR[0] and x.month != NOV]
    three = six[-3:]
    share = lambda a, s, at: abs(sum(get(a, s, x) for x in at)) / sum(get(4000, s, x) for x in at)              # noqa: E731
    out = property_and_people(m)
    for s in RENT:
        before = [x - back for x in three]
        gross = get(4000, s, ly) * sum(get(4000, s, x) for x in six) / sum(get(4000, s, x - back) for x in six)
        off = max(0, share(4010, s, [ly]) + share(4010, s, three) - share(4010, s, before))
        cost = share(5000, s, three)
        out |= selling(s, gross, off, share(4020, s, three), cost, share(5010, s, three))
        out[6000, s] = get(6000, s, ly) * sum(get(6000, s, x) for x in three) / sum(get(6000, s, x) for x in before)
        if known >= D("2025-11-01"):
            out[6030, s] = -POWER[s] * KWH[m.month] * 1.42
    net = lambda at: sum(get(4000, ONLINE, x) + get(4010, ONLINE, x) for x in at)                                # noqa: E731
    rate = -sum(get(6050, ONLINE, x) for x in three[:2]) / net(three[:2])                    # the latest month may still hold mistakes
    out[6050, ONLINE] = -(out[4000, ONLINE] + out[4010, ONLINE]) * rate
    for c in CENTRES:
        out[7000, c] = get(7000, c, known)
    return out


def rows(version, m, values):
    return [(version, m, a, c, round(v, 2)) for (a, c), v in values.items() if v]


made = [r for m in YEAR for r in rows("Budget", m, budget(m))]
for name, known in FORECASTS.items():
    for m in YEAR:
        actual = {(a, c): v for (a, c, x), v in A.items() if x == m} if m <= known else None
        made += rows(name, m, actual or forecast(m, known))
plan = pd.DataFrame(made, columns=["version", "period", "account", "cost_centre", "amount"])
assert np.isfinite(plan.amount).all()
