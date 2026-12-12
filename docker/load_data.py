import argparse
from contextlib import closing
import csv
import fcntl
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import NamedTemporaryFile

import psycopg2

DATA_DIR = Path(__file__).resolve().parent / "data"
BRONZE_CSV = DATA_DIR / "bronze" / "egx_raw_latest.csv"
BRONZE_COLUMNS = {
    "Financial Term", "End Of Quarter", "Amount", "Company",
    "Statement Type", "Extracted_At_UTC", "Run_ID",
}


def has_financials():
    with closing(psycopg2.connect(connect_timeout=5)) as connection:
        connection.set_session(readonly=True)
        with connection, connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM information_schema.columns
                    WHERE table_schema = 'gold' AND table_name = 'FactFinancials'
                      AND column_name = 'Amount' AND numeric_precision = 24
                      AND numeric_scale = 4
                )
                """
            )
            if cursor.fetchone()[0]:
                cursor.execute('SELECT EXISTS (SELECT 1 FROM gold."FactFinancials")')
                return cursor.fetchone()[0]
    return False


def import_bronze():
    BRONZE_CSV.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=BRONZE_CSV.parent, delete=False) as snapshot:
        temporary_path = Path(snapshot.name)
        try:
            shutil.copyfileobj(sys.stdin.buffer, snapshot)
            snapshot.flush()
            with temporary_path.open(encoding="utf-8-sig", newline="") as source:
                rows = csv.reader(source)
                if not BRONZE_COLUMNS.issubset(next(rows, ())) or not next(rows, None):
                    raise SystemExit("Provide a nonempty CSV produced by the EGX Bronze scraper.")
            temporary_path.replace(BRONZE_CSV)
        finally:
            temporary_path.unlink(missing_ok=True)


def run_stage(script):
    subprocess.run([sys.executable, str(Path("src") / script)], check=True)


def write_coverage_report():
    with NamedTemporaryFile(dir=DATA_DIR, mode="w", delete=False) as output:
        temporary_path = Path(output.name)
        try:
            subprocess.run(
                [sys.executable, "src/audit_coverage.py"],
                stdout=output,
                check=True,
            )
            output.flush()
            temporary_path.chmod(0o644)
            temporary_path.replace(DATA_DIR / "coverage-audit.json")
        finally:
            temporary_path.unlink(missing_ok=True)



def main():
    parser = argparse.ArgumentParser(description="Load EGX quarterly financials into PostgreSQL.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--if-empty", action="store_true", help="Reuse persisted data on startup.")
    mode.add_argument("--apply-fallback", action="store_true", help="Reprocess saved Bronze with verified filing values.")
    mode.add_argument("--refresh", action="store_true", help="Fetch and load the latest source data.")
    mode.add_argument("--bronze-stdin", action="store_true", help="Import a Bronze CSV from stdin.")
    options = parser.parse_args()

    with (DATA_DIR / ".load.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if options.if_empty and has_financials():
            print("PostgreSQL already contains EGX financials.")
            return

        if options.apply_fallback and not BRONZE_CSV.exists():
            raise SystemExit("Load a Bronze snapshot before applying filing fallback values.")
        if options.bronze_stdin:
            import_bronze()
        elif options.refresh or not BRONZE_CSV.exists():
            run_stage("egx_scraper.py")

        run_stage("silver_transform.py")
        run_stage("gold_transform.py")
        if not has_financials():
            raise SystemExit("The load finished without any EGX financials.")
        write_coverage_report()


if __name__ == "__main__":
    main()
