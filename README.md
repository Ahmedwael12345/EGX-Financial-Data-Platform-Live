# EGX Financial Data Platform

[![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![PySpark](https://img.shields.io/badge/PySpark-3.5-E25A1C?style=for-the-badge&logo=apachespark&logoColor=white)](https://spark.apache.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Power BI](https://img.shields.io/badge/Power_BI-DAX-F2C811?style=for-the-badge&logo=powerbi&logoColor=black)](https://powerbi.microsoft.com/)
[![Architecture](https://img.shields.io/badge/Architecture-Medallion-00A86B?style=for-the-badge)](#-data-architecture)

> An enterprise-grade, end-to-end data pipeline processing Egyptian Exchange (EGX) non-bank financial datasets. Converts raw market filings into a Star Schema data warehouse and powers validated Power BI executive dashboards.

---

## 🎯 Executive Summary

Financial reporting across emerging markets like the EGX often suffers from disparate reporting formats, inconsistent time-series structures, and aggregation pitfalls. This platform automates the end-to-end flow of financial metrics—including **Total Assets**, **Total Liabilities**, **Shareholders' Equity**, and **Total Revenue**—from web extraction to interactive BI reporting.

### Key Engineering Highlights
* **Medallion Architecture:** Enforces strict physical and logical separation across Bronze (Raw), Silver (Cleansed/Conformed), and Gold (Analytical Serving) layers.
* **DAX & SQL Equivalence:** Resolves financial accounting nuances by reconciling point-in-time **Snapshot metrics** (Balance Sheet items via `LASTNONBLANK` logic) and cumulative **Flow metrics** (Income Statement items) directly in PostgreSQL and DAX.
* **Pre-Scaled Data Modeling:** Optimizes database storage and reporting performance by handling metric precision and unit scaling directly within backend transformations.

---

## 📊 Business Intelligence & Reporting

The platform culminates in a Power BI executive dashboard that translates the underlying Star Schema into actionable financial insights.

### Income Statement & Profitability
Tracks revenue growth, EBITDA, and profitability margins across the sector.
![Income Statement](assets/income-statement.png)

### Balance Sheet & Capital Structure
Visualizes asset composition, total liabilities, and debt-to-equity ratios.
![Balance Sheet](assets/balance-sheet.png)

### Liquidity & Working Capital
Monitors the Cash Conversion Cycle (CCC), current ratios, and net working capital components.
![Working Capital](assets/working-capital.png)
![Liquidity Ratios](assets/liquidity.png)

### Cash Flow & Margin Trends
Correlates net income with operating cash flow and historical margin trends.
![Cash Flow](assets/cash-flow.png)

### Company Performance Matrix
Provides cross-company comparisons utilizing DAX snapshot measures for accurate aggregate totals.
![Company Matrix](assets/company-matrix.png)

### Run the EGX website with Docker

Install Docker with Compose v2. Copy `.env.example` to `.env` and set `EGX_DB_PASSWORD` to a unique password. From the project directory, run:

```sh
docker compose up --build -d
```

Open http://127.0.0.1:8000 once `docker compose ps` shows the frontend running and the web service healthy. The Next.js and Tailwind frontend serves the six analytics pages, and Flask supplies the financial data from PostgreSQL. On a fresh deployment, the loader fetches quarterly financials from Stock Analysis and loads PostgreSQL before the website starts. The first run can take several minutes. Follow it with `docker compose logs -f loader`. PostgreSQL and the Bronze and Silver data persist in Docker volumes. Docker needs outbound access to load from Stock Analysis, and the Spark loader needs approximately 2 GB of available memory.

To bootstrap from an existing Bronze CSV, including on a host where Stock Analysis is unavailable, import it before starting the full stack:

```sh
docker compose build loader
docker compose run --rm -T loader --bronze-stdin < /path/to/egx_raw_latest.csv
docker compose up --build -d
```

To refresh financials later, run `docker compose run --rm loader --refresh`. If the first load failed, check its logs, then rerun `docker compose up -d` to retry. The Compose setup runs the loader directly. For a separate Airflow deployment, the DAG accepts `EGX_PROJECT_DIR` and `EGX_PROJECT_PYTHON` if the project checkout and Python environment are outside the default paths.

The web port binds to localhost by default. Change `EGX_PORT` to avoid a port conflict or configure your server's HTTPS reverse proxy for remote access.

### Deploy the dashboard with Vercel, Supabase, and GitHub Actions

This deployment keeps the local Docker database local. A first GitHub Actions run scrapes the configured public sources and creates the Gold tables in a fresh Supabase PostgreSQL database. Later runs scrape again and incrementally upsert the results. The action also publishes a coverage audit as a workflow artifact.

1. Create a Supabase project. In its Connect dialog, copy the **session pooler** host and username, and note the database password. In the GitHub repository settings, add these Actions secrets:
   - `SUPABASE_SESSION_POOLER_HOST`
   - `SUPABASE_SESSION_POOLER_USER`
   - `SUPABASE_DATABASE_PASSWORD`
2. Push this repository to its GitHub default branch. Under **Actions**, run **Refresh EGX financial data** once with **Run workflow**. The same workflow then runs quarterly. Check the run summary and download the detailed coverage audit artifact.
3. In Vercel, import the repository twice:
   - **Dashboard project:** set Root Directory to `frontend` and add `ANALYTICS_API_URL` with the Flask API project's production URL.
   - **Flask API project:** set Root Directory to the repository root. Add `PGHOST` and `PGUSER` from Supabase's **transaction pooler** connection details, `PGPORT=6543`, `PGDATABASE=postgres`, `PGPASSWORD` with the database password, and `PGSSLMODE=require`.
4. Deploy the Flask API project first, copy its deployment URL into `ANALYTICS_API_URL` in the dashboard project's Production environment, then redeploy the dashboard project.

The API uses Supabase's transaction pooler for short-lived Vercel functions; the scraper loader uses the session pooler for its JDBC writes. The API sets each query's timeout within the transaction so it works with the transaction pooler. Never commit the database password. Supabase Free currently has a 500 MB database limit and can pause after a week of low activity. Vercel Hobby is for personal, noncommercial use.

### Fill gaps from verified public filings

Silver checks the saved scraper data for gaps and fetches public filings listed in `src/official_sources.json` when a mapped value is missing. Each mapping identifies the issuer, source URL and checksum, table, unit, and exact reporting quarter. It skips changed documents and unverified values. After each successful Docker load, the loader writes a fresh coverage report to `/app/data/coverage-audit.json` in the pipeline volume. The dashboard also lists unavailable chart values and keeps missing quarters visible.

Add another reviewed document mapping for automatic retrieval, or add a verified value to `src/filing_fallback.csv` in source millions with its public filing URL. Use standalone quarter values on an accounting basis consistent with the primary data. The raw Bronze snapshot remains available for coverage audits.

The fallback runs during normal loads. To apply newly added filing values to an existing snapshot without scraping again:

```sh
docker compose build loader
docker compose run --rm -T --no-deps loader --apply-fallback
```

### Audit financial data coverage

Build the loader image, then run this read-only Bronze and PostgreSQL audit:

```sh
docker compose build loader
docker compose run --rm -T --no-deps --entrypoint python loader src/audit_coverage.py > coverage-audit.json
```

Add `--summary` for totals only. The full report lists missing tickers, quarters, statements, dashboard inputs, and Bronze account values absent from PostgreSQL.

### Run the Flask website directly in Python

With PostgreSQL running and `gold."FactFinancials"` populated, run these commands from the project directory.

```sh
python3 -m pip install -r requirements-web.txt
python3 app.py
```

Open http://127.0.0.1:8000 and choose an EGX ticker and a date range. The page shows revenue and net income for available quarter ends within the range, including both selected dates. It connects to `egx_financial_db` on `localhost:5432` by default and accepts standard PostgreSQL connection variables such as `PGHOST`, `PGDATABASE`, `PGUSER`, and `PGPASSWORD`.

---

## 🏗️ Data Architecture

```mermaid
flowchart LR
    subgraph Extraction
        A[EGX Market Filings] -->|egx_scraper.py| B[(Bronze Layer / Raw Data)]
    end

    subgraph Transformation
        B -->|silver_transform.py| C[(Silver Layer / Cleansed)]
        C -->|gold_transform.py| D[(Gold Layer / PostgreSQL DW)]
    end

    subgraph Analytics
        D -->|Optimized Queries| E[Power BI Engine]
        E -->|DAX Snapshot/Flow Logic| F[Executive Dashboard]
    end
