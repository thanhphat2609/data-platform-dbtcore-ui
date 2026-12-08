from app.config import Settings


def test_database_defaults_to_sqlite_file():
    assert Settings().database_url.startswith("sqlite:///")


def test_database_url_is_overridable_for_postgres(monkeypatch):
    monkeypatch.setenv("DBTUI_DATABASE_URL", "postgresql://u:p@db:5432/dbtui")
    assert Settings().database_url.startswith("postgresql://")
