"""Builds a year and three quarters of ledger entries for Meridian Retail Co from its generated sales, plus stated faults.

Sign: income is positive and cost is negative, so a positive difference to budget is always good for profit.
Every journal has a balancing line on a balance sheet account.
"""
import os

import numpy as np
import pandas as pd

SOURCE = os.environ.get("MERIDIAN_SALES", "https://raw.githubusercontent.com/isaactony/meridian-report-design/7fed2afd75923640de37c2975d8610a1a248fdea/data")
START, END = pd.Timestamp("2024-04-01"), pd.Timestamp("2025-12-31")
MONTHS = pd.date_range(START, END, freq="MS")
D = pd.Timestamp
rng = np.random.default_rng(909)

ACCOUNTS = [  # code, name, section
    (4000, "Gross sales", "Net sales"), (4010, "Discounts", "Net sales"), (4020, "Refunds", "Net sales"),
    (5000, "Cost of goods sold", "Cost of sales"), (5010, "Returned goods put back in stock", "Cost of sales"),
    (6000, "Store wages", "Store costs"), (6010, "Rent", "Store costs"), (6020, "Business rates", "Store costs"), (6030, "Energy", "Store costs"),
    (6040, "Card fees", "Store costs"), (6050, "Delivery", "Store costs"),
    (7000, "Head office salaries", "Central costs"), (7010, "Marketing", "Central costs"), (7020, "IT and software", "Central costs"),
    (7030, "Professional fees", "Central costs"), (7040, "Insurance", "Central costs"),
    (8000, "Depreciation", "Depreciation"), (8100, "Interest", "Interest"),
    (1100, "Stock", "Balance sheet"), (1200, "Cash", "Balance sheet"), (1500, "Fixed assets", "Balance sheet"), (2100, "Suppliers", "Balance sheet"), (2200, "Accruals", "Balance sheet")]
CENTRES = {"HO1": "Merchandising", "HO2": "Marketing", "HO3": "Technology", "HO4": "Finance and HR"}


def read(name, *dates):
    df = pd.read_parquet(f"{SOURCE}/{name}.parquet")
    for c in dates:
        df[c] = pd.to_datetime(df[c])
    return df


sales, returns, targets = read("sales", "date"), read("returns", "sale_date", "return_date"), read("targets", "month_start")
stores = read("store")
sales["cost"] = sales.net_sales - sales.profit_amount
SHOPS = [s for s in stores.store_id if s != "ST016"]
ONLINE = "ST016"


def close_date(month):
    """Books close on the fifth working day of the next month."""
    return pd.bdate_range(month + pd.offsets.MonthBegin(1), periods=5)[-1]


class Ledger:
    def __init__(self):
        self.rows, self.n = [], 0

    def post(self, day, lines, source, text, against, period=None, service=None, created=None, supplier=None, invoice=None):
        """lines is [(account, cost centre, amount)]. The balancing line goes to the account in `against`, or to several when it is a dict."""
        self.n += 1
        month = day.to_period("M").start_time
        lines = [(a, c, round(float(v), 2)) for a, c, v in lines if abs(v) >= 0.005]
        total = round(sum(v for *_, v in lines), 2)
        other = against if isinstance(against, dict) else {against: total}
        lines = lines + [(a, lines[0][1], -round(float(v), 2)) for a, v in other.items() if abs(v) >= 0.005]
        for i, (a, c, v) in enumerate(lines, 1):
            self.rows.append((f"J{self.n:06d}", i, day, created or day, period or month, service or period or month, a, c, source, supplier, invoice, text, v))

    def frame(self):
        return pd.DataFrame(self.rows, columns=["journal_id", "line_no", "posted_on", "created_on", "period", "service_month", "account", "cost_centre", "source", "supplier", "invoice_no", "description", "amount"])


L = Ledger()
MISSING_DAY = ("ST014", D("2025-12-23"))                                     # Leicester: the till file of this day never reached the ledger

# ---- sales and refunds, one journal for each shop and day
window = sales[sales.date.between(START, END)]
daily = window.groupby(["date", "store_id"])[["gross_sales", "discount", "net_sales", "cost"]].sum().round(2)
for (day, shop), x in daily.iterrows():
    if (shop, day) != MISSING_DAY:
        L.post(day, [(4000, shop, x.gross_sales), (4010, shop, -x.discount), (5000, shop, -x.cost)], "Tills", "Daily sales", {1200: x.gross_sales - x.discount, 1100: -x.cost})
unit = sales.groupby(["order_id", "product_id"])[["cost", "quantity"]].sum()
back = returns[returns.return_date.between(START, END)].join(unit.cost / unit.quantity.rename("cost"), on=["order_id", "product_id"], rsuffix="_x")
back = back.rename(columns={back.columns[-1]: "unit_cost"})
back["restocked"] = np.where(back.reason == "Damaged on arrival", 0, back.unit_cost.fillna(0) * back["quantity"])
refunds = back.groupby(["return_date", "store_id"])[["refund", "restocked"]].sum().round(2)
for (day, shop), x in refunds.iterrows():
    L.post(day, [(4020, shop, -x.refund), (5010, shop, x.restocked)], "Tills", "Daily refunds", {1200: -x.refund, 1100: x.restocked})

net = daily.net_sales.unstack().resample("MS").sum()
size = (net[SHOPS].iloc[:12].sum() / net[SHOPS].iloc[:12].sum().mean())
fy = lambda m: m.year + (m.month > 3)                                        # noqa: E731  the year in which the financial year ends
noise = lambda s: 1 + rng.normal(0, s)                                       # noqa: E731
last = lambda m: m + pd.offsets.MonthEnd(0)                                  # noqa: E731

# ---- payroll, property and energy
RENT = {s: round((21000 + 9000 * size[s]) / 12, 0) for s in SHOPS} | {ONLINE: 6500}
RATES = {s: round(RENT[s] * 0.38, 0) for s in RENT}
WAGES = {s: (30000 + 25000 * size[s]) / 12 for s in SHOPS} | {ONLINE: 9400}
SEASON = {11: 1.18, 12: 1.24, 1: 0.95, 2: 0.94}
KWH = {1: 1.45, 2: 1.35, 3: 1.2, 4: 1.0, 5: 0.8, 6: 0.7, 7: 0.7, 8: 0.7, 9: 0.75, 10: 1.0, 11: 1.25, 12: 1.4}
POWER = {s: (5200 + 2600 * size[s]) / 12 for s in SHOPS} | {ONLINE: 1100}
TARIFF_FROM, TARIFF = D("2025-10-01"), 1.42                                  # a fixed price contract ended on 30 September 2025


def energy(shop, m, known=True):
    return POWER[shop] * KWH[m.month] * (TARIFF if known and m >= TARIFF_FROM else 1)


bills = {}
for m in MONTHS:
    pay = 1.035 if fy(m) == 2026 else 1.0
    for s in RENT:
        L.post(m, [(6010, s, -RENT[s])], "Payables", "Rent", 2100, supplier="Landlords")
        L.post(m, [(6020, s, -RATES[s])], "Payables", "Business rates", 2100, supplier="Local councils")
        L.post(last(m), [(6000, s, -WAGES[s] * pay * SEASON.get(m.month, 1) * noise(0.015))], "Payroll", "Wages", 1200)
        # Energy: an estimate at month end, reversed the next day, and the real bill a month later
        prior = m - pd.offsets.MonthBegin(1)
        if (s, prior) in bills:
            guess, bill = bills[s, prior]
            if guess:
                L.post(m, [(6030, s, guess)], "Accruals", "Reversal of energy estimate", 2200, service=prior)
            L.post(m + pd.Timedelta(days=17), [(6030, s, -bill)], "Payables", "Energy bill", 2100, service=prior, supplier="Norvolt Energy", invoice=f"NE-{prior:%y%m}-{s[-2:]}")
        else:
            bill = 0
        # October's estimate still used the old price, because the first dearer bill came in November
        guess = round(energy(s, m, known=m >= D("2025-11-01")), 2)
        if (s, m) == ("ST015", D("2025-12-01")):
            guess = 0                                                        # Coventry: the December estimate was forgotten
        if guess:
            L.post(last(m), [(6030, s, -guess)], "Accruals", "Energy estimate", 2200)
        bills[s, m] = (guess, round(energy(s, m) * noise(0.02), 2))

# ---- card fees and delivery, from net sales
for m in MONTHS:
    for s in RENT:
        L.post(last(m), [(6040, s, -net.loc[m, s] * 0.0135)], "Bank", "Card fees", 1200)
    peak = m >= D("2025-11-01")
    amount = net.loc[m, ONLINE] * (0.079 if peak else 0.062) * noise(0.01)   # a peak surcharge that the budget did not have
    L.post(last(m), [(6050, ONLINE, -amount * 0.7)], "Payables", "Parcel delivery", 2100, supplier="Swiftlane Couriers", invoice=f"SC-{m:%y%m}-1")
    L.post(last(m), [(6050, ONLINE, -amount * 0.3)], "Payables", "Pallet delivery", 2100, supplier="Hallam Freight", invoice=f"HF-{m:%y%m}-1")
    if m == D("2025-12-01"):                                                 # the pallet invoice was entered twice
        L.post(last(m), [(6050, ONLINE, -amount * 0.3)], "Payables", "Pallet delivery", 2100, supplier="Hallam Freight", invoice=f"HF-{m:%y%m}-1", created=D("2026-01-05"))

# ---- head office
TEAM = {"HO1": 10800, "HO2": 6900, "HO3": 8200, "HO4": 9300}
AD = {4: 11, 5: 11, 6: 13, 7: 13, 8: 11, 9: 12, 10: 16, 11: 38, 12: 26, 1: 9, 2: 9, 3: 11}
for m in MONTHS:
    y26 = fy(m) == 2026
    for c, v in TEAM.items():
        vacancy = c == "HO1" and D("2025-08-01") <= m <= D("2025-12-01")     # a buyer left in July and was not replaced
        L.post(last(m), [(7000, c, -(v - (3100 if vacancy else 0)) * (1.035 if y26 else 1) * noise(0.004))], "Payroll", "Salaries", 1200)
    ads = AD[m.month] * 1000 * (1.05 if y26 else 1) * noise(0.03)
    if m == D("2025-11-01"):
        L.post(last(m), [(7010, "HO2", -21500)], "Payables", "Extra Black Friday advertising", 2100, supplier="Brightside Media", invoice=f"BM-{m:%y%m}-3")
    L.post(last(m), [(7010, "HO2", -ads)], "Payables", "Advertising", 2100, supplier="Brightside Media", invoice=f"BM-{m:%y%m}-1")
    L.post(last(m), [(7020, "HO3", -(7400 if y26 else 7000) * noise(0.02))], "Payables", "Software licences", 2100, supplier="Various software", invoice=f"SW-{m:%y%m}-1")
    if m.month in (6, 9, 12, 3):
        L.post(last(m), [(7030, "HO4", -8200 * noise(0.05))], "Payables", "Audit and legal", 2100, supplier="Pell and Marsh", invoice=f"PM-{m:%y%m}-1")
    L.post(m, [(7040, "HO4", -(2950 if y26 else 2800))], "Payables", "Insurance", 2100, supplier="Harbour Mutual")
    for s in RENT:
        L.post(last(m), [(8000, s, -(420 + 160 * size.get(s, 4)))], "Fixed assets", "Depreciation", 1500)
    L.post(last(m), [(8100, "HO4", -4350 if y26 else -4700)], "Bank", "Loan interest", 1200)

# ---- the remaining faults of the close
nov, dec = D("2025-11-01"), D("2025-12-01")
L.post(D("2025-11-28"), [(7020, "HO3", -9600)], "Payables", "Till software support", 2100, supplier="Tillwise", invoice="TW-4471")
L.post(D("2025-11-28"), [(7020, "HO3", -9600)], "Payables", "Till software support", 2100, supplier="Tillwise", invoice="TW-4471", created=D("2025-12-02"))
L.post(D("2025-12-15"), [(7020, "HO3", 9600)], "Payables", "Credit for TW-4471 entered twice", 2100, service=nov, supplier="Tillwise", invoice="TW-4471-CR")
L.post(D("2025-12-11"), [(7010, "HO2", -22400)], "Payables", "Black Friday video, invoice came after the close", 2100, service=nov, supplier="Brightside Media", invoice="BM-2511-2")
L.post(D("2025-12-19"), [(7010, "ST012", -18500)], "Payables", "Winter outdoor posters, all regions", 2100, supplier="Outpost Media", invoice="OM-1187")
L.post(D("2025-10-31"), [(7030, "HO4", -4180)], "Manual", "Recruitment advice", 2100, supplier="Pell and Marsh", invoice="PM-2510-9", created=D("2025-12-09"))

ledger = L.frame()
