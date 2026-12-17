from unittest.mock import Mock

import pytest
from sqlalchemy.orm import Session

from app.db import session


def test_get_db_yields_session_and_closes_it(monkeypatch: pytest.MonkeyPatch) -> None:
    db = Mock(spec=Session)
    monkeypatch.setattr(session, "SessionLocal", lambda: db)

    db_generator = session.get_db()

    assert next(db_generator) is db
    assert isinstance(db, Session)

    with pytest.raises(StopIteration):
        next(db_generator)

    db.close.assert_called_once_with()


def test_get_db_closes_session_when_generator_receives_exception(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = Mock(spec=Session)
    monkeypatch.setattr(session, "SessionLocal", lambda: db)
    db_generator = session.get_db()

    assert next(db_generator) is db

    with pytest.raises(RuntimeError, match="test error"):
        db_generator.throw(RuntimeError("test error"))

    db.close.assert_called_once_with()
