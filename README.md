# Centralized Persistent LAN Notification System

A host-controlled notification system for Windows LAN environments. One host PC sends persistent notifications to a group of Windows PCs via REST API. Client PCs display always-on-top sidebar popups that remain until the user accepts them.

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│  HOST PC                                                     │
│  ┌────────────────┐  ┌────────────┐  ┌──────────────────┐  │
│  │  FastAPI Server │──│  SQLite DB │  │  Admin Dashboard  │  │
│  │  (REST API)     │  └────────────┘  │  (Jinja2 HTML)   │  │
│  └───────┬────────┘                   └──────────────────┘  │
│          │                                                   │
└──────────┼───────────────────────────────────────────────────┘
           │ HTTP (LAN)
     ┌─────┼─────┬──────────┐
     │     │     │          │
┌────▼──┐ ┌▼───┐ ┌▼────┐ ┌──▼───┐
│ PC-01 │ │PC-02│ │PC-03│ │PC-04 │  ← PyQt5 Popup Clients
└───────┘ └────┘ └─────┘ └──────┘
```

## Features

- **Host Dashboard**: Create, schedule, and track notifications from a web UI
- **Priority Levels**: LOW, MEDIUM, CRITICAL with visual differentiation
- **Flexible Targeting**: Send to all, specific clients, groups, or IP ranges
- **Fixed Client Groups**: Assign PCs to ADs or Heads from the dashboard and target either group
- **Scheduling**: Immediate or time-scheduled notifications with expiry
- **Reminder Timer**: Popups repeat every 5 minutes up to 3 displays, then expire
- **Media Attachments**: Upload image, video, audio, or PDF media for clients to open from the popup
- **Persistent Popups**: Always-on-top, no auto-dismiss, comment before accept
- **Notification Stacking**: Multiple notifications stack vertically
- **Delivery Tracking**: Pending → Delivered → Displayed → Acknowledged
- **Offline Resilience**: Client caches notifications locally
- **Auto-Start**: Windows Task Scheduler integration

## Prerequisites

- **Python 3.8+** on both host and client machines
- **Windows 10/11** for client PCs (host can run on any OS)
- All machines on the **same LAN**

## Quick Start

### 1. Set Up the Host Server

```bash
cd host
pip install -r requirements.txt
```

Start the server:

```bash
# From the project root directory
python -m uvicorn host.main:app --host 0.0.0.0 --port 8000
```

Or run directly:

```bash
cd <project_root>
python -m host.main
```

The admin dashboard is available at `http://<host-ip>:8000`

**Default admin credentials:**
- Username: `admin`
- Password: `admin123`

> **Important**: Change the default credentials in `shared/constants.py` before deploying.

### 2. Set Up the Client

On each Windows client PC:

```bash
cd client
pip install -r requirements.txt
```

Create `client/config.json` from the template:
```bash
cp client/config.example.json client/config.json
```

Edit `client/config.json`:
```json
{
    "host_url": "http://<HOST_IP>:8000",
    "poll_interval_seconds": 5,
    "heartbeat_interval_seconds": 30,
    "client_id": null,
    "token": null,
    "log_level": "INFO"
}
```

Replace `<HOST_IP>` with the actual IP address of the host PC.

Run the client:

```bash
cd <project_root>
python -m client.main
```

The client will:
1. Register itself with the host
2. Save its token to `config.json`
3. Start heartbeat and polling loops
4. Show a system tray icon

### 3. Send a Notification

1. Open the dashboard: `http://<host-ip>:8000`
2. Login with admin credentials
3. Assign clients to **ADs** or **Heads** from the dashboard if you want group targeting
4. Click **"New Notification"**
5. Fill in the form: title, message, priority, target, and optional media
6. Click **"Send Notification"**
7. The notification will appear on the targeted clients within 5 seconds and repeat every 5 minutes up to 3 displays if not acknowledged

## Packaging the Client as EXE

Using PyInstaller:

```bash
cd client
pip install pyinstaller
pyinstaller --onefile --windowed --name LANNotifyClient --add-data "config.json;." main.py
```

The EXE will be in `client/dist/LANNotifyClient.exe`.

> **Note**: Copy `config.json` next to the EXE if using `--onefile` mode, or adjust the config path in `main.py`.

### For a more complete build with icon:

```bash
pyinstaller --onefile --windowed ^
    --name LANNotifyClient ^
    --add-data "config.json;." ^
    --hidden-import PyQt5.sip ^
    main.py
```

## Auto-Start on Windows Login

### Option A: Task Scheduler (Recommended)

Run the provided script as Administrator:

```bash
setup_task_scheduler.bat
```

This creates a scheduled task that starts the client 10 seconds after user login.

### Option B: Manual Setup

1. Open Task Scheduler (`taskschd.msc`)
2. Create Basic Task → Name: `LANNotifyClient`
3. Trigger: **When I log on**
4. Action: **Start a program** → Browse to `LANNotifyClient.exe`
5. Finish

### Option C: Startup Folder

1. Press `Win+R` → type `shell:startup`
2. Create a shortcut to `LANNotifyClient.exe` in the opened folder

## API Documentation

### Client Endpoints

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `POST` | `/api/register` | None | Register client (hostname + IP) |
| `POST` | `/api/heartbeat` | Bearer Token | Update online status |
| `GET` | `/api/notifications/{client_id}` | Bearer Token | Poll for notifications |
| `POST` | `/api/acknowledge` | Bearer Token | Acknowledge notification |
| `POST` | `/api/delivered` | Bearer Token | Update delivery status |

### Admin Endpoints

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `POST` | `/api/admin/login` | Credentials | Admin login |
| `GET` | `/api/admin/clients` | Session | List all clients |
| `POST` | `/api/admin/media` | Session | Upload notification media |
| `POST` | `/api/admin/notifications` | Session | Create notification |
| `GET` | `/api/admin/notifications` | Session | List notifications |
| `GET` | `/api/admin/delivery-status/{id}` | Session | Delivery tracking |
| `POST` | `/api/admin/groups` | Session | Create/update groups |
| `GET` | `/api/admin/groups` | Session | List groups |

### Example: Register Client

```bash
curl -X POST http://localhost:8000/api/register \
  -H "Content-Type: application/json" \
  -d '{"hostname": "WORKSTATION-01", "ip_address": "192.168.1.50"}'
```

Response:
```json
{
  "client_id": 1,
  "token": "a1b2c3d4e5f6...",
  "message": "Registration successful"
}
```

### Example: Create Notification

```bash
curl -X POST http://localhost:8000/api/admin/notifications \
  -H "Content-Type: application/json" \
  -H "Cookie: lan_notify_session=<session_token>" \
  -d '{
    "title": "System Maintenance",
    "message": "The server will be down for maintenance at 10 PM tonight.",
    "priority": "CRITICAL",
    "targets": [{"target_type": "all", "target_value": null}]
  }'
```

## Database Schema

The SQLite database (`host/lan_notify.db`) contains 4 tables:

- **clients**: Registered client PCs with hostname, IP, group, token, online status
- **notifications**: Admin-created notifications with title, message, priority, schedule
- **notification_targets**: Targeting rules (specific client, group, IP range, or all)
- **delivery_logs**: Per-client delivery tracking with timestamps and comments

## Project Structure

```
InternCFEES/
├── host/                          # Host server
│   ├── main.py                    # FastAPI entry point
│   ├── database.py                # SQLAlchemy engine & session
│   ├── models.py                  # ORM models (4 tables)
│   ├── schemas.py                 # Pydantic schemas
│   ├── auth.py                    # Token & session auth
│   ├── scheduler.py               # Background scheduler
│   ├── routes/
│   │   ├── clients.py             # Registration & heartbeat
│   │   ├── notifications.py       # CRUD & delivery tracking
│   │   └── dashboard.py           # Web dashboard pages
│   ├── templates/                 # Jinja2 HTML templates
│   ├── static/                    # CSS & JS
│   └── requirements.txt
├── client/                        # Client application
│   ├── main.py                    # Entry point & orchestrator
│   ├── api.py                     # HTTP client
│   ├── popup.py                   # PyQt5 popup UI
│   ├── cache.py                   # Local SQLite cache
│   ├── config.json                # Configuration
│   └── requirements.txt
├── shared/
│   └── constants.py               # Shared enums & constants
├── setup_task_scheduler.bat       # Windows auto-start setup
└── README.md
```

## Configuration

### Host Configuration

Edit `shared/constants.py` to change:
- Admin credentials (`DEFAULT_ADMIN_USERNAME`, `DEFAULT_ADMIN_PASSWORD`)
- Session secret (`ADMIN_SESSION_SECRET`)
- Online threshold (`ONLINE_THRESHOLD`)
- Default port (`DEFAULT_HOST_PORT`)

### Client Configuration

Edit `client/config.json`:
- `host_url`: URL of the host server
- `poll_interval_seconds`: How often to check for notifications (default: 5)
- `heartbeat_interval_seconds`: How often to send heartbeat (default: 30)

## Troubleshooting

| Problem | Solution |
|---------|----------|
| Client can't connect to host | Check firewall rules, ensure port 8000 is open |
| Popup doesn't appear | Check if another instance is already running |
| Client shows as offline | Verify heartbeat is running, check network |
| Notifications not arriving | Check targeting rules, verify client is registered |
| EXE crashes on startup | Run from command line to see error output |

## Security Notes

- This system is designed for **LAN-only** use
- Change default admin credentials before deployment
- Tokens are auto-generated UUIDs — no manual management needed
- No data is sent outside the local network
- No sound alerts — popups are visual only

## License

Internal use only — Internship project.
