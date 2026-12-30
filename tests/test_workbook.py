"""The formulas of the workbook give the same subtotals as the separate calculation."""
import json
from pathlib import Path

import pandas as pd
import pytest

from deploy.workbook import AMOUNTS, plain, workbook, wrong_totals
from lines import LINES

EXPECTED = json.loads((Path(__file__).parent.parent / "data" / "expected.json").read_text())


@pytest.mark.parametrize("month", EXPECTED)
def test_formulas_agree(month):
    want = EXPECTED[month]["lines"]
    lines = [(n, k, *(want[n][a] for a in AMOUNTS)) for n, k, _ in LINES]
    data = workbook(lines, {n: set(a) for n, _, a in LINES}, [("Marketing", -1.0, "text", "me")], [("Check", "Fine", "text", 0.0)], month)
    assert wrong_totals(data, lines) == []
    lines[3] = (*lines[3][:2], lines[3][2] + 5, *lines[3][3:])                                                       # and a wrong amount is noticed
    assert (lines[3][0], "Actual") in wrong_totals(data, lines)


def test_empty_cells():
    assert plain(("a", pd.NA, float("nan"), 0.0)) == ("a", None, None, 0.0)
