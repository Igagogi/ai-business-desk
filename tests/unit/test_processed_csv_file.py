from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models.processed_csv_file import ProcessedCsvFile


@pytest.fixture
def db_session() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    test_session_factory = sessionmaker(bind=engine)
    try:
        with test_session_factory() as db:
            yield db
    finally:
        engine.dispose()


def test_processed_csv_file_can_be_created(db_session: Session) -> None:
    processed_file = ProcessedCsvFile(
        checksum="a" * 64,
        filename="inquiries.csv",
        imported_count=3,
        skipped_count=1,
    )

    db_session.add(processed_file)
    db_session.commit()

    assert processed_file.id is not None
    assert processed_file.filename == "inquiries.csv"
    assert processed_file.imported_count == 3
    assert processed_file.skipped_count == 1
    assert processed_file.processed_at is not None


def test_processed_csv_file_saves_checksum(db_session: Session) -> None:
    checksum = "b" * 64
    processed_file = ProcessedCsvFile(checksum=checksum, filename="data.csv")

    db_session.add(processed_file)
    db_session.commit()
    db_session.refresh(processed_file)

    assert processed_file.checksum == checksum
    assert processed_file.imported_count == 0
    assert processed_file.skipped_count == 0


def test_processed_csv_file_rejects_duplicate_checksum(db_session: Session) -> None:
    checksum = "c" * 64
    db_session.add_all(
        [
            ProcessedCsvFile(checksum=checksum, filename="first.csv"),
            ProcessedCsvFile(checksum=checksum, filename="duplicate.csv"),
        ]
    )

    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()


def test_processed_csv_files_allow_distinct_checksums(db_session: Session) -> None:
    first = ProcessedCsvFile(checksum="d" * 64, filename="first.csv")
    second = ProcessedCsvFile(checksum="e" * 64, filename="second.csv")
    db_session.add_all([first, second])
    db_session.commit()

    assert first.id != second.id
    assert first.checksum != second.checksum
