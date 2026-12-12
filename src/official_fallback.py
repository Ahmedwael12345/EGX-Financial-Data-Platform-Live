"""Fetch verified official disclosures for gaps in the saved primary data."""
from datetime import date
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from urllib.request import urlopen

import fitz

from audit_coverage import read_bronze

SOURCE_CONFIG = Path(__file__).with_name("official_sources.json")
OFFICIAL_HOSTS = {"ir.te.eg", "www.rns-pdf.londonstockexchange.com"}
MAX_PDF_BYTES = 12 * 1024 * 1024
NUMBER = r"\(?-?\d[\d,]*(?:\.\d+)?%?\)?"


def fetch_pdf(source):
    url = source["url"]
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc not in OFFICIAL_HOSTS:
        raise ValueError("Source URL must identify an approved official HTTPS host")
    with urlopen(url, timeout=12) as response:
        if response.geturl() != url:
            raise ValueError("Unexpected redirect from the official filing URL")
        payload = response.read(MAX_PDF_BYTES + 1)
    if len(payload) > MAX_PDF_BYTES or not payload.startswith(b"%PDF-"):
        raise ValueError("Unexpected filing format or size")
    if hashlib.sha256(payload).hexdigest() != source["sha256"]:
        raise ValueError("The filing changed since its layout was verified")
    return payload


def read_table(source, payload):
    with fitz.open(stream=payload, filetype="pdf") as document:
        page = document[source["page"] - 1].get_text(sort=True)
    if source["issuer"].casefold() not in page.casefold():
        raise ValueError("Issuer label not found on the configured page")
    _, found, table = page.partition(source["table"])
    if not found:
        raise ValueError("Configured table title not found")
    header, *rows = [line.strip() for line in table.splitlines() if line.strip()]
    if " ".join(header.replace("∆", "Δ").split()) != source["header"]:
        raise ValueError("Period or unit header differs from the verified layout")
    if not source["header"].startswith("EGP mn "):
        raise ValueError("The official table must use EGP millions")
    return rows


def read_amount(rows, line, column, column_count):
    matches = []
    suffix = re.compile(rf"\s+{re.escape(line)}$")
    for item in rows:
        before, count = suffix.subn("", item)
        if count:
            values = before.split()
            if len(values) == column_count and all(re.fullmatch(NUMBER, value) for value in values):
                matches.append(values[column])
    if len(matches) != 1 or "%" in matches[0]:
        raise ValueError(f"Expected one numeric row for {line}")
    value = matches[0].replace(",", "")
    if value.startswith("(") and value.endswith(")"):
        value = "-" + value[1:-1]
    return Decimal(value)


def official_rows(bronze_path):
    primary, _ = read_bronze(Path(bronze_path))
    configured = json.loads(SOURCE_CONFIG.read_text(encoding="utf-8"))
    metrics = []
    for source in configured:
        pending = []
        for target in source["targets"]:
            quarter = date.fromisoformat(target["quarter"])
            statement = target["statement"]
            source_periods = re.findall(r"(?:H[12]|Q[1-4]) \d{2}|Δ %(?: YoY| QoQ)?", source["header"])
            quarter_label = f"Q{(quarter.month + 2) // 3} {quarter.year % 100:02d}"
            if (quarter.month, quarter.day) not in {(3, 31), (6, 30), (9, 30), (12, 31)} or (
                len(source_periods) != source["column_count"]
                or not 0 <= target["column"] < len(source_periods)
                or source_periods[target["column"]] != quarter_label
            ):
                print(f"Official fallback skipped {source['ticker']} {quarter}: unverified quarter column")
                continue
            saved = primary.get((source["ticker"], quarter, statement), {})
            for line, label in target["lines"].items():
                aliases = ("revenue", "total revenue") if line.lower() == "revenue" else (line.lower(),)
                if any(saved.get(alias) == "numeric" for alias in aliases):
                    continue
                pending.append((quarter, statement, line, label, target["column"]))
        if not pending:
            continue
        try:
            table = read_table(source, fetch_pdf(source))
        except (OSError, ValueError, IndexError, RuntimeError) as error:
            print(f"Official fallback unresolved for {source['ticker']} ({len(pending)} inputs): {error}")
            continue
        for quarter, statement, line, label, column in pending:
            try:
                amount = read_amount(table, label, column, source["column_count"])
            except (ValueError, IndexError) as error:
                print(f"Official fallback unresolved for {source['ticker']} {quarter} {line}: {error}")
                continue
            metrics.append((
                source["ticker"], quarter.strftime("%b %d, %Y"), statement, line, str(amount),
                f"{source['url']}#page={source['page']}",
            ))
            print(f"Official fallback verified {source['ticker']} {quarter} {line}: {amount} EGP million")
    return metrics
