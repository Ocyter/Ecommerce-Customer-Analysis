# Retail invoice bridge: Power BI project

This practice report uses historical [UCI Online Retail](https://doi.org/10.24432/C5BW33) invoice data, 1 December 2010 to 9 December 2011. The same figures appear on the [retail case study page](https://ocyter.github.io/Ecommerce-Customer-Analysis/case-studies/public-data/retail/).

**The data has no discount, cost of goods, fulfillment, payment fee, return handling or campaign fields.** It also has no campaign names. Do not read profit, margin or campaign return from it. The report calls the final value **Net sales**, not profit. Net sales is positive sales plus credits and other adjustments.

## Open it

1. Download [RetailBridge-PowerBI.zip](https://ocyter.github.io/Ecommerce-Customer-Analysis/case-studies/public-data/retail/power-bi/RetailBridge-PowerBI.zip) and **extract all files** to a writable folder on Windows.
2. In a current Power BI Desktop version with project and enhanced report-format support, open **RetailBridge.pbip**. Keep the adjacent Report and SemanticModel folders together. If necessary, enable the Power BI Project/PBIR options available in your Desktop version and restart.
3. Select **Home > Refresh**. No data cache is bundled. All three import queries read aggregate snapshots embedded in the model, so no local path changes, credentials, external database or online connection are needed for the data itself.
4. Open **Monthly bridge**. Clear both slicers to read the full extract. Open **By country** to see the same figures grouped by country.
5. In Model view verify the two standalone tables: `Retail` (country-month totals) and the unconnected `Steps` and `Notes` helper tables. No relationships are defined.

## What to check in Desktop

| View / test | Expected result |
| --- | --- |
| Monthly bridge, no filters | Positive sales £10,666,684.54; Credits −£896,812.49; Net sales £9,747,747.93; Credit rate 8.41%; Invoice lines 541,909; Orders 25,900 |
| Month slicer = Nov 2011 | Positive sales £1,509,496.33; Credits −£47,740.08; Other adjustments £0.00; Net sales £1,461,756.25; Credit rate 3.16%; Invoice lines 84,711; Orders 3,462 |
| Month slicer = Dec 2011* (partial) | Positive sales £638,792.68; Credits −£205,124.67; Net sales £433,668.01; Credit rate 32.11%; Invoice lines 25,525; Orders 1,015 |
| Country slicer = United Kingdom | Positive sales £9,025,222.08; Credits −£815,291.60; Net sales £8,187,806.36; Credit rate 9.03%; Invoice lines 495,478; Orders 23,494 |
| Waterfall, no filters | Positive sales £10,666,684.54, then Credits −£896,812.49, then Other adjustments −£22,124.12, closing at £9,747,747.93 |
| Takeaway box, no filters | "Positive sales £10.67m fall to net sales £9.75m." / "Credits £896,812.49; other adjustments £22,124.12." / "Credit rate 8.41% on 541,909 lines and 25,900 orders." |
| Takeaway box, month = Nov 2011 | "Positive sales £1.51m fall to net sales £1.46m." / "Credits £47,740.08; other adjustments £0.00." / "Credit rate 3.16% on 84,711 lines and 3,462 orders." |
| Country page, top markets by net sales | United Kingdom £8,187,806.36; Netherlands £284,661.54; EIRE £263,276.82; Germany £221,698.21; France £197,403.90; Australia £137,077.27 |

December 2011 stops on 9 December, so it is not a full month. The month label carries an asterisk. The bar chart and country chart show credit rate as line labels (credit rate = absolute credits ÷ positive sales). Positive sales and credits are columns. The season chart shows net sales by month.

Power BI's native waterfall chart adds a closing total column. Power BI labels that bar **Total**; it equals **Net sales**. The visual title says "Total bar = net sales". The three change bars are Positive sales, Credits and Other adjustments, in that order.

## What was implemented and verified

The project includes two report pages and 25 visuals: six KPI cards on each page, one monthly bar chart with credit-rate labels, one waterfall, one season chart, one country bar chart with credit-rate labels, two written takeaway tables, one country detail table, four dropdown slicers and a header note on each page. The model has nine DAX measures and three typed Power Query imports with embedded snapshots (314 country-month rows, 3 waterfall steps, 3 takeaway lines). The country bar chart groups the full-extract top 10 countries and folds the other 28 into "Other countries (28)"; the country detail table lists all 38 countries. The country labels "EIRE", "USA" and "Unspecified" are the source spellings.

`build_project.py` checks every input against the published retail aggregates and `checks.json` before it writes the project: totals, invoice lines, orders, country count, month count, month-country rows, both roll-ups and the ranking figures. The visual field references are checked against the semantic model. These checks do not execute the Power Query or DAX engine. **Desktop check: 22 December 2026, Power BI Desktop 2.161.851.0 64-bit (December 2026).** Power BI Desktop opened the project and refreshed the embedded snapshots with no error. The figures in the screenshots below match the expected values above for the full extract, month = Nov 2011 and country = United Kingdom.

## Screenshots

These captures come from Power BI Desktop and are stored in the `screenshots/` folder next to this README.

### Monthly bridge — full extract, no filters

![Monthly bridge, full extract](screenshots/monthly-bridge-full.png)

### Monthly bridge — month slicer = Nov 2011

![Monthly bridge, Nov 2011](screenshots/monthly-bridge-nov-2011.png)

### By country — full extract, no filters

![By country, full extract](screenshots/by-country-full.png)

### By country — country slicer = United Kingdom

![By country, United Kingdom](screenshots/by-country-united-kingdom.png)

### By country — month slicer = Nov 2011

![By country, Nov 2011](screenshots/by-country-nov-2011.png)

### Model view — tables and no relationships

![Model view](screenshots/model-view.png)

## Source and rebuilding

The readable source in this repository is under `power-bi/project/`. DAX is in the measures of `RetailBridge.SemanticModel/model.bim`; the Power Query definitions are in its import partitions. The separate `measures.dax` is a readable copy of the project measures. To refresh the aggregates from the pinned UCI archive and regenerate the portable project and its ZIP from the repository root:

~~~sh
python case-studies/public-data/analyse.py --cache /tmp/osita-uci-cache
python case-studies/public-data/check_outputs.py
python case-studies/public-data/render.py
python case-studies/public-data/retail/power-bi/build_project.py
~~~

`analyse.py` downloads both official UCI ZIP files on first use, refuses changed hashes, and writes the aggregate CSVs and audit JSON. Raw invoice rows are not stored in the repository; the Power BI project embeds the checked aggregates. Rebuild after changing the inputs. No service publishing, client data or deployment credentials are required for this demonstration.

**Microsoft references:** [Power BI Desktop projects](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-overview), [report format](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-report), [semantic model format](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-dataset).
