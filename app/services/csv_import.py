import csv
import io
from typing import BinaryIO

from sqlalchemy.orm import Session

from app.models.inquiry import Inquiry
from app.schemas.csv_import import CSVImportResponse, CSVImportRowError

MAX_CSV_FILE_SIZE = 5 * 1024 * 1024
MAX_CSV_DATA_ROWS = 1000


class CSVImportError(ValueError):
    """Raised when an uploaded CSV cannot be imported."""


class UnsupportedCSVFormatError(CSVImportError):
    """Raised when the uploaded file does not have a CSV filename."""


class CSVFileTooLargeError(CSVImportError):
    """Raised when the uploaded file exceeds the allowed size."""


class EmptyCSVFileError(CSVImportError):
    """Raised when the uploaded CSV has no content."""


class MissingMessageColumnError(CSVImportError):
    """Raised when the CSV header has no required message column."""


class TooManyCSVRowsError(CSVImportError):
    """Raised when the CSV contains more rows than the allowed limit."""


class MalformedCSVError(CSVImportError):
    """Raised when the CSV structure cannot be parsed safely."""


def _detect_delimiter(sample: str) -> str:
    header = sample.splitlines()[0] if sample.splitlines() else ""
    try:
        dialect = csv.Sniffer().sniff(header, delimiters=",;")
        return dialect.delimiter
    except csv.Error:
        return ";" if header.count(";") > header.count(",") else ","


def import_inquiries_csv(
    db: Session,
    uploaded_file: BinaryIO,
    filename: str | None,
) -> CSVImportResponse:
    if not filename or not filename.lower().endswith(".csv"):
        raise UnsupportedCSVFormatError("Загрузите файл в формате CSV.")

    content = uploaded_file.read(MAX_CSV_FILE_SIZE + 1)
    if len(content) > MAX_CSV_FILE_SIZE:
        raise CSVFileTooLargeError("Размер CSV-файла не должен превышать 5 МБ.")
    if not content:
        raise EmptyCSVFileError("CSV-файл пуст.")

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise MalformedCSVError(
            "Файл должен быть сохранён в кодировке UTF-8."
        ) from exc
    if not text.strip():
        raise EmptyCSVFileError("CSV-файл пуст.")

    delimiter = _detect_delimiter(text[:8192])
    reader = csv.reader(
        io.StringIO(text, newline=""),
        delimiter=delimiter,
        strict=True,
    )
    try:
        header = next(reader)
    except StopIteration as exc:
        raise EmptyCSVFileError("CSV-файл пуст.") from exc
    except csv.Error as exc:
        raise MalformedCSVError(
            "Не удалось прочитать заголовок CSV-файла."
        ) from exc

    normalized_header = [column.strip().casefold() for column in header]
    if "message" not in normalized_header:
        raise MissingMessageColumnError(
            "В CSV-файле должна быть колонка message."
        )

    message_index = normalized_header.index("message")
    customer_name_index = (
        normalized_header.index("customer_name")
        if "customer_name" in normalized_header
        else None
    )

    rows: list[list[str]] = []
    try:
        for row in reader:
            rows.append(row)
            if len(rows) > MAX_CSV_DATA_ROWS:
                raise TooManyCSVRowsError(
                    "CSV-файл не должен содержать более 1000 строк данных."
                )
    except csv.Error as exc:
        raise MalformedCSVError(
            "Структура CSV-файла повреждена. Проверьте кавычки и разделители."
        ) from exc

    inquiries: list[Inquiry] = []
    errors: list[CSVImportRowError] = []
    for row_number, row in enumerate(rows, start=2):
        if len(row) != len(header):
            errors.append(
                CSVImportRowError(
                    row_number=row_number,
                    reason="Количество значений не совпадает с количеством колонок.",
                )
            )
            continue

        message = row[message_index]
        if not message.strip():
            errors.append(
                CSVImportRowError(
                    row_number=row_number,
                    reason="Пустое сообщение обращения.",
                )
            )
            continue

        customer_name = (
            row[customer_name_index]
            if customer_name_index is not None
            else None
        )
        if customer_name is not None and not customer_name.strip():
            customer_name = None

        inquiries.append(
            Inquiry(
                customer_name=customer_name,
                message=message,
                status="new",
            )
        )

    try:
        if inquiries:
            db.add_all(inquiries)
            db.commit()
    except Exception:
        db.rollback()
        raise

    return CSVImportResponse(
        imported_count=len(inquiries),
        skipped_count=len(errors),
        errors=errors,
    )
