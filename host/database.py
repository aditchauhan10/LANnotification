"""
Database engine and session management for the host server.
Uses SQLAlchemy with SQLite.
"""
import os
from sqlalchemy import create_engine, event
from sqlalchemy import inspect, text
from sqlalchemy.orm import sessionmaker, declarative_base

DATABASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_URL = f"sqlite:///{os.path.join(DATABASE_DIR, 'lan_notify.db')}"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=False,
)

# Enable WAL mode and foreign keys for SQLite
@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """FastAPI dependency that yields a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Create all tables if they don't exist."""
    from host.models import (  # noqa: F401
        Client, Notification, NotificationTarget, DeliveryLog,
        AdsSystem, HeadSystem,
    )
    Base.metadata.create_all(bind=engine)
    _ensure_runtime_columns()


def _ensure_runtime_columns():
    """Add columns to existing SQLite databases created before later features."""
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())

    table_migrations = {}
    if "notifications" in table_names:
        table_migrations["notifications"] = {
            "media_filename": "ALTER TABLE notifications ADD COLUMN media_filename VARCHAR(255)",
            "media_original_name": "ALTER TABLE notifications ADD COLUMN media_original_name VARCHAR(255)",
            "media_content_type": "ALTER TABLE notifications ADD COLUMN media_content_type VARCHAR(100)",
            "media_size_bytes": "ALTER TABLE notifications ADD COLUMN media_size_bytes INTEGER",
            "reminder_interval_seconds": "ALTER TABLE notifications ADD COLUMN reminder_interval_seconds INTEGER NOT NULL DEFAULT 300",
            "max_display_count": "ALTER TABLE notifications ADD COLUMN max_display_count INTEGER NOT NULL DEFAULT 3",
            "escalation_group": "ALTER TABLE notifications ADD COLUMN escalation_group VARCHAR(20)",
        }

    if "delivery_logs" in table_names:
        table_migrations["delivery_logs"] = {
            "display_count": "ALTER TABLE delivery_logs ADD COLUMN display_count INTEGER NOT NULL DEFAULT 0",
            "last_displayed_at": "ALTER TABLE delivery_logs ADD COLUMN last_displayed_at DATETIME",
            "next_display_at": "ALTER TABLE delivery_logs ADD COLUMN next_display_at DATETIME",
        }

    with engine.begin() as connection:
        for table_name, migrations in table_migrations.items():
            existing_columns = {column["name"] for column in inspector.get_columns(table_name)}
            for column_name, statement in migrations.items():
                if column_name not in existing_columns:
                    connection.execute(text(statement))
