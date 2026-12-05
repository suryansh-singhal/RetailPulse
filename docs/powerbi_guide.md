# Power BI Guide - build the RetailPulse report

> **Status, stated plainly:** Power BI Desktop is Windows-only and was not available while this project was built, so **no `.pbix` file is included and the DAX has not been executed in Power BI**. Everything needed to recreate the report in about 1-2 hours is here: a ready data model (CSV or PostgreSQL), the complete DAX in [`dashboards/powerbi/dax_measures.md`](../dashboards/powerbi/dax_measures.md), a theme file, and a page-by-page design spec. Treat the DAX as carefully written but unverified: if a measure disagrees with the SQL/Streamlit number, the numbers in `docs/business_insights.md` (computed in Python and cross-checked against PostgreSQL) are the reference.

## 1. Load the data

**Option A - CSV (simplest, works anywhere)**
1. Home > Get data > Text/CSV; load these files from `data/processed/`: `fact_sales.csv`, `dim_date.csv`, `dim_customer.csv`, `dim_product.csv`, `dim_region.csv`.
2. Also load `reports/rfm_customers.csv` (the RFM table produced by `python main.py analyze`).
3. In Power Query confirm types: dates as *Date*, `discount`/`sales`/`cost`/`profit`/`unit_price` as *Fixed decimal* (or Decimal), keys as *Whole number*, booleans as *True/False*.

**Option B - PostgreSQL (live)**
1. Get data > PostgreSQL database (install the Npgsql provider if prompted). Server `localhost:5432`, database `retailpulse`, Database credentials (never save passwords in the file you publish).
2. Select the five tables (or the `vw_sales_completed` view for a single flat table, though the star schema is preferred for DAX).

## 2. Data model
Create these **single-direction, one-to-many** relationships (dimension -> fact):

| From (one) | To (many) |
|---|---|
| `dim_date[date_key]` | `fact_sales[date_key]` |
| `dim_customer[customer_key]` | `fact_sales[customer_key]` |
| `dim_product[product_key]` | `fact_sales[product_key]` |
| `dim_region[region_key]` | `fact_sales[region_key]` |
| `dim_customer[customer_key]` | `rfm_customers[customer_key]` (one-to-one, or relate `rfm_customers` to dim_customer) |

Then:
1. Select `dim_date` > Table tools > **Mark as date table** using `full_date`.
2. Sort `dim_date[month_name]` by `month`; sort `year_month` ascending.
3. Hide the key columns from Report view.
4. Create a measures table (Home > Enter data > name it `_Measures`) and paste the DAX measures from `dax_measures.md`, grouped in display folders (Core, Time, Customer, Product, Regional, KPI).
5. Add the calculated columns/tables listed in the DAX file (e.g. `Discount Band`, `Is Loss Making`, `Year-Quarter`, `Month Short`).

**Completed-only revenue.** The measures filter `fact_sales[order_status] = "Completed"` inside `Total Revenue` etc. Do not filter the page; keep the status field available for the return/cancellation visuals.

## 3. Apply the theme
View > Themes > Browse for themes > `dashboards/powerbi/retailpulse_theme.json`. Fonts: Segoe UI. Keep one accent colour for "good" and the orange for "bad/at risk" consistently on every page.

## 4. Report pages

General layout: 16:9 canvas, title strip at top, slicers in a left or top band, KPI cards in the first row, one hero chart, supporting charts below. Sync the **Year** and **Region** slicers across all pages (View > Sync slicers).

### Page 1 - Executive Overview
* **KPI cards (6):** `Total Revenue`, `Total Profit`, `Total Orders`, `Total Customers`, `Average Order Value`, `Profit Margin %`. Add `Revenue YoY %` as the card's reference label and use `KPI Colour` for conditional formatting.
* **Line + clustered column:** axis `dim_date[year_month]`; columns `Total Revenue`, line `Total Profit` (revenue vs profit).
* **Filled map / bar:** `dim_region[region]` by `Total Revenue`.
* **Slicers:** Year, Region, Category.
* Dynamic title: `Selected Period Title`.

### Page 2 - Product Analytics
* Treemap or matrix: `category` > `subcategory` with `Total Revenue` and `Profit Margin %` (colour scale red-to-blue).
* **Top 10 / Bottom 10 products:** bar charts with a Top-N filter on `Total Revenue` (top) and `Total Profit` ascending (bottom).
* Scatter: x = `Total Revenue`, y = `Profit Margin %`, detail = `subcategory` (profitability).
* Column: `Units Sold` by subcategory.
* Discount analysis: column by `Discount Band` with `Profit Margin %`, plus `Loss-Making Lines %`.
* **Drill-through target:** a hidden page "Product Detail" with `product_name` in the drill-through field.

### Page 3 - Customer Analytics
* Segmentation: bar/donut by `rfm_customers[segment]` with `Customers in Segment` and `Segment Revenue Share %`.
* Stacked column by month: `New Customers` vs `Returning Customers`.
* Cards: `Average CLV`, `Repeat Purchase Rate %`, `Top 10 Customers Revenue Share %`.
* Table: top customers (`customer_name`, `Customer Lifetime Value`, `Frequency`, `Recency Days`).
* Scatter: `Frequency` vs `Monetary` coloured by segment (purchase behaviour).
* **Drill-through target:** "Customer Detail".

### Page 4 - Regional Analytics
* Map (or filled map) by `state`/`city` sized by `Total Revenue`, coloured by `Profit Margin %` (set `Country` = "India" for geocoding).
* Matrix region > state > city with revenue, margin and growth (`Revenue Growth L12M %`).
* Line: revenue by `year` x `region` for growth trends.
* Bar: `Profit Margin %` by region against the company margin.

### Page 5 - Time Intelligence
* Line: monthly revenue with `Revenue Rolling 3M Avg` / `Rolling 6M Avg`.
* Column + line: `Revenue YoY %`, `Revenue MoM %`.
* Area: `Revenue YTD` vs `Revenue YTD LY`.
* Column: `Seasonality Index` by `Month Short`.
* Matrix: quarter (`Year-Quarter`) revenue.
* Use a **Year slicer**; note 2026 is a partial year (data ends Oct 2026) - `Data End Date` is provided so YoY/YTD measures do not compare against empty months.

## 5. Interactivity checklist
- [ ] Slicers: Year, Region, Category, Order status (hidden page-level filter = Completed).
- [ ] Sync slicers across pages.
- [ ] Drill-through pages: Product Detail, Customer Detail, Region Detail.
- [ ] Tooltips pages for the revenue trend (margin, orders).
- [ ] Bookmarks: "Festive season (Oct-Nov)" and "Loss-making lines".
- [ ] Format: consistent fonts, number formats (`₹#,0` / lakh-crore via the label measures), alt text on visuals.

## 6. Validation - reconcile before presenting
Compare the Overview cards with `docs/business_insights.md` and the SQL (`q01_total_revenue_profit.sql`). With the shipped data they must match: revenue **₹14.78 crore** (₹147,767,291), profit **₹1.86 crore**, **13,442** orders, **1,897** customers, margin **12.6%**. If they do not, check (1) the Completed-only filter, (2) relationship direction/active status, (3) that the date table is marked.

## 7. Publishing
Save as `RetailPulse.pbix`, export 4-5 screenshots to `docs/images/` and reference them in the README. Do not commit a `.pbix` that contains database credentials.
