"""
PyQt5 popup notification system for the LAN Notify client.
Displays persistent bottom-right sidebar popups that stack vertically.
"""
import logging
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTextEdit, QGraphicsDropShadowEffect, QSizePolicy, QApplication
)
from PyQt5.QtCore import Qt, QPropertyAnimation, QEasingCurve, pyqtSignal, QPoint, QTimer, QUrl
from PyQt5.QtGui import QFont, QColor, QPalette, QPainter, QPainterPath, QBrush, QDesktopServices

logger = logging.getLogger("lan_notify.client.popup")

# ─── Constants ──────────────────────────────────────────────────
POPUP_WIDTH = 380
POPUP_MARGIN = 16
POPUP_SPACING = 8
TASKBAR_HEIGHT = 48

# Priority color schemes
PRIORITY_COLORS = {
    "LOW": {
        "border": "#4a90d9",
        "bg": "#1a2332",
        "header_bg": "#1e2a3d",
        "badge_bg": "#1e3a5f",
        "badge_text": "#7dd3fc",
        "title": "#e0e6ed",
    },
    "MEDIUM": {
        "border": "#e6a817",
        "bg": "#2a2210",
        "header_bg": "#332a14",
        "badge_bg": "#4a3520",
        "badge_text": "#fbbf24",
        "title": "#f0e6d0",
    },
    "CRITICAL": {
        "border": "#e53e3e",
        "bg": "#2a1515",
        "header_bg": "#331a1a",
        "badge_bg": "#4a1c1c",
        "badge_text": "#fca5a5",
        "title": "#fce0e0",
    },
}


class NotificationPopup(QWidget):
    """
    A single notification popup widget.
    Displays title, message, priority badge, comment box, accept and minimize buttons.
    """
    accepted = pyqtSignal(int, str)  # delivery_log_id, comment
    minimized_signal = pyqtSignal(int)  # delivery_log_id
    restored_signal = pyqtSignal(int)  # delivery_log_id

    def __init__(self, notification: dict, parent=None):
        super().__init__(parent)
        self.notification = notification
        self.delivery_log_id = notification["delivery_log_id"]
        self.priority = notification.get("priority", "LOW")
        self.media_url = notification.get("media_url")
        self.is_minimized = False
        self._expanded_height = 0

        self.colors = PRIORITY_COLORS.get(self.priority, PRIORITY_COLORS["LOW"])
        self._setup_window()
        self._build_ui()
        self._apply_styles()

    def _setup_window(self):
        """Configure window flags for an always-on-top popup."""
        self.setWindowFlags(
            Qt.WindowStaysOnTopHint |
            Qt.FramelessWindowHint |
            Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(POPUP_WIDTH)
        self.setMinimumHeight(40)

    def bring_to_front(self):
        """Make the popup visible above normal app windows."""
        self.show()
        self.raise_()
        self.activateWindow()

    def _build_ui(self):
        """Build the popup layout."""
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)

        # Container widget (for rounded corners and border)
        self.container = QWidget()
        self.container.setObjectName("popupContainer")
        container_layout = QVBoxLayout(self.container)
        container_layout.setContentsMargins(0, 0, 0, 0)
        container_layout.setSpacing(0)

        # ── Header row ──
        self.header = QWidget()
        self.header.setObjectName("popupHeader")
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(16, 12, 12, 12)
        header_layout.setSpacing(8)

        # Priority badge
        self.badge = QLabel(self.priority)
        self.badge.setObjectName("priorityBadge")
        self.badge.setFixedHeight(22)
        header_layout.addWidget(self.badge)

        # Title
        self.title_label = QLabel(self.notification.get("title", "Notification"))
        self.title_label.setObjectName("popupTitle")
        self.title_label.setWordWrap(False)
        self.title_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        header_layout.addWidget(self.title_label, 1)

        # Minimize/Restore button
        self.minimize_btn = QPushButton("—")
        self.minimize_btn.setObjectName("minimizeBtn")
        self.minimize_btn.setFixedSize(28, 28)
        self.minimize_btn.setCursor(Qt.PointingHandCursor)
        self.minimize_btn.clicked.connect(self._toggle_minimize)
        header_layout.addWidget(self.minimize_btn)

        container_layout.addWidget(self.header)

        # ── Body (collapsible) ──
        self.body = QWidget()
        self.body.setObjectName("popupBody")
        body_layout = QVBoxLayout(self.body)
        body_layout.setContentsMargins(16, 12, 16, 16)
        body_layout.setSpacing(12)

        # Message text
        self.message_label = QLabel(self.notification.get("message", ""))
        self.message_label.setObjectName("popupMessage")
        self.message_label.setWordWrap(True)
        self.message_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        body_layout.addWidget(self.message_label)

        if self.media_url:
            media_layout = QHBoxLayout()
            media_layout.setSpacing(8)

            original_media_name = self.notification.get("media_original_name") or "Attached media"
            display_media_name = original_media_name
            if len(display_media_name) > 34:
                display_media_name = f"{display_media_name[:21]}...{display_media_name[-10:]}"

            media_name = QLabel(display_media_name)
            media_name.setObjectName("mediaName")
            media_name.setToolTip(original_media_name)
            media_name.setWordWrap(False)
            media_name.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            media_layout.addWidget(media_name, 1)

            self.media_btn = QPushButton("Open Media")
            self.media_btn.setObjectName("mediaBtn")
            self.media_btn.setCursor(Qt.PointingHandCursor)
            self.media_btn.setFixedHeight(32)
            self.media_btn.clicked.connect(self._open_media)
            media_layout.addWidget(self.media_btn)

            body_layout.addLayout(media_layout)

        # Comment input
        comment_label = QLabel("Comment (optional):")
        comment_label.setObjectName("commentLabel")
        body_layout.addWidget(comment_label)

        self.comment_input = QTextEdit()
        self.comment_input.setObjectName("commentInput")
        self.comment_input.setPlaceholderText("Enter a comment before accepting...")
        self.comment_input.setFixedHeight(60)
        body_layout.addWidget(self.comment_input)

        # Action buttons
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(8)

        self.accept_btn = QPushButton("✓  Accept")
        self.accept_btn.setObjectName("acceptBtn")
        self.accept_btn.setCursor(Qt.PointingHandCursor)
        self.accept_btn.setFixedHeight(36)
        self.accept_btn.clicked.connect(self._on_accept)
        btn_layout.addWidget(self.accept_btn)

        body_layout.addLayout(btn_layout)
        container_layout.addWidget(self.body)

        self.main_layout.addWidget(self.container)

        # Add shadow effect
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(24)
        shadow.setColor(QColor(0, 0, 0, 120))
        shadow.setOffset(0, 4)
        self.container.setGraphicsEffect(shadow)

    def _apply_styles(self):
        """Apply priority-based CSS styling."""
        c = self.colors
        self.setStyleSheet(f"""
            #popupContainer {{
                background: {c['bg']};
                border: 1px solid {c['border']};
                border-left: 4px solid {c['border']};
                border-radius: 10px;
            }}
            #popupHeader {{
                background: {c['header_bg']};
                border-top-left-radius: 10px;
                border-top-right-radius: 10px;
                border-bottom: 1px solid rgba(255,255,255,0.06);
            }}
            #priorityBadge {{
                background: {c['badge_bg']};
                color: {c['badge_text']};
                font-size: 10px;
                font-weight: 700;
                padding: 2px 10px;
                border-radius: 11px;
                letter-spacing: 0.5px;
            }}
            #popupTitle {{
                color: {c['title']};
                font-size: 14px;
                font-weight: 600;
            }}
            #minimizeBtn {{
                background: transparent;
                color: #8b8fa3;
                border: 1px solid rgba(255,255,255,0.1);
                border-radius: 6px;
                font-size: 14px;
                font-weight: 700;
            }}
            #minimizeBtn:hover {{
                background: rgba(255,255,255,0.08);
                color: #e0e0e0;
            }}
            #popupBody {{
                background: transparent;
            }}
            #popupMessage {{
                color: #b0b4c4;
                font-size: 13px;
                line-height: 1.5;
            }}
            #mediaName {{
                color: #d0d4e0;
                font-size: 12px;
            }}
            #mediaBtn {{
                background: rgba(255,255,255,0.08);
                color: #e0e6ed;
                border: 1px solid rgba(255,255,255,0.14);
                border-radius: 6px;
                font-size: 12px;
                font-weight: 600;
                padding: 0 12px;
            }}
            #mediaBtn:hover {{
                background: rgba(255,255,255,0.14);
                border-color: {c['border']};
            }}
            #commentLabel {{
                color: #6b7080;
                font-size: 11px;
                font-weight: 600;
                text-transform: uppercase;
                letter-spacing: 0.5px;
            }}
            #commentInput {{
                background: rgba(0,0,0,0.25);
                color: #d0d4e0;
                border: 1px solid rgba(255,255,255,0.08);
                border-radius: 6px;
                padding: 8px;
                font-size: 12px;
                font-family: 'Segoe UI', sans-serif;
            }}
            #commentInput:focus {{
                border-color: {c['border']};
            }}
            #acceptBtn {{
                background: {c['border']};
                color: white;
                border: none;
                border-radius: 6px;
                font-size: 13px;
                font-weight: 600;
                padding: 0 20px;
            }}
            #acceptBtn:hover {{
                opacity: 0.85;
            }}
        """)

        # Set font
        font = QFont("Segoe UI", 10)
        self.setFont(font)

    def _toggle_minimize(self):
        """Toggle between minimized (header only) and expanded view."""
        if self.is_minimized:
            self.body.show()
            self.minimize_btn.setText("—")
            self.is_minimized = False
            self.adjustSize()
            self.restored_signal.emit(self.delivery_log_id)
        else:
            self._expanded_height = self.height()
            self.body.hide()
            self.minimize_btn.setText("□")
            self.is_minimized = True
            self.adjustSize()
            self.minimized_signal.emit(self.delivery_log_id)

    def _on_accept(self):
        """Handle accept button click."""
        comment = self.comment_input.toPlainText().strip()
        self.accepted.emit(self.delivery_log_id, comment)

    def _open_media(self):
        """Open attached media with the system default handler."""
        if not self.media_url:
            return
        if not QDesktopServices.openUrl(QUrl(self.media_url)):
            logger.warning(f"Could not open media URL: {self.media_url}")

    def get_height(self):
        """Get the current height of the popup."""
        self.adjustSize()
        return self.sizeHint().height()


class PopupManager:
    """
    Manages a stack of notification popups in the bottom-right corner.
    Handles positioning, stacking, and animations.
    """

    def __init__(self):
        self.popups = {}  # delivery_log_id -> NotificationPopup
        self._on_accept_callback = None
        self._on_display_callback = None

    def set_accept_callback(self, callback):
        """Set callback for when user accepts a notification: callback(delivery_log_id, comment)"""
        self._on_accept_callback = callback

    def set_display_callback(self, callback):
        """Set callback for when a notification is displayed: callback(delivery_log_id)"""
        self._on_display_callback = callback

    def show_notification(self, notification: dict):
        """Show a notification popup or bring an existing reminder to the front."""
        dlid = notification["delivery_log_id"]

        if dlid in self.popups:
            popup = self.popups[dlid]
            if popup.is_minimized:
                popup._toggle_minimize()
            popup.bring_to_front()
            if self._on_display_callback:
                self._on_display_callback(dlid)
            logger.info(f"Reminder popup for delivery #{dlid}: {notification.get('title')}")
            return

        popup = NotificationPopup(notification)
        popup.accepted.connect(self._handle_accept)
        popup.minimized_signal.connect(lambda _: self._reposition())
        popup.restored_signal.connect(lambda _: self._reposition())

        self.popups[dlid] = popup
        popup.bring_to_front()
        popup.adjustSize()

        # Trigger display callback
        if self._on_display_callback:
            self._on_display_callback(dlid)

        self._reposition()
        popup.bring_to_front()
        logger.info(f"Showing popup for delivery #{dlid}: {notification.get('title')}")

    def _handle_accept(self, delivery_log_id: int, comment: str):
        """Handle popup acceptance."""
        popup = self.popups.pop(delivery_log_id, None)
        if popup:
            popup.close()
            popup.deleteLater()

        if self._on_accept_callback:
            self._on_accept_callback(delivery_log_id, comment)

        self._reposition()

    def _reposition(self):
        """Recalculate and animate all popup positions in the stack."""
        screen = QApplication.primaryScreen()
        if not screen:
            return

        screen_geo = screen.availableGeometry()
        x = screen_geo.right() - POPUP_WIDTH - POPUP_MARGIN
        y = screen_geo.bottom() - POPUP_MARGIN

        # Stack from bottom, newest on top (but visually at top of stack = higher y)
        # We iterate in order and place from bottom up
        sorted_popups = list(self.popups.values())

        for popup in sorted_popups:
            popup.adjustSize()
            h = popup.sizeHint().height()
            y -= h
            target_pos = QPoint(x, y)

            if popup.pos() != target_pos:
                popup.move(target_pos)
                logger.info(
                    f"Popup delivery #{popup.delivery_log_id} positioned at "
                    f"x={target_pos.x()}, y={target_pos.y()}, h={h}"
                )

            y -= POPUP_SPACING

    def remove_all(self):
        """Remove all popups."""
        for popup in list(self.popups.values()):
            popup.close()
            popup.deleteLater()
        self.popups.clear()

    def has_popup(self, delivery_log_id: int) -> bool:
        """Check if a popup is already showing for this delivery."""
        return delivery_log_id in self.popups

    @property
    def count(self) -> int:
        return len(self.popups)
