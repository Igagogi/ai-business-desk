import hashlib
import importlib.util
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType

import pytest
from sqlalchemy import Engine, create_engine, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import Inquiry, ProcessedCsvFile

DAG_PATH = (
    Path(__file__).resolve().parents[2]
    / "airflow"
    / "dags"
    / "import_inquiries_csv.py"
)
DAG_MODULE_NAME = "ai_business_desk_import_inquiries_csv_dag"


@pytest.fixture(scope="module")
def dag_module() -> ModuleType:
    pytest.importorskip("airflow.sdk")
    spec = importlib.util.spec_from_file_location(DAG_MODULE_NAME, DAG_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[DAG_MODULE_NAME] = module
    spec.loader.exec_module(module)
    return module


class TrackingSession(Session):
    def __init__(
        self,
        *args: object,
        close_calls: list[bool],
        **kwargs: object,
    ) -> None:
        super().__init__(*args, **kwargs)
        self._close_calls = close_calls

    def close(self) -> None:
        self._close_calls.append(True)
        super().close()


class DAGTestEnvironment:
    def __init__(
        self,
        process_files: Callable[[], dict[str, int]],
        dag_module: ModuleType,
        data_root: Path,
        engine: Engine,
        session_factory: sessionmaker[TrackingSession],
        close_calls: list[bool],
    ) -> None:
        self.process_files = process_files
        self.dag_module = dag_module
        self.data_root = data_root
        self.engine = engine
        self.session_factory = session_factory
        self.close_calls = close_calls


@pytest.fixture
def dag_environment(
    dag_module: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Iterator[DAGTestEnvironment]:
    monkeypatch.setenv("DATABASE_URL", "sqlite://")

    from app.db import session as db_session

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    close_calls: list[bool] = []
    test_session_factory = sessionmaker(
        bind=engine,
        class_=TrackingSession,
        close_calls=close_calls,
    )
    monkeypatch.setattr(db_session, "SessionLocal", test_session_factory)
    data_root = tmp_path / "data"
    monkeypatch.setattr(dag_module, "DATA_ROOT", data_root)
    task_callable = dag_module.dag_instance.get_task(
        "process_incoming_files"
    ).python_callable

    try:
        yield DAGTestEnvironment(
            process_files=task_callable,
            dag_module=dag_module,
            data_root=data_root,
            engine=engine,
            session_factory=test_session_factory,
            close_calls=close_calls,
        )
    finally:
        engine.dispose()


def _write_csv(data_root: Path, filename: str, content: bytes) -> Path:
    incoming = data_root / "incoming"
    incoming.mkdir(parents=True, exist_ok=True)
    file_path = incoming / filename
    file_path.write_bytes(content)
    return file_path


def test_dag_has_expected_id_and_hourly_schedule(dag_module: ModuleType) -> None:
    assert dag_module.dag_instance.dag_id == "import_inquiries_csv"
    assert str(dag_module.dag_instance.schedule) == "0 * * * *"
    assert dag_module.dag_instance.catchup is False
    assert dag_module.dag_instance.max_active_runs == 1


def test_empty_incoming_directory_succeeds(dag_environment: DAGTestEnvironment) -> None:
    stats = dag_environment.process_files()

    assert stats["found_csv"] == 0
    assert stats["imported_files"] == 0
    assert (dag_environment.data_root / "archive").is_dir()
    assert (dag_environment.data_root / "failed").is_dir()


def test_successful_csv_is_imported_and_archived(
    dag_environment: DAGTestEnvironment,
) -> None:
    source = _write_csv(
        dag_environment.data_root,
        "inquiries.csv",
        b"message,customer_name\nNeed help,Alex\n",
    )

    stats = dag_environment.process_files()

    assert not source.exists()
    assert (dag_environment.data_root / "archive" / "inquiries.csv").is_file()
    assert stats["imported_files"] == 1
    assert stats["imported_inquiries"] == 1
    with dag_environment.session_factory() as db:
        inquiry = db.scalar(select(Inquiry))
        ledger_entry = db.scalar(select(ProcessedCsvFile))
    assert inquiry is not None and inquiry.message == "Need help"
    assert ledger_entry is not None
    assert ledger_entry.checksum == hashlib.sha256(
        b"message,customer_name\nNeed help,Alex\n"
    ).hexdigest()
    assert ledger_entry.imported_count == 1


@pytest.mark.parametrize(
    ("occupied_names", "expected_name"),
    [
        (["collision.csv"], "collision_1.csv"),
        (["collision.csv", "collision_1.csv"], "collision_2.csv"),
    ],
)
def test_archive_name_collision_uses_unique_name(
    dag_environment: DAGTestEnvironment,
    occupied_names: list[str],
    expected_name: str,
) -> None:
    archive_dir = dag_environment.data_root / "archive"
    archive_dir.mkdir(parents=True)
    for existing_name in occupied_names:
        (archive_dir / existing_name).write_bytes(b"existing archive content")
    content = b"message\nNew inquiry\n"
    source = _write_csv(dag_environment.data_root, "collision.csv", content)

    dag_environment.process_files()

    assert not source.exists()
    assert all(
        (archive_dir / existing_name).read_bytes() == b"existing archive content"
        for existing_name in occupied_names
    )
    assert (archive_dir / expected_name).read_bytes() == content


def test_existing_checksum_skips_import_and_archives_file(
    dag_environment: DAGTestEnvironment,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services import csv_import

    content = b"message\nAlready imported\n"
    source = _write_csv(dag_environment.data_root, "duplicate.csv", content)
    checksum = hashlib.sha256(content).hexdigest()
    with dag_environment.session_factory() as db:
        db.add(ProcessedCsvFile(checksum=checksum, filename="original.csv"))
        db.commit()
    monkeypatch.setattr(
        csv_import,
        "import_inquiries_csv",
        lambda *args, **kwargs: pytest.fail("CSV service must not run for duplicate"),
    )

    stats = dag_environment.process_files()

    assert not source.exists()
    assert (dag_environment.data_root / "archive" / "duplicate.csv").is_file()
    assert stats["duplicates"] == 1


def test_csv_import_error_moves_file_to_failed(
    dag_environment: DAGTestEnvironment,
) -> None:
    source = _write_csv(
        dag_environment.data_root,
        "invalid.csv",
        b"wrong_header\nvalue\n",
    )

    stats = dag_environment.process_files()

    assert not source.exists()
    assert (dag_environment.data_root / "failed" / "invalid.csv").is_file()
    assert stats["failed_files"] == 1
    assert stats["imported_files"] == 0


def test_failed_directory_move_error_keeps_source_and_propagates(
    dag_environment: DAGTestEnvironment,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_move = dag_environment.dag_module._move_without_overwrite
    source = _write_csv(
        dag_environment.data_root,
        "invalid.csv",
        b"wrong_header\nvalue\n",
    )

    def fail_failed_move(source_path: Path, destination_dir: Path) -> Path:
        if destination_dir.name == "failed":
            raise OSError("failed directory unavailable")
        return original_move(source_path, destination_dir)

    monkeypatch.setattr(
        dag_environment.dag_module,
        "_move_without_overwrite",
        fail_failed_move,
    )

    with pytest.raises(OSError, match="failed directory unavailable"):
        dag_environment.process_files()

    assert source.is_file()
    assert not (dag_environment.data_root / "failed" / "invalid.csv").exists()


def test_infrastructure_error_leaves_file_in_incoming(
    dag_environment: DAGTestEnvironment,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services import csv_import

    source = _write_csv(
        dag_environment.data_root,
        "retry.csv",
        b"message\nPlease retry\n",
    )

    def fail_with_database_error(*args: object, **kwargs: object) -> None:
        raise OperationalError("INSERT", {}, RuntimeError("database unavailable"))

    monkeypatch.setattr(csv_import, "import_inquiries_csv", fail_with_database_error)

    with pytest.raises(OperationalError):
        dag_environment.process_files()

    assert source.is_file()
    assert not (dag_environment.data_root / "failed" / "retry.csv").exists()


def test_archive_move_failure_does_not_import_again_on_next_run(
    dag_environment: DAGTestEnvironment,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_move = dag_environment.dag_module._move_without_overwrite
    source = _write_csv(
        dag_environment.data_root,
        "move-retry.csv",
        b"message\nDo not duplicate\n",
    )
    move_calls = 0

    def fail_first_move(source_path: Path, destination_dir: Path) -> Path:
        nonlocal move_calls
        move_calls += 1
        if move_calls == 1:
            raise OSError("archive unavailable")
        return original_move(source_path, destination_dir)

    monkeypatch.setattr(
        dag_environment.dag_module,
        "_move_without_overwrite",
        fail_first_move,
    )
    with pytest.raises(OSError, match="archive unavailable"):
        dag_environment.process_files()
    assert source.is_file()

    stats = dag_environment.process_files()

    assert not source.exists()
    assert stats["duplicates"] == 1
    with dag_environment.session_factory() as db:
        inquiry_count = db.scalar(select(func.count()).select_from(Inquiry))
        ledger_count = db.scalar(select(func.count()).select_from(ProcessedCsvFile))
    assert inquiry_count == 1
    assert ledger_count == 1


def test_repeated_csv_after_success_does_not_duplicate_inquiries(
    dag_environment: DAGTestEnvironment,
) -> None:
    content = b"message\nOnly once\n"
    _write_csv(dag_environment.data_root, "first.csv", content)

    first_stats = dag_environment.process_files()
    _write_csv(dag_environment.data_root, "replayed.csv", content)
    second_stats = dag_environment.process_files()

    assert first_stats["imported_inquiries"] == 1
    assert second_stats["duplicates"] == 1
    with dag_environment.session_factory() as db:
        inquiry_count = db.scalar(select(func.count()).select_from(Inquiry))
        ledger_count = db.scalar(select(func.count()).select_from(ProcessedCsvFile))
    assert inquiry_count == 1
    assert ledger_count == 1


def test_multiple_csv_files_are_processed_sequentially(
    dag_environment: DAGTestEnvironment,
) -> None:
    _write_csv(dag_environment.data_root, "b.csv", b"message\nSecond\n")
    _write_csv(dag_environment.data_root, "a.csv", b"message\nFirst\n")

    stats = dag_environment.process_files()

    assert stats["found_csv"] == 2
    assert stats["imported_files"] == 2
    assert stats["imported_inquiries"] == 2
    assert (dag_environment.data_root / "archive" / "a.csv").is_file()
    assert (dag_environment.data_root / "archive" / "b.csv").is_file()


def test_session_closes_after_successful_processing(
    dag_environment: DAGTestEnvironment,
) -> None:
    _write_csv(dag_environment.data_root, "success.csv", b"message\nDone\n")

    dag_environment.process_files()

    assert len(dag_environment.close_calls) == 1


def test_session_closes_after_import_error(
    dag_environment: DAGTestEnvironment,
) -> None:
    _write_csv(dag_environment.data_root, "invalid.csv", b"bad_header\nvalue\n")

    dag_environment.process_files()

    assert len(dag_environment.close_calls) == 1
