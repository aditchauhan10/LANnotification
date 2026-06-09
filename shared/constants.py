"""
Shared constants for the LAN Notification System.
Used by both host and client components.
"""

# ─── Priority Levels ────────────────────────────────────────────────
class Priority:
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    CRITICAL = "CRITICAL"
    ALL = [LOW, MEDIUM, CRITICAL]


# ─── Notification Status ────────────────────────────────────────────
class NotificationStatus:
    DRAFT = "draft"
    ACTIVE = "active"
    EXPIRED = "expired"
    CANCELLED = "cancelled"
    ALL = [DRAFT, ACTIVE, EXPIRED, CANCELLED]


# ─── Delivery Status ────────────────────────────────────────────────
class DeliveryStatus:
    PENDING = "pending"
    DELIVERED = "delivered"
    DISPLAYED = "displayed"
    ACKNOWLEDGED = "acknowledged"


# ─── Target Types ───────────────────────────────────────────────────
class TargetType:
    CLIENT = "client"
    GROUP = "group"
    IP_RANGE = "ip_range"
    ALL = "all"


# ─── Admin-managed Groups ───────────────────────────────────────────
class ClientGroup:
    ADS = "ADs"
    HEADS = "Heads"
    ALL = [ADS, HEADS]


# ─── Escalation Groups ──────────────────────────────────────────────
class EscalationGroup:
    ALL = "ALL"
    ADS = "ADS"
    HEADS = "HEADS"
    VALUES = [ALL, ADS, HEADS]


# ─── Designations ───────────────────────────────────────────────────
DESIGNATIONS = [
    "Scientist B",
    "Scientist C",
    "Scientist D",
    "Scientist E",
    "Scientist F",
    "Scientist G",
]


# ─── Reminder Policy ────────────────────────────────────────────────
REMINDER_INTERVAL_SECONDS = 300
MAX_DISPLAY_COUNT = 3


# ─── API Paths ──────────────────────────────────────────────────────
API_PREFIX = "/api"

# Client-facing endpoints
REGISTER_PATH = f"{API_PREFIX}/register"
HEARTBEAT_PATH = f"{API_PREFIX}/heartbeat"
CLIENT_NOTIFICATIONS_PATH = f"{API_PREFIX}/notifications"  # + /{client_id}
ACKNOWLEDGE_PATH = f"{API_PREFIX}/acknowledge"
DELIVERED_PATH = f"{API_PREFIX}/delivered"

# Admin-facing endpoints
ADMIN_PREFIX = f"{API_PREFIX}/admin"
ADMIN_LOGIN_PATH = f"{ADMIN_PREFIX}/login"
ADMIN_CLIENTS_PATH = f"{ADMIN_PREFIX}/clients"
ADMIN_MEDIA_PATH = f"{ADMIN_PREFIX}/media"
ADMIN_NOTIFICATIONS_PATH = f"{ADMIN_PREFIX}/notifications"
ADMIN_DELIVERY_STATUS_PATH = f"{ADMIN_PREFIX}/delivery-status"  # + /{notification_id}
ADMIN_GROUPS_PATH = f"{ADMIN_PREFIX}/groups"

# ─── Defaults ───────────────────────────────────────────────────────
DEFAULT_POLL_INTERVAL = 5        # seconds
DEFAULT_HEARTBEAT_INTERVAL = 30  # seconds
ONLINE_THRESHOLD = 60            # seconds — client is offline if last_seen > this
DEFAULT_HOST_PORT = 8000
DEFAULT_ADMIN_USERNAME = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"  # Change in production
ADMIN_SESSION_SECRET = "lan-notify-secret-key-change-me"
