"""The formulas of the workbook give the same subtotals as the separate calculation."""
import io
import json
import re
from pathlib import Path

import pytest
from openpyxl import load_workbook

from deploy.workbook import AMOUNTS, workbook
from lines import LINES

EXPECTED = json.loads((Path(__file__).parent.parent / "data" / "expected.json").read_text())


@pytest.mark.parametrize("month", EXPECTED)
def test_formulas_agree(month):
    want = EXPECTED[month]["lines"]
    data = workbook([(n, k, *(want[n][a] for a in AMOUNTS)) for n, k, _ in LINES], {n: set(a) for n, _, a in LINES}, [("Marketing", -1.0, "text", "me")], [("Check", "Fine", "text", 0.0)], month)
    s = load_workbook(io.BytesIO(data))["Profit and loss"]

    def value(ref):
        v = s[ref].value
        if not isinstance(v, str):
            return v
        return eval(re.sub(r"[A-Z]+\d+", lambda m: f"({value(m[0])!r})", v[1:]))             # noqa: S307  only plus, minus and divide
    for r, (n, _, _) in enumerate(LINES, 5):
        assert s.cell(r, 1).value == n
        for column, a in zip("BCEFGIJK", AMOUNTS):
            assert abs(value(f"{column}{r}") - want[n][a]) < 0.1, (n, a)
