"""
Local SQLite cache for the client.
Stores unacknowledged notifications locally so they survive host downtime
and client restarts. Also queues pending acknowledgments for retry.
"""
import os
import json
import sqlite3
import logging
from datetime import datetime

logger = logging.getLogger("lan_notify.client.cache")

CACHE_DIR = os.path.join(os.path.expanduser("~"), ".lan_notify")
CACHE_DB = os.path.join(CACHE_DIR, "cache.db")


class LocalCache:
    """SQLite-backed local cache for notifications and pending acknowledgments."""

    def __init__(self):
        os.makedirs(CACHE_DIR, exist_ok=True)
        self.conn = sqlite3.connect(CACHE_DB, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_tables()
        logger.info(f"Local cache initialized at {CACHE_DB}")

    def _init_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS cached_notifications (
                delivery_log_id INTEGER PRIMARY KEY,
                client_id INTEGER,
                notification_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                priority TEXT NOT NULL,
                created_at TEXT,
                expiry_time TEXT,
                media_url TEXT,
                media_original_name TEXT,
                media_content_type TEXT,
                media_size_bytes INTEGER,
                display_count INTEGER DEFAULT 0,
                max_display_count INTEGER DEFAULT 3,
                fetched_at TEXT DEFAULT CURRENT_TIMESTAMP,
                is_displayed INTEGER DEFAULT 0,
                is_acknowledged INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS pending_acks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                delivery_log_id INTEGER NOT NULL,
                client_id INTEGER NOT NULL,
                comment TEXT,
                queued_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(delivery_log_id)
            );
        """)
        self._ensure_cached_notification_columns()
        self.conn.commit()

    def _ensure_cached_notification_columns(self):
        """Add media columns to existing client cache databases."""
        rows = self.conn.execute("PRAGMA table_info(cached_notifications)").fetchall()
        existing_columns = {row["name"] for row in rows}
        migrations = {
            "media_url": "ALTER TABLE cached_notifications ADD COLUMN media_url TEXT",
            "media_original_name": "ALTER TABLE cached_notifications ADD COLUMN media_original_name TEXT",
            "media_content_type": "ALTER TABLE cached_notifications ADD COLUMN media_content_type TEXT",
            "media_size_bytes": "ALTER TABLE cached_notifications ADD COLUMN media_size_bytes INTEGER",
            "client_id": "ALTER TABLE cached_notifications ADD COLUMN client_id INTEGER",
            "display_count": "ALTER TABLE cached_notifications ADD COLUMN display_count INTEGER DEFAULT 0",
            "max_display_count": "ALTER TABLE cached_notifications ADD COLUMN max_display_count INTEGER DEFAULT 3",
        }
        for column_name, statement in migrations.items():
            if column_name not in existing_columns:
                self.conn.execute(statement)

    def store_notification(self, notif: dict, client_id: int = None):
        """Cache a notification received from the host."""
        try:
            self.conn.execute("""
                INSERT OR IGNORE INTO cached_notifications
                (delivery_log_id, client_id, notification_id, title, message, priority, created_at, expiry_time,
                 media_url, media_original_name, media_content_type, media_size_bytes,
                 display_count, max_display_count)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                notif["delivery_log_id"],
                client_id,
                notif["notification_id"],
                notif["title"],
                notif["message"],
                notif["priority"],
                notif.get("created_at"),
                notif.get("expiry_time"),
                notif.get("media_url"),
                notif.get("media_original_name"),
                notif.get("media_content_type"),
                notif.get("media_size_bytes"),
                notif.get("display_count", 0),
                notif.get("max_display_count", 3),
            ))
            self.conn.execute("""
                UPDATE cached_notifications
                SET client_id = COALESCE(?, client_id),
                    media_url = COALESCE(?, media_url),
                    media_original_name = COALESCE(?, media_original_name),
                    media_content_type = COALESCE(?, media_content_type),
                    media_size_bytes = COALESCE(?, media_size_bytes),
                    display_count = COALESCE(?, display_count),
                    max_display_count = COALESCE(?, max_display_count)
                WHERE delivery_log_id = ?
            """, (
                client_id,
                notif.get("media_url"),
                notif.get("media_original_name"),
                notif.get("media_content_type"),
                notif.get("media_size_bytes"),
                notif.get("display_count", 0),
                notif.get("max_display_count", 3),
                notif["delivery_log_id"],
            ))
            self.conn.commit()
        except sqlite3.Error as e:
            logger.error(f"Cache store error: {e}")

    def mark_displayed(self, delivery_log_id: int):
        """Mark a cached notification as displayed."""
        self.conn.execute(
            "UPDATE cached_notifications SET is_displayed = 1 WHERE delivery_log_id = ?",
            (delivery_log_id,)
        )
        self.conn.commit()

    def mark_acknowledged(self, delivery_log_id: int):
        """Mark a cached notification as acknowledged."""
        self.conn.execute(
            "UPDATE cached_notifications SET is_acknowledged = 1 WHERE delivery_log_id = ?",
            (delivery_log_id,)
        )
        self.conn.commit()

    def get_unacknowledged(self, client_id: int = None) -> list:
        """Get all cached notifications not yet acknowledged."""
        if client_id is None:
            rows = self.conn.execute(
                "SELECT * FROM cached_notifications WHERE is_acknowledged = 0 ORDER BY fetched_at DESC"
            ).fetchall()
        else:
            rows = self.conn.execute("""
                SELECT * FROM cached_notifications
                WHERE is_acknowledged = 0 AND client_id = ?
                ORDER BY fetched_at DESC
            """, (client_id,)).fetchall()
        return [dict(r) for r in rows]

    def queue_acknowledgment(self, delivery_log_id: int, client_id: int, comment: str = None):
        """Queue an acknowledgment for retry when host is unavailable."""
        try:
            self.conn.execute("""
                INSERT OR REPLACE INTO pending_acks (delivery_log_id, client_id, comment)
                VALUES (?, ?, ?)
            """, (delivery_log_id, client_id, comment))
            self.conn.commit()
            logger.info(f"Queued pending acknowledgment for delivery #{delivery_log_id}")
        except sqlite3.Error as e:
            logger.error(f"Queue ack error: {e}")

    def get_pending_acks(self) -> list:
        """Get all pending acknowledgments that need to be retried."""
        rows = self.conn.execute("SELECT * FROM pending_acks ORDER BY queued_at ASC").fetchall()
        return [dict(r) for r in rows]

    def remove_pending_ack(self, delivery_log_id: int):
        """Remove a pending acknowledgment after successful send."""
        self.conn.execute("DELETE FROM pending_acks WHERE delivery_log_id = ?", (delivery_log_id,))
        self.conn.commit()

    def close(self):
        """Close the database connection."""
        self.conn.close()
