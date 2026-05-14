# FRIDAY: The Mobile Subsystem

## Overview
FRIDAY acts as J.A.R.V.I.S.'s proxy on Android devices. It is a bidirectional intelligence bridge consisting of a Flutter-based mobile application and a Python-based asynchronous FastAPI WebSocket server (`friday_core/websocket_server.py`) running within the desktop JARVIS orchestrator.

## Core Capabilities
- **Notification Mirroring & Intelligence:** Captures incoming Android notifications and securely transmits them to JARVIS. The Notification Intelligence engine parses these to suggest AI-generated replies.
- **Bi-Directional Commands:** JARVIS can send commands to the phone (e.g., mute ringer, lock screen, dial contact) without cloud intervention.
- **Hardware Telemetry:** Streams battery levels, Wi-Fi status, and screen state via periodic background heartbeats.

## Architecture

```mermaid
graph LR
    subgraph Android Device
        APP[FRIDAY App]
        SVC[Background Service]
        NOTIF[Notification Listener]
    end

    subgraph JARVIS Desktop
        WS[FastAPI WebSocket]
        BUS[Event Bus]
        AUTH[Device Registry]
    end

    NOTIF --> SVC
    SVC -->|JSON Payloads| APP
    APP -->|WSS| WS
    
    WS <--> AUTH
    WS -->|Publish| BUS
    BUS -->|Subscribe| WS
```

## Protocol & Security
FRIDAY operates entirely on the Local Area Network (LAN). No data leaves the local router. 
- **Handshake (`HELLO`):** The device establishes a connection by providing a Pre-Shared Key (PSK) token configured in JARVIS's `.env`.
- **Heartbeat (`PING/PONG`):** The server issues a `PING` every `HEARTBEAT_INTERVAL`. If the client fails to `PONG`, the Health Manager marks the subsystem as `DEGRADED`.
- **Payloads:** All messages use a strict, strongly-typed JSON schema with explicit `type` enumerations (e.g., `NOTIFICATION`, `TELEMETRY`, `RESULT`).

## Command Execution
JARVIS modules can issue mobile commands utilizing `send_command_threadsafe`. The request suspends a Future in the Python async loop, which resolves asynchronously when the device responds with a `RESULT` payload, achieving non-blocking synchronous-like semantics in the UI.
