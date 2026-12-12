"""Audit local Bronze and Gold financial coverage without modifying either."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
from datetime import date
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re

import psycopg2

from egx_scraper import BRONZE_CSV_PATH, COMPANIES, STATEMENTS

INCOME = "income-statement"
BALANCE = "balance-sheet"
CASH_FLOW = "cash-flow-statement"
DASHBOARD_INPUTS = {
    INCOME: {
        "revenue": ("revenue", "total revenue"),
        **{term: (term,) for term in (
            "net income", "cost of revenue", "gross profit", "operating expenses",
            "operating income", "interest expense",
        )},
    },
    BALANCE: {
        "debt components": (
            "short-term debt", "current portion of long-term debt", "current portion of leases",
            "long-term debt", "long-term leases",
        ),
        **{term: (term,) for term in (
            "total assets", "total liabilities", "shareholders' equity", "cash & equivalents",
            "cash & short-term investments", "total current assets", "total current liabilities",
            "receivables", "inventory", "accounts payable", "property, plant & equipment",
        )},
    },
    CASH_FLOW: {term: (term,) for term in (
        "operating cash flow", "capital expenditures", "depreciation & amortization",
    )},
}
MONTHS = {name: index for index, name in enumerate(
    ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1
)}
DATE_PATTERN = re.compile(r"([A-Za-z]{3})\s(\d{1,2}),\s(\d{4})")
QUARTER_ENDS = ((3, 31), (6, 30), (9, 30), (12, 31))


def read_bronze(path):
    entries = defaultdict(dict)
    rejected = Counter()
    with path.open(newline="", encoding="utf-8-sig") as source:
        for row in csv.DictReader(source):
            match = DATE_PATTERN.search(row["End Of Quarter"])
            if not match or match[1] not in MONTHS:
                rejected["unparsed date"] += 1
                continue
            try:
                quarter = date(int(match[3]), MONTHS[match[1]], int(match[2]))
            except ValueError:
                rejected["invalid date"] += 1
                continue
            if quarter.year < 2020 or quarter.month not in (3, 6, 9, 12):
                rejected["outside Gold date rules"] += 1
                continue
            key = row["Company"].strip(), quarter, row["Statement Type"].strip()
            term = row["Financial Term"].strip().lower()
            value = row["Amount"].strip().replace(",", "")
            try:
                amount = Decimal(value)
                status = "numeric" if amount.is_finite() and abs(amount) < 10**14 else "non-numeric"
            except InvalidOperation:
                status = "source blank or dash" if value in ("", "-", "–", "—") else "non-numeric"
            # Keep a numeric candidate if the snapshot has alternate date labels for the same key.
            if entries[key].get(term) != "numeric":
                entries[key][term] = status
    return entries, dict(rejected)


def read_gold():
    entries = defaultdict(set)
    with closing(psycopg2.connect(connect_timeout=5)) as connection:
        connection.set_session(readonly=True)
        with connection, connection.cursor() as cursor:
            cursor.execute("""
                SELECT "Company", "End Of Quarter", "Statement Type", lower(trim("Financial Term"))
                FROM gold."FactFinancials"
                WHERE "Amount" IS NOT NULL AND "End Of Quarter" IS NOT NULL
                  AND "Company" IS NOT NULL AND "Statement Type" IS NOT NULL
                  AND "Financial Term" IS NOT NULL
            """)
            for company, quarter, statement, term in cursor:
                entries[company, quarter, statement].add(term)
    return entries


def missing_reason(statuses, raw_statement):
    if "numeric" in statuses:
        return "numeric in Bronze, missing in Gold"
    if "non-numeric" in statuses:
        return "non-numeric in Bronze"
    if "source blank or dash" in statuses:
        return "source blank or dash"
    return "line absent from Bronze" if raw_statement else "statement absent from Bronze"


def audit(bronze, gold, rejected):
    if not gold:
        raise SystemExit("Gold has no usable financial records.")
    gold_periods = defaultdict(set)
    bronze_companies = {key[0] for key in bronze}
    for company, quarter, _ in gold:
        gold_periods[company].add(quarter)
    first = min(quarter for _, quarter, _ in gold)
    latest = max(quarter for _, quarter, _ in gold)
    calendar = [
        date(year, month, day)
        for year in range(first.year, latest.year + 1)
        for month, day in QUARTER_ENDS
        if first <= date(year, month, day) <= latest
    ]
    missing_quarters, gaps, numeric_losses = [], [], []
    missing_source_cells = []
    missing_source_counts = Counter()
    for key, raw in sorted(bronze.items()):
        company, quarter, statement = key
        context = {"ticker": company, "quarter": quarter, "statement": statement}
        stored = gold.get(key, set())
        absent = {term: status for term, status in raw.items() if term not in stored}
        missing = sorted(term for term, status in absent.items() if status == "numeric")
        if missing:
            numeric_losses.append({**context, "terms": missing})
        unavailable = {term: status for term, status in absent.items() if status != "numeric"}
        if unavailable:
            missing_source_cells.append({**context, "terms": unavailable})
            missing_source_counts.update(unavailable.values())

    for company, periods in sorted(gold_periods.items()):
        start, end = min(periods), max(periods)
        for quarter in calendar:
            if not start <= quarter <= end:
                continue
            if quarter not in periods:
                missing_quarters.append({"ticker": company, "quarter": quarter})
            for statement in STATEMENTS:
                inputs = DASHBOARD_INPUTS[statement]
                key = company, quarter, statement
                raw = bronze.get(key, {})
                stored = gold.get(key, set())
                context = {"ticker": company, "quarter": quarter, "statement": statement}
                if not stored:
                    gaps.append({**context, "type": "statement", "input": None,
                                 "reason": missing_reason(raw.values(), raw)})
                for label, terms in inputs.items():
                    if stored.isdisjoint(terms):
                        statuses = [raw[term] for term in terms if term in raw]
                        gaps.append({**context, "type": "dashboard input", "input": label,
                                     "reason": missing_reason(statuses, raw)})

    missing_tickers = sorted(set(COMPANIES) - gold_periods.keys())
    summary = {
        "first_quarter": first,
        "latest_quarter": latest,
        "gold_account_keys": sum(map(len, gold.values())),
        "configured_tickers": len(set(COMPANIES)),
        "gold_tickers": len(gold_periods),
        "configured_tickers_missing_from_gold": [
            {"ticker": ticker, "has_bronze_rows": ticker in bronze_companies} for ticker in missing_tickers
        ],
        "tickers_with_any_latest_quarter_data": sum(latest in periods for periods in gold_periods.values()),
        "tickers_missing_latest_quarter": sorted(company for company, periods in gold_periods.items() if latest not in periods),
        "missing_interior_company_quarters": len(missing_quarters),
        "missing_statements_by_reason": dict(Counter(gap["reason"] for gap in gaps if gap["type"] == "statement")),
        "missing_dashboard_inputs_by_reason": dict(Counter(gap["reason"] for gap in gaps if gap["type"] == "dashboard input")),
        "numeric_bronze_account_keys_missing_from_gold": sum(len(item["terms"]) for item in numeric_losses),
        "bronze_rows_excluded_by_date": rejected,
        "unavailable_source_account_keys_missing_from_gold": dict(missing_source_counts),
    }
    return {
        "summary": summary,
        "scope": (
            "Checks gaps inside each ticker’s observed Gold date span and compares the latest Gold quarter separately. "
            "All parseable numeric Bronze account keys passing the Gold date rules are checked independently. "
            "A missing dashboard input may be inapplicable to the issuer. Source reasons refer to the local Bronze snapshot."
        ),
        "ticker_coverage": [
            {"ticker": company, "first": min(periods), "last": max(periods), "quarters": len(periods)}
            for company, periods in sorted(gold_periods.items())
        ],
        "missing_company_quarters": missing_quarters,
        "statement_and_input_gaps": gaps,
        "numeric_bronze_keys_missing_from_gold": numeric_losses,
        "unavailable_source_cells_missing_from_gold": missing_source_cells,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bronze", type=Path, default=BRONZE_CSV_PATH)
    parser.add_argument("--summary", action="store_true", help="Emit only the coverage totals as JSON.")
    args = parser.parse_args()
    if not args.bronze.is_file():
        parser.error(f"Bronze file not found: {args.bronze}")
    bronze, rejected = read_bronze(args.bronze)
    report = audit(bronze, read_gold(), rejected)
    print(json.dumps(report["summary"] if args.summary else report, indent=2, default=str))


if __name__ == "__main__":
    main()
