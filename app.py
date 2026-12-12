from contextlib import closing
from datetime import date
from decimal import Decimal
import os

from flask import Flask, abort, render_template, request
import psycopg2
from psycopg2.extras import NamedTupleCursor

app = Flask(__name__)

PAGES = {
    "overview": ("/", "Overview"),
    "profit_loss": ("/profit-loss", "Profit & Loss"),
    "balance_sheet": ("/balance-sheet", "Balance Sheet"),
    "liquidity": ("/liquidity-and-leverage", "Liquidity and Leverage"),
    "working_capital": ("/working-capital", "Working Capital"),
    "compare": ("/compare-companies", "Compare Companies"),
}
PAGE_METRICS = {
    "overview": ("revenue", "net_income", "net_margin", "revenue_yoy", "revenue_qoq",
                 "operating_cash_flow", "free_cash_flow", "roe", "roa"),
    "profit_loss": ("revenue", "gross_profit", "ebit", "ebitda", "net_income",
                    "opex", "net_margin", "revenue_yoy", "revenue_qoq"),
    "balance_sheet": ("assets", "liabilities", "equity", "cash", "debt"),
    "liquidity": ("current_ratio", "quick_ratio", "cash_ratio", "debt_to_equity",
                  "debt_to_assets", "interest_coverage", "working_capital"),
    "working_capital": ("working_capital", "operating_working_capital", "dso", "dio", "dpo", "ccc"),
}

TICKERS_SQL = """
    SELECT DISTINCT "Company"
    FROM gold."FactFinancials"
    WHERE "Company" IS NOT NULL AND "Company" <> ''
    ORDER BY "Company"
"""

QUARTERS_SQL = """
    WITH accounts AS (
        SELECT "Company" AS company, "End Of Quarter" AS quarter, "Statement Type" AS statement,
               lower("Financial Term") AS term, "Amount" AS amount
        FROM gold."FactFinancials"
        WHERE "Company" = ANY(%s)
    ), financials AS (
        SELECT company, quarter,
               date_trunc('quarter', quarter::timestamp) AS period,
               coalesce(
                   max(amount) FILTER (WHERE statement = 'income-statement' AND term = 'revenue'),
                   max(amount) FILTER (WHERE statement = 'income-statement' AND term = 'total revenue')
               ) AS revenue,
               max(amount) FILTER (WHERE statement = 'income-statement' AND term = 'net income') AS net_income,
               max(amount) FILTER (WHERE statement = 'income-statement' AND term = 'gross profit') AS gross_profit,
               max(amount) FILTER (WHERE statement = 'income-statement' AND term = 'operating expenses') AS opex,
               max(amount) FILTER (WHERE statement = 'income-statement' AND term = 'operating income') AS ebit,
               max(amount) FILTER (WHERE statement = 'income-statement' AND term = 'ebitda') AS reported_ebitda,
               max(amount) FILTER (WHERE statement = 'cash-flow-statement' AND term = 'depreciation & amortization') AS depreciation,
               max(amount) FILTER (WHERE statement = 'cash-flow-statement' AND term = 'operating cash flow') AS operating_cash_flow,
               max(amount) FILTER (WHERE statement = 'cash-flow-statement' AND term = 'capital expenditures') AS capex,
               max(amount) FILTER (WHERE statement = 'balance-sheet' AND term = 'total assets') AS assets,
               max(amount) FILTER (WHERE statement = 'balance-sheet' AND term = 'property, plant & equipment') AS ppe,
               max(amount) FILTER (WHERE statement = 'balance-sheet' AND term = 'cash & equivalents') AS cash,
               sum(amount) FILTER (WHERE statement = 'balance-sheet' AND term IN (
                   'short-term debt', 'current portion of long-term debt', 'current portion of leases',
                   'long-term debt', 'long-term leases'
               )) AS debt,
               max(amount) FILTER (WHERE statement = 'balance-sheet' AND term = 'total liabilities') AS liabilities,
               max(amount) FILTER (WHERE statement = 'balance-sheet' AND term = 'shareholders'' equity') AS equity,
               max(amount) FILTER (WHERE statement = 'balance-sheet' AND term = 'total current assets') AS current_assets,
               max(amount) FILTER (WHERE statement = 'balance-sheet' AND term = 'total current liabilities') AS current_liabilities,
               max(amount) FILTER (WHERE statement = 'balance-sheet' AND term = 'cash & short-term investments') AS liquid_cash,
               max(amount) FILTER (WHERE statement = 'balance-sheet' AND term = 'receivables') AS receivables,
               max(amount) FILTER (WHERE statement = 'balance-sheet' AND term = 'inventory') AS inventory,
               max(amount) FILTER (WHERE statement = 'balance-sheet' AND term = 'accounts payable') AS payables,
               max(amount) FILTER (WHERE statement = 'income-statement' AND term = 'cost of revenue') AS cogs,
               max(amount) FILTER (WHERE statement = 'income-statement' AND term = 'interest expense') AS interest_expense
        FROM accounts
        GROUP BY company, quarter
    ), metrics AS (
    SELECT current.company, current.quarter, current.revenue, current.net_income,
           current.net_income / nullif(current.revenue, 0) AS net_margin,
           (current.revenue - prior_year.revenue) / nullif(prior_year.revenue, 0) AS revenue_yoy,
           (current.revenue - prior_quarter.revenue) / nullif(prior_quarter.revenue, 0) AS revenue_qoq,
           current.gross_profit, current.opex, current.ebit,
           coalesce(current.reported_ebitda, current.ebit + current.depreciation) AS ebitda,
           current.operating_cash_flow,
           current.operating_cash_flow - abs(current.capex) AS free_cash_flow,
           current.assets, current.liabilities, current.equity, current.cash, current.debt, current.ppe,
           current.net_income / nullif((current.equity + prior_quarter.equity) / 2, 0) AS roe,
           current.net_income / nullif((current.assets + prior_quarter.assets) / 2, 0) AS roa,
           current.current_assets, current.current_liabilities,
           current.receivables, current.inventory, current.payables,
           current.current_assets - current.current_liabilities AS working_capital,
           current.receivables + current.inventory - current.payables AS operating_working_capital,
           current.current_assets / nullif(current.current_liabilities, 0) AS current_ratio,
           (current.liquid_cash + current.receivables) / nullif(current.current_liabilities, 0) AS quick_ratio,
           current.liquid_cash / nullif(current.current_liabilities, 0) AS cash_ratio,
           current.debt / nullif(current.equity, 0) AS debt_to_equity,
           current.debt / nullif(current.assets, 0) AS debt_to_assets,
           current.ebit / nullif(abs(current.interest_expense), 0) AS interest_coverage,
           current.cogs
    FROM financials AS current
    LEFT JOIN financials AS prior_year ON prior_year.company = current.company AND prior_year.period = current.period - interval '1 year'
    LEFT JOIN financials AS prior_quarter ON prior_quarter.company = current.company AND prior_quarter.period = current.period - interval '3 months'
    WHERE current.quarter BETWEEN %s AND %s
    )
    SELECT *
    FROM metrics
    ORDER BY quarter, company
"""


def pad_reporting_quarters(rows, expected_quarters):
    """Represent absent periods as missing on the chart timeline."""
    if not rows:
        return []
    actual = {row.quarter: row for row in rows}
    empty = rows[0]._make([None] * len(rows[0]))
    return [
        actual.get(quarter) or empty._replace(quarter=quarter, company=rows[0].company)
        for quarter in sorted(actual.keys() | set(expected_quarters))
    ]


@app.template_filter()
def compact_amount(value):
    for divisor, suffix in ((10**12, "T"), (10**9, "B"), (10**6, "M"), (1000, "K")):
        if abs(value) >= divisor:
            return f"{value / divisor:,.2f}{suffix}"
    return f"{value:,.2f}"


def working_capital_for_period(rows):
    snapshot = rows[-1]
    result = snapshot._asdict()
    period_days = Decimal("91.25") * len(rows)
    revenue = [row.revenue for row in rows]
    cogs = [row.cogs for row in rows]
    sales = sum(revenue) if None not in revenue else None
    cost = sum(abs(value) for value in cogs) if None not in cogs else None
    for metric, balance, flow in (
        ("dso", snapshot.receivables, sales),
        ("dio", snapshot.inventory, cost),
        ("dpo", snapshot.payables, cost),
    ):
        result[metric] = balance / flow * period_days if balance is not None and flow else None
    dso, dio, dpo = (result[key] for key in ("dso", "dio", "dpo"))
    result["ccc"] = dso + dio - dpo if None not in (dso, dio, dpo) else None
    return result


def annual_charts_for_page(quarters, page):
    if page == "liquidity":
        specs = [
            ("Liquidity ratios", "Multiples", [("Current", "current_ratio"), ("Quick", "quick_ratio"), ("Cash", "cash_ratio")]),
            ("Leverage ratios", "Multiples", [("Debt to equity", "debt_to_equity"), ("Debt to assets", "debt_to_assets")]),
            ("Interest coverage", "Multiples", [("Interest coverage", "interest_coverage")]),
            ("Working capital and current balances", "Base units", [
                ("Working capital", "working_capital"), ("Current assets", "current_assets"),
                ("Current liabilities", "current_liabilities")
            ]),
        ]
        return [
            (title, unit, series, [
                (row.quarter.strftime("%b %Y"), {key: getattr(row, key) for _, key in series})
                for row in quarters
            ])
            for title, unit, series in specs
        ]

    by_year = {}
    for row in quarters:
        by_year.setdefault(row.quarter.year, []).append(row)

    if page == "working_capital":
        periods = [
            (str(year) if len(rows) == 4 else f"{year} ({len(rows)}Q)", working_capital_for_period(rows))
            for year, rows in by_year.items()
        ]
        return [
            ("Receivables, inventory and payables", "Base units at period end", [
                ("Receivables", "receivables"), ("Inventory", "inventory"), ("Payables", "payables")
            ], periods),
            ("Cash conversion cycle", "Days", [
                ("DSO", "dso"), ("DIO", "dio"), ("DPO (COGS proxy)", "dpo"), ("CCC", "ccc")
            ], periods),
        ]

    annual = []
    for year, rows in by_year.items():
        totals = {}
        for metric in ("revenue", "net_income", "ebitda", "operating_cash_flow", "gross_profit", "opex", "ebit"):
            values = [getattr(row, metric) for row in rows]
            totals[metric] = sum(values) if None not in values else None
        revenue = totals["revenue"]
        for metric in ("gross_profit", "opex", "ebitda", "net_income"):
            value = totals[metric]
            totals[f"{metric}_margin"] = 100 * value / revenue if revenue and value is not None else None
        snapshot = rows[-1]
        for metric in ("assets", "liabilities", "equity", "cash", "debt", "receivables", "inventory", "ppe"):
            totals[metric] = getattr(snapshot, metric)
        label = str(year) if len(rows) == 4 else f"{year} ({len(rows)}Q)"
        annual.append((label, totals))

    overview = [
        ("Revenue, net income and EBITDA", "Base units", [
            ("Revenue", "revenue"), ("Net income", "net_income"), ("EBITDA", "ebitda")
        ], annual),
        ("Operating expenses and profitability margins", "% of revenue", [
            ("Operating expenses", "opex_margin"), ("Gross profit", "gross_profit_margin"),
            ("EBITDA", "ebitda_margin"), ("Net income", "net_income_margin")
        ], annual),
        ("Assets, liabilities and equity", "Base units at the latest selected quarter in each year", [
            ("Assets", "assets"), ("Liabilities", "liabilities"), ("Equity", "equity")
        ], annual),
        ("Net income and operating cash flow", "Base units", [
            ("Net income", "net_income"), ("Operating cash flow", "operating_cash_flow")
        ], annual),
    ]

    if page == "profit_loss":
        return [
            ("Annual income statement", "Base units", [
                ("Revenue", "revenue"), ("Gross profit", "gross_profit"),
                ("Operating income", "ebit"), ("EBITDA", "ebitda"), ("Net income", "net_income")
            ], annual),
            overview[1],
            ("Revenue and net income by year", "Base units", [
                ("Revenue", "revenue"), ("Net income", "net_income")
            ], annual),
        ]
    if page == "balance_sheet":
        return [
            overview[2],
            ("Asset composition", "Selected balance-sheet accounts in base units", [
                ("Receivables", "receivables"), ("Inventory", "inventory"),
                ("Property, plant and equipment", "ppe"), ("Cash", "cash")
            ], annual),
            ("Cash and debt", "Base units at the latest selected quarter in each year", [
                ("Cash and equivalents", "cash"), ("Debt and leases", "debt")
            ], annual),
        ]
    return overview


def chart_geometry(series, periods):
    values = [row[key] for _, row in periods for _, key in series if row[key] is not None]
    low, high = min([0, *values]), max([0, *values])
    scale = high - low or 1
    groups = [
        (label, [
            (row[key], 100 * (high - max(row[key], 0)) / scale, 100 * abs(row[key]) / scale)
            if row[key] is not None else None
            for _, key in series
        ])
        for label, row in periods
    ]
    return 100 * high / scale, groups


def connect_to_database():
    connection = psycopg2.connect(
        host=os.getenv("PGHOST", "localhost"),
        port=os.getenv("PGPORT", "5432"),
        dbname=os.getenv("PGDATABASE", "egx_financial_db"),
        connect_timeout=3,
        sslmode=os.getenv("PGSSLMODE", "prefer"),
    )
    connection.set_session(readonly=True)
    return connection


@app.get("/healthz")
def health():
    try:
        with closing(connect_to_database()) as connection, connection.cursor() as cursor:
            cursor.execute("SET LOCAL statement_timeout = 3000")
            cursor.execute('SELECT 1 FROM gold."FactFinancials" LIMIT 1')
            if cursor.fetchone():
                return {"status": "ready"}
    except psycopg2.Error:
        pass
    return {"status": "unavailable"}, 503


@app.get("/", defaults={"page": "overview"})
@app.get("/profit-loss", defaults={"page": "profit_loss"})
@app.get("/balance-sheet", defaults={"page": "balance_sheet"})
@app.get("/liquidity-and-leverage", defaults={"page": "liquidity"})
@app.get("/working-capital", defaults={"page": "working_capital"})
@app.get("/compare-companies", defaults={"page": "compare"})
@app.get("/api/analytics")
def index(page=None):
    api = page is None
    if api:
        page = request.args.get("page", "overview")
        if page not in PAGES:
            abort(404)
    ticker = request.args.get("ticker", "").strip().upper()
    symbols = list(dict.fromkeys(symbol.strip() for symbol in ticker.split(",") if symbol.strip()))
    if page != "compare":
        symbols = [ticker]
    peers = []
    available_years = []
    calendar = []
    expected_quarters = []
    peer_quarter = None
    missing_peers = []
    start = request.args.get("start", "")
    end = request.args.get("end", "")
    submitted = any(field in request.args for field in ("ticker", "start", "end"))
    tickers = []
    quarters = []
    error = ""
    status = 200

    try:
        with closing(connect_to_database()) as connection:
            with connection, connection.cursor(cursor_factory=NamedTupleCursor) as cursor:
                cursor.execute("SET LOCAL statement_timeout = 3000")
                cursor.execute(TICKERS_SQL)
                tickers = [row[0] for row in cursor]
                if api:
                    cursor.execute('SELECT min("End of Quarter"), max("End of Quarter") FROM gold."DimDate"')
                    first_quarter, last_quarter = cursor.fetchone()
                    if first_quarter and last_quarter:
                        available_years = list(range(first_quarter.year, last_quarter.year + 1))
                        calendar = [
                            day for year in available_years
                            for month, end_day in ((3, 31), (6, 30), (9, 30), (12, 31))
                            if first_quarter <= (day := date(year, month, end_day)) <= last_quarter
                        ]

                if not submitted and tickers:
                    symbols = [symbol for symbol in ("ETEL", "SWDY") if symbol in tickers]
                    symbols = (symbols or tickers[:1]) if page == "compare" else (symbols or tickers)[:1]
                    cursor.execute(
                        'SELECT max("End Of Quarter") FROM gold."FactFinancials" WHERE "Company" = %s',
                        (symbols[0],),
                    )
                    latest_date = cursor.fetchone()[0]
                    if latest_date:
                        ticker = ", ".join(symbols)
                        start = date(max(1, latest_date.year - 3), 1, 1).isoformat()
                        end = latest_date.isoformat()
                        submitted = True

                if submitted:
                    if not symbols or any(symbol not in tickers for symbol in symbols):
                        error = "Enter valid tickers from the EGX dataset." if page == "compare" else "Enter a ticker from the EGX dataset."
                    else:
                        try:
                            start_date = date.fromisoformat(start)
                            end_date = date.fromisoformat(end)
                        except ValueError:
                            error = "Enter a valid start date and end date."
                        else:
                            if start_date > end_date:
                                error = "The end date must be on or after the start date."
                            else:
                                cursor.execute(QUARTERS_SQL, (symbols, start_date, end_date))
                                results = cursor.fetchall()
                                if page == "compare" and results:
                                    reports_by_quarter = {}
                                    for row in results:
                                        reports_by_quarter.setdefault(row.quarter, {})[row.company] = row
                                    peer_quarter = max(
                                        reports_by_quarter, key=lambda quarter: (len(reports_by_quarter[quarter]), quarter)
                                    )
                                    peers = list(reports_by_quarter[peer_quarter].values())
                                    reported = {row.company for row in peers}
                                    missing_peers = [symbol for symbol in symbols if symbol not in reported]
                                else:
                                    quarters = results
                                    expected_quarters = [quarter for quarter in calendar if start_date <= quarter <= end_date]
                    if error:
                        status = 400
    except psycopg2.Error:
        app.logger.exception("Could not read EGX financial data")
        error = "The financial database is unavailable. Try again when PostgreSQL is running."
        status = 503

    amounts = [amount for row in quarters for amount in (row.revenue, row.net_income)
               if amount is not None]
    low, high = min([0, *amounts]), max([0, *amounts])
    scale = high - low or 1
    baseline = 100 * high / scale
    chart = [
        (
            row.quarter,
            [
                None if amount is None else (
                    100 * (high - max(amount, 0)) / scale,
                    100 * abs(amount) / scale,
                )
                for amount in (row.revenue, row.net_income)
            ],
        )
        for row in quarters
    ]
    timeline = pad_reporting_quarters(quarters, expected_quarters) if api else quarters
    annual_charts = [
        (title, unit, series, *chart_geometry(series, periods))
        for title, unit, series, periods in annual_charts_for_page(timeline, page)
    ] if timeline else []
    scatter = []
    if peers:
        points = [row for row in peers if row.debt_to_equity is not None and row.roe is not None]
        if points:
            left = min(0, *(row.debt_to_equity for row in points))
            right = max(0, *(row.debt_to_equity for row in points))
            bottom = min(0, *(row.roe for row in points))
            top = max(0, *(row.roe for row in points))
            scatter = [
                (row.company, 5 + 90 * (row.debt_to_equity - left) / (right - left or 1),
                 95 - 90 * (row.roe - bottom) / (top - bottom or 1), row.debt_to_equity, row.roe)
                for row in points
            ]
        peer_series = [("Quarterly ROE", "roe")]
        peer_periods = [(row.company, {"roe": row.roe * 100 if row.roe is not None else None}) for row in peers]
        annual_charts.append(("Return on equity by company", "%", peer_series, *chart_geometry(peer_series, peer_periods)))

    latest_metrics = {}
    cycle_period = None
    if quarters:
        latest_metrics = quarters[-1]._asdict()
        if page == "working_capital":
            if api:
                year = quarters[-1].quarter.year
                cycle_rows = [row for row in timeline if row.quarter.year == year and row.quarter <= quarters[-1].quarter]
                latest_metrics = working_capital_for_period(cycle_rows)
                cycle_period = f"{year} ({len(cycle_rows)} selected quarters)"
            else:
                latest_metrics = working_capital_for_period(quarters)

    if api:
        return {
            "page": page, "pages": PAGES, "ticker": ticker, "tickers": tickers, "availableYears": available_years,
            "start": start, "end": end, "error": error, "primaryTicker": symbols[0] if symbols else "",
            "metrics": PAGE_METRICS.get(page, ()), "latest": latest_metrics, "cyclePeriod": cycle_period,
            "quarters": [row._asdict() for row in quarters],
            "timeline": [row._asdict() for row in timeline],
            "missingQuarters": sorted(set(expected_quarters) - {row.quarter for row in quarters}),
            "peers": [row._asdict() for row in peers], "peerQuarter": peer_quarter,
            "missingPeers": missing_peers,
            "charts": [
                {
                    "title": title, "unit": unit, "series": series,
                    "rows": [
                        {"period": label, **{key: bar[0] for (_, key), bar in zip(series, bars) if bar is not None}}
                        for label, bars in groups
                    ],
                }
                for title, unit, series, _, groups in annual_charts
            ],
        }, status

    return render_template(
        "index.html",
        ticker=ticker, start=start, end=end, tickers=tickers, quarters=quarters,
        submitted=submitted, error=error, chart=chart, baseline=baseline, annual_charts=annual_charts,
        page=page, pages=PAGES, page_metrics=PAGE_METRICS.get(page, ()),
        peers=peers, peer_quarter=peer_quarter, missing_peers=missing_peers, scatter=scatter,
        primary_ticker=symbols[0] if symbols else "",
        snapshot_charts=page in ("overview", "profit_loss", "balance_sheet", "working_capital"),
        latest_metrics=latest_metrics,
    ), status


if __name__ == "__main__":
    app.run(port=8000)
