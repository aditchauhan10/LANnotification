"""
LAN Notification Client — Main Entry Point.

Orchestrates:
- Registration with host server
- Background heartbeat thread
- Background notification polling thread
- PyQt5 popup display via PopupManager
- Local cache for offline resilience
- System tray icon for management
"""
import sys
import os
import json
import logging
import threading
import time
import argparse

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PyQt5.QtWidgets import QApplication, QSystemTrayIcon, QMenu, QAction
from PyQt5.QtGui import QIcon, QPixmap, QPainter, QColor, QFont
from PyQt5.QtCore import QTimer, Qt, pyqtSignal, QObject

from client.api import HostAPI
from client.popup import PopupManager
from client.cache import LocalCache

# ─── Logging ────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(name)-30s │ %(levelname)-7s │ %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("lan_notify.client")

# ─── Config ─────────────────────────────────────────────────────
DEFAULT_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
CONFIG_PATH = DEFAULT_CONFIG_PATH  # May be overridden by --config arg


def load_config(config_path: str = None) -> dict:
    """Load client configuration from config.json."""
    global CONFIG_PATH
    if config_path:
        CONFIG_PATH = config_path
    try:
        with open(CONFIG_PATH, "r") as f:
            return json.load(f)
    except FileNotFoundError:
        logger.error(f"Config file not found: {CONFIG_PATH}")
        sys.exit(1)
    except json.JSONDecodeError as e:
        logger.error(f"Invalid config JSON: {e}")
        sys.exit(1)


def save_config(config: dict):
    """Save updated config (e.g., after registration)."""
    with open(CONFIG_PATH, "w") as f:
        json.dump(config, f, indent=4)
    logger.info("Config saved")


# ─── Signal Bridge ──────────────────────────────────────────────
class SignalBridge(QObject):
    """Bridges background threads to the Qt main thread via signals."""
    new_notifications = pyqtSignal(list)
    connection_status = pyqtSignal(bool)


class NotificationClient:
    """Main client application controller."""

    def __init__(self, config_path: str = None, hostname_override: str = None):
        self.config = load_config(config_path)
        self.hostname_override = hostname_override
        self.api = HostAPI(self.config["host_url"], self.config.get("token"), hostname_override=hostname_override)
        self.cache = LocalCache()
        self.popup_manager = PopupManager()
        self.signal_bridge = SignalBridge()
        self.client_id = self.config.get("client_id")
        self.running = True
        self._known_delivery_versions = {}

        # Wire up callbacks
        self.popup_manager.set_accept_callback(self._on_accept)
        self.popup_manager.set_display_callback(self._on_displayed)
        self.signal_bridge.new_notifications.connect(self._handle_notifications)

    def start(self):
        """Start the client: register, then launch background threads."""
        logger.info("═" * 60)
        logger.info("  LAN Notification Client Starting")
        logger.info(f"  Host: {self.config['host_url']}")
        logger.info("═" * 60)

        # Register or re-register with host
        self._register()

        # Show any cached unacknowledged notifications
        self._restore_cached()

        # Flush any pending acknowledgments
        self._flush_pending_acks()

        # Start background threads
        self._start_heartbeat_thread()
        self._start_polling_thread()

    def _register(self):
        """Register with the host server."""
        if self.client_id and self.config.get("token"):
            logger.info(f"Already registered as client #{self.client_id}")
            # Re-register to update IP if needed
            try:
                data = self.api.register()
                self.client_id = data["client_id"]
                self.config["client_id"] = data["client_id"]
                self.config["token"] = data["token"]
                self.api.set_token(data["token"])
                save_config(self.config)
            except Exception as e:
                logger.warning(f"Re-registration failed (will retry): {e}")
            return

        # First-time registration
        max_retries = 10
        for attempt in range(1, max_retries + 1):
            try:
                data = self.api.register()
                self.client_id = data["client_id"]
                self.config["client_id"] = data["client_id"]
                self.config["token"] = data["token"]
                save_config(self.config)
                logger.info(f"Registered as client #{self.client_id}")
                return
            except Exception as e:
                logger.warning(f"Registration attempt {attempt}/{max_retries} failed: {e}")
                if attempt < max_retries:
                    time.sleep(5)

        logger.error("Failed to register with host after all retries")

    def _restore_cached(self):
        """Show any cached unacknowledged notifications from previous session."""
        cached = self.cache.get_unacknowledged(self.client_id)
        for notif in cached:
            dlid = notif["delivery_log_id"]
            self._known_delivery_versions[dlid] = notif.get("display_count", 0)
            if not self.popup_manager.has_popup(dlid):
                self.popup_manager.show_notification({
                    "delivery_log_id": dlid,
                    "notification_id": notif["notification_id"],
                    "title": notif["title"],
                    "message": notif["message"],
                    "priority": notif["priority"],
                    "media_url": notif.get("media_url"),
                    "media_original_name": notif.get("media_original_name"),
                    "media_content_type": notif.get("media_content_type"),
                    "media_size_bytes": notif.get("media_size_bytes"),
                    "display_count": notif.get("display_count", 0),
                    "max_display_count": notif.get("max_display_count", 3),
                })
        if cached:
            logger.info(f"Restored {len(cached)} cached notifications")

    def _flush_pending_acks(self):
        """Send any pending acknowledgments that failed previously."""
        pending = self.cache.get_pending_acks()
        for ack in pending:
            success = self.api.acknowledge(
                ack["delivery_log_id"],
                ack["client_id"],
                ack.get("comment"),
            )
            if success:
                self.cache.remove_pending_ack(ack["delivery_log_id"])
                self.cache.mark_acknowledged(ack["delivery_log_id"])
                logger.info(f"Flushed pending ack for delivery #{ack['delivery_log_id']}")

    # ─── Background Threads ─────────────────────────────────────

    def _start_heartbeat_thread(self):
        """Start heartbeat thread that runs in the background."""
        interval = self.config.get("heartbeat_interval_seconds", 30)

        def heartbeat_loop():
            while self.running:
                if self.client_id:
                    self.api.heartbeat(self.client_id)
                time.sleep(interval)

        thread = threading.Thread(target=heartbeat_loop, daemon=True, name="heartbeat")
        thread.start()
        logger.info(f"Heartbeat thread started (interval={interval}s)")

    def _start_polling_thread(self):
        """Start polling thread that fetches new notifications."""
        interval = self.config.get("poll_interval_seconds", 5)

        def poll_loop():
            while self.running:
                if self.client_id:
                    notifications = self.api.poll_notifications(self.client_id)
                    if notifications:
                        # Filter out already-known notifications
                        new_notifs = [
                            n for n in notifications
                            if self._known_delivery_versions.get(n["delivery_log_id"]) != n.get("display_count", 0)
                        ]
                        if new_notifs:
                            self.signal_bridge.new_notifications.emit(new_notifs)
                time.sleep(interval)

        thread = threading.Thread(target=poll_loop, daemon=True, name="poller")
        thread.start()
        logger.info(f"Polling thread started (interval={interval}s)")

    # ─── Handlers (Qt Main Thread) ──────────────────────────────

    def _handle_notifications(self, notifications: list):
        """Handle new notifications from polling thread (called on Qt main thread)."""
        for notif in notifications:
            dlid = notif["delivery_log_id"]
            self._known_delivery_versions[dlid] = notif.get("display_count", 0)

            # Cache locally
            self.cache.store_notification(notif, self.client_id)

            # Update delivery status to "delivered"
            if self.client_id:
                self.api.update_delivery_status(dlid, self.client_id, "delivered")

            # Show popup
            self.popup_manager.show_notification(notif)

    def _on_displayed(self, delivery_log_id: int):
        """Called when a popup is shown to the user."""
        self.cache.mark_displayed(delivery_log_id)
        if self.client_id:
            self.api.update_delivery_status(delivery_log_id, self.client_id, "displayed")

    def _on_accept(self, delivery_log_id: int, comment: str):
        """Called when user clicks Accept on a popup."""
        logger.info(f"User accepted delivery #{delivery_log_id}" +
                     (f" with comment: {comment}" if comment else ""))

        success = self.api.acknowledge(delivery_log_id, self.client_id, comment)
        if success:
            self.cache.mark_acknowledged(delivery_log_id)
        else:
            # Queue for retry
            self.cache.queue_acknowledgment(delivery_log_id, self.client_id, comment)
            logger.warning(f"Queued ack for retry: delivery #{delivery_log_id}")

    def stop(self):
        """Stop the client."""
        self.running = False
        self.popup_manager.remove_all()
        self.cache.close()
        logger.info("Client stopped")


def create_tray_icon(app: QApplication, client: NotificationClient) -> QSystemTrayIcon:
    """Create a system tray icon with context menu."""
    # Create a simple icon programmatically
    pixmap = QPixmap(32, 32)
    pixmap.fill(QColor(0, 0, 0, 0))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setBrush(QColor(79, 125, 245))
    painter.setPen(Qt.NoPen)
    painter.drawEllipse(2, 2, 28, 28)
    painter.setPen(QColor(255, 255, 255))
    painter.setFont(QFont("Segoe UI", 14, QFont.Bold))
    painter.drawText(pixmap.rect(), Qt.AlignCenter, "N")
    painter.end()

    icon = QIcon(pixmap)
    tray = QSystemTrayIcon(icon, app)
    tray.setToolTip("LAN Notify Client")

    # Context menu
    menu = QMenu()

    status_action = QAction(f"Client #{client.client_id or '?'}", menu)
    status_action.setEnabled(False)
    menu.addAction(status_action)

    menu.addSeparator()

    quit_action = QAction("Quit", menu)
    quit_action.triggered.connect(lambda: (client.stop(), app.quit()))
    menu.addAction(quit_action)

    tray.setContextMenu(menu)
    tray.show()
    return tray


def main():
    """Main entry point for the client application."""
    parser = argparse.ArgumentParser(description="LAN Notify Client")
    parser.add_argument("--hostname", type=str, default=None,
                        help="Override hostname (for simulating multiple clients on one PC)")
    parser.add_argument("--config", type=str, default=None,
                        help="Path to config.json (for running multiple instances)")
    args = parser.parse_args()

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("LAN Notify Client")

    # Set application-wide font
    font = QFont("Segoe UI", 10)
    app.setFont(font)

    # Create and start the client
    client = NotificationClient(config_path=args.config, hostname_override=args.hostname)
    client.start()

    # System tray
    tray = create_tray_icon(app, client)

    # Periodic flush of pending acks (every 60 seconds)
    flush_timer = QTimer()
    flush_timer.timeout.connect(client._flush_pending_acks)
    flush_timer.start(60000)

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
