# Monthly finance pack in Power BI and Microsoft Fabric

The pack that a finance team sends to the directors after closing a month, for a fictional retailer called Meridian Retail Co. It shows the result against budget and last year, the reasons in the words of the budget owners, the expected year, and whether the books are ready to be reported at all.

![Summary of December 2025](images/summary.png)

The ledger, the model, the report and the deployment are written as code.

## The pages

| Page | Question |
|---|---|
| Summary | Did we make money, and why is it not what we planned? |
| Profit and loss | What does every line look like, for the month, the year to date and the full year? |
| Comments | Who has explained the large differences, and which one is still open? |
| Shops and days | Which shops and which days earned the profit? |
| Outlook | Where will the year end, and how has that expectation moved? |
| Checks | Can the figures be trusted, and what would change if the mistakes were put right? |
| Entries | Which ledger entries are behind a figure? Opens with Drill through. |

![Profit and loss](images/profitandloss.png)

![Comments and where the differences come from](images/comments.png)

![Shops and days in November 2025](images/november.png)

![Outlook](images/outlook.png)

![Checks](images/checks.png)

Pages have the shape of A4 paper, so the PDF export prints one page on each sheet. `deploy/workbook.py` writes the same month as an Excel workbook into the lakehouse. Its subtotals are formulas, and every one is compared with the model before the file is saved. The workbook is a copy of one month and has no live connection.

## Rules of the pack

- Income is positive and cost is negative. A positive difference is always good for profit.
- The financial year runs from April to March. Books close on the fifth working day of the next month.
- The amounts of a month are kept as they were at closing. When the ledger changes later, the summary of that month says what the pack showed at the time.
- A line needs a comment when it is at least £5k and 5 percent away from budget.
- The outlook is the closed months plus the latest forecast. Forecasts are made after June, September and December, and use only what was known then.
- A subtotal is a list of accounts in the table `line_account`. It needs no DAX of its own.

## The data

Everything is generated. Sales, discounts, refunds and store targets come from [meridian-report-design](https://github.com/isaactony/meridian-report-design). `data/ledger.py` turns them into 56,000 ledger lines and adds wages, rent, energy, delivery and head office costs. Every journal balances.

These mistakes are put in on purpose, and the page Checks has to find them:

| Month | Mistake |
|---|---|
| October | An invoice of £4,180 was entered in December, after October was closed |
| October | The energy estimate used the old price, so part of the cost fell into November |
| November | A software invoice of £9,600 was entered twice, and credited in December |
| November | The Black Friday video, £22,400, was invoiced after the close and fell into December |
| December | One day of sales in Leicester never reached the ledger |
| December | A delivery invoice of £14,440 was entered twice |
| December | The energy estimate for Coventry was forgotten |
| December | Posters for all regions, £18,500, were charged to the shop in Exeter |
| December | One large difference has no comment |

The loss in November was not planned. In the generated sales, Black Friday goods went out below cost on all eight days from 22 to 29 November.

## How it is checked

`data/expected.json` holds figures worked out separately in pandas. After each deployment `deploy/check.py` asks the published model for the same figures, for three months. The tests in `tests/` run without Fabric. They also check that the amounts quoted in the comments are right.

## Run it

In any Fabric notebook on a capacity:

```python
import requests
url = "https://raw.githubusercontent.com/isaactony/meridian-finance-pack/main/deploy/deploy.py"
exec(requests.get(url).text)
deploy()
```

This creates the workspace Meridian Finance Pack with a lakehouse, the model and the report. Deneb has to be allowed in the tenant, because it is a visual from AppSource.

```bash
pip install -r requirements-dev.txt
python -m pytest
```

## Limits

- Comments are a CSV file in the repository. A finance team would type them into a form or a shared list.
- VAT, tax and the balance sheet are left out. The balance sheet accounts exist only so that journals balance.
- The budget for January to March 2026 extends the store targets, which end in December 2025.
- The forecast is a set of simple rules, not a statistical model.
