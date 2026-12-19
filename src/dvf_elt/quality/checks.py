import logging
from dataclasses import dataclass

import psycopg

from dvf_elt.config import CONN_STR

log = logging.getLogger(__name__)


class QualityError(Exception):
    """Raised when at least one data quality check fails."""


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str


def _fetch_value(conn, sql: str, source_file: str):
    return conn.execute(sql, (source_file,)).fetchone()[0]


def check_no_negative_or_zero_prices(conn, source_file: str) -> CheckResult:
    bad = _fetch_value(
        conn,
        "SELECT count(*) FROM silver_dvf WHERE source_file = %s AND valeur_fonciere <= 0",
        source_file,
    )
    return CheckResult(
        "no_negative_or_zero_prices",
        bad == 0,
        f"{bad} rows with valeur_fonciere <= 0",
    )


def check_no_nulls_in_required_columns(conn, source_file: str) -> CheckResult:
    bad = _fetch_value(
        conn,
        """
        SELECT count(*) FROM silver_dvf
        WHERE source_file = %s
          AND (date_mutation IS NULL OR code_commune IS NULL OR valeur_fonciere IS NULL)
        """,
        source_file,
    )
    return CheckResult(
        "no_nulls_in_required_columns",
        bad == 0,
        f"{bad} rows with a null in a required column",
    )


def check_row_count_not_suspiciously_low(
    conn, source_file: str, min_expected: int = 1000
) -> CheckResult:
    total = _fetch_value(
        conn, "SELECT count(*) FROM silver_dvf WHERE source_file = %s", source_file
    )
    return CheckResult(
        "row_count_not_suspiciously_low",
        total >= min_expected,
        f"{total} rows (minimum expected: {min_expected})",
    )


def check_median_price_per_m2_is_plausible(
    conn, source_file: str, low: int = 500, high: int = 10_000
) -> CheckResult:
    """Catches a wrong unit or a broken surface, which the other checks cannot see."""
    median = _fetch_value(
        conn,
        """
        SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY prix_m2)
        FROM silver_dvf WHERE source_file = %s
        """,
        source_file,
    )
    found = "no price per m2" if median is None else f"median {median:.0f} EUR/m2"
    return CheckResult(
        "median_price_per_m2_is_plausible",
        median is not None and low <= median <= high,
        f"{found} (expected: {low} to {high})",
    )


def run_all_checks(source_file: str) -> list[CheckResult]:
    with psycopg.connect(CONN_STR) as conn:
        results = [
            check_no_negative_or_zero_prices(conn, source_file),
            check_no_nulls_in_required_columns(conn, source_file),
            check_row_count_not_suspiciously_low(conn, source_file),
            check_median_price_per_m2_is_plausible(conn, source_file),
        ]
    for r in results:
        level = logging.INFO if r.passed else logging.ERROR
        log.log(level, "[%s] %s — %s", "PASS" if r.passed else "FAIL", r.name, r.detail)
    return results


def enforce_quality(source_file: str) -> int:
    """Run every check on the file's silver rows; raise if any fails. Returns the check count."""
    results = run_all_checks(source_file)
    failed = [f"{r.name}: {r.detail}" for r in results if not r.passed]
    if failed:
        raise QualityError("; ".join(failed))
    return len(results)
