# FRIDAY Mobile Subsystem

Control your Android phone by voice through JARVIS over Wi-Fi.

---

## Overview

FRIDAY is a WebSocket-based mobile execution subsystem built into JARVIS. It lets you control your Android phone using natural language commands — the same way you control your desktop. Commands prefixed with `friday` are intercepted at Layer -0B in `jarvis.py` and routed entirely through FRIDAY. Desktop execution is structurally impossible for any `friday ...` command.

**Architecture:**
```
jarvis.py  →  FridayAgent  →  FridayServer (WebSocket)  →  Android FRIDAY app
```

The FRIDAY Flutter app on your phone connects to JARVIS over your local Wi-Fi network. Once connected, JARVIS can send commands to the phone and receive results, telemetry, and notifications.

---

## Setup

### 1. Configure `.env`

```bash
FRIDAY_HOST=0.0.0.0          # bind to all interfaces (recommended)
FRIDAY_PORT=8765              # WebSocket port
FRIDAY_SECRET_TOKEN=friday-secret   # change this to something random
```

### 2. Install the FRIDAY app

Build and install the Flutter app from `FRIDAY/jarvis_mobile/` on your Android device.

### 3. Configure the app

In the FRIDAY app settings:
- Set **Server IP** to your PC's local IP address (shown in JARVIS console on first `friday` command)
- Set **Token** to match `FRIDAY_SECRET_TOKEN` in your `.env`
- Make sure both devices are on the **same Wi-Fi network**

### 4. Start FRIDAY

FRIDAY starts automatically on the first `friday` command:

```
INPUT > friday test
```

JARVIS will print the WebSocket endpoint and wait for the app to connect.

---

## Commands

### Connectivity

```
friday test                     # ping the phone, confirm connection
```

### Flashlight

```
friday turn on flashlight
friday turn off flashlight
friday toggle flashlight
```

### Calls & Messages

```
friday call mom
friday call John
friday send message to Sarah saying I'm on my way
friday text Adish hello
```

### Volume

```
friday volume up
friday volume down
friday mute
friday unmute
friday volume up 3 steps
```

### Brightness

```
friday brightness 50
friday brightness up
friday brightness down
```

### Wi-Fi

```
friday wifi on
friday wifi off
friday toggle wifi
```

### Bluetooth

```
friday bluetooth on
friday bluetooth off
friday toggle bluetooth
```

### Hotspot / Tethering

```
friday hotspot on
friday hotspot off
friday toggle hotspot
```

### Do Not Disturb

```
friday do not disturb on
friday dnd off
friday toggle dnd
```

### Battery

```
friday battery                  # reads from live telemetry cache — instant, no round-trip
```

### Screenshot

```
friday screenshot               # takes a screenshot on the phone
```

### Open App

```
friday open spotify
friday open camera
friday open settings
```

### Alarms & Timers

```
friday set alarm for 7am
friday set alarm for 6:30
friday set a timer for 10 minutes
friday set a timer for 30 seconds
```

### Media Controls

```
friday play
friday pause
friday next
friday previous
```

### Location

```
friday share my location with mom
friday send location to John
```

---

## How It Works

### Connection Lifecycle

```
1. JARVIS starts FridayServer on ws://0.0.0.0:8765/ws
2. FRIDAY app sends HELLO { token, device_id, device_name, platform, app_version }
3. Server validates token → sends WELCOME { reconnect_delay, heartbeat_interval }
4. Server sends PING every 20s → app replies PONG
5. JARVIS sends COMMAND { action, params } → app executes → sends RESULT { status, message }
6. App sends STATUS (battery, Wi-Fi) periodically → stored in TelemetryStore
7. App sends NOTIFICATION on new phone notifications → stored in NotificationStore
```

### Command Routing

Every `friday ...` command goes through `CommandRouter` which maps natural language to a canonical action:

| Natural Language | Action | Payload |
|-----------------|--------|---------|
| `turn on flashlight` | `flashlight_on` | `{}` |
| `call mom` | `call` | `{ contact: "mom" }` |
| `volume up 3 steps` | `volume_up` | `{ steps: 3 }` |
| `brightness 75` | `brightness_set` | `{ level: 75 }` |
| `wifi off` | `wifi_off` | `{}` |
| `set alarm for 7am` | `alarm_set` | `{ time: "7am", label: "JARVIS alarm" }` |
| `set timer for 5 minutes` | `timer_set` | `{ duration_seconds: 300 }` |
| `battery` | `battery_status` | `{}` (reads from cache) |

If no handler matches, FRIDAY speaks an error and returns — it never falls through to desktop JARVIS execution.

### Battery Status (No Round-Trip)

Battery queries are answered instantly from the `TelemetryStore` cache — no WebSocket round-trip needed. The FRIDAY app pushes telemetry periodically, so the data is always fresh.

```
INPUT > friday battery
JARVIS: Battery is at 73 percent, not charging, Boss.
```

If the data is stale (> 2 minutes old), JARVIS says so:
```
JARVIS: Last known battery was 73 percent, but that data is 180 seconds old, Boss.
```

---

## Console Output

When FRIDAY starts, JARVIS prints a clear banner:

```
[12:34:56] [FRIDAY] ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
[12:34:56] [FRIDAY] FRIDAY WebSocket server ONLINE
[12:34:56] [FRIDAY]   Endpoint  : ws://192.168.1.5:8765/ws
[12:34:56] [FRIDAY]   Health    : http://192.168.1.5:8765/health
[12:34:56] [FRIDAY]   Token     : frid****
[12:34:56] [FRIDAY] ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
[12:34:56] [FRIDAY] Waiting for FRIDAY app to connect…
[12:34:56] [FRIDAY]   → Open the FRIDAY app on your phone
[12:34:56] [FRIDAY]   → Make sure phone is on the same Wi-Fi as this PC
[12:34:56] [FRIDAY]   → Set server IP to 192.168.1.5 in the app
```

When the phone connects:
```
[12:35:10] [FRIDAY] ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
[12:35:10] [FRIDAY] PHONE CONNECTED
[12:35:10] [FRIDAY]   Name     : Vansh's Phone
[12:35:10] [FRIDAY]   Platform : android
[12:35:10] [FRIDAY]   Version  : 1.0.0
[12:35:10] [FRIDAY]   Total    : 1 device(s) online
```

---

## HTTP Endpoints

While FRIDAY is running, two HTTP endpoints are available:

| Endpoint | Description |
|----------|-------------|
| `GET /health` | Server status, device count |
| `GET /devices` | List of connected devices with metadata |

---

## Troubleshooting

**"No phone connected, Boss."**
- Make sure the FRIDAY app is open and running
- Confirm both devices are on the same Wi-Fi network
- Check the server IP in the app matches what JARVIS printed
- Try `friday test` after the app shows "Connected"

**"FRIDAY connection test failed"**
- Check `FRIDAY_SECRET_TOKEN` matches in both `.env` and the app
- Check `FRIDAY_PORT=8765` is not blocked by Windows Firewall
- Try temporarily disabling the firewall to test

**Command not recognised**
- FRIDAY uses rule-based routing — check the command list above
- Unrecognised commands are spoken back to you and never reach the desktop

**Battery shows stale data**
- The app pushes telemetry periodically — wait a few seconds and try again
- If the app is in the background, Android may throttle background tasks

---

## Configuration Reference

| Variable | Default | Description |
|----------|---------|-------------|
| `FRIDAY_HOST` | `0.0.0.0` | Interface to bind (0.0.0.0 = all) |
| `FRIDAY_PORT` | `8765` | WebSocket server port |
| `FRIDAY_SECRET_TOKEN` | `friday-secret` | Shared auth token — change this |
| `FRIDAY_HEARTBEAT_INTERVAL` | `20.0` | Seconds between server PINGs |
| `FRIDAY_HEARTBEAT_TIMEOUT` | `60.0` | Seconds before device considered dead |
| `FRIDAY_COMMAND_TIMEOUT` | `15.0` | Seconds to wait for a RESULT |
| `FRIDAY_CONNECT_TIMEOUT` | `10.0` | Seconds to wait for HELLO handshake |
| `FRIDAY_RECONNECT_DELAY` | `3.0` | Hint sent to app: reconnect delay |
| `FRIDAY_MAX_RECONNECT_TRIES` | `10` | Hint sent to app: max reconnect attempts |

---

## Implementation

| File | Role |
|------|------|
| `FRIDAY/friday_core/agent.py` | Top-level interface — `FridayAgent` used by `jarvis.py` |
| `FRIDAY/friday_core/websocket_server.py` | Async FastAPI WebSocket server |
| `FRIDAY/friday_core/command_router.py` | Natural language → structured action mapping |
| `FRIDAY/friday_core/device_registry.py` | Tracks connected devices, heartbeat state |
| `FRIDAY/friday_core/protocol.py` | Shared JSON message schema (HELLO, COMMAND, RESULT, etc.) |
| `FRIDAY/friday_core/telemetry_store.py` | Battery/Wi-Fi telemetry cache |
| `FRIDAY/friday_core/notification_store.py` | Phone notification cache |
| `FRIDAY/friday_core/config.py` | Reads all `FRIDAY_*` env vars |
| `FRIDAY/jarvis_mobile/` | Flutter Android app source |

---

## See Also

- [ARCHITECTURE.md](ARCHITECTURE.md) — FRIDAY data flow diagram
- [VOICE_AND_RATE_LIMITING.md](VOICE_AND_RATE_LIMITING.md) — Voice output used by FRIDAY responses
- [REPLY_SYSTEM.md](REPLY_SYSTEM.md) — WhatsApp messaging (desktop-side)
