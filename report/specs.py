"""The Vega-Lite charts that Deneb draws. Field names are the names in the model."""
HOT, INK, DARK, BAR, MUTED, GRID = "#c2410c", "#1b2733", "#3d4f5f", "#8fa1b0", "#5d6b78", "#dfe4e8"
FONT = "Segoe UI, wf_segoe-ui_normal, Helvetica Neue, Helvetica, Arial, sans-serif"
CONFIG = {"view": {"stroke": None}, "font": FONT, "background": None, "text": {"font": FONT, "fontSize": 12, "color": INK}, "title": {"font": FONT},
          "axis": {"labelFont": FONT, "titleFont": FONT, "labelFontSize": 12, "labelColor": MUTED, "titleFontSize": 12, "titleColor": MUTED, "titleFontWeight": "normal", "grid": False, "domain": False, "ticks": False}}


def money(v, plus=False):
    """A Vega expression that writes -55465 as −£55k."""
    a = f"abs({v})"
    sign = f"({v} <= -0.5 ? '−' : {v} < 0.5 ? '' : '{'+' if plus else ''}')"
    return f"{sign} + '£' + ({a} >= 1e6 ? format({a} / 1e6, '.2f') + 'm' : {a} >= 1e3 ? format({a} / 1e3, {a} < 1e4 ? '.1f' : '.0f') + 'k' : format({a}, '.0f'))"


def calc(**k):
    return [{"calculate": v, "as": n} for n, v in k.items()]


def chart(**k):
    return {"data": {"name": "dataset"}, "width": "container", "height": "container", "autosize": {"type": "fit", "contains": "padding"}, **k}


def q(field, **k):
    return {"field": field, "type": "quantitative", **k}


def o(field, **k):
    return {"field": field, "type": "ordinal", **k}


def when(test, yes, no):
    return {"condition": {"test": test, "value": yes}, "value": no}


def waterfall():
    """Eight steps from the budget to the actual result. Bars may end below zero, so nothing is cut off."""
    x = o("step_sort", axis=None, scale={"paddingInner": 0.3, "paddingOuter": 0.1})
    y = {"axis": None, "scale": {"nice": False}}
    whole = "datum.step_sort == 1 || datum.step_sort == 8"
    return chart(
        transform=calc(value="datum['Step value']", whole=whole, move="datum.step_sort == 8 ? 0 : datum['Step value']") + [
            {"window": [{"op": "sum", "field": "move", "as": "run"}], "sort": [{"field": "step_sort"}]}] + calc(
            a="datum.whole ? datum.value : datum.run", b="datum.whole ? 0 : datum.run - datum.move", step="datum.whole ? 0 : datum.value") + [
            {"joinaggregate": [{"op": "min", "field": "step", "as": "worst"}, {"op": "min", "field": "a", "as": "low"}, {"op": "max", "field": "a", "as": "high"}]},
            {"window": [{"op": "lead", "field": "step_sort", "as": "next"}], "sort": [{"field": "step_sort"}]}] + calc(
            upper="max(datum.a, datum.b)", floor="min(0, datum.low) - (datum.high - min(0, datum.low)) * 0.12",
            kind="datum.whole ? 'whole' : datum.value < 0 && datum.value == datum.worst ? 'worst' : 'step'", words=f"datum.whole ? {money('datum.value')} : {money('datum.value', True)}"),
        layer=[
            {"mark": {"type": "rule", "color": "#9aa7b1"}, "encoding": {"y": {"datum": 0, "type": "quantitative", **y}}},
            {"transform": [{"filter": "datum.next != null"}], "mark": {"type": "rule", "color": "#9aa7b1", "strokeDash": [2, 2]}, "encoding": {"x": x, "x2": {"field": "next"}, "y": q("a", **y)}},
            {"mark": {"type": "bar"}, "encoding": {"x": x, "y": q("a", **y), "y2": {"field": "b"}, "color": {"field": "kind", "type": "nominal", "legend": None, "scale": {"domain": ["whole", "step", "worst"], "range": [DARK, BAR, HOT]}},
                                                  "tooltip": [{"field": "Step name", "title": "Step"}, {"field": "words", "title": "Amount"}]}},
            {"mark": {"type": "text", "dy": -8, "fontSize": 12, "fontWeight": 600}, "encoding": {"x": x, "y": q("upper", **y), "text": {"field": "words"}, "color": when("datum.kind == 'worst'", HOT, INK)}},
            {"mark": {"type": "text", "baseline": "top", "fontSize": 11, "color": MUTED}, "encoding": {"x": x, "y": q("floor", **y), "text": {"field": "Step name"}}}])


def year(small=False):
    """Profit of each month: closed months dark, forecast light, budget as a line across each bar."""
    name = "slice(timeFormat(datum.value, '%b'), 0, 1)" if small else "timeFormat(datum.value, '%b')"
    label = f"month(datum.value) == 3 ? [{name}, timeFormat(datum.value, '%Y')] : {name}"
    x = {"field": "month_start", "type": "ordinal", "timeUnit": "yearmonth", "axis": {"labelAngle": 0, "title": None, "labelPadding": 12, "labelOverlap": False, "labelExpr": label}, "scale": {"paddingInner": 0.28, "paddingOuter": 0.1}}
    y = {"axis": None}
    fill = {"condition": [{"test": "datum.v < 0", "value": HOT}, {"test": "datum.closed == 1", "value": DARK}], "value": BAR}
    layer = [
        {"mark": {"type": "bar"}, "encoding": {"x": x, "y": q("v", **y), "color": fill, "opacity": when("datum.closed == 1", 1, 0.55), "tooltip": [{"field": "words", "title": "Profit"}, {"field": "plan", "title": "Budget"}]}},
        {"mark": {"type": "rule", "color": "#9aa7b1"}, "encoding": {"y": {"datum": 0, "type": "quantitative", **y}}},
        {"mark": {"type": "tick", "color": INK, "thickness": 2, "width": {"band": 1}}, "encoding": {"x": x, "y": q("budget", **y)}},
        {"mark": {"type": "text", "fontSize": 10 if small else 12, "fontWeight": 600, "dy": {"expr": "datum.v < 0 ? 10 : -8"}}, "encoding": {"x": x, "y": q("edge", **y), "text": {"field": "short"}, "color": when("datum.v < 0", HOT, INK)}}]
    return chart(transform=calc(v="datum['Year month profit']", budget="datum['Year month budget']", closed="datum['Year month closed']") + [{"joinaggregate": [{"op": "max", "field": "budget", "as": "tall"}]}] + calc(
        edge="datum.v < 0 ? datum.v : datum.budget > datum.v && datum.budget - datum.v < datum.tall * 0.25 ? datum.budget : datum.v", words=money("datum.v"), plan=money("datum.budget"),
                                                                                                                                                 short="(datum.v < 0 ? '−' : '') + format(abs(datum.v) / 1000, '.0f')"), layer=layer)


def days():
    x = {"field": "day_of_month", "type": "ordinal", "axis": {"labelAngle": 0, "title": None, "labelPadding": 4}, "scale": {"paddingInner": 0.22, "paddingOuter": 0.1}}
    y = {"axis": {"title": None, "tickCount": 4, "labelExpr": "(datum.value < 0 ? '−' : '') + '£' + format(abs(datum.value) / 1000, ',.0f') + 'k'", "grid": True, "gridColor": GRID}}
    tips = [{"field": "day_of_month", "title": "Day"}, {"field": "words", "title": "Gross profit"}, {"field": "past", "title": "A year before"}, {"field": "off", "title": "Discount"}, {"field": "pastoff", "title": "Discount a year before"}]
    return chart(transform=calc(v="datum['Gross profit of the day']", ly="datum['Gross profit a year before']") + calc(words=money("datum.v"), past=money("datum.ly"), off="format(datum['Discount of the day'], '.0%')", pastoff="format(datum['Discount a year before'], '.0%')"),
                 layer=[{"mark": {"type": "bar"}, "encoding": {"x": x, "y": q("v", **y), "color": when("datum.v < 0", HOT, BAR), "tooltip": tips}},
                        {"mark": {"type": "rule", "color": "#9aa7b1"}, "encoding": {"y": {"datum": 0, "type": "quantitative"}}},
                        {"mark": {"type": "tick", "color": INK, "thickness": 2, "width": {"band": 1}}, "encoding": {"x": x, "y": q("ly", **y), "tooltip": tips}}])


def grid():
    """Which cost centre caused each large difference. Empty cells had no difference worth showing."""
    x = {"field": "centre", "type": "nominal", "sort": {"field": "cost_centre", "op": "min"}, "axis": {"title": None, "orient": "top", "labelAngle": -35, "labelPadding": 4, "labelFontSize": 11, "labelLimit": 120}}
    y = {"field": "line", "type": "nominal", "sort": {"field": "line_sort", "op": "min"}, "axis": {"title": None, "labelPadding": 8, "labelLimit": 180, "labelColor": INK}}
    tips = [{"field": "line", "title": "Line"}, {"field": "centre", "title": "Cost centre"}, {"field": "words", "title": "Difference"}]
    colours = {"field": "share", "type": "quantitative", "legend": None, "scale": {"domain": [-1, 0, 1], "range": [HOT, "#f4f6f7", "#5b7488"], "clamp": True, "interpolate": "rgb"}}
    return chart(transform=[{"filter": "isValid(datum['Difference of a large line'])"}] + calc(v="datum['Difference of a large line']", size="abs(datum['Difference of a large line'])") + [{"joinaggregate": [{"op": "max", "field": "size", "as": "most"}]}] + calc(
        share="(datum.v < 0 ? -1 : 1) * sqrt(abs(datum.v) / datum.most)", words=money("datum.v", True), short="abs(datum.v) < 500 ? '' : (datum.v < 0 ? '−' : '+') + format(abs(datum.v) / 1000, '.0f')"),
        layer=[{"mark": {"type": "rect", "stroke": "#ffffff", "strokeWidth": 2}, "encoding": {"x": x, "y": y, "color": colours, "tooltip": tips}},
               {"mark": {"type": "text", "fontSize": 11}, "encoding": {"x": x, "y": y, "text": {"field": "short"}, "color": when("abs(datum.share) > 0.62", "#ffffff", INK)}}])


def corrected():
    """Reported profit, then the effect of every mistake, then the profit with all of them put right."""
    x = o("place", axis=None, scale={"paddingInner": 0.3, "paddingOuter": 0.1})
    y = {"axis": None, "scale": {"nice": False}}
    effects = [{"filter": "abs(datum.effect) >= 0.5"}]
    first = [{"filter": "datum.check_sort == 1"}] + calc(place="0", a="datum.reported", b="0", name="'Reported'", words=money("datum.reported"), kind="'whole'")
    last = [{"filter": "datum.check_sort == 1"}] + calc(place="99", a="datum.reported + datum.all", b="0", name="'Corrected'", words=money("datum.reported + datum.all"), kind="'whole'")
    middle = effects + calc(place="datum.check_sort", a="datum.reported + datum.run", b="datum.reported + datum.run - datum.effect", name="datum.check", words=money("datum.effect", True), kind="datum.effect < 0 ? 'less' : 'more'")
    colours = {"field": "kind", "type": "nominal", "legend": None, "scale": {"domain": ["whole", "more", "less"], "range": [DARK, BAR, HOT]}}
    layers = []
    for part in (first, middle, last):
        after = part + calc(upper="max(datum.a, datum.b)", floor="min(0, datum.a, datum.b)")
        layers += [
            {"transform": after, "mark": {"type": "bar"}, "encoding": {"x": x, "y": q("a", **y), "y2": {"field": "b"}, "color": colours, "tooltip": [{"field": "name", "title": "Step"}, {"field": "words", "title": "Amount"}]}},
            {"transform": after, "mark": {"type": "text", "dy": -8, "fontWeight": 600}, "encoding": {"x": x, "y": q("upper", **y), "text": {"field": "words"}, "color": when("datum.kind == 'less'", HOT, INK)}},
            {"transform": after, "mark": {"type": "text", "baseline": "middle", "fontSize": 11, "color": MUTED}, "encoding": {"x": x, "y": q("bottom", **y), "text": {"field": "name"}}}]
    return chart(transform=calc(effect="datum['Check effect']", reported="datum['Reported profit']") + [
        {"window": [{"op": "sum", "field": "effect", "as": "run"}], "sort": [{"field": "check_sort"}]}, {"joinaggregate": [{"op": "sum", "field": "effect", "as": "all"}, {"op": "min", "field": "run", "as": "least"}, {"op": "max", "field": "run", "as": "most"}]}] + calc(
        low="min(0, datum.reported, datum.reported + datum.least)", high="max(0, datum.reported, datum.reported + datum.most)") + calc(bottom="datum.low - (datum.high - datum.low) * 0.06"),
        layer=[{"mark": {"type": "rule", "color": "#9aa7b1"}, "encoding": {"y": {"datum": 0, "type": "quantitative", **y}}}] + layers)
