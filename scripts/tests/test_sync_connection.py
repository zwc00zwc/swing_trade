from unittest.mock import Mock

from src.common import config
from src.repository.postgres import connection


def test_sync_connection_priority(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.delenv("SWING_DATABASE_URL", raising=False)
    monkeypatch.setattr(connection.psycopg, "connect", lambda dsn, **kwargs: dsn)
    prompt = Mock(return_value="test")
    monkeypatch.setattr(connection, "getpass", prompt)
    assert connection.connection_factory()() == ""
    (tmp_path / ".env.sync").write_text("postgresql://localhost/local\n", encoding="utf-8-sig")
    assert connection.connection_factory()() == "postgresql://localhost/local"
    assert config.database_url() is None
    monkeypatch.setenv("SWING_DATABASE_URL", "postgresql://localhost/override")
    assert connection.connection_factory()() == "postgresql://localhost/override"
    prompt.assert_called_once()
