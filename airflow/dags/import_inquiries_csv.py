import hashlib
import logging
import shutil
from datetime import timedelta
from pathlib import Path

from airflow.sdk import dag, task

logger = logging.getLogger(__name__)
DATA_ROOT = Path("/opt/airflow/data")


def _move_without_overwrite(source: Path, destination_dir: Path) -> Path:
    suffix = source.suffix
    stem = source.stem
    counter = 0

    while True:
        candidate_name = (
            source.name if counter == 0 else f"{stem}_{counter}{suffix}"
        )
        destination = destination_dir / candidate_name
        destination_created = False
        destination_exists = False
        try:
            with source.open("rb") as source_file:
                try:
                    destination_file = destination.open("xb")
                except FileExistsError:
                    destination_exists = True
                else:
                    destination_created = True
                    with destination_file:
                        shutil.copyfileobj(source_file, destination_file)
        except OSError as exc:
            if destination_created:
                try:
                    destination.unlink()
                except OSError as cleanup_error:
                    logger.error(
                        "Could not remove partial destination for %s (%s)",
                        source.name,
                        type(cleanup_error).__name__,
                    )
            logger.error(
                "Could not move file %s (%s)", source.name, type(exc).__name__
            )
            raise
        if destination_exists:
            counter += 1
            continue

        try:
            source.unlink()
        except OSError as exc:
            logger.error(
                "Could not move file %s (%s)", source.name, type(exc).__name__
            )
            raise
        return destination


def _process_incoming_files(data_root: Path) -> dict[str, int]:
    import io

    from sqlalchemy import select

    from app.db.session import SessionLocal
    from app.models.processed_csv_file import ProcessedCsvFile
    from app.services.csv_import import CSVImportError, import_inquiries_csv

    incoming_dir = data_root / "incoming"
    archive_dir = data_root / "archive"
    failed_dir = data_root / "failed"
    for directory in (incoming_dir, archive_dir, failed_dir):
        directory.mkdir(parents=True, exist_ok=True)

    csv_files = sorted(
        (
            path
            for path in incoming_dir.iterdir()
            if path.is_file() and path.suffix.casefold() == ".csv"
        ),
        key=lambda path: path.name.casefold(),
    )
    stats = {
        "found_csv": len(csv_files),
        "imported_files": 0,
        "duplicates": 0,
        "failed_files": 0,
        "imported_inquiries": 0,
        "skipped_rows": 0,
    }

    if not csv_files:
        logger.info("No CSV files found in %s", incoming_dir)
        logger.info("CSV import summary: %s", stats)
        return stats

    for csv_path in csv_files:
        content = csv_path.read_bytes()
        checksum = hashlib.sha256(content).hexdigest()
        duplicate = False
        csv_error: CSVImportError | None = None

        with SessionLocal() as db:
            try:
                duplicate = (
                    db.scalar(
                        select(ProcessedCsvFile.id).where(
                            ProcessedCsvFile.checksum == checksum
                        )
                    )
                    is not None
                )
                if not duplicate:
                    ledger_entry = ProcessedCsvFile(
                        checksum=checksum,
                        filename=csv_path.name,
                    )
                    db.add(ledger_entry)
                    try:
                        result = import_inquiries_csv(
                            db,
                            io.BytesIO(content),
                            csv_path.name,
                        )
                    except CSVImportError as exc:
                        db.rollback()
                        csv_error = exc
                    else:
                        ledger_entry.imported_count = result.imported_count
                        ledger_entry.skipped_count = result.skipped_count
                        db.commit()
            except Exception:
                db.rollback()
                raise

        if duplicate:
            _move_without_overwrite(csv_path, archive_dir)
            stats["duplicates"] += 1
            continue

        if csv_error is not None:
            logger.warning(
                "CSV file %s was rejected (%s)",
                csv_path.name,
                type(csv_error).__name__,
            )
            _move_without_overwrite(csv_path, failed_dir)
            stats["failed_files"] += 1
            continue

        _move_without_overwrite(csv_path, archive_dir)
        stats["imported_files"] += 1
        stats["imported_inquiries"] += result.imported_count
        stats["skipped_rows"] += result.skipped_count

    logger.info("CSV import summary: %s", stats)
    return stats


@dag(
    dag_id="import_inquiries_csv",
    schedule="0 * * * *",
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=5)},
    description="Import incoming CSV files as customer inquiries.",
)
def import_inquiries_csv_dag() -> None:
    @task(task_id="process_incoming_files")
    def process_incoming_files() -> dict[str, int]:
        return _process_incoming_files(DATA_ROOT)

    process_incoming_files()


dag_instance = import_inquiries_csv_dag()
