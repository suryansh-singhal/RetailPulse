# RetailPulse – DAX Measures, Calculated Columns and Calculated Tables

> **Status.** These formulas are written for the data model in `docs/powerbi_guide.md`
> (tables `fact_sales`, `dim_date`, `dim_customer`, `dim_product`, `dim_region`, optional `rfm_customers`).
> A `.pbix` file has **not** been generated: Power BI Desktop is not available in the build environment, so
> the DAX could not be executed here. The business definitions are, however, **verified against SQL/pandas**
> (the same logic is reconciled to the penny in `tests/test_database_and_sql.py`), and `docs/powerbi_guide.md`
> lists the expected values so you can check each measure after you build the report.

**Conventions.** Measures are grouped in a table called `_Measures` (create with *Enter data*, then delete the dummy column).
All revenue-type measures count **completed orders only** (`order_status = "Completed"`), matching the SQL view `vw_sales_completed`.
Set formats: currency `₹ #,##0`, percentages `0.0%`, counts `#,##0`.

Data-model prerequisites: `dim_date` marked as a **date table** on `dim_date[full_date]`; relationships are
`dim_date[date_key] → fact_sales[date_key]`, `dim_customer[customer_key] → fact_sales[customer_key]`,
`dim_product[product_key] → fact_sales[product_key]`, `dim_region[region_key] → fact_sales[region_key]`
(all one-to-many, single direction, dimension filters fact).

---

## 1. Core measures

```dax
Total Revenue =
CALCULATE ( SUM ( fact_sales[sales] ), fact_sales[order_status] = "Completed" )

Total Cost =
CALCULATE ( SUM ( fact_sales[cost] ), fact_sales[order_status] = "Completed" )

Total Profit =
CALCULATE ( SUM ( fact_sales[profit] ), fact_sales[order_status] = "Completed" )

Profit Margin % =
DIVIDE ( [Total Profit], [Total Revenue] )

Total Orders =
CALCULATE ( DISTINCTCOUNT ( fact_sales[order_id] ), fact_sales[order_status] = "Completed" )

Total Customers =
CALCULATE ( DISTINCTCOUNT ( fact_sales[customer_key] ), fact_sales[order_status] = "Completed" )

Units Sold =
CALCULATE ( SUM ( fact_sales[quantity] ), fact_sales[order_status] = "Completed" )

Average Order Value =
DIVIDE ( [Total Revenue], [Total Orders] )

Average Discount % =
CALCULATE (
    DIVIDE (
        SUMX ( fact_sales, fact_sales[quantity] * fact_sales[unit_price] * fact_sales[discount] ),
        SUMX ( fact_sales, fact_sales[quantity] * fact_sales[unit_price] )
    ),
    fact_sales[order_status] = "Completed"
)   -- value-weighted: discount given / list value sold

Loss-Making Lines % =
DIVIDE (
    CALCULATE ( COUNTROWS ( fact_sales ), fact_sales[order_status] = "Completed", fact_sales[profit] < 0 ),
    CALCULATE ( COUNTROWS ( fact_sales ), fact_sales[order_status] = "Completed" )
)

Return Rate % =                     -- share of ALL order lines that were returned
DIVIDE (
    CALCULATE ( COUNTROWS ( fact_sales ), fact_sales[order_status] = "Returned" ),
    COUNTROWS ( fact_sales )
)

Revenue Share % =                   -- share of the total for the current slice (use in category / region visuals)
DIVIDE ( [Total Revenue], CALCULATE ( [Total Revenue], ALL ( dim_product ), ALL ( dim_region ) ) )
```

## 2. Time intelligence

```dax
Revenue LY =
CALCULATE ( [Total Revenue], SAMEPERIODLASTYEAR ( dim_date[full_date] ) )

Revenue YoY % =
VAR _ly = [Revenue LY]
RETURN IF ( NOT ISBLANK ( _ly ), DIVIDE ( [Total Revenue] - _ly, _ly ) )

Profit LY =
CALCULATE ( [Total Profit], SAMEPERIODLASTYEAR ( dim_date[full_date] ) )

Profit YoY % =
VAR _ly = [Profit LY]
RETURN IF ( NOT ISBLANK ( _ly ), DIVIDE ( [Total Profit] - _ly, ABS ( _ly ) ) )

Revenue PM =                         -- previous month
CALCULATE ( [Total Revenue], DATEADD ( dim_date[full_date], -1, MONTH ) )

Revenue MoM % =
VAR _pm = [Revenue PM]
RETURN IF ( NOT ISBLANK ( _pm ), DIVIDE ( [Total Revenue] - _pm, _pm ) )

Revenue YTD =
TOTALYTD ( [Total Revenue], dim_date[full_date] )

Revenue YTD LY =
CALCULATE ( [Revenue YTD], SAMEPERIODLASTYEAR ( dim_date[full_date] ) )

Revenue QTD =
TOTALQTD ( [Total Revenue], dim_date[full_date] )

Running Revenue (All Time) =
CALCULATE (
    [Total Revenue],
    FILTER ( ALL ( dim_date[full_date] ), dim_date[full_date] <= MAX ( dim_date[full_date] ) )
)

Revenue Rolling 3M Avg =             -- use with a month-level axis
DIVIDE (
    CALCULATE ( [Total Revenue], DATESINPERIOD ( dim_date[full_date], MAX ( dim_date[full_date] ), -3, MONTH ) ),
    3
)

Revenue Rolling 6M Avg =
DIVIDE (
    CALCULATE ( [Total Revenue], DATESINPERIOD ( dim_date[full_date], MAX ( dim_date[full_date] ), -6, MONTH ) ),
    6
)

Seasonality Index =                  -- month revenue / average month of the same year (matches SQL Q15)
DIVIDE (
    [Total Revenue],
    CALCULATE (
        AVERAGEX ( VALUES ( dim_date[year_month] ), [Total Revenue] ),
        ALLEXCEPT ( dim_date, dim_date[year] )
    )
)

Data End Date =                      -- last completed-order date in the data (not "today")
MAXX ( FILTER ( ALL ( fact_sales ), fact_sales[order_status] = "Completed" ), RELATED ( dim_date[full_date] ) )

Revenue Last 12M =
VAR _end = [Data End Date]
RETURN
    CALCULATE (
        [Total Revenue],
        REMOVEFILTERS ( dim_date ),
        DATESBETWEEN ( dim_date[full_date], EDATE ( _end, -12 ) + 1, _end )
    )

Revenue Prior 12M =
VAR _end = [Data End Date]
RETURN
    CALCULATE (
        [Total Revenue],
        REMOVEFILTERS ( dim_date ),
        DATESBETWEEN ( dim_date[full_date], EDATE ( _end, -24 ) + 1, EDATE ( _end, -12 ) )
    )

Revenue Growth L12M % =              -- identifies declining products / regions (matches SQL Q20)
DIVIDE ( [Revenue Last 12M] - [Revenue Prior 12M], [Revenue Prior 12M] )
```

## 3. Customer analytics

```dax
New Customers =                      -- customers whose first order falls inside the selected period
VAR _min = MIN ( dim_date[full_date] )
VAR _max = MAX ( dim_date[full_date] )
RETURN
    CALCULATE (
        DISTINCTCOUNT ( fact_sales[customer_key] ),
        fact_sales[order_status] = "Completed",
        FILTER ( ALL ( dim_customer ), dim_customer[first_order_date] >= _min && dim_customer[first_order_date] <= _max )
    )

Returning Customers =
[Total Customers] - [New Customers]

Returning Customers % =
DIVIDE ( [Returning Customers], [Total Customers] )

Customer Lifetime Revenue =          -- per customer (put dim_customer[customer_name] in the visual)
CALCULATE ( [Total Revenue], REMOVEFILTERS ( dim_date ) )

Customer Lifetime Value =            -- observed lifetime PROFIT (same definition as SQL Q09)
CALCULATE ( [Total Profit], REMOVEFILTERS ( dim_date ) )

Average CLV =
AVERAGEX ( VALUES ( dim_customer[customer_key] ), [Customer Lifetime Value] )

Customer Order Count (Lifetime) =
CALCULATE ( [Total Orders], REMOVEFILTERS ( dim_date ) )

Repeat Customers (Lifetime) =
COUNTROWS (
    FILTER ( VALUES ( dim_customer[customer_key] ), [Customer Order Count (Lifetime)] >= 2 )
)

Repeat Purchase Rate % =             -- matches SQL Q10 "ALL" row
DIVIDE (
    [Repeat Customers (Lifetime)],
    CALCULATE ( [Total Customers], REMOVEFILTERS ( dim_date ) )
)

Revenue per Customer =
DIVIDE ( [Total Revenue], [Total Customers] )

Top 10 Customers Revenue Share % =   -- concentration KPI
VAR _top10 =
    TOPN ( 10, ALL ( dim_customer[customer_key] ), [Total Revenue], DESC )
RETURN
    DIVIDE ( CALCULATE ( [Total Revenue], KEEPFILTERS ( _top10 ) ), CALCULATE ( [Total Revenue], ALL ( dim_customer ) ) )
```

### RFM segmentation in Power BI

**Option A – recommended, exact.** Import `reports/rfm_customers.csv` (written by `python main.py analyze`) as table
`rfm_customers` and relate `rfm_customers[customer_key] → dim_customer[customer_key]` (one-to-one → set to
*dim_customer filters rfm_customers*). Its `segment`, `r_score`, `f_score`, `m_score` are identical to SQL Q12 and
`src/analytics/rfm.py`. Segment sort order (calculated column on `rfm_customers`):

```dax
Segment Order =
SWITCH (
    rfm_customers[segment],
    "Champions", 1, "Loyal Customers", 2, "Potential Loyalists", 3,
    "Needs Attention", 4, "At Risk", 5, "Lost Customers", 6
)

Customers in Segment =
DISTINCTCOUNT ( rfm_customers[customer_key] )

Segment Revenue Share % =
DIVIDE ( SUM ( rfm_customers[monetary] ), CALCULATE ( SUM ( rfm_customers[monetary] ), ALL ( rfm_customers ) ) )
```

**Option B – native DAX (approximate).** Calculated columns on `dim_customer`. DAX has no `NTILE`, so scores use
`ceil(5 × rank ÷ customers)`; segment sizes can differ from SQL/Python by a few customers because ties are ranked equally.

```dax
Last Order Date =
MAXX ( FILTER ( RELATEDTABLE ( fact_sales ), fact_sales[order_status] = "Completed" ), RELATED ( dim_date[full_date] ) )

Frequency =
CALCULATE ( DISTINCTCOUNT ( fact_sales[order_id] ), fact_sales[order_status] = "Completed" )

Monetary =
CALCULATE ( SUM ( fact_sales[sales] ), fact_sales[order_status] = "Completed" )

Recency Days =
DATEDIFF ( dim_customer[Last Order Date], [Data End Date] + 1, DAY )

R Score =                            -- 5 = most recent
VAR _n = COUNTROWS ( FILTER ( ALL ( dim_customer ), NOT ISBLANK ( dim_customer[Last Order Date] ) ) )
VAR _rank = RANKX ( FILTER ( ALL ( dim_customer ), NOT ISBLANK ( dim_customer[Last Order Date] ) ), dim_customer[Recency Days], , DESC, SKIP )
RETURN IF ( NOT ISBLANK ( dim_customer[Last Order Date] ), ROUNDUP ( 5 * _rank / _n, 0 ) )

F Score =
VAR _n = COUNTROWS ( FILTER ( ALL ( dim_customer ), NOT ISBLANK ( dim_customer[Last Order Date] ) ) )
VAR _rank = RANKX ( FILTER ( ALL ( dim_customer ), NOT ISBLANK ( dim_customer[Last Order Date] ) ), dim_customer[Frequency], , ASC, SKIP )
RETURN IF ( NOT ISBLANK ( dim_customer[Last Order Date] ), ROUNDUP ( 5 * _rank / _n, 0 ) )

M Score =
VAR _n = COUNTROWS ( FILTER ( ALL ( dim_customer ), NOT ISBLANK ( dim_customer[Last Order Date] ) ) )
VAR _rank = RANKX ( FILTER ( ALL ( dim_customer ), NOT ISBLANK ( dim_customer[Last Order Date] ) ), dim_customer[Monetary], , ASC, SKIP )
RETURN IF ( NOT ISBLANK ( dim_customer[Last Order Date] ), ROUNDUP ( 5 * _rank / _n, 0 ) )

Segment =
SWITCH (
    TRUE (),
    ISBLANK ( dim_customer[R Score] ), BLANK (),
    dim_customer[R Score] >= 4 && dim_customer[F Score] >= 4, "Champions",
    dim_customer[R Score] >= 3 && dim_customer[F Score] >= 3, "Loyal Customers",
    dim_customer[R Score] >= 4, "Potential Loyalists",
    dim_customer[R Score] = 3, "Needs Attention",
    dim_customer[F Score] >= 3, "At Risk",
    "Lost Customers"
)
```

## 4. Product, discount and regional analytics

```dax
Product Revenue Rank =
RANKX ( ALL ( dim_product[product_name] ), [Total Revenue], , DESC, DENSE )

Product Profit Rank =
RANKX ( ALL ( dim_product[product_name] ), [Total Profit], , DESC, DENSE )

Profit per Unit =
DIVIDE ( [Total Profit], [Units Sold] )

Region Revenue Rank =
RANKX ( ALL ( dim_region[region] ), [Total Revenue], , DESC, DENSE )

Region Revenue Share % =
DIVIDE ( [Total Revenue], CALCULATE ( [Total Revenue], ALL ( dim_region ) ) )

Region Margin vs Company (pp) =
([Profit Margin %] - CALCULATE ( [Profit Margin %], ALL ( dim_region ) )) * 100
```

Calculated columns:

```dax
-- fact_sales
Discount Band =
SWITCH (
    TRUE (),
    fact_sales[discount] = 0,    "0 No discount",
    fact_sales[discount] <= 0.10, "1 Up to 10%",
    fact_sales[discount] <= 0.20, "2 11-20%",
    fact_sales[discount] <= 0.30, "3 21-30%",
    "4 Over 30%"
)

Is Loss Making = fact_sales[profit] < 0

-- dim_region (needed so map visuals geocode Indian states correctly)
Country = "India"

-- dim_date
Month Short = FORMAT ( dim_date[full_date], "MMM" )          -- sort by dim_date[month]
Year-Quarter = dim_date[year] & " Q" & dim_date[quarter]     -- sort by (year * 10 + quarter) if needed
```

## 5. Dynamic KPI cards and titles

```dax
Revenue KPI Label =
VAR _chg = [Revenue YoY %]
RETURN
    IF ( ISBLANK ( _chg ), "vs LY: n/a",
        IF ( _chg >= 0, "▲ ", "▼ " ) & FORMAT ( ABS ( _chg ), "0.0%" ) & " vs last year" )

Margin KPI Label =
VAR _chg = ( [Profit Margin %] - CALCULATE ( [Profit Margin %], SAMEPERIODLASTYEAR ( dim_date[full_date] ) ) ) * 100
RETURN IF ( ISBLANK ( _chg ), "vs LY: n/a", IF ( _chg >= 0, "▲ ", "▼ " ) & FORMAT ( ABS ( _chg ), "0.0" ) & " pp vs last year" )

KPI Colour =                          -- use in conditional formatting ("Field value")
IF ( [Revenue YoY %] >= 0, "#2a78d6", "#eb6834" )

Selected Period Title =
VAR _min = MIN ( dim_date[full_date] )
VAR _max = MIN ( MAX ( dim_date[full_date] ), [Data End Date] )
RETURN "Revenue and profit, " & FORMAT ( _min, "MMM YYYY" ) & " - " & FORMAT ( _max, "MMM YYYY" )

Revenue (Crore) Title =
"Revenue ₹" & FORMAT ( [Total Revenue] / 10000000, "0.00" ) & " Cr"
```

## 6. Measure-to-visual map

| Report page | Visual | Measures / fields |
|---|---|---|
| 1 Executive Overview | KPI cards | `Total Revenue`, `Total Profit`, `Total Orders`, `Total Customers`, `Average Order Value`, `Profit Margin %`, `Revenue KPI Label` |
| | Revenue vs profit trend (line) | axis `dim_date[year_month]`; `Total Revenue`, `Total Profit` |
| | Sales by region | `dim_region[region]`; `Total Revenue` |
| 2 Product Analytics | Category / sub-category | matrix or treemap: `dim_product[category]`, `[subcategory]`; `Total Revenue`, `Profit Margin %` |
| | Top 10 / bottom 10 | `dim_product[product_name]` + Top-N filter on `Total Revenue` (top) or `Total Profit` (bottom) |
| | Discount analysis | axis `fact_sales[Discount Band]`; `Profit Margin %`, `Loss-Making Lines %` |
| 3 Customer Analytics | Segmentation | `rfm_customers[segment]` (sorted by `Segment Order`); `Customers in Segment`, `Segment Revenue Share %` |
| | New vs returning | axis `dim_date[year_month]`; `New Customers`, `Returning Customers` |
| | CLV, repeat rate | `Average CLV`, `Repeat Purchase Rate %`; top customers table with `Customer Lifetime Value` |
| 4 Regional Analytics | Map + table | `dim_region[state]`, `[city]`, `[Country]`; `Total Revenue`, `Profit Margin %`, `Region Margin vs Company (pp)` |
| | Regional growth | line: `dim_date[year]` × `dim_region[region]`; `Total Revenue`; table with `Revenue Growth L12M %` |
| 5 Time Intelligence | Monthly / quarterly | `dim_date[Year-Quarter]`, `dim_date[year_month]` |
| | YoY / MoM | `Revenue YoY %`, `Revenue MoM %` |
| | Running, rolling, seasonal | `Revenue YTD`, `Running Revenue (All Time)`, `Revenue Rolling 3M Avg`, `Revenue Rolling 6M Avg`, `Seasonality Index` by `Month Short` |
