"""
HTTP API client for communicating with the LAN Notify host server.
Handles registration, heartbeat, notification polling, and acknowledgment.
"""
import socket
import logging
import requests
from typing import Optional, List

logger = logging.getLogger("lan_notify.client.api")

# Timeout for all HTTP requests (connect, read) in seconds
REQUEST_TIMEOUT = (5, 10)


class HostAPI:
    """HTTP client for the LAN Notify host server."""

    def __init__(self, host_url: str, token: Optional[str] = None, hostname_override: Optional[str] = None):
        self.host_url = host_url.rstrip("/")
        self.token = token
        self.hostname_override = hostname_override
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        if token:
            self.session.headers["Authorization"] = f"Bearer {token}"

    def set_token(self, token: str):
        """Update the auth token."""
        self.token = token
        self.session.headers["Authorization"] = f"Bearer {token}"

    def _url(self, path: str) -> str:
        return f"{self.host_url}{path}"

    # ─── Registration ────────────────────────────────────────────

    def register(self) -> dict:
        """
        Register this client with the host.
        Returns {"client_id": int, "token": str}.
        """
        hostname = self.hostname_override or socket.gethostname()
        ip_address = self._get_local_ip()

        logger.info(f"Registering with host: hostname={hostname}, ip={ip_address}")
        resp = self.session.post(
            self._url("/api/register"),
            json={"hostname": hostname, "ip_address": ip_address},
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
        self.set_token(data["token"])
        logger.info(f"Registered successfully: client_id={data['client_id']}")
        return data

    # ─── Heartbeat ───────────────────────────────────────────────

    def heartbeat(self, client_id: int) -> bool:
        """Send heartbeat to host. Returns True if successful."""
        try:
            ip_address = self._get_local_ip()
            resp = self.session.post(
                self._url("/api/heartbeat"),
                json={"client_id": client_id, "ip_address": ip_address},
                timeout=REQUEST_TIMEOUT,
            )
            resp.raise_for_status()
            return True
        except Exception as e:
            logger.warning(f"Heartbeat failed: {e}")
            return False

    # ─── Poll Notifications ─────────────────────────────────────

    def poll_notifications(self, client_id: int) -> List[dict]:
        """
        Fetch pending notifications for this client.
        Returns list of notification dicts.
        """
        try:
            resp = self.session.get(
                self._url(f"/api/notifications/{client_id}"),
                timeout=REQUEST_TIMEOUT,
            )
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.warning(f"Poll failed: {e}")
            return []

    # ─── Update Delivery Status ──────────────────────────────────

    def update_delivery_status(self, delivery_log_id: int, client_id: int, status: str) -> bool:
        """Mark a notification as delivered or displayed."""
        try:
            resp = self.session.post(
                self._url("/api/delivered"),
                json={
                    "delivery_log_id": delivery_log_id,
                    "client_id": client_id,
                    "status": status,
                },
                timeout=REQUEST_TIMEOUT,
            )
            resp.raise_for_status()
            return True
        except Exception as e:
            logger.warning(f"Delivery status update failed: {e}")
            return False

    # ─── Acknowledge ─────────────────────────────────────────────

    def acknowledge(self, delivery_log_id: int, client_id: int, comment: str = None) -> bool:
        """Acknowledge a notification with optional comment."""
        try:
            payload = {
                "delivery_log_id": delivery_log_id,
                "client_id": client_id,
            }
            if comment:
                payload["comment"] = comment

            resp = self.session.post(
                self._url("/api/acknowledge"),
                json=payload,
                timeout=REQUEST_TIMEOUT,
            )
            resp.raise_for_status()
            logger.info(f"Acknowledged delivery #{delivery_log_id}")
            return True
        except Exception as e:
            logger.warning(f"Acknowledge failed: {e}")
            return False

    # ─── Utility ─────────────────────────────────────────────────

    def is_host_reachable(self) -> bool:
        """Check if the host server is reachable."""
        try:
            resp = self.session.get(self._url("/health"), timeout=(3, 5))
            return resp.status_code == 200
        except Exception:
            return False

    @staticmethod
    def _get_local_ip() -> str:
        """Get the local IP address used for LAN communication."""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            return "127.0.0.1"
