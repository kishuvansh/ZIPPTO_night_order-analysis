"""Raw ingestion script for the Zippto Night Owl v1.1 dataset into DuckDB.

Strictly ELT bronze-layer load:
- Reads original files from zippto_dataset/ in read-only mode.
- Preserves raw values losslessly (all CSV columns loaded as VARCHAR with empty
  fields as NULL; cost_sheet.json loaded as-is via read_json_auto).
- Performs zero cleaning, deduplication, standardization, or transformation.
- Records SHA-256 checksums, expected-vs-loaded row/column counts, raw-value
  preservation checks, and ingestion metadata in both DuckDB (meta.ingestion_log)
  and logs/ingestion_log.json.
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import duckdb

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "zippto_dataset"
DB_PATH = PROJECT_ROOT / "data" / "zippto.duckdb"
LOG_PATH = PROJECT_ROOT / "logs" / "ingestion_log.json"

# Baseline counts verified during the read-only data audit (Phase 1)
EXPECTED_CSV_TABLES: list[dict] = [
    {"table": "orders", "file": "orders.csv", "rows": 340_249, "cols": 15},
    {"table": "customers", "file": "customers.csv", "rows": 42_000, "cols": 3},
    {"table": "experiment_assignment", "file": "experiment_assignment.csv", "rows": 42_000, "cols": 3},
    {"table": "riders", "file": "riders.csv", "rows": 240, "cols": 2},
    {"table": "stores", "file": "stores.csv", "rows": 28, "cols": 3},
    {"table": "cost_rider_by_hour", "file": "cost_rider_by_hour.csv", "rows": 24, "cols": 2},
]

EXPECTED_JSON_TABLE = {"table": "cost_sheet", "file": "cost_sheet.json", "rows": 1, "cols": 4}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    run_started_utc = datetime.now(timezone.utc)
    if not RAW_DIR.exists():
        print(f"ERROR: Raw dataset directory not found: {RAW_DIR}", file=sys.stderr)
        return 1

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

    # Record pre-ingestion SHA-256 checksums for all source files
    source_files = [RAW_DIR / item["file"] for item in EXPECTED_CSV_TABLES] + [
        RAW_DIR / EXPECTED_JSON_TABLE["file"]
    ]
    pre_hashes = {p.name: sha256_file(p) for p in source_files}

    con = duckdb.connect(str(DB_PATH))
    con.execute("CREATE SCHEMA IF NOT EXISTS raw;")
    con.execute("CREATE SCHEMA IF NOT EXISTS meta;")

    log_entries: list[dict] = []
    all_passed = True

    # Load all six CSV files with all_varchar=true to preserve raw values losslessly
    for spec in EXPECTED_CSV_TABLES:
        file_path = RAW_DIR / spec["file"]
        fq_table = f"raw.{spec['table']}"
        file_bytes = file_path.stat().st_size

        t0 = time.perf_counter()
        con.execute(
            f"""
            CREATE OR REPLACE TABLE {fq_table} AS
            SELECT *
            FROM read_csv(
                ?,
                header = true,
                all_varchar = true,
                auto_detect = true,
                nullstr = '',
                strict_mode = true
            );
            """,
            [str(file_path)],
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

        actual_rows = con.execute(f"SELECT COUNT(*) FROM {fq_table};").fetchone()[0]
        actual_cols = len(con.execute(f"DESCRIBE {fq_table};").fetchall())
        status = (
            "PASS"
            if actual_rows == spec["rows"] and actual_cols == spec["cols"]
            else "FAIL"
        )
        if status != "PASS":
            all_passed = False

        log_entries.append(
            {
                "table_name": fq_table,
                "source_file": str(file_path.relative_to(PROJECT_ROOT)),
                "format": "CSV",
                "load_mode": "all_varchar=true, nullstr=''",
                "source_bytes": file_bytes,
                "source_sha256": pre_hashes[spec["file"]],
                "expected_rows": spec["rows"],
                "loaded_rows": actual_rows,
                "expected_cols": spec["cols"],
                "loaded_cols": actual_cols,
                "duration_ms": elapsed_ms,
                "status": status,
                "ingested_at_utc": datetime.now(timezone.utc).isoformat(),
            }
        )

    # Load cost_sheet.json into raw.cost_sheet preserving exact keys and values
    json_path = RAW_DIR / EXPECTED_JSON_TABLE["file"]
    json_fq = f"raw.{EXPECTED_JSON_TABLE['table']}"
    t0 = time.perf_counter()
    con.execute(
        f"""
        CREATE OR REPLACE TABLE {json_fq} AS
        SELECT *
        FROM read_json_auto(?);
        """,
        [str(json_path)],
    )
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    actual_rows = con.execute(f"SELECT COUNT(*) FROM {json_fq};").fetchone()[0]
    actual_cols = len(con.execute(f"DESCRIBE {json_fq};").fetchall())
    json_status = (
        "PASS"
        if actual_rows == EXPECTED_JSON_TABLE["rows"]
        and actual_cols == EXPECTED_JSON_TABLE["cols"]
        else "FAIL"
    )
    if json_status != "PASS":
        all_passed = False

    log_entries.append(
        {
            "table_name": json_fq,
            "source_file": str(json_path.relative_to(PROJECT_ROOT)),
            "format": "JSON",
            "load_mode": "read_json_auto",
            "source_bytes": json_path.stat().st_size,
            "source_sha256": pre_hashes[EXPECTED_JSON_TABLE["file"]],
            "expected_rows": EXPECTED_JSON_TABLE["rows"],
            "loaded_rows": actual_rows,
            "expected_cols": EXPECTED_JSON_TABLE["cols"],
            "loaded_cols": actual_cols,
            "duration_ms": elapsed_ms,
            "status": json_status,
            "ingested_at_utc": datetime.now(timezone.utc).isoformat(),
        }
    )

    # Verify raw-value preservation invariants directly inside DuckDB
    checks = {
        "distinct_order_ids": con.execute("SELECT COUNT(DISTINCT order_id) FROM raw.orders;").fetchone()[0],
        "duplicate_order_id_extra_rows": con.execute(
            "SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM raw.orders;"
        ).fetchone()[0],
        "raw_city_bengaluru_trailing_space": con.execute(
            "SELECT COUNT(*) FROM raw.orders WHERE city = 'bengaluru ';"
        ).fetchone()[0],
        "raw_city_hyderabad_trailing_space": con.execute(
            "SELECT COUNT(*) FROM raw.orders WHERE city = 'hyderabad ';"
        ).fetchone()[0],
        "raw_distinct_city_values": con.execute("SELECT COUNT(DISTINCT city) FROM raw.orders;").fetchone()[0],
        "utc_z_timestamps": con.execute(
            "SELECT COUNT(*) FROM raw.orders WHERE created_at LIKE '%Z';"
        ).fetchone()[0],
        "naive_ist_timestamps": con.execute(
            "SELECT COUNT(*) FROM raw.orders WHERE created_at NOT LIKE '%Z';"
        ).fetchone()[0],
        "refund_dash_r_rows": con.execute(
            "SELECT COUNT(*) FROM raw.orders WHERE order_id LIKE '%-R';"
        ).fetchone()[0],
        "is_test_true_rows": con.execute(
            "SELECT COUNT(*) FROM raw.orders WHERE is_test = 'True';"
        ).fetchone()[0],
    }

    expected_checks = {
        "distinct_order_ids": 336_547,
        "duplicate_order_id_extra_rows": 3_702,
        "raw_city_bengaluru_trailing_space": 11_624,
        "raw_city_hyderabad_trailing_space": 9_041,
        "raw_distinct_city_values": 13,
        "utc_z_timestamps": 102_224,
        "naive_ist_timestamps": 238_025,
        "refund_dash_r_rows": 10_128,
        "is_test_true_rows": 917,
    }
    checks_passed = checks == expected_checks
    if not checks_passed:
        all_passed = False

    # Re-verify source file SHA-256 checksums to prove zero modification
    post_hashes = {p.name: sha256_file(p) for p in source_files}
    files_unchanged = pre_hashes == post_hashes
    if not files_unchanged:
        all_passed = False

    # Persist ingestion audit log inside DuckDB meta schema
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS meta.ingestion_log (
            run_id VARCHAR,
            table_name VARCHAR,
            source_file VARCHAR,
            format VARCHAR,
            load_mode VARCHAR,
            source_bytes BIGINT,
            source_sha256 VARCHAR,
            expected_rows BIGINT,
            loaded_rows BIGINT,
            expected_cols INTEGER,
            loaded_cols INTEGER,
            duration_ms DOUBLE,
            status VARCHAR,
            ingested_at_utc VARCHAR
        );
        """
    )
    run_id = run_started_utc.strftime("%Y%m%dT%H%M%SZ")
    for entry in log_entries:
        con.execute(
            """
            INSERT INTO meta.ingestion_log VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            [
                run_id,
                entry["table_name"],
                entry["source_file"],
                entry["format"],
                entry["load_mode"],
                entry["source_bytes"],
                entry["source_sha256"],
                entry["expected_rows"],
                entry["loaded_rows"],
                entry["expected_cols"],
                entry["loaded_cols"],
                entry["duration_ms"],
                entry["status"],
                entry["ingested_at_utc"],
            ],
        )

    con.close()

    run_finished_utc = datetime.now(timezone.utc)
    db_size_bytes = DB_PATH.stat().st_size

    report = {
        "run_id": run_id,
        "duckdb_version": duckdb.__version__,
        "database_path": str(DB_PATH.relative_to(PROJECT_ROOT)),
        "database_size_bytes": db_size_bytes,
        "database_size_mib": round(db_size_bytes / (1024**2), 2),
        "raw_directory": str(RAW_DIR.relative_to(PROJECT_ROOT)),
        "started_at_utc": run_started_utc.isoformat(),
        "finished_at_utc": run_finished_utc.isoformat(),
        "overall_status": "PASS" if all_passed else "FAIL",
        "source_files_unchanged": files_unchanged,
        "raw_value_preservation_checks_passed": checks_passed,
        "raw_value_preservation_checks": checks,
        "tables": log_entries,
    }
    LOG_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    # Console summary
    print(f"DuckDB Ingestion Run ID : {run_id}")
    print(f"Database                : {DB_PATH} ({report['database_size_mib']} MiB)")
    print(f"DuckDB version          : {duckdb.__version__}")
    print(f"Overall status          : {report['overall_status']}")
    print(f"Source files unchanged  : {files_unchanged}")
    print(f"Raw-value checks passed : {checks_passed}\n")
    for e in log_entries:
        print(
            f"  [{e['status']}] {e['table_name']:28s} "
            f"rows={e['loaded_rows']:>7,} (exp {e['expected_rows']:>7,}) "
            f"cols={e['loaded_cols']:>2} (exp {e['expected_cols']:>2}) "
            f"{e['duration_ms']:>6.1f} ms"
        )
    print("\nRaw-value preservation checks:")
    for k, v in checks.items():
        exp_v = expected_checks[k]
        print(f"  [{'PASS' if v == exp_v else 'FAIL'}] {k:36s}: {v:,} (expected {exp_v:,})")

    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
