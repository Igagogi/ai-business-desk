from io import BytesIO
from unittest.mock import Mock

import pytest

from app.services.csv_import import (
    CSVFileTooLargeError,
    EmptyCSVFileError,
    MalformedCSVError,
    MissingMessageColumnError,
    TooManyCSVRowsError,
    UnsupportedCSVFormatError,
    import_inquiries_csv,
)


def test_import_inquiries_csv_preserves_message_and_normalizes_optional_name() -> None:
    db = Mock()
    uploaded_file = BytesIO(
        b"customer_name,message,extra\n"
        b" Alice ,  Keep this text exactly  ,ignored\n"
        b",Another message,value\n"
    )

    result = import_inquiries_csv(db, uploaded_file, "inquiries.csv")

    assert result.imported_count == 2
    assert result.skipped_count == 0
    assert result.errors == []
    inquiries = db.add_all.call_args.args[0]
    assert inquiries[0].customer_name == " Alice "
    assert inquiries[0].message == "  Keep this text exactly  "
    assert inquiries[0].status == "new"
    assert inquiries[1].customer_name is None
    assert inquiries[1].message == "Another message"
    assert inquiries[1].category is None
    db.commit.assert_called_once()
    db.rollback.assert_not_called()


def test_import_inquiries_csv_accepts_bom_and_semicolon_delimiter() -> None:
    db = Mock()
    uploaded_file = BytesIO("\ufeffMESSAGE;CUSTOMER_NAME\nТекст;Клиент\n".encode())

    result = import_inquiries_csv(db, uploaded_file, "inquiries.csv")

    assert result.imported_count == 1
    inquiry = db.add_all.call_args.args[0][0]
    assert inquiry.message == "Текст"
    assert inquiry.customer_name == "Клиент"


def test_import_inquiries_csv_skips_invalid_rows_with_row_numbers() -> None:
    db = Mock()
    uploaded_file = BytesIO(
        b"message,customer_name\nValid message,Alice\n   ,Bob\nOnly one value\n"
    )

    result = import_inquiries_csv(db, uploaded_file, "inquiries.csv")

    assert result.imported_count == 1
    assert result.skipped_count == 2
    assert [error.row_number for error in result.errors] == [3, 4]
    db.commit.assert_called_once()


def test_import_inquiries_csv_rejects_missing_message_header() -> None:
    with pytest.raises(MissingMessageColumnError):
        import_inquiries_csv(
            Mock(),
            BytesIO(b"customer_name\nAlice\n"),
            "file.csv",
        )


def test_import_inquiries_csv_rejects_empty_file() -> None:
    with pytest.raises(EmptyCSVFileError):
        import_inquiries_csv(Mock(), BytesIO(b""), "file.csv")


def test_import_inquiries_csv_rejects_unsupported_extension() -> None:
    with pytest.raises(UnsupportedCSVFormatError):
        import_inquiries_csv(
            Mock(),
            BytesIO(b"message\nText\n"),
            "file.txt",
        )


def test_import_inquiries_csv_rejects_oversized_file() -> None:
    content = b"x" * (5 * 1024 * 1024 + 1)

    with pytest.raises(CSVFileTooLargeError):
        import_inquiries_csv(Mock(), BytesIO(content), "file.csv")


def test_import_inquiries_csv_rejects_malformed_csv() -> None:
    content = b'message,customer_name\n"unclosed message,Alice\n'
    db = Mock()

    with pytest.raises(MalformedCSVError):
        import_inquiries_csv(db, BytesIO(content), "file.csv")

    db.add_all.assert_not_called()
    db.commit.assert_not_called()


def test_import_inquiries_csv_rejects_more_than_row_limit() -> None:
    content = "message\n" + "request\n" * 1001

    with pytest.raises(TooManyCSVRowsError):
        import_inquiries_csv(Mock(), BytesIO(content.encode()), "file.csv")


def test_import_inquiries_csv_rolls_back_after_database_error() -> None:
    db = Mock()
    db.commit.side_effect = RuntimeError("database failure")

    with pytest.raises(RuntimeError, match="database failure"):
        import_inquiries_csv(
            db,
            BytesIO(b"message\nRequest\n"),
            "file.csv",
        )

    db.rollback.assert_called_once()
