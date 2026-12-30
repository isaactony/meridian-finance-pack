"""Asks the published model for its figures and compares them with the separate pandas calculation in data/expected.json."""
import json
import re
from concurrent.futures import ThreadPoolExecutor

AMOUNTS = ["Actual", "Budget", "Last year", "Actual YTD", "Budget YTD", "Last year YTD", "Outlook", "Budget year", "Last full year"]


def check(root, model, workspace):
    import sempy.fabric as fabric

    from model.measures import M
    expected = json.loads((root / "data" / "expected.json").read_text())
    problems, done = [], 0

    def ask(dax):
        try:
            return fabric.evaluate_dax(model, dax, workspace=workspace)
        except Exception as e:
            return "ERROR " + re.sub(r"^.*?AdomdCommandActivityId: '[^']*'", "", " ".join(str(e).split()))[:400]

    def by(column, measures, month):
        cols = ", ".join(f'"{i}", {m}' for i, m in enumerate(measures))
        got = ask(f"EVALUATE SUMMARIZECOLUMNS ( {column}, TREATAS ( {{ \"{month}\" }}, 'Month'[month] ), {cols} )")
        if isinstance(got, str):
            problems.append(f"{month} {column}: {got}")
            return {}
        return {row[0]: [0.0 if v is None or v != v else float(v) for v in row[1:]] for row in got.itertuples(index=False)}

    def same(what, got, want):
        nonlocal done
        done += 1
        if got is None or abs(got - want) > (0.0005 if abs(want) < 2 and abs(got) < 2 else 1):
            problems.append(f"{what}: {got} should be {want}")
    with ThreadPoolExecutor(6) as pool:                                      # does every measure calculate at all?
        for n, got in zip(M, pool.map(lambda n: ask(f"EVALUATE CALCULATETABLE ( ROW ( \"v\", [{n}] ), 'Month'[month] = \"December 2025\", 'Line'[line] = \"Marketing\", 'Check'[check_sort] = 1, 'Step'[step_sort] = 2 )"), M)):
            if isinstance(got, str):
                problems.append(f"{n}: {got[:300]}")
    for month, want in expected.items():
        lines, centres = by("'Line'[line]", [f"[{a}]" for a in AMOUNTS], month), by("'Centre'[centre]", ["[Profit: Actual]", "[Profit: Budget]", "[Profit: Actual YTD]"], month)
        checks, steps = by("'Check'[check_sort]", ["[Check effect]"], month), by("'Step'[step]", ["[Step value]"], month)
        for line, values in want["lines"].items():
            for i, a in enumerate(AMOUNTS):
                same(f"{month} {line} {a}", lines.get(line, [None] * 9)[i], values[a])
        for centre, values in want["centres"].items():
            for i, v in enumerate(values.values()):
                same(f"{month} {centre} {i}", centres.get(centre, [None] * 3)[i], v)
        for n, v in want["checks"].items():
            same(f"{month} check {n}", checks.get(int(n), [0.0])[0], v)
        for n, v in want["steps"].items():
            same(f"{month} step {n}", steps.get(n, [None])[0], v)
        one = by("'Month'[month]", ["[Corrected profit]", "[Comments missing]", "[Comments needed]", "[Head office costs on a shop]", "[Profit at closing]"], month).get(month, [None] * 5)
        for i, v in enumerate((want["corrected"], len(want["found"]["unexplained"]), len(want["found"]["large"]), want["found"]["on shops"], want["closing"])):
            same(f"{month} single {i}", one[i], v)
    print("\n".join(problems[:25]))
    print(len(M), "measures,", done, "figures checked,", len(problems), "problems")
    return problems
