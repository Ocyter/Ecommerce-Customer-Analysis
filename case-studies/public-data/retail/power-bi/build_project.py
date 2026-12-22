"""Rebuild the self-contained RetailBridge Power BI project from checked retail aggregates; no external services."""
import base64
import csv
import io
import json
import zipfile
from decimal import Decimal as D, ROUND_HALF_UP
from pathlib import Path

HERE = Path(__file__).resolve().parent
RETAIL = HERE.parent
OUT = HERE / "project"
REPORT = OUT / "RetailBridge.Report"
MODEL = OUT / "RetailBridge.SemanticModel"
DEFINITION = REPORT / "definition"
S = "https://developer.microsoft.com/json-schemas/fabric/"
R = S + "item/report/definition/"

# Expected controls. They come from the published retail aggregate and audit JSON, never from Desktop.
EXPECTED = {
    "positive_gbp": D("10666684.544"), "credit_gbp": D("-896812.49"),
    "other_gbp": D("-22124.12"), "signed_total_gbp": D("9747747.934"),
    "positive_lines": 530104, "credit_lines": 9288, "other_lines": 2517, "lines": 541909,
    "orders": 25900, "countries": 38, "months": 13, "month_country_rows": 314,
    "top_month": "2011-11", "top_country": "United Kingdom",
    "top10": ["United Kingdom", "Netherlands", "EIRE", "Germany", "France", "Australia",
              "Switzerland", "Spain", "Belgium", "Sweden"],
    "other_countries": 28,
}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def schema(uri, **data):
    return {"$schema": uri + "/schema.json", **data}


def read_csv(name):
    with (RETAIL / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


monthly = read_csv("monthly-bridge.csv")
country = read_csv("country-bridge.csv")
month_country = read_csv("monthly-country-bridge.csv")
monthly_orders = read_csv("monthly-orders.csv")
checks = json.loads((RETAIL / "checks.json").read_text(encoding="utf-8"))


def total(rows, key):
    return sum(D(r[key]) for r in rows)


def check_inputs():
    assert D(checks["totals"]["positive_gbp"]) == EXPECTED["positive_gbp"]
    assert D(checks["totals"]["credit_gbp"]) == EXPECTED["credit_gbp"]
    assert D(checks["totals"]["other_gbp"]) == EXPECTED["other_gbp"]
    assert D(checks["totals"]["signed_total_gbp"]) == EXPECTED["signed_total_gbp"]
    assert checks["lines"] == EXPECTED["lines"] == sum(int(r["positive_lines"]) + int(r["credit_lines"]) + int(r["other_lines"]) for r in monthly)
    assert checks["orders"] == EXPECTED["orders"]
    assert checks["countries"] == EXPECTED["countries"]
    assert checks["top_country_by_net_sales"] == EXPECTED["top_country"]
    assert (len(monthly), len(country), len(month_country), len(monthly_orders)) == (
        EXPECTED["months"], EXPECTED["countries"], EXPECTED["month_country_rows"], EXPECTED["months"])
    for rows, label in ((monthly, "monthly"), (country, "country"), (month_country, "month-country")):
        assert total(rows, "positive_gbp") == EXPECTED["positive_gbp"], label
        assert total(rows, "credit_gbp") == EXPECTED["credit_gbp"], label
        assert total(rows, "other_gbp") == EXPECTED["other_gbp"], label
        assert total(rows, "signed_total_gbp") == EXPECTED["signed_total_gbp"], label
    assert sum(int(r["invoice_lines"]) for r in country) == EXPECTED["lines"]
    assert sum(int(r["invoice_lines"]) for r in month_country) == EXPECTED["lines"]
    assert sum(int(r["orders"]) for r in country) == EXPECTED["orders"]
    assert sum(int(r["orders"]) for r in month_country) == EXPECTED["orders"]
    assert sum(int(r["orders"]) for r in monthly_orders) == EXPECTED["orders"]
    for r in month_country:
        assert D(r["positive_gbp"]) + D(r["credit_gbp"]) + D(r["other_gbp"]) == D(r["signed_total_gbp"])
        assert int(r["positive_lines"]) + int(r["credit_lines"]) + int(r["other_lines"]) == int(r["invoice_lines"])
    # Roll the month-country table up both ways and compare with the published aggregates.
    by_month = {}
    by_country = {}
    for r in month_country:
        for bucket, key in ((by_month, r["month"]), (by_country, r["country"])):
            acc = bucket.setdefault(key, {"positive_gbp": D(0), "credit_gbp": D(0), "other_gbp": D(0),
                                          "signed_total_gbp": D(0), "invoice_lines": 0, "orders": 0})
            for k in ("positive_gbp", "credit_gbp", "other_gbp", "signed_total_gbp"):
                acc[k] += D(r[k])
            acc["invoice_lines"] += int(r["invoice_lines"])
            acc["orders"] += int(r["orders"])
    for row, acc in ((r, by_month[r["month"]]) for r in monthly):
        assert all(D(row[k]) == acc[k] for k in ("positive_gbp", "credit_gbp", "other_gbp", "signed_total_gbp"))
        assert int(row["positive_lines"]) + int(row["credit_lines"]) + int(row["other_lines"]) == acc["invoice_lines"]
    for row, acc in ((r, by_country[r["country"]]) for r in country):
        assert all(D(row[k]) == acc[k] for k in ("positive_gbp", "credit_gbp", "other_gbp", "signed_total_gbp", "orders"))
        assert int(row["invoice_lines"]) == acc["invoice_lines"]
    assert {r["month"]: int(r["orders"]) for r in monthly_orders} == {m: a["orders"] for m, a in by_month.items()}
    # Ranking controls used by the labels, takeaway text and country grouping.
    top_month = max(monthly, key=lambda r: D(r["signed_total_gbp"]))["month"]
    assert top_month == EXPECTED["top_month"]
    assert max(country, key=lambda r: D(r["signed_total_gbp"]))["country"] == EXPECTED["top_country"]
    ranked = [r["country"] for r in sorted(country, key=lambda r: D(r["signed_total_gbp"]), reverse=True)]
    assert ranked[:10] == EXPECTED["top10"]
    assert len(ranked) - 10 == EXPECTED["other_countries"]
    rate = (-EXPECTED["credit_gbp"] / EXPECTED["positive_gbp"] * 100).quantize(D("0.01"), rounding=ROUND_HALF_UP)
    assert rate == D("8.41")
    return ranked


def check_readme():
    text = (HERE / "README.md").read_text(encoding="utf-8")

    def money(v):
        return f"{abs(v):,.2f}"

    def rate(cr, pos):
        return f"{(-cr / pos * 100).quantize(D('0.01'), rounding=ROUND_HALF_UP)}%"

    def compact(v):
        return (f"£{(v / 1000000).quantize(D('0.01'), rounding=ROUND_HALF_UP)}m" if abs(v) >= 1000000
                else f"£{v.quantize(D('1'), rounding=ROUND_HALF_UP):,.0f}")

    def sel(month=None, name=None):
        rs = [r for r in month_country if (month is None or r["month"] == month)
              and (name is None or r["country"] == name)]
        return [total(rs, k) for k in ("positive_gbp", "credit_gbp", "other_gbp", "signed_total_gbp")] + [
            sum(int(r[k]) for r in rs) for k in ("invoice_lines", "orders")]

    pos, cr, ot, net, lines, orders = sel()
    expected = [
        f"Positive sales £{money(pos)}; Credits −£{money(cr)}; Net sales £{money(net)}; Credit rate {rate(cr, pos)}; Invoice lines {lines:,}; Orders {orders:,}",
        f"Positive sales {compact(pos)} fall to net sales {compact(net)}.",
        f"Credits £{money(cr)}; other adjustments £{money(ot)}.",
        f"Credit rate {rate(cr, pos)} on {lines:,} lines and {orders:,} orders.",
        f"closing at £{money(net)}",
    ]
    for label, month in (("Nov 2011", "2011-11"), ("Dec 2011* (partial)", "2011-12")):
        p, c, o, n, l, d = sel(month=month)
        expected.append(f"Month slicer = {label} | Positive sales £{money(p)}; Credits −£{money(c)}; "
                        f"{'Other adjustments £' + money(o) + '; ' if month == '2011-11' else ''}Net sales £{money(n)}; "
                        f"Credit rate {rate(c, p)}; Invoice lines {l:,}; Orders {d:,}")
    p, c, o, n, l, d = sel(month="2011-11")
    expected += [f"Positive sales {compact(p)} fall to net sales {compact(n)}.",
                 f"Credits £{money(c)}; other adjustments £{money(o)}.",
                 f"Credit rate {rate(c, p)} on {l:,} lines and {d:,} orders."]
    p, c, o, n, l, d = sel(name="United Kingdom")
    expected.append(f"Country slicer = United Kingdom | Positive sales £{money(p)}; Credits −£{money(c)}; "
                    f"Net sales £{money(n)}; Credit rate {rate(c, p)}; Invoice lines {l:,}; Orders {d:,}")
    top = sorted(country, key=lambda r: D(r["signed_total_gbp"]), reverse=True)[:6]
    expected.append("Country page, top markets by net sales | " +
                    "; ".join(f"{r['country']} £{money(D(r['signed_total_gbp']))}" for r in top))
    for line in expected:
        assert line in text, f"README check failed: {line}"


def month_label(month):
    year, number = month.split("-")
    return f"{MONTHS[int(number) - 1]} {year}" + ("*" if month == checks["last"][:7] else "")


measured = {
    "Retail": {
        "Positive Sales": ("COALESCE(SUM(Retail[positive_gbp]), 0)", "£#,##0.00;-£#,##0.00;£0.00"),
        "Credits": ("COALESCE(SUM(Retail[credit_gbp]), 0)", "£#,##0.00;-£#,##0.00;£0.00"),
        "Other Adjustments": ("COALESCE(SUM(Retail[other_gbp]), 0)", "£#,##0.00;-£#,##0.00;£0.00"),
        "Net Sales": ("COALESCE(SUM(Retail[signed_total_gbp]), 0)", "£#,##0.00;-£#,##0.00;£0.00"),
        "Credit Rate": ("DIVIDE(-[Credits], [Positive Sales])", "0.00%"),
        "Invoice Lines": ("COALESCE(SUM(Retail[invoice_lines]), 0)", "#,##0"),
        "Order Count": ("COALESCE(SUM(Retail[orders]), 0)", "#,##0"),
        "Bridge Value": ('SWITCH(SELECTEDVALUE(Steps[step_name]), "Positive sales", [Positive Sales], '
                         '"Credits", [Credits], "Other adjustments", [Other Adjustments], BLANK())',
                         "£#,##0.00;-£#,##0.00;£0.00"),
    },
    "Notes": {
        "Takeaway": (
            'VAR Pos = [Positive Sales]\n'
            'VAR Net = [Net Sales]\n'
            'VAR PosText = IF(ABS(Pos) >= 1000000, "£" & FORMAT(Pos / 1000000, "0.00") & "m", "£" & FORMAT(Pos, "#,##0"))\n'
            'VAR NetText = IF(ABS(Net) >= 1000000, "£" & FORMAT(Net / 1000000, "0.00") & "m", "£" & FORMAT(Net, "#,##0"))\n'
            'VAR BridgeText = "Positive sales " & PosText & " fall to net sales " & NetText & "."\n'
            'VAR ScaleText = "Credits £" & FORMAT(ABS([Credits]), "#,##0.00") & "; other adjustments £" '
            '& FORMAT(ABS([Other Adjustments]), "#,##0.00") & "."\n'
            'VAR QualityText = "Credit rate " & FORMAT([Credit Rate], "0.00%") & " on " & FORMAT([Invoice Lines], "#,##0") '
            '& " lines and " & FORMAT([Order Count], "#,##0") & " orders."\n'
            'RETURN SWITCH(SELECTEDVALUE(Notes[note_name]), "Bridge", BridgeText, "Scale", ScaleText, '
            '"Quality", QualityText, "")',
            None),
    },
}


def model_table(name, columns, rows, sort_by=None):
    """columns: list of (name, kind) with kind text/int/decimal. Rows become a literal import snapshot."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=[c[0] for c in columns], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    encoded = base64.b64encode(buf.getvalue().encode("utf-8")).decode("ascii")
    m_type = {"text": "type text", "int": "Int64.Type", "decimal": "Currency.Type"}
    bim_type = {"text": "string", "int": "int64", "decimal": "decimal"}
    mtypes = ", ".join('{"%s", %s}' % (f, m_type[k]) for f, k in columns)
    # Split the base64 snapshot into short string pieces so every source line stays readable.
    chunks = [encoded[i:i + 1000] for i in range(0, len(encoded), 1000)]
    encoded_expr = '("' + ('" &\n        "'.join(chunks)) + '")'
    expression = ["let",
                  f"    Encoded = {encoded_expr},",
                  '    Csv = Csv.Document(Binary.FromText(Encoded, BinaryEncoding.Base64), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),',
                  "    Headers = Table.PromoteHeaders(Csv, [PromoteAllScalars=true]),",
                  f'    Typed = Table.TransformColumnTypes(Headers, {{{mtypes}}}, "en-US")',
                  "in", "    Typed"]
    columns_out = []
    for field, kind in columns:
        col = {"name": field, "dataType": bim_type[kind], "sourceColumn": field, "summarizeBy": "none"}
        if sort_by and field in sort_by:
            col["sortByColumn"] = sort_by[field]
        columns_out.append(col)
    table = {"name": name, "columns": columns_out,
             "partitions": [{"name": name, "mode": "import", "source": {"type": "m", "expression": expression}}]}
    if name in measured:
        table["measures"] = []
        for measure_name, (expr, fmt) in measured[name].items():
            m = {"name": measure_name, "expression": expr}
            if fmt:
                m["formatString"] = fmt
            table["measures"].append(m)
    return table


def projection(kind, entity, field):
    return {"field": {kind: {"Expression": {"SourceRef": {"Entity": entity}}, "Property": field}},
            "queryRef": entity + "." + field}


def literal(v):
    return {"expr": {"Literal": {"Value": v}}}


def title_object(text):
    return {"title": [{"properties": {"show": literal("true"),
                                      "text": literal("'" + text.replace("'", "''") + "'")}}]}


def query_state(roles):
    return {"queryState": {role: {"projections": [projection(*arg) for arg in args]} for role, args in roles.items()}}


_order = {}


def visual_file(page, name, visual, pos):
    x, y, w, h = pos[:4]
    order = pos[4] if len(pos) > 4 else _order.get(page, 0) + 1
    _order[page] = max(_order.get(page, 0), order)
    write(DEFINITION / "pages" / page / "visuals" / name / "visual.json",
          schema(R + "visualContainer/1.0.0", name=name,
                 position={"x": x, "y": y, "width": w, "height": h, "z": order, "tabOrder": order},
                 visual=visual))


def textbox(page, name, pos, paragraphs):
    runs = []
    for text, size, weight, color in paragraphs:
        runs.append({"textRuns": [{"value": text,
                                   "textStyle": {"fontFamily": "Segoe UI", "fontSize": size + "pt",
                                                 "fontWeight": weight, "color": color}}]})
    visual = {"visualType": "textbox",
              "objects": {"general": [{"properties": {"paragraphs": runs}}]},
              "visualContainerObjects": {
                  "title": [{"properties": {"show": literal("false")}}],
                  "background": [{"properties": {"show": literal("false")}}],
                  "border": [{"properties": {"show": literal("false")}}],
                  "dropShadow": [{"properties": {"show": literal("false")}}]}}
    visual_file(page, name, visual, pos)


def slicer(page, name, title, pos, entity, field):
    visual = {"visualType": "slicer",
              "query": query_state({"Values": [("Column", entity, field)]}),
              "objects": {
                  "data": [{"properties": {"mode": literal("'Dropdown'")}}],
                  "header": [{"properties": {"show": literal("true"), "text": literal("'" + title + "'")}}]},
              "visualContainerObjects": {"title": [{"properties": {"show": literal("false")}}]}}
    visual_file(page, name, visual, pos)


def card(page, name, title, pos, entity, measure):
    visual = {"visualType": "card",
              "query": query_state({"Values": [("Measure", entity, measure)]}),
              "visualContainerObjects": title_object(title)}
    visual_file(page, name, visual, pos)


def combo(page, name, title, pos, category_field, sort_measure=None):
    query = query_state({
        "Category": [("Column", "Retail", category_field)],
        "Y": [("Measure", "Retail", "Positive Sales"), ("Measure", "Retail", "Credits")],
        "Y2": [("Measure", "Retail", "Credit Rate")]})
    if sort_measure:
        query["sortDefinition"] = {"sort": [{"field": {"Measure": {
            "Expression": {"SourceRef": {"Entity": "Retail"}}, "Property": sort_measure}},
            "direction": "Descending"}], "isDefaultSort": True}
    visual = {"visualType": "lineClusteredColumnComboChart", "query": query,
              "objects": {"labels": [
                  {"properties": {"show": literal("false")}},
                  {"properties": {"show": literal("true"), "labelPrecision": literal("1L"),
                                  "labelDisplayUnits": literal("1D")},
                   "selector": {"metadata": "Retail.Credit Rate"}}]},
              "visualContainerObjects": title_object(title)}
    visual_file(page, name, visual, pos)


def waterfall(page, name, title, pos):
    visual = {"visualType": "waterfallChart",
              "query": query_state({"Category": [("Column", "Steps", "step_name")],
                                    "Y": [("Measure", "Retail", "Bridge Value")]}),
              "objects": {"labels": [{"properties": {"show": literal("true")}}]},
              "visualContainerObjects": title_object(title)}
    visual_file(page, name, visual, pos)


def season_chart(page, name, title, pos):
    visual = {"visualType": "clusteredColumnChart",
              "query": query_state({"Category": [("Column", "Retail", "month_name")],
                                    "Y": [("Measure", "Retail", "Net Sales")]}),
              "objects": {"labels": [{"properties": {"show": literal("true"),
                                                     "labelPrecision": literal("1L"),
                                                     "labelDisplayUnits": literal("0D")}}]},
              "visualContainerObjects": title_object(title)}
    visual_file(page, name, visual, pos)


def table(page, name, title, pos, values, sort_measure=None, widths=None):
    query = query_state({"Values": values})
    if sort_measure:
        query["sortDefinition"] = {"sort": [{"field": {"Measure": {
            "Expression": {"SourceRef": {"Entity": "Retail"}}, "Property": sort_measure}},
            "direction": "Descending"}], "isDefaultSort": True}
    visual = {"visualType": "tableEx", "query": query, "visualContainerObjects": title_object(title)}
    if widths:
        visual["objects"] = {"columnWidth": [
            {"properties": {"value": literal(f"{w}D")}, "selector": {"metadata": ref}} for ref, w in widths]}
    visual_file(page, name, visual, pos)


def build():
    ranked = check_inputs()
    check_readme()
    top10 = set(ranked[:10])
    other_label = f"Other countries ({len(ranked) - 10})"
    retail_rows = []
    for r in month_country:
        retail_rows.append({
            "country": r["country"], "market": r["country"] if r["country"] in top10 else other_label,
            "month_key": r["month"], "month_name": month_label(r["month"]),
            "positive_gbp": r["positive_gbp"], "credit_gbp": r["credit_gbp"],
            "other_gbp": r["other_gbp"], "signed_total_gbp": r["signed_total_gbp"],
            "positive_lines": int(r["positive_lines"]), "credit_lines": int(r["credit_lines"]),
            "other_lines": int(r["other_lines"]), "invoice_lines": int(r["invoice_lines"]),
            "orders": int(r["orders"])})
    retail_rows.sort(key=lambda r: (r["month_key"], r["country"]))
    retail_columns = [("country", "text"), ("market", "text"), ("month_key", "text"), ("month_name", "text"),
                      ("positive_gbp", "decimal"), ("credit_gbp", "decimal"), ("other_gbp", "decimal"),
                      ("signed_total_gbp", "decimal"), ("positive_lines", "int"), ("credit_lines", "int"),
                      ("other_lines", "int"), ("invoice_lines", "int"), ("orders", "int")]
    step_rows = [{"step_order": 1, "step_name": "Positive sales"},
                 {"step_order": 2, "step_name": "Credits"},
                 {"step_order": 3, "step_name": "Other adjustments"}]
    note_rows = [{"note_order": 1, "note_name": "Bridge"}, {"note_order": 2, "note_name": "Scale"},
                 {"note_order": 3, "note_name": "Quality"}]
    tables = [
        model_table("Retail", retail_columns, retail_rows, {"month_name": "month_key"}),
        model_table("Steps", [("step_order", "int"), ("step_name", "text")], step_rows, {"step_name": "step_order"}),
        model_table("Notes", [("note_order", "int"), ("note_name", "text")], note_rows, {"note_name": "note_order"}),
    ]

    (HERE / "measures.dax").write_text(
        "// Report model measures by table. DAX engine execution requires Power BI Desktop.\n" +
        "\n".join(f"\n// {table_name}\n" + "\n\n".join(f"{name} = {expr}" for name, (expr, _) in group.items())
                  for table_name, group in measured.items()) + "\n", encoding="utf-8")

    write(OUT / "RetailBridge.pbip", schema(S + "pbip/pbipProperties/1.0.0", version="1.0",
          artifacts=[{"report": {"path": "RetailBridge.Report"}}], settings={"enableAutoRecovery": True}))
    write(REPORT / "definition.pbir", schema(S + "item/report/definitionProperties/2.0.0", version="4.0",
          datasetReference={"byPath": {"path": "../RetailBridge.SemanticModel"}}))
    write(MODEL / "definition.pbism", schema(S + "item/semanticModel/definitionProperties/1.0.0", version="1.0", settings={}))
    write(MODEL / "model.bim", {"compatibilityLevel": 1567, "name": "RetailBridge",
          "model": {"culture": "en-US", "sourceQueryCulture": "en-US",
                    "defaultPowerBIDataSourceVersion": "powerBI_V3", "tables": tables, "relationships": []}})
    write(DEFINITION / "version.json", schema(R + "versionMetadata/1.0.0", version="2.0.0"))
    write(DEFINITION / "report.json", schema(R + "report/1.0.0", themeCollection={}, layoutOptimization="None"))
    pages = [("monthly", "Monthly bridge"), ("country", "By country")]
    write(DEFINITION / "pages" / "pages.json",
          schema(R + "pagesMetadata/1.0.0", pageOrder=[p for p, _ in pages], activePageName="monthly"))
    for page_name, title in pages:
        write(DEFINITION / "pages" / page_name / "page.json",
              schema(R + "page/1.0.0", name=page_name, displayName=title, width=1280, height=880, displayOption="FitToPage"))

    note = ("Historical UCI Online Retail data, 1 Dec 2010 to 9 Dec 2011. No cost, discount or profit fields. "
            "Last waterfall bar = net sales. *December 2011 stops on 9 December.")
    cards = [("kpi_positive", "Positive sales", "Positive Sales"), ("kpi_credits", "Credits", "Credits"),
             ("kpi_net", "Net sales", "Net Sales"), ("kpi_rate", "Credit rate", "Credit Rate"),
             ("kpi_lines", "Invoice lines", "Invoice Lines"), ("kpi_orders", "Orders", "Order Count")]
    takeaway_widths = [("Notes.note_name", 74), ("Notes.Takeaway", 356)]

    for page_name in ("monthly", "country"):
        heading = "Retail invoice bridge" if page_name == "monthly" else "Retail invoice bridge: by country"
        textbox(page_name, "header", (20, 12, 900, 64), [
            (heading, "20", "700", "#1F2933"), (note, "10", "400", "#52606D")])
        slicer(page_name, "month", "Month", (940, 12, 155, 76), "Retail", "month_name")
        slicer(page_name, "country", "Country", (1105, 12, 155, 76), "Retail", "country")
        for i, (name, title, measure) in enumerate(cards):
            card(page_name, name, title, (20 + 204 * i, 100, 200, 92), "Retail", measure)

    # Page 1: monthly bridge, waterfall and season chart.
    combo("monthly", "month_bars", "Positive sales and credits by month (line = credit rate)", (20, 204, 620, 300), "month_name")
    waterfall("monthly", "bridge_waterfall", "From positive sales to net sales (Total bar = net sales)", (652, 204, 608, 300))
    season_chart("monthly", "season_chart", "When in the year is net sales made?", (20, 516, 760, 348))
    table("monthly", "takeaways", "What the numbers say (changes with filters)", (792, 516, 468, 348),
          [("Column", "Notes", "note_name"), ("Measure", "Notes", "Takeaway")], widths=takeaway_widths)

    # Page 2: country view with the same figures grouped by country.
    combo("country", "country_bars", "Positive sales and credits by country (full-extract top 10 and other)", (20, 204, 760, 300),
          "market", sort_measure="Positive Sales")
    table("country", "takeaways_country", "What the numbers say (changes with filters)", (792, 204, 468, 300),
          [("Column", "Notes", "note_name"), ("Measure", "Notes", "Takeaway")], widths=takeaway_widths)
    table("country", "country_detail", "Country detail", (20, 516, 1240, 348),
          [("Column", "Retail", "country"), ("Measure", "Retail", "Positive Sales"), ("Measure", "Retail", "Credits"),
           ("Measure", "Retail", "Net Sales"), ("Measure", "Retail", "Credit Rate"),
           ("Measure", "Retail", "Invoice Lines"), ("Measure", "Retail", "Order Count")],
          sort_measure="Net Sales",
          widths=[("Retail.country", 210), ("Retail.Positive Sales", 170), ("Retail.Credits", 150),
                  ("Retail.Net Sales", 170), ("Retail.Credit Rate", 120), ("Retail.Invoice Lines", 150),
                  ("Retail.Order Count", 110)])

    # Ensure every visual binding resolves to an actual model field of the declared kind.
    model = json.loads((MODEL / "model.bim").read_text(encoding="utf-8"))["model"]
    fields = {(t["name"], k, i["name"]) for t in model["tables"]
              for k, group in [("Column", "columns"), ("Measure", "measures")] for i in t.get(group, [])}
    visual_count = 0
    for f in DEFINITION.rglob("visual.json"):
        visual_count += 1
        vis = json.loads(f.read_text(encoding="utf-8"))["visual"]
        for role in vis.get("query", {}).get("queryState", {}).values():
            for binding in role["projections"]:
                kind, field = next(iter(binding["field"].items()))
                assert (field["Expression"]["SourceRef"]["Entity"], kind, field["Property"]) in fields
    assert visual_count == 25, visual_count
    with zipfile.ZipFile(HERE / "RetailBridge-PowerBI.zip", "w") as z:
        for p in sorted(OUT.rglob("*")):
            if p.is_file():
                meta = zipfile.ZipInfo(str(p.relative_to(OUT)), (2020, 1, 1, 0, 0, 0))
                z.writestr(meta, p.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
        z.writestr(zipfile.ZipInfo("README.md", (2020, 1, 1, 0, 0, 0)),
                   (HERE / "README.md").read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
    print("Built two report pages and 25 visuals from the checked retail aggregates; all inputs, figures and bindings passed.")


if __name__ == "__main__":
    build()
