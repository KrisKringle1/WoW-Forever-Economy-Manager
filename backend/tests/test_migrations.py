from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command
from app.config import settings


def test_alembic_upgrade_and_downgrade(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "alembic_smoke.db"
    db_url = f"sqlite:///{db_file}"
    monkeypatch.setattr(settings, "database_url", db_url)

    backend_dir = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))

    command.upgrade(cfg, "head")
    engine = create_engine(db_url)
    tables = set(inspect(engine).get_table_names())
    assert {"items", "price_snapshots", "watchlist_items", "etl_runs", "trades"} <= tables
    engine.dispose()

    command.downgrade(cfg, "base")
    engine = create_engine(db_url)
    tables_after = set(inspect(engine).get_table_names())
    assert "trades" not in tables_after
    assert "etl_runs" not in tables_after
    engine.dispose()

    command.upgrade(cfg, "head")
