"""The lines of the profit and loss account, and which accounts each one adds up."""
SALES, COGS = [4000, 4010, 4020], [5000, 5010]
STORE, CENTRAL = [6000, 6010, 6020, 6030, 6040, 6050], [7000, 7010, 7020, 7030, 7040]
ALL = SALES + COGS + STORE + CENTRAL
LINES = [  # line, kind, accounts
    ("Gross sales", "detail", [4000]), ("Discounts", "detail", [4010]), ("Refunds", "detail", [4020]), ("Net sales", "total", SALES),
    ("Cost of goods sold", "detail", [5000]), ("Returned goods restocked", "detail", [5010]), ("Gross profit", "total", SALES + COGS), ("Gross margin", "percent", SALES + COGS),
    ("Store wages", "detail", [6000]), ("Rent and business rates", "detail", [6010, 6020]), ("Energy", "detail", [6030]), ("Card fees", "detail", [6040]), ("Delivery", "detail", [6050]),
    ("Profit after store costs", "total", SALES + COGS + STORE),
    ("Head office salaries", "detail", [7000]), ("Marketing", "detail", [7010]), ("IT and software", "detail", [7020]), ("Professional fees and insurance", "detail", [7030, 7040]),
    ("Operating profit before depreciation", "total", ALL), ("Depreciation", "detail", [8000]), ("Interest", "detail", [8100]),
    ("Profit before tax", "total", ALL + [8000, 8100]), ("Profit as share of net sales", "percent", ALL + [8000, 8100])]
